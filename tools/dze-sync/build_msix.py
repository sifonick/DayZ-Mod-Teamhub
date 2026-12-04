"""Builds the Microsoft Store package of Patch Atlas DZE Sync: build\\PatchAtlasDzeSync_<version>_x64.msix.
Run by Build-Msix.cmd. Needs Python with PyInstaller and Pillow, and the Windows SDK (for makeappx).

1. Builds the app with PyInstaller as a folder (--onedir; a one-file .exe unpacks itself to a temp
   folder on every start, which doesn't suit a Store package).
2. Lays out the package: the app folder, the icons in msix\\Assets and AppxManifest.xml, filled in
   from msix\\msix.json (your Store identity) and VERSION in dze_sync_app.py (1.4.0 -> 1.4.0.0).
3. Packs it with makeappx. It isn't signed: upload it to Partner Center and the Store signs it.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
MSIX = HERE / "msix"
BUILD = HERE / "build"
LAYOUT = BUILD / "msix_layout"
NAME = "PatchAtlasDzeSync"


def fail(msg):
    print("\n" + msg)
    sys.exit(1)


def app_version():
    text = (HERE / "dze_sync_app.py").read_text(encoding="utf-8")
    m = re.search(r'^VERSION\s*=\s*"(\d+)\.(\d+)\.(\d+)"', text, re.M)
    if not m:
        fail('Couldn\'t find VERSION = "x.y.z" in dze_sync_app.py.')
    # The Store needs four numbers and the last one must be 0
    return "{}.{}.{}.0".format(*m.groups())


def identity():
    data = json.loads((MSIX / "msix.json").read_text(encoding="utf-8"))
    for key in ("identity_name", "publisher", "publisher_display_name", "display_name"):
        if not str(data.get(key, "")).strip() or "PASTE" in str(data[key]):
            fail(f'Fill in "{key}" in msix\\msix.json first (Partner Center > your app > Product management > '
                 f"Product identity).")
    if not data["publisher"].startswith("CN="):
        fail('"publisher" in msix\\msix.json should start with CN= (copy Package/Identity/Publisher exactly).')
    return data


def sdk_tool(name):
    """makeappx.exe / makepri.exe from the newest Windows SDK, or from PATH."""
    found = shutil.which(name)
    if found:
        return found
    roots = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", r"C:\Program Files")]
    hits = []
    for root in roots:
        hits += glob.glob(os.path.join(root, "Windows Kits", "10", "bin", "10.*", "x64", name))
    if not hits:
        return None
    def ver(p):
        return tuple(int(x) for x in re.findall(r"\d+", Path(p).parent.parent.name))
    return max(hits, key=ver)


def run(args, **kw):
    print("> " + " ".join(f'"{a}"' if " " in str(a) else str(a) for a in args))
    return subprocess.run([str(a) for a in args], **kw)


def build_app():
    brand = HERE / "brand"
    if not (brand / "app.ico").exists():
        run([sys.executable, HERE / "make_brand.py"])
    extra = []
    if (brand / "app.ico").exists():
        extra = ["--icon", brand / "app.ico", "--add-data", f"{brand}{os.pathsep}brand"]
    r = run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--name", NAME, *extra,
             "--distpath", BUILD / "dist", "--workpath", BUILD / "work", "--specpath", BUILD / "work",
             HERE / "dze_sync_app.py"])
    if r.returncode:
        fail("PyInstaller failed; send Claude a screenshot.")
    return BUILD / "dist" / NAME


def lay_out(app_dir, ident, version):
    if LAYOUT.exists():
        shutil.rmtree(LAYOUT)
    shutil.copytree(app_dir, LAYOUT / NAME)
    shutil.copytree(MSIX / "Assets", LAYOUT / "Assets")
    xml = (MSIX / "AppxManifest.template.xml").read_text(encoding="utf-8")
    for key, value in {"IDENTITY_NAME": ident["identity_name"], "PUBLISHER": ident["publisher"],
                       "PUBLISHER_DISPLAY_NAME": ident["publisher_display_name"],
                       "DISPLAY_NAME": ident["display_name"], "VERSION": version}.items():
        xml = xml.replace("{{" + key + "}}", escape(value.strip(), {'"': "&quot;"}))
    (LAYOUT / "AppxManifest.xml").write_text(xml, encoding="utf-8")


def make_pri():
    """resources.pri lets Windows pick the right-sized taskbar and Start icons. Optional."""
    makepri = sdk_tool("makepri.exe")
    if not makepri:
        print("makepri.exe not found; packaging without resources.pri (icons may look slightly less sharp).")
        return
    cfg = BUILD / "priconfig.xml"
    run([makepri, "createconfig", "/cf", cfg, "/dq", "en-GB", "/pv", "10.0.0", "/o"])
    r = run([makepri, "new", "/pr", LAYOUT, "/cf", cfg, "/mn", LAYOUT / "AppxManifest.xml",
             "/of", LAYOUT / "resources.pri", "/o"])
    if r.returncode:
        print("makepri failed; packaging without resources.pri.")
        (LAYOUT / "resources.pri").unlink(missing_ok=True)


def pack(version):
    makeappx = sdk_tool("makeappx.exe")
    if not makeappx:
        fail("makeappx.exe wasn't found. Install the Windows SDK (free): "
             "https://developer.microsoft.com/windows/downloads/windows-sdk/ , then run this again.")
    out = BUILD / f"{NAME}_{version}_x64.msix"
    r = run([makeappx, "pack", "/o", "/d", LAYOUT, "/p", out])
    if r.returncode:
        fail("makeappx failed; send Claude a screenshot.")
    return out


def main():
    os.chdir(HERE)
    ident = identity()
    version = app_version()
    print(f"Building {ident['display_name']} {version} for the Microsoft Store\n")
    app_dir = build_app()
    lay_out(app_dir, ident, version)
    make_pri()
    out = pack(version)
    print(f"""
Done: {out}

Upload it in Partner Center (your app > Packages). Don't sign it; the Store does that.

To try it on this PC first: turn on Developer Mode (Settings > System > For developers), then in PowerShell:
  Add-AppxPackage -Register "{LAYOUT / 'AppxManifest.xml'}"
and open "{ident['display_name']}" from the Start menu. Remove it again with:
  Get-AppxPackage *{ident['identity_name'].split('.')[-1]}* | Remove-AppxPackage""")


if __name__ == "__main__":
    main()
