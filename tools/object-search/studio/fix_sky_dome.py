"""Clean the dark "sky dome" arc out of studio pictures that were taken before capture.py
learned to remove it, and re-centre those objects.

Run from the repo root:
    python tools/object-search/studio/fix_sky_dome.py            # report only
    python tools/object-search/studio/fix_sky_dome.py --apply    # clean the pictures

With --apply it
- rewrites each picture that has the arc, with the arc painted out and the object centred;
- deletes pictures that are nothing but the arc (the object itself never showed up - mostly
  thin power lines and wires) and records them in studio_captures.jsonl as "nothing visible",
  so batches don't keep trying them again.
Then run cutout.py and build_catalogue.py (or any Batch_*.bat, which does both) so the
cut-outs, Finder pictures and catalogue catch up.
Needs Pillow, numpy and scipy.
"""
import argparse
import json
import os
import sys

from PIL import Image, JpegImagePlugin

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sky_dome import clean  # noqa: E402

SRC = "assets/model-images-studio"
LOG = os.path.join(HERE, "studio_captures.jsonl")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="change the pictures (default: just report)")
    args = ap.parse_args()
    if not os.path.isdir(SRC):
        sys.exit(f"Run this from the repo root: can't find {SRC}/")

    files = []
    for root, dirs, names in os.walk(SRC):
        dirs[:] = [d for d in dirs if not d.startswith("_")]
        files += [os.path.join(root, n).replace("\\", "/") for n in names if n.lower().endswith(".jpg")]
    fixed, empty = [], []
    for i, path in enumerate(sorted(files), 1):
        with Image.open(path) as im:
            # save the cleaned picture with the original's own JPEG settings, so it keeps its quality
            keep = {"qtables": im.quantization, "subsampling": JpegImagePlugin.get_sampling(im)}
            out, status = clean(im)
        if status == "fixed":
            fixed.append(path)
            if args.apply:
                out.save(path, "JPEG", **keep)
                for folder in ("assets/model-images-cutout", "assets/model-images-photo"):
                    old = os.path.join(folder, os.path.splitext(os.path.relpath(path, SRC))[0] + ".webp")
                    if os.path.exists(old):
                        os.remove(old)       # cutout.py remakes it from the cleaned picture
        elif status == "empty":
            empty.append(path)
        if i % 500 == 0:
            print(f"  {i}/{len(files)}")

    print(f"{len(files)} pictures: {len(fixed)} had the arc, {len(empty)} were nothing but the arc.")
    if not args.apply:
        for p in empty:
            print("  nothing but the arc:", p)
        print("Nothing changed. Run again with --apply to clean them.")
        return

    # Arc-only pictures: delete them, drop their log lines, and log the object as
    # "nothing visible" when none of its pictures are left.
    gone = set(empty)
    for p in empty:
        os.remove(p)
    kept, dropped = [], {}
    with open(LOG, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            f = os.path.normpath(r.get("file") or "").replace("\\", "/")
            if f in gone:
                dropped[r["spawn"]] = r
                continue
            kept.append(line.rstrip("\n"))
    still_has = {json.loads(l)["spawn"] for l in kept if json.loads(l).get("file")}
    for spawn, r in dropped.items():
        if spawn not in still_has:
            kept.append(json.dumps({"spawn": spawn, "empty": True, "view": r.get("view", 0), "imgs": r["imgs"]}))
    with open(LOG, "w", encoding="utf-8") as fh:
        fh.write("\n".join(kept) + "\n")
    print(f"Cleaned {len(fixed)} pictures, removed {len(empty)}. "
          "Now run cutout.py and build_catalogue.py (any Batch_*.bat does both).")


if __name__ == "__main__":
    main()
