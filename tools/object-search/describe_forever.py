"""Describe every Object Finder picture with the local AI model, unattended, and keep the
Object Finder on GitHub up to date while it works. Started by studio/Describe_Forever.bat.

What it does, over and over until every picture is described:
  1. makes sure Ollama is running and the AI model is downloaded;
  2. runs describe_images.py (which saves after every picture);
  3. every few hours (UPDATE_HOURS, default 3) it pauses the AI, rebuilds the catalogue and the
     description search data, and uploads them to GitHub, so the Object Finder shows the new
     descriptions while the rest are still being made;
  4. when nothing is left, it does a last upload and stops.

It restarts the AI after a crash or an Ollama hiccup, keeps Windows from going to sleep while it
runs, and writes everything it does to describe_forever.log (next to this file).

To stop: create a file called STOP_DESCRIBE.txt in this folder. It uploads what it has and stops.
Run it again to carry on; finished pictures are never redone.

With JOB=words (studio/Add_Search_Words.bat) it does the same with add_search_words.py instead:
extra search words for every described object, saved to search_words.jsonl.
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))           # tools/object-search
ROOT = os.path.dirname(os.path.dirname(HERE))                 # repo root
PY = sys.executable
JOB = os.environ.get("JOB", "describe").strip().lower()
WORDS = JOB == "words"
SCRIPT = "add_search_words.py" if WORDS else "describe_images.py"
OUT = os.path.join(HERE, "search_words.jsonl" if WORDS else "descriptions.jsonl")
OUT_REL = "tools/object-search/" + os.path.basename(OUT)
LOG = os.path.join(HERE, "add_search_words.log" if WORDS else "describe_forever.log")
WHAT = "search words" if WORDS else "descriptions"
STOP = os.path.join(HERE, "STOP_DESCRIBE.txt")

MODEL = os.environ.get("MODEL", "qwen2.5vl:7b")
UPDATE_HOURS = float(os.environ.get("UPDATE_HOURS", "3"))
HOST = os.environ.get("OLLAMA_HOST_URL", "http://localhost:11434")
PUSH = os.environ.get("PUSH", "1") != "0"

GENERATED = ["tools/object-search/catalogue.json", "tools/object-search/map_images.json",
             "tools/object-search/text_embeddings.bin", "tools/object-search/text_embeddings.json"]


# ---------------------------------------------------------------- output
def log(msg, end="\n"):
    line = time.strftime("%Y-%m-%d %H:%M  ") + msg
    print(line, end=end, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def keep_awake(on=True):
    """Stop Windows sleeping while this runs (the screen may still turn off)."""
    if os.name != "nt":
        return
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
    except Exception:
        pass


# ---------------------------------------------------------------- Ollama
def ollama_get(path, timeout=5):
    with urllib.request.urlopen(HOST.rstrip("/") + path, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def ollama_up():
    try:
        ollama_get("/api/tags")
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def ollama_exe():
    exe = shutil.which("ollama")
    if exe:
        return exe
    for p in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"),
              r"C:\Program Files\Ollama\ollama.exe"):
        if os.path.exists(p):
            return p
    return None


def stop_ollama():
    """Close any Ollama already running (e.g. the tray app started at sign-in without Vulkan),
    so the copy started below is guaranteed to use the graphics chip."""
    if os.name != "nt":
        return
    was_up = ollama_up()
    for name in ("ollama app.exe", "ollama.exe"):
        subprocess.run(["taskkill", "/F", "/IM", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if was_up:
        log("Closed the Ollama that was already running, to restart it with the graphics chip on.")
        for _ in range(15):
            if not ollama_up():
                break
            time.sleep(1)


def start_ollama():
    stop_ollama()
    if ollama_up():
        return True
    exe = ollama_exe()
    if not exe:
        log("Ollama isn't installed. Install it from https://ollama.com, then run this again.")
        return False
    log("Starting Ollama...")
    env = dict(os.environ, OLLAMA_VULKAN="1", OLLAMA_IGPU_ENABLE="1")  # use the built-in Radeon through Vulkan
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    subprocess.Popen([exe, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags)
    for _ in range(60):
        time.sleep(1)
        if ollama_up():
            return True
    log("Ollama didn't start within a minute.")
    return False


def ensure_model():
    try:
        names = [m.get("name", "") for m in ollama_get("/api/tags").get("models", [])]
    except Exception:
        names = []
    if any(n == MODEL or n == MODEL + ":latest" for n in names):
        return True
    log(f"Downloading the AI model {MODEL} (one time, several GB)...")
    exe = ollama_exe()
    return bool(exe) and subprocess.run([exe, "pull", MODEL]).returncode == 0


def check_gpu():
    """A few minutes in, say whether the model is on the graphics chip or the (slow) processor."""
    time.sleep(180)
    try:
        for m in ollama_get("/api/ps").get("models", []):
            size, vram = m.get("size", 0), m.get("size_vram", 0)
            if size and vram >= size * 0.9:
                log(f"AI model is running on the graphics chip ({vram / 1e9:.1f} GB). Good.")
            elif size:
                log(f"WARNING: only {100 * vram / size:.0f}% of the AI model is on the graphics chip; the rest "
                    "runs on the processor, which is much slower. Quit Ollama from its tray icon so this "
                    "script can start it with Vulkan, or see the notes in Describe_Forever.bat.")
    except Exception:
        pass


# ---------------------------------------------------------------- describing
def repair_tail():
    """If the AI was stopped mid-write, end the half line so the next picture starts on its own line."""
    try:
        with open(OUT, "rb+") as fh:
            fh.seek(0, 2)
            if fh.tell() and (fh.seek(-1, 2) or True) and fh.read(1) != b"\n":
                fh.write(b"\n")
    except OSError:
        pass


def describe_for(seconds):
    """Run SCRIPT (describe_images.py or add_search_words.py) for up to `seconds`. Returns (exit code or None if paused, pictures left at start)."""
    repair_tail()
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    p = subprocess.Popen([PY, os.path.join(HERE, SCRIPT), "--model", MODEL], cwd=ROOT, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    left = [None]

    def pump():
        first = b""
        while True:
            chunk = p.stdout.read1(4096) if hasattr(p.stdout, "read1") else p.stdout.read(1)
            if not chunk:
                break
            sys.stdout.write(chunk.decode("utf-8", "replace"))
            sys.stdout.flush()
            if left[0] is None:
                first += chunk
                text = first.decode("utf-8", "replace")
                if " to go" in text:
                    try:
                        left[0] = int(text.split(" already described, ")[1].split(" to go")[0])
                    except (IndexError, ValueError):
                        left[0] = -1
    t = threading.Thread(target=pump, daemon=True)
    t.start()
    deadline = time.time() + seconds
    while True:
        try:
            rc = p.wait(timeout=max(1, min(30, deadline - time.time())))
            t.join(5)
            print()
            return rc, left[0]
        except subprocess.TimeoutExpired:
            pass
        if time.time() >= deadline or os.path.exists(STOP):
            print()
            log("Pausing the AI to update the Object Finder...")
            p.terminate()
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill()
            t.join(5)
            repair_tail()
            return None, left[0]


# ---------------------------------------------------------------- updating GitHub
def git(*args, quiet=False):
    return subprocess.run(["git", *args], cwd=ROOT,
                          stdout=subprocess.DEVNULL if quiet else None).returncode


def rebuild():
    for script in ("build_catalogue.py", "build_text_index.py"):
        log(f"Running {script}...")
        if subprocess.run([PY, os.path.join(HERE, script)], cwd=ROOT).returncode:
            log(f"{script} stopped with an error; the Object Finder wasn't updated this time.")
            return False
    return True


def update():
    """Rebuild the catalogue and description search data and upload them, safely alongside
    another PC uploading pictures at the same time (same steps as studio/run_batch.py)."""
    log(f"Updating the Object Finder with the new {WHAT}...")
    if not PUSH or not shutil.which("git"):
        if PUSH:
            log("Git isn't installed for the command line, so this only rebuilds locally. Install Git for "
                "Windows (https://git-scm.com/download/win) to upload automatically.")
        rebuild()
        return
    git("add", "--", OUT_REL)
    if git("diff", "--cached", "--quiet"):
        git("commit", "-q", "-m", "Object Finder: AI " + WHAT)
    for attempt in range(1, 6):
        git("checkout", "-q", "HEAD", "--", *GENERATED)
        if git("pull", "--rebase", "--autostash", "-q"):
            git("rebase", "--abort")
            log("Couldn't merge with GitHub. The descriptions are kept here and go up next time.")
            return
        if not rebuild():
            return
        git("add", "--", *GENERATED)
        made = bool(git("diff", "--cached", "--quiet"))
        if made:
            git("commit", "-q", "-m", "Object Finder: catalogue and search data update")
        if git("push", "-q") == 0:
            log(f"Uploaded. Patch Atlas shows the new {WHAT} within a few minutes.")
            return
        log(f"Another PC uploaded at the same time; trying again ({attempt}/5)...")
        if made:
            git("reset", "-q", "--soft", "HEAD~1")
            git("reset", "-q", "--", *GENERATED)
        time.sleep(5 + 10 * attempt)
    log("Couldn't upload after 5 tries. Everything is kept here and goes up next time.")


# ---------------------------------------------------------------- main loop
def main():
    os.chdir(ROOT)
    if os.path.exists(STOP):
        os.remove(STOP)
    keep_awake(True)
    log(f"Started ({WHAT}). Model {MODEL}; the Object Finder is updated every {UPDATE_HOURS:g} hours.")
    if PUSH and shutil.which("git"):
        log("Getting the latest from GitHub...")
        git("pull", "--rebase", "--autostash", "-q")
    threading.Thread(target=check_gpu, daemon=True).start()
    fails, last_left, since_update = 0, None, 0.0
    while True:
        if not start_ollama() or not ensure_model():
            fails += 1
            wait = min(600, 60 * fails)
            log(f"Trying again in {wait // 60} min...")
            time.sleep(wait)
            continue
        started = time.time()
        rc, left = describe_for(UPDATE_HOURS * 3600 - since_update)
        since_update += time.time() - started
        if left == 0:
            log("Every object has search words." if WORDS else "Every picture is described.")
            update()
            break
        if rc is None:                       # paused for the regular update (or STOP_DESCRIBE.txt)
            update()
            since_update, fails = 0.0, 0
            if os.path.exists(STOP):
                os.remove(STOP)
                log("Stopped because STOP_DESCRIBE.txt was found. Run the batch file again to carry on.")
                break
            continue
        if rc == 0:                          # went through the whole list; some may have been skipped
            if last_left is not None and left is not None and left >= last_left:
                log(f"{left} objects keep failing, so they've been left out. Everything else is described.")
                update()
                break
            last_left = left
            fails = 0
            continue                         # go round again to retry the skipped ones
        fails += 1
        wait = min(600, 30 * fails)
        log(f"The AI stopped with an error (code {rc}). Restarting in {wait} s...")
        time.sleep(wait)
    keep_awake(False)
    log("Finished.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        keep_awake(False)
        log("Stopped (window closed or Ctrl+C). Run the batch file again to carry on.")
