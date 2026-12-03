"""Patch Atlas DZE Sync: a small Windows app around dze_sync.py.

Double-click it to set up: your Patch Atlas community ID and sync key, the folders of .dze
files (each with a build type), and how often to sync. It then syncs in the background on a
schedule (Windows Task Scheduler runs it with --run, so no window ever opens), and you can open
it again any time to change settings, sync now or read the log.

Settings, the list of already-sent files and the log live in %APPDATA%\\Patch Atlas DZE Sync.
Built into one .exe with Build-Exe.cmd (PyInstaller); also runs as a plain script.

  PatchAtlasDzeSync.exe          open the settings window
  PatchAtlasDzeSync.exe --run    sync once, silently (what the schedule runs)
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import dze_sync

APP = "Patch Atlas DZE Sync"
EXE_NAME = "PatchAtlasDzeSync.exe"
TASK = "Patch Atlas DZE sync"          # same name as the old Setup-Hourly-Sync.cmd task, so it replaces it
FROZEN = getattr(sys, "frozen", False)
WINDOWS = os.name == "nt"

DATA = Path(os.environ.get("APPDATA") or Path.home()) / APP
CFG = DATA / "config.json"
STATE = DATA / "state.json"
LOG = DATA / "sync.log"
STATUS = DATA / "last_run.json"
LOCK = DATA / "running.lock"
INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Programs" / APP
SHORTCUT = Path(os.environ.get("APPDATA") or Path.home()) / "Microsoft/Windows/Start Menu/Programs" / (APP + ".lnk")
NO_WINDOW = 0x08000000 if WINDOWS else 0   # CREATE_NO_WINDOW: schtasks/powershell never flash a window
MAPS = ["", "Chernarus", "Livonia", "Sakhal", "Nasdara"]


# ---------------------------------------------------------------- settings
def here():
    return Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent


def load_settings():
    """This app's settings; on first run, the old config.json next to the script/exe if there is one."""
    src = CFG
    if not CFG.exists():
        old = here() / "config.json"
        src = old if old.exists() else CFG
    try:
        cfg = dze_sync.load_config(src)
    except SystemExit:                 # unreadable file: start fresh rather than refuse to open
        cfg = dict(dze_sync.DEFAULTS, folders=[])
    cfg.setdefault("auto", True)
    cfg.setdefault("interval", 60)
    cfg["folders"] = [{"path": str(p), "type": t} for p, t in dze_sync.folder_entries(cfg)]
    return cfg


def save_settings(cfg):
    DATA.mkdir(parents=True, exist_ok=True)
    out = {k: cfg.get(k, v) for k, v in dze_sync.DEFAULTS.items()}
    out["auto"], out["interval"] = bool(cfg.get("auto")), int(cfg.get("interval") or 60)
    CFG.write_text(json.dumps(out, indent=2), encoding="utf-8")


