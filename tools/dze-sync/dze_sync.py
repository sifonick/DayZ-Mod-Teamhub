"""
DZE location sync for Patch Atlas.

Reads every .dze file in a folder (DayZ Editor saves, binary or JSON), works out
where each build sits (the median of its objects' X/Z) and how many objects it
has, and sends both to Patch Atlas. Patch Atlas puts it on the build tracker row (Map task) whose
name matches the file name, so it shows on the map. Small differences are allowed: case,
spaces, _ - . ".dze" and leading zeros (02 = 2) are ignored, and a near-identical name (a typo) still matches, but
numbers must match exactly. If the task had no map icon yet, it gets the icon used by the other
tasks of the same build type.

Only rows that are still unplaced, or that this sync placed before, are moved:
pins someone placed by hand stay where they are (use --force to override).
Only new or changed files are sent; --all sends everything again.

  python dze_sync.py                 # uses config.json next to this script
  python dze_sync.py --dry-run       # show what would be sent, send nothing
  python dze_sync.py --folder "D:/DayZ/Builds" --all

Needs Python 3.8+ and nothing else.
"""
import argparse
import re
import hashlib
import json
import os
import statistics
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

# DayZ world name (in the .dze) -> (Patch Atlas map option, world bounds west X, east X, south Z, north Z).
# Bounds match each map's calibration in Patch Atlas (Settings > Map imagery); uncalibrated maps use 0..size.
MAPS = {
    "chernarusplus": ("Chernarus", (0, 15360, 0, 15360)),
    "chernarus": ("Chernarus", (0, 15360, 0, 15360)),
    "enoch": ("Livonia", (0, 12800, 0, 12800)),
    "livonia": ("Livonia", (0, 12800, 0, 12800)),
    "sakhal": ("Sakhal", (0, 15360, 0, 15360)),
    "nasdara": ("Nasdara", (-0.027, 16384.023, 0.343, 16383.754)),
}

DEFAULTS = {
    "folders": [],                # folders of .dze files: "path", or {"path": ..., "type": "Roadblocks"}
    "app": "dayz-mod-hq",
    "version": "test",            # "test" = Main (development), "live" = your live site
    "base_url": "",               # leave empty for https://<app>.bubbleapps.io
    "community": "",              # Patch Atlas community unique id
    "sync_key": "",               # community's DZE sync key (Settings > Sheets), or PATCH_ATLAS_KEY
    "default_map": "",            # used when a .dze has no map name, e.g. "Nasdara"
    "recursive": True,
}


