"""Which objects are decals: shared by build_catalogue.py (the Object Finder's Decals section)
and studio/make_capture_list.py (which objects Batch_Decals.bat photographs).

An object is a decal if
  - its name, class or model has "decal" in it (or "graffiti", unless it's a whole wall), or
  - it's listed in studio/use_decal_mode.txt, or
  - the owner marked it with "Mark as decal" on the Object Finder (kept on Patch Atlas and read
    from https://patch-atlas.com/api/1.1/wf/decal_list).
"""
import os
import re
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DECAL_LIST_URLS = (
    "https://patch-atlas.com/api/1.1/wf/decal_list",
    "https://patch-atlas.com/version-test/api/1.1/wf/decal_list",
)

_FILE = None
_OWNER = None


def _stem(text):
    text = (text or "").strip().lower().replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"\.(p3d|jpg|jpeg|webp|png)$", "", text)


def file_decals():
    """Names listed in studio/use_decal_mode.txt (text after # is ignored)."""
    global _FILE
    if _FILE is None:
        _FILE = set()
        path = os.path.join(HERE, "studio", "use_decal_mode.txt")
        if os.path.exists(path):
            for line in open(path, encoding="utf-8"):
                name = _stem(line.split("#")[0])
                if name:
                    _FILE.add(name)
    return _FILE


def owner_decals():
    """Names the owner marked as decals on the Object Finder. Empty if Patch Atlas can't be
    reached (nothing else depends on it)."""
    global _OWNER
    if _OWNER is None:
        _OWNER = set()
        for url in DECAL_LIST_URLS:
            try:
                with urllib.request.urlopen(url, timeout=15) as r:
                    text = r.read().decode("utf-8", "replace")
            except Exception:
                continue
            text = text.strip().strip('"').replace("\\n", "\n")
            for line in text.splitlines():
                line = line.strip()
                if line.lower().startswith("decal:"):
                    _OWNER.add(_stem(line[6:]))
        if _OWNER:
            print(f"Marked as decals on the Object Finder: {len(_OWNER)}")
    return _OWNER


def names_of(it):
    return {_stem(it.get("class")), _stem(it.get("name")), _stem(it.get("model")), _stem(it.get("img"))} - {""}


def listed(it):
    """Listed in use_decal_mode.txt or marked by the owner."""
    names = names_of(it)
    return bool(names & file_decals() or names & owner_decals())


def by_name(it):
    where = " ".join(str(it.get(k) or "") for k in ("class", "model", "name")).lower()
    return "decal" in where or ("graffiti" in where and "wall" not in _stem(it.get("name")))


def is_decal(it):
    """For the Object Finder's Decals section."""
    return by_name(it) or listed(it)


# Decals section sub-categories, in the order the Finder shows them
DECAL_SUBS = ["Graffiti", "Sign decals", "Road & runway markings", "Damage & cracks", "Ground & terrain", "Other decals"]


def decal_sub(it):
    # name and class only: the model folder (roads/decals) would put everything under roads
    where = " ".join(str(it.get(k) or "") for k in ("class", "name")).lower()
    if "graffiti" in where:
        return "Graffiti"
    if "sign" in where:
        return "Sign decals"
    if re.search(r"crack|damage|bullet|hole|wreck|burn|scorch|blood|crater", where):
        return "Damage & cracks"
    if re.search(r"road|runway|asphalt|street|cross|marking|parking|stripe|line|num|arrow|patch|panel", where):
        return "Road & runway markings"
    if re.search(r"snow|dirt|mud|sand|ground|grass|path|terrain|gravel|puddle|stain|soil|leaves|oil", where):
        return "Ground & terrain"
    return "Other decals"