def last_status():
    try:
        return json.loads(STATUS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- one sync
def log_line(text):
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        if LOG.exists() and LOG.stat().st_size > 2_000_000:          # keep the log small
            LOG.replace(LOG.with_name("sync.old.log"))
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(text + "\n")
    except OSError:
        pass


def sync_once(all_files=False, force=False, dry_run=False, out=None):
    """Run one sync with the saved settings. Every line goes to the log and to `out` (if given)."""
    def emit(line):
        log_line(line)
        if out:
            out(line)

    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 2 * 3600:
        emit("A sync is already running; skipped.")
        return {"error": "A sync is already running."}
    DATA.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    try:
        cfg = load_settings()
        emit(("Checking (nothing is sent)" if dry_run else "Sync") + " started " + time.strftime("%Y-%m-%d %H:%M"))
        try:
            res = dze_sync.run_sync(cfg, STATE, all_files=all_files, force=force, dry_run=dry_run, out=emit)
        except Exception as e:                                       # never crash silently in the background
            res = {"sent": 0, "unchanged": 0, "empty": 0, "problems": 0, "error": f"Unexpected error: {e}"}
        if res.get("error"):
            emit("  ! " + res["error"])
        if not dry_run:
            STATUS.write_text(json.dumps(dict(res, time=time.strftime("%Y-%m-%d %H:%M"))), encoding="utf-8")
        return res
    finally:
        try:
            LOCK.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------- Windows schedule and install
def run_hidden(args):
    return subprocess.run(args, capture_output=True, text=True, creationflags=NO_WINDOW)


def installed_exe():
    return INSTALL_DIR / EXE_NAME


def install_self():
    """Copy the .exe to %LOCALAPPDATA%\\Programs and add a Start menu shortcut, so the schedule
    keeps working if the downloaded copy is moved or deleted. Returns the path to schedule."""
    if not FROZEN:
        return None
    me = Path(sys.executable).resolve()
    target = installed_exe()
    if me != target.resolve():
        INSTALL_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(me, target)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='{exe}';"
          "$s.WorkingDirectory='{dir}';$s.Description='{app}';$s.Save()").format(
        lnk=str(SHORTCUT).replace("'", "''"), exe=str(target).replace("'", "''"),
        dir=str(INSTALL_DIR).replace("'", "''"), app=APP)
    run_hidden(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
    return target


def task_command():
    if FROZEN:
        return f'"{install_self()}" --run'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else sys.executable}" "{Path(__file__).resolve()}" --run'


def set_schedule(on, minutes):
    """Create or remove the scheduled task. Returns (ok, message)."""
    if not WINDOWS:
        return False, "Automatic sync is only set up on Windows."
    if not on:
        r = run_hidden(["schtasks", "/Delete", "/F", "/TN", TASK])
        return True, "Automatic sync is off." if r.returncode == 0 else "Automatic sync was already off."
    minutes = max(5, min(1439, int(minutes)))
    r = run_hidden(["schtasks", "/Create", "/F", "/SC", "MINUTE", "/MO", str(minutes), "/TN", TASK,
                    "/TR", task_command()])
    if r.returncode:
        return False, "Couldn't set up the schedule: " + (r.stderr or r.stdout).strip()
    return True, f"Syncs automatically every {minutes} minutes while you're logged in."


def schedule_exists():
    return WINDOWS and run_hidden(["schtasks", "/Query", "/TN", TASK]).returncode == 0