# ---------------------------------------------------------------- reading .dze
def read_binary(buf):
    n = len(buf)
    world = ""
    if n > 24 and struct.unpack_from("<i", buf, 0)[0] == 12 and buf[4:16] == b"EditorBinned":
        ml = struct.unpack_from("<i", buf, 20)[0]
        if 0 < ml < 64:
            world = buf[24:24 + ml].decode("latin1")
    ident = set(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_")
    objs = []
    i = 0
    while i + 40 < n:
        l1 = struct.unpack_from("<i", buf, i)[0]
        if 2 <= l1 <= 96 and i + 4 + l1 + 4 <= n and all(c in ident for c in buf[i + 4:i + 4 + l1]):
            j = i + 4 + l1
            l2 = struct.unpack_from("<i", buf, j)[0]
            if 0 <= l2 <= 255 and j + 4 + l2 + 16 <= n and all(32 <= c <= 126 for c in buf[j + 4:j + 4 + l2]):
                k = j + 4 + l2
                if struct.unpack_from("<i", buf, k)[0] == 3:
                    x, y, z = struct.unpack_from("<3f", buf, k + 4)
                    if all(map(lambda v: v == v and abs(v) < 1e7, (x, y, z))) and -60000 < x < 80000 \
                            and -60000 < z < 80000 and -3000 < y < 6000:
                        objs.append((buf[i + 4:i + 4 + l1].decode(), x, y, z))
                        i = k + 16
                        continue
        i += 1
    return world, objs


def read_json(text):
    data = json.loads(text)
    world = data.get("MapName") or data.get("mapName") or data.get("Map") or ""
    objs = []

    def walk(o):
        if isinstance(o, dict):
            p = o.get("Position") or o.get("position") or o.get("pos")
            if isinstance(p, list) and len(p) == 3 and all(isinstance(v, (int, float)) for v in p):
                objs.append((str(o.get("Type") or o.get("ClassName") or o.get("type") or "?"), *p))
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    return world, objs


def read_dze(path):
    buf = path.read_bytes()
    if buf.lstrip()[:1] == b"{":
        return read_json(buf.decode("utf-8", "replace"))
    return read_binary(buf)


def locate(path, default_map):
    world, objs = read_dze(path)
    if not objs:
        return {"empty": True}, None
    # A prefab is saved relative to its building, so its objects sit within a few
    # metres of 0,0. It has no map position of its own; only its object count is sent.
    if all(abs(o[1]) < 150 and abs(o[3]) < 150 for o in objs):
        return {"map": "", "map_x": None, "map_y": None, "relative": True, "objects": len(objs)}, None
    key = (world or default_map or "").lower().replace(" ", "")
    if key not in MAPS:
        return None, f"unknown map '{world or '(none)'}' (set default_map in config.json)"
    map_name, (bx0, bx1, bz0, bz1) = MAPS[key]
    x = statistics.median(o[1] for o in objs)
    z = statistics.median(o[3] for o in objs)
    # Patch Atlas map units: 0..1000 across the map's bounds, Y counted down from the north edge
    mx = round((x - bx0) / (bx1 - bx0) * 1000, 2)
    my = round((bz1 - z) / (bz1 - bz0) * 1000, 2)
    if not (0 <= mx <= 1000 and 0 <= my <= 1000):
        return {"map": map_name, "map_x": None, "map_y": None, "x": round(x, 1), "z": round(z, 1),
                "objects": len(objs)}, None
    return {"map": map_name, "map_x": mx, "map_y": my, "x": round(x, 1), "z": round(z, 1),
            "objects": len(objs)}, None


def names_for(path):
    stem = path.stem.strip()
    full = path.name.strip()
    out = []
    for n in (full, stem, full.lower(), stem.lower(), stem.replace("_", " "), stem + " .dze"):
        if n and n not in out:
            out.append(n)
    return out


# ---------------------------------------------------------------- matching file names to tasks
def name_key(name):
    """Compare names ignoring case, spaces, _ - . a .dze ending and leading zeros:
    "Bala Kalay Car-Trader" == "bala_kalay_car_trader.dze", "Land_Border_02" == "land border 2"."""
    n = name.strip().lower()
    if n.endswith(".dze"):
        n = n[:-4]
    # numbers without leading zeros ("02" == "2"), each kept apart so "1_23" never equals "12_3"
    n = re.sub(r"\d+", lambda m: f"#{int(m.group())}#", n)
    return re.sub(r"[^a-z0-9#]", "", n)


def _numbers(key):
    return [int(x) for x in re.findall(r"\d+", key)]


def match_tasks(path, task_names):
    """The Patch Atlas task names that belong to this file. Exact match after ignoring case and
    punctuation first; otherwise the closest name if it's clearly the closest and nearly the same
    (a typo, a missing or extra letter or word). Numbers must always match exactly, so
    096_044_roadblock never matches 097_045_roadblock."""
    import difflib
    want = name_key(path.name)
    if not want:
        return []
    by_key = {}
    for t in task_names:
        k = name_key(t)
        if k:
            by_key.setdefault(k, []).append(t)
    if want in by_key:
        return by_key[want]
    nums = _numbers(want)
    scored = []
    for k, names in by_key.items():
        if _numbers(k) != nums:
            continue
        sm = difflib.SequenceMatcher(None, want, k)
        if sm.real_quick_ratio() < 0.8 or sm.quick_ratio() < 0.8:
            continue
        ratio = sm.ratio()
        # one name inside the other ("tajbeg_palace" / "tajbeg_palace_v2") counts as close too
        if len(want) >= 6 and len(k) >= 6 and (want in k or k in want):
            ratio = max(ratio, 0.9)
        scored.append((ratio, k, names))
    scored.sort(reverse=True)
    if scored and scored[0][0] >= 0.85 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.04):
        return scored[0][2]
    return []


# ---------------------------------------------------------------- Patch Atlas
def endpoint(cfg, name="dze_set_location"):
    base = (cfg["base_url"] or f"https://{cfg['app']}.bubbleapps.io").rstrip("/")
    ver = "" if cfg["version"] == "live" else f"/version-{cfg['version']}"
    return f"{base}{ver}/api/1.1/wf/{name}"


