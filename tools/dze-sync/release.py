"""Release helper for the "Release DZE Sync app" GitHub workflow (dze-sync-release.yml).

A release happens when VERSION in dze_sync_app.py changes: pushing a change without a new version
number builds nothing. For a new version it

  python release.py check              is this version released yet? (sets "released" for the workflow)
  python release.py publish <exe>      makes the release dze-sync-v<version> with the .exe and
                                       version.json, and puts both on the "dze-sync" release that
                                       installed apps check for updates
  python release.py discord            posts the version's notes (CHANGELOG) to Discord, if the
                                       repository secret DZE_SYNC_DISCORD_WEBHOOK is set

Needs the GitHub CLI (gh) with GH_TOKEN, as the workflow provides.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dze_sync_app as app  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY") or app.REPO
VERSION = app.VERSION
NOTES = app.CHANGELOG[0][1] if app.CHANGELOG and app.CHANGELOG[0][0] == VERSION else []
TAG = f"dze-sync-v{VERSION}"
LATEST = "dze-sync"               # the release installed apps read version.json from
RELEASE_URL = f"https://github.com/{REPO}/releases/tag/{TAG}"
DOWNLOAD = f"https://github.com/{REPO}/releases/download/{LATEST}/PatchAtlasDzeSync.exe"


def gh(*args, check=True):
    r = subprocess.run(["gh", *args, "--repo", REPO], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"gh {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def output(name, value):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{name}={value}\n")
    print(f"{name}={value}")


def check():
    released = gh("release", "view", TAG, check=False).returncode == 0
    if app.CHANGELOG[0][0] != VERSION:
        print(f"Warning: CHANGELOG's first entry is {app.CHANGELOG[0][0]}, not {VERSION}; no notes will be shown.")
    print(f"Version {VERSION}: " + ("already released, nothing to do." if released else "new, releasing."))
    output("released", "true" if released else "false")
    output("version", VERSION)


def publish(exe):
    exe = Path(exe)
    data = exe.read_bytes()
    info = {
        "version": VERSION,
        "notes": NOTES,
        "url": f"https://github.com/{REPO}/releases/download/{TAG}/PatchAtlasDzeSync.exe",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "published": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release": RELEASE_URL,
    }
    tmp = Path(tempfile.mkdtemp())
    vj = tmp / "version.json"
    vj.write_text(json.dumps(info, indent=2), encoding="utf-8")
    notes = tmp / "notes.md"
    notes.write_text("\n".join(f"- {n}" for n in NOTES) + "\n\n"
                     "Installed copies update themselves. New here? Download **PatchAtlasDzeSync.exe**, "
                     "double-click it, enter your community ID and DZE sync key (Patch Atlas > Settings > "
                     "Sheets > DZE build sync), add your .dze folders and press Save.\n", encoding="utf-8")
    sha = os.environ.get("GITHUB_SHA", "")
    gh("release", "create", TAG, str(exe), str(vj), "--title", f"Patch Atlas DZE Sync {VERSION}",
       "--notes-file", str(notes), "--latest=false", *(["--target", sha] if sha else []))
    if gh("release", "view", LATEST, check=False).returncode:
        gh("release", "create", LATEST, "--title", "Patch Atlas DZE Sync (newest)", "--notes", "The newest Patch Atlas DZE Sync.",
           "--latest=false", *(["--target", sha] if sha else []))
    gh("release", "upload", LATEST, str(exe), str(vj), "--clobber")
    gh("release", "edit", LATEST, "--notes",
       f"The newest Patch Atlas DZE Sync: **{VERSION}**.\n\n" + "\n".join(f"- {n}" for n in NOTES) +
       f"\n\nDownload **PatchAtlasDzeSync.exe** below. Installed copies update themselves. "
       f"Older versions: [all releases](https://github.com/{REPO}/releases).")
    print(f"Released {TAG}; installed apps will pick it up from {LATEST}/version.json.")


def discord():
    url = os.environ.get("DZE_SYNC_DISCORD_WEBHOOK", "").strip()
    if not url:
        print("No DZE_SYNC_DISCORD_WEBHOOK secret, so nothing is posted to Discord.")
        return
    embed = {
        "title": f"Patch Atlas DZE Sync {VERSION} is out",
        "url": RELEASE_URL,
        "color": 0xE5A830,
        "description": "\n".join(f"• {n}" for n in NOTES) or "Fixes and improvements.",
        "fields": [{"name": "How to get it",
                    "value": "It installs itself within a few hours, or open the app and press "
                             f"**Update and restart**. New here? [Download the app]({DOWNLOAD})."}],
        "footer": {"text": "Patch Atlas · Map it. Find it. Ship it."},
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    body = json.dumps({"username": "Patch Atlas", "embeds": [embed], "allowed_mentions": {"parse": []}}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "PatchAtlasRelease/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30):
            print("Posted the release notes to Discord.")
    except urllib.error.HTTPError as e:
        print(f"::warning::Discord answered {e.code}: {e.read()[:200].decode('utf-8', 'replace')}")
    except urllib.error.URLError as e:
        print(f"::warning::Couldn't reach Discord: {e.reason}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "check":
        check()
    elif cmd == "publish" and len(sys.argv) > 2:
        publish(sys.argv[2])
    elif cmd == "discord":
        discord()
    else:
        sys.exit(__doc__)