# ---------------------------------------------------------------- the window
def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    cfg = load_settings()
    root = tk.Tk()
    root.title(APP)
    root.geometry("760x700")
    root.minsize(640, 600)
    try:
        ttk.Style().theme_use("vista" if WINDOWS else "clam")
    except tk.TclError:
        pass
    pad = {"padx": 8, "pady": 4}

    # Patch Atlas account
    acc = ttk.LabelFrame(root, text="Patch Atlas")
    acc.pack(fill="x", padx=10, pady=(10, 4))
    community = tk.StringVar(value=cfg.get("community", ""))
    key = tk.StringVar(value=cfg.get("sync_key", ""))
    version = tk.StringVar(value=cfg.get("version", "live") or "live")
    show_key = tk.BooleanVar(value=False)
    ttk.Label(acc, text="Community ID").grid(row=0, column=0, sticky="w", **pad)
    ttk.Entry(acc, textvariable=community, width=48).grid(row=0, column=1, columnspan=2, sticky="we", **pad)
    ttk.Label(acc, text="DZE sync key").grid(row=1, column=0, sticky="w", **pad)
    key_entry = ttk.Entry(acc, textvariable=key, width=48, show="•")
    key_entry.grid(row=1, column=1, sticky="we", **pad)
    ttk.Checkbutton(acc, text="Show", variable=show_key,
                    command=lambda: key_entry.config(show="" if show_key.get() else "•")).grid(row=1, column=2, **pad)
    vf = ttk.Frame(acc)
    vf.grid(row=2, column=1, columnspan=2, sticky="w", **pad)
    ttk.Radiobutton(vf, text="Live site", value="live", variable=version).pack(side="left")
    ttk.Radiobutton(vf, text="Development (Main)", value="test", variable=version).pack(side="left", padx=12)
    ttk.Label(acc, text="Site").grid(row=2, column=0, sticky="w", **pad)
    ttk.Label(acc, text="Both are on Patch Atlas > Settings > Sheets > DZE build sync.",
              foreground="#666").grid(row=3, column=1, columnspan=2, sticky="w", padx=8, pady=(0, 6))
    acc.columnconfigure(1, weight=1)

    # Folders
    fl = ttk.LabelFrame(root, text="Folders of .dze files")
    fl.pack(fill="x", padx=10, pady=4)
    tree = ttk.Treeview(fl, columns=("folder", "type"), show="headings", height=5)
    tree.heading("folder", text="Folder")
    tree.heading("type", text="Build type (shown on the map)")
    tree.column("folder", width=470)
    tree.column("type", width=180)
    tree.grid(row=0, column=0, columnspan=4, sticky="we", **pad)
    for f in cfg["folders"]:
        tree.insert("", "end", values=(f["path"], f["type"]))

    def add_folder():
        p = filedialog.askdirectory(title="Choose a folder of .dze files", mustexist=True)
        if not p:
            return
        p = os.path.normpath(p)
        default = dze_sync.folder_entries({"folders": [p]})[0][1]
        t = simpledialog.askstring("Build type", "What type of builds are in this folder?\n"
                                   "(This is the name of its switch on the map, e.g. Builds, Prefabs, Roadblocks.)",
                                   initialvalue=default, parent=root)
        if t is not None:
            tree.insert("", "end", values=(p, t.strip() or default))

    def change_type():
        sel = tree.selection()
        if not sel:
            return messagebox.showinfo(APP, "Pick a folder in the list first.", parent=root)
        p, t = tree.item(sel[0], "values")
        n = simpledialog.askstring("Build type", "Build type for\n" + p, initialvalue=t, parent=root)
        if n:
            tree.item(sel[0], values=(p, n.strip()))

    def remove_folder():
        for s in tree.selection():
            tree.delete(s)

    ttk.Button(fl, text="Add folder…", command=add_folder).grid(row=1, column=0, sticky="w", **pad)
    ttk.Button(fl, text="Change type…", command=change_type).grid(row=1, column=1, sticky="w", **pad)
    ttk.Button(fl, text="Remove", command=remove_folder).grid(row=1, column=2, sticky="w", **pad)
    recursive = tk.BooleanVar(value=bool(cfg.get("recursive", True)))
    ttk.Checkbutton(fl, text="Include subfolders", variable=recursive).grid(row=1, column=3, sticky="e", **pad)
    mf = ttk.Frame(fl)
    mf.grid(row=2, column=0, columnspan=4, sticky="w", **pad)
    ttk.Label(mf, text="Map for files that don't say which map they're on").pack(side="left")
    default_map = tk.StringVar(value=cfg.get("default_map", ""))
    ttk.Combobox(mf, textvariable=default_map, values=MAPS, width=14, state="readonly").pack(side="left", padx=8)
    fl.columnconfigure(3, weight=1)

    # Schedule
    sc = ttk.LabelFrame(root, text="Automatic sync")
    sc.pack(fill="x", padx=10, pady=4)
    auto = tk.BooleanVar(value=bool(cfg.get("auto", True)))
    interval = tk.StringVar(value=str(cfg.get("interval", 60)))
    row = ttk.Frame(sc)
    row.pack(fill="x", **pad)
    ttk.Checkbutton(row, text="Sync automatically every", variable=auto).pack(side="left")
    ttk.Spinbox(row, from_=15, to=1440, increment=15, textvariable=interval, width=6).pack(side="left", padx=6)
    ttk.Label(row, text="minutes (in the background, no window)").pack(side="left")
    status = tk.StringVar()
    ttk.Label(sc, textvariable=status, foreground="#444").pack(anchor="w", padx=8, pady=(0, 6))

    def refresh_status():
        st = last_status()
        sched = "On" if schedule_exists() else "Off"
        if st:
            msg = (f"Last sync {st.get('time', '?')}: sent {st.get('sent', 0)}, unchanged {st.get('unchanged', 0)}, "
                   f"problems {st.get('problems', 0)}" + (f" ({st['error']})" if st.get("error") else ""))
        else:
            msg = "Not synced yet."
        status.set(f"Automatic sync: {sched}.   {msg}")

    # Buttons and output
    bf = ttk.Frame(root)
    bf.pack(fill="x", padx=10, pady=(6, 2))
    out = tk.Text(root, height=12, wrap="none", font=("Consolas", 9))
    ysb = ttk.Scrollbar(root, orient="vertical", command=out.yview)
    out.configure(yscrollcommand=ysb.set, state="disabled")
    ysb.pack(side="right", fill="y", padx=(0, 10), pady=(4, 10))
    out.pack(fill="both", expand=True, padx=(10, 0), pady=(4, 10))
    lines = queue.Queue()
    buttons = []

    def write(text):
        out.configure(state="normal")
        out.insert("end", text + "\n")
        out.see("end")
        out.configure(state="disabled")

    def pump():
        try:
            while True:
                item = lines.get_nowait()
                if item is None:
                    for b in buttons:
                        b.state(["!disabled"])
                    refresh_status()
                else:
                    write(item)
        except queue.Empty:
            pass
        root.after(150, pump)

    def gather():
        try:
            minutes = int(float(interval.get()))
        except ValueError:
            minutes = 60
        return {"community": community.get().strip(), "sync_key": key.get().strip(), "version": version.get(),
                "folders": [{"path": tree.item(i, "values")[0], "type": tree.item(i, "values")[1]} for i in tree.get_children()],
                "recursive": recursive.get(), "default_map": default_map.get(), "auto": auto.get(),
                "interval": max(15, min(1440, minutes)), "app": cfg.get("app", "dayz-mod-hq"), "base_url": cfg.get("base_url", "")}

    def save(quiet=False):
        new = gather()
        save_settings(new)
        ok, msg = set_schedule(new["auto"], new["interval"])
        write(("Saved. " if ok else "Saved, but: ") + msg)
        if FROZEN and new["auto"] and ok and Path(sys.executable).resolve() != installed_exe().resolve():
            write(f"Installed to {INSTALL_DIR} with a Start menu shortcut, so you can delete the downloaded copy.")
        refresh_status()
        if not ok and not quiet:
            messagebox.showwarning(APP, msg, parent=root)
        return new

    def start(**kw):
        save(quiet=True)
        for b in buttons:
            b.state(["disabled"])

        def work():
            sync_once(out=lines.put, **kw)
            lines.put(None)
        threading.Thread(target=work, daemon=True).start()

    def send_all():
        if messagebox.askyesno(APP, "Send every .dze file again, even ones that haven't changed?", parent=root):
            start(all_files=True)

    def open_log():
        if LOG.exists():
            os.startfile(LOG) if WINDOWS else write(LOG.read_text(encoding="utf-8")[-4000:])
        else:
            messagebox.showinfo(APP, "There's no log yet; it starts with the first sync.", parent=root)

    for text, cmd in (("Save", save), ("Check files", lambda: start(dry_run=True)), ("Sync now", start),
                      ("Send everything again", send_all), ("Open log", open_log)):
        b = ttk.Button(bf, text=text, command=cmd)
        b.pack(side="left", padx=(0, 6))
        if text != "Open log":
            buttons.append(b)
    ttk.Label(bf, text="'Check files' shows what would be sent and sends nothing.", foreground="#666").pack(side="left", padx=6)

    refresh_status()
    if not CFG.exists():
        write("Welcome. Fill in your community ID and sync key, add your .dze folders, then press Save.")
        if (here() / "config.json").exists():
            write("Your settings were copied from the old config.json next to this program; check them and press Save.")
    pump()
    root.mainloop()


def main():
    if "--run" in sys.argv:
        res = sync_once()
        return 1 if res.get("error") or (res.get("problems") and not res.get("sent")) else 0
    gui()
    return 0


if __name__ == "__main__":
    sys.exit(main())