def parse_task_info(text):
    """Patch Atlas's reply: task rows, then "##SHEETS##", then the linked sheets.
    Task row: name~~sheet id~~DZE file~~DZE type. Sheet: id~~name~~link~~last synced~~row count.
    (An older site sends only names joined by ||; that still works.)"""
    rows_part, _, sheets_part = text.partition("##SHEETS##")
    tasks, sheets = [], []
    for row in rows_part.split("||"):
        f = [x.strip() for x in row.split("~~")]
        if f and f[0]:
            f += [""] * (4 - len(f))
            tasks.append({"name": f[0], "sheet": f[1], "file": f[2], "type": f[3]})
    for row in sheets_part.split("||"):
        f = [x.strip() for x in row.split("~~")]
        if len(f) >= 2 and f[0]:
            f += [""] * (5 - len(f))
            sheets.append({"id": f[0], "name": f[1] or "Sheet", "url": f[2], "synced": f[3], "rows": f[4]})
    return {"tasks": tasks, "sheets": sheets}


def fetch_task_info(cfg, key, community):
    """{"tasks": [...], "sheets": [...]} for the community, or None if Patch Atlas couldn't say
    (older site version, wrong key, offline): then files are matched by their exact name, as before."""
    body = json.dumps({"community": community, "key": key}).encode()
    req = urllib.request.Request(endpoint(cfg, "dze_task_names"), data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            text = r.read().decode("utf-8", "replace").strip()
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if not text or text.startswith("{"):   # a JSON reply means the key was refused or nothing came back
        return None
    return parse_task_info(text)


def fetch_task_names(cfg, key, community):
    info = fetch_task_info(cfg, key, community)
    return None if info is None else [t["name"] for t in info["tasks"]]


def closest_task(path, task_names):
    """(closest task name, why it didn't match) for a file with no match, or ("", "")."""
    import difflib
    want = name_key(path.name)
    words = re.sub(r"#\d+#", "", want)
    best, best_r = "", 0.0
    for t in task_names:
        k = name_key(t)
        if not k:
            continue
        r = difflib.SequenceMatcher(None, want, k).ratio()
        if words and words == re.sub(r"#\d+#", "", k):
            r = max(r, 0.95)
        if r > best_r:
            best, best_r = t, r
    if best_r < 0.6:
        return "", ""
    k = name_key(best)
    if _numbers(k) != _numbers(want):
        return best, "number differs"
    return best, "no row with this name"


def scan_files(cfg):
    """[(folder Path, type, file Path)] for every .dze file in the configured folders."""
    files = []
    for folder, ftype in folder_entries(cfg):
        if folder.is_dir():
            found = sorted(folder.rglob("*.dze") if cfg.get("recursive", True) else folder.glob("*.dze"))
            files += [(folder, ftype, f) for f in found]
    return files


def sheet_check(cfg):
    """Compare the .dze files with the rows in the community's linked sheets.
    Returns {"error": ..., "sheets": [...], "no_row": [...], "no_file": [...], "renamed": [...]}."""
    token = os.environ.get("PATCH_ATLAS_KEY") or cfg.get("sync_key", "")
    community = os.environ.get("PATCH_ATLAS_COMMUNITY") or cfg.get("community", "")
    out = {"error": "", "sheets": [], "no_row": [], "no_file": [], "renamed": []}
    if not token or not community:
        out["error"] = "Add your community ID and sync key in Settings first."
        return out
    info = fetch_task_info(cfg, token, community)
    if info is None:
        out["error"] = ("Couldn't get your sheet rows from Patch Atlas. Check the sync key and that "
                        "you're online.")
        return out
    sheets = {s["id"]: s for s in info["sheets"]}
    out["sheets"] = info["sheets"]
    names = [t["name"] for t in info["tasks"]]
    by_name = {}
    for t in info["tasks"]:
        by_name.setdefault(t["name"], t)
    used, used_sheets = set(), set()
    for folder, ftype, f in scan_files(cfg):
        rel = f.relative_to(folder).as_posix()
        try:
            loc, _ = locate(f, cfg.get("default_map"))
            if loc and loc.get("empty"):
                continue                      # empty saves are never sent, so they need no row
        except Exception:
            pass
        matched = match_tasks(f, names)
        if not matched:
            best, why = closest_task(f, names)
            out["no_row"].append({"file": rel, "name": f.name, "type": ftype, "closest": best, "why": why})
            continue
        for n in matched:
            used.add(n)
            used_sheets.add(by_name[n]["sheet"])
        if name_key(f.name) != name_key(matched[0]):
            out["renamed"].append({"file": rel, "type": ftype, "task": matched[0],
                                   "sheet": sheets.get(by_name[matched[0]]["sheet"], {}).get("name", "")})
    # sheet rows nothing matched, from the sheets that hold .dze builds (so ordinary to-do rows in
    # other sheets aren't listed)
    for t in info["tasks"]:
        if t["name"] in used or t["sheet"] not in used_sheets:
            continue
        out["no_file"].append({"task": t["name"], "type": t["type"],
                               "sheet": sheets.get(t["sheet"], {}).get("name", "")})
    return out


def send(cfg, key, body):
    body = dict(body, key=key)
    req = urllib.request.Request(endpoint(cfg), data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status


# ---------------------------------------------------------------- config
VERSION_ALIASES = {"main": "test", "development": "test", "dev": "test", "test": "test", "live": "live"}


def load_config(path):
    """Read config.json. Copes with several settings blocks pasted one after another
    (their folders are combined), the older single "folder" setting and "api_token"."""
    cfg = dict(DEFAULTS)
    cfg["folders"] = []
    if not path.exists():
        return cfg
    text = path.read_text(encoding="utf-8-sig")
    dec, i, blocks = json.JSONDecoder(), 0, []
    while True:
        while i < len(text) and text[i] in " \t\r\n,":
            i += 1
        if i >= len(text):
            break
        try:
            obj, i = dec.raw_decode(text, i)
        except ValueError as e:
            sys.exit(f"{path.name} isn't valid JSON ({e}). Fix it, or delete it and run Setup-Hourly-Sync.cmd again.")
        if isinstance(obj, dict):
            blocks.append(obj)
    for b in blocks:
        for k, v in b.items():
            if k in ("folder", "folders"):
                for f in ([v] if isinstance(v, (str, dict)) else v or []):
                    p = f.get("path") if isinstance(f, dict) else f
                    if p and p not in [g.get("path") if isinstance(g, dict) else g for g in cfg["folders"]]:
                        cfg["folders"].append(f)
            elif k == "api_token":
                if v and not cfg.get("sync_key"):
                    cfg["sync_key"] = v
            else:
                cfg[k] = v
    return normalise(cfg)


def normalise(cfg):
    v = str(cfg.get("version", "test")).strip().lower()
    cfg["version"] = VERSION_ALIASES.get(v, v)
    return cfg


def folder_entries(cfg):
    """[(Path, type)] for every folder. The type is what the map's Build types switches show;
    it defaults to the folder's own name with a capital first letter (prefabs -> Prefabs)."""
    out = []
    for f in cfg.get("folders", []):
        if isinstance(f, dict):
            p, t = f.get("path") or f.get("folder") or "", (f.get("type") or "").strip()
        else:
            p, t = f, ""
        if not p:
            continue
        path = Path(p).expanduser()
        name = re.split(r"[\\/]", str(p).rstrip("\\/"))[-1].replace("_", " ").replace("-", " ").strip()
        out.append((path, t or (name[:1].upper() + name[1:])))
    return out


def save_config(path, cfg):
    out = {k: cfg[k] for k in DEFAULTS if k in cfg}
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- setup (Windows)
def setup(config_path):
    """Ask for the folder, community and key, write config.json, and register an hourly task."""
    import subprocess
    cfg = load_config(config_path)
    print("Patch Atlas DZE sync setup. Press Enter to keep the value in [brackets].\n")

    def ask(label, key, secret=False):
        shown = ("*" * 8 if cfg[key] else "") if secret else cfg[key]
        v = input(f"{label} [{shown}]: ").strip().strip('"')
        if v:
            cfg[key] = v
    if cfg["folders"]:
        print("Folders with .dze files (and the build type each one shows as on the map):")
        for p, t in folder_entries(cfg):
            print(f"  {p}  ->  {t}")
        keep = input("Keep these folders? [Y/n]: ").strip().lower()
        if keep.startswith("n"):
            cfg["folders"] = []
    if not cfg["folders"]:
        print("Enter each folder with .dze files. Press Enter on an empty line when done.")
    while True:
        f = input("Add a folder (or Enter to finish): ").strip().strip('"')
        if not f:
            if cfg["folders"]:
                break
            print("  Add at least one folder.")
            continue
        if Path(f).expanduser().is_dir():
            dflt = folder_entries({"folders": [f]})[0][1]
            t = input(f"  Build type for this folder [{dflt}]: ").strip()
            cfg["folders"].append({"path": f, "type": t or dflt})
        else:
            print("  That folder doesn't exist.")
    print("\nThe community ID and sync key are on Patch Atlas > Settings > Sheets > DZE build sync.")
    ask("Community ID", "community")
    ask("DZE sync key", "sync_key", secret=True)
    ask("Which version to update: test (Main) or live", "version")
    normalise(cfg)
    save_config(config_path, cfg)
    print(f"\nSaved {config_path}")

    if os.name != "nt":
        print("Not on Windows: schedule 'python dze_sync.py' hourly with cron instead.")
        return
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    exe = pyw if pyw.exists() else py
    log = HERE / "sync.log"
    action = f'cmd /c ""{exe}" "{Path(__file__).resolve()}" >> "{log}" 2>&1"'
    r = subprocess.run(["schtasks", "/Create", "/F", "/SC", "HOURLY", "/MO", "1",
                        "/TN", "Patch Atlas DZE sync", "/TR", action], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    if r.returncode == 0:
        print(f"Runs every hour while you're logged in. Results go to {log}")


# ---------------------------------------------------------------- main
def run_sync(cfg, state_path, all_files=False, force=False, dry_run=False, out=print):
    """Send new or changed .dze files to Patch Atlas. `out` receives each line of the report.
    Returns {"sent", "unchanged", "empty", "problems", "error"}; "error" is a reason the run
    couldn't start at all (bad settings), else empty."""
    res = {"sent": 0, "unchanged": 0, "empty": 0, "problems": 0, "error": ""}
    token = os.environ.get("PATCH_ATLAS_KEY") or cfg.get("sync_key", "")
    community = os.environ.get("PATCH_ATLAS_COMMUNITY") or cfg.get("community", "")
    if cfg.get("version") not in ("test", "live"):
        res["error"] = f"version is '{cfg.get('version')}': use test (Main) or live."
        return res
    entries = folder_entries(cfg)
    if not entries:
        res["error"] = "No folders set. Add at least one folder of .dze files."
        return res
    for f, _ in entries:
        if not f.is_dir():
            out(f"  ! Folder not found, skipped: {f}")
    entries = [(f, t) for f, t in entries if f.is_dir()]
    if not entries:
        res["error"] = "None of the folders exist."
        return res
    if not dry_run and (not token or not community):
        res["error"] = ("The sync key or community ID is missing. Both are on Patch Atlas > Settings > Sheets > "
                        "DZE build sync.")
        return res

    state_path = Path(state_path)
    state = {}
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except ValueError:
            state = {}

    state_before = set(state)
    tasks = None if dry_run and (not token or not community) else fetch_task_names(cfg, token, community)
    if tasks is None and not dry_run:
        out("  (Couldn't get the task list from Patch Atlas, so files only match tasks with exactly "
            "the same name.)")
    res["unmatched"] = 0
    res["types"] = {}
    res["changes"] = []        # what was sent, for notifications (Discord)
    unmatched = []

    files = []
    for folder, ftype in entries:
        found = sorted(folder.rglob("*.dze") if cfg.get("recursive", True) else folder.glob("*.dze"))
        out(f"{time.strftime('%Y-%m-%d %H:%M')}  {len(found)} .dze files in {folder}  ({ftype})")
        files += [(folder, ftype, f) for f in found]
    for folder, ftype, f in files:
        rel = f.relative_to(folder).as_posix()
        skey = f"{folder.name}/{rel}"
        ts = res["types"].setdefault(ftype, {"files": 0, "placed": 0, "unmatched": 0, "empty": 0})
        ts["files"] += 1
        try:
            loc, err = locate(f, cfg.get("default_map"))
        except Exception as e:  # unreadable file
            loc, err = None, f"could not read ({e})"
        if err:
            res["problems"] += 1
            out(f"  ! {rel}: {err}")
            continue
        if loc.get("empty"):
            res["empty"] += 1
            ts["empty"] += 1
            out(f"  - {rel}: empty save (no objects), skipped")
            continue
        names = names_for(f)
        note = ""
        if tasks is not None:
            matched = match_tasks(f, tasks)
            if not matched:
                res["unmatched"] += 1
                ts["unmatched"] += 1
                unmatched.append(rel)
                continue
            if f.name not in matched and f.stem not in matched:
                note = f"  (matched to task \"{matched[0]}\")"
            names = matched + [n for n in names if n not in matched]
        body = {"community": community, "names": names, "file": rel, "map": loc["map"],
                "map_x": loc["map_x"], "map_y": loc["map_y"], "objects": loc["objects"], "type": ftype}
        if force:
            body["force"] = True
        # "matched" changes the fingerprint once, so files sent before tasks were matched (when a
        # file could be "sent" without any task to land on) are sent again on the first run.
        sig = [body["names"], loc, ftype] + (["matched"] if tasks is not None else [])
        digest = hashlib.sha1(json.dumps(sig, sort_keys=True).encode()).hexdigest()
        if not all_files and state.get(skey) == digest:
            res["unchanged"] += 1
            ts["placed"] += 1
            continue
        if loc["map_x"] is None:   # outside the map: send the object count only, no position
            body.pop("map_x"); body.pop("map_y"); body.pop("map")
            why = "prefab, placed per building" if loc.get("relative") else "centre is off the map, position not sent"
            line = f"  {rel} -> {loc['objects']} objects ({why}){note}"
        else:
            line = f"  {rel} -> {loc['map']} X {loc['map_x']} Y {loc['map_y']} ({loc['objects']} objects){note}"
        if dry_run:
            out(line + "  [check only]")
            continue
        try:
            send(cfg, token, body)
            state[skey] = digest
            res["sent"] += 1
            ts["placed"] += 1
            res["changes"].append({"file": rel, "type": ftype, "map": loc.get("map", ""),
                                   "map_x": loc["map_x"], "map_y": loc["map_y"], "objects": loc["objects"],
                                   "task": names[0] if tasks is not None else "", "new": skey not in state_before})
            out(line)
        except urllib.error.HTTPError as e:
            res["problems"] += 1
            out(f"  ! {rel}: Patch Atlas answered {e.code} {e.read()[:200].decode('utf-8', 'replace')}")
            if e.code in (401, 403):
                break
        except urllib.error.URLError as e:
            res["problems"] += 1
            out(f"  ! {rel}: could not reach Patch Atlas ({e.reason})")
            break

    res["unmatched_files"] = unmatched
    if unmatched:
        shown = ", ".join(unmatched[:12]) + (f" and {len(unmatched) - 12} more" if len(unmatched) > 12 else "")
        out(f"  ? No task on Patch Atlas for {len(unmatched)} file(s): {shown}. Add a row with the file's "
            "name to your sheet and it's placed on the next sync.")
    if not dry_run:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
    out(f"Sent {res['sent']}, unchanged {res['unchanged']}, empty {res['empty']}, "
        f"no matching task {res['unmatched']}, problems {res['problems']}.")
    return res


def main():
    ap = argparse.ArgumentParser(description="Send .dze build locations to Patch Atlas.")
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    ap.add_argument("--folder", action="append", help="Folder of .dze files (overrides config; repeat for more; PATH=Type sets its build type)")
    ap.add_argument("--state", type=Path, default=HERE / "state.json")
    ap.add_argument("--all", action="store_true", help="Send every file, not just new or changed ones")
    ap.add_argument("--force", action="store_true", help="Also move pins that were placed by hand")
    ap.add_argument("--dry-run", action="store_true", help="Show what would be sent; send nothing")
    ap.add_argument("--setup", action="store_true", help="Set the folder, community and key, and schedule an hourly run (Windows)")
    args = ap.parse_args()
    if args.setup:
        setup(args.config)
        return 0
    cfg = load_config(args.config)
    if args.folder:
        cfg["folders"] = [{"path": f.split("=", 1)[0], "type": f.split("=", 1)[1]} if "=" in f else f for f in args.folder]
    res = run_sync(cfg, args.state, args.all, args.force, args.dry_run)
    if res["error"]:
        sys.exit(res["error"])
    return 1 if res["problems"] and not res["sent"] else 0


if __name__ == "__main__":
    sys.exit(main())
