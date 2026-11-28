"""Find (and clean up) studio pictures that got saved under the wrong object's name.

Why this exists: capture.py only waited for the on-screen picture to stop changing before
saving it. If the game got stuck showing the PREVIOUS object - for example because it didn't
despawn in time - the picture looked perfectly "settled" (nothing was loading) and capture.py
would happily save that stale, wrong picture under the NEW object's name. capture.py now
guards against this going forward (it compares each new picture to the last one actually
saved and treats an identical repeat as a failure to retry, restarting the studio after a
few in a row), but pictures already taken before that fix can still be wrong.

This scans assets/model-images-studio for pictures that are byte-identical to some OTHER
object's picture - a dead giveaway, since two unrelated objects should never render to
the exact same bytes. (A few small groups of truly identical twin objects can exist -
interior/exterior variants of the same model and the like - so skip over --delete at
first and look at the printed groups before trusting it with a big batch.)

Usage (run from the repo root, on the PC that has the full assets/model-images-studio
folder - the smaller assets/model-images-photo/-cutout copies on GitHub aren't enough,
since a few hundred different classes sharing one one picture means the bug could have
hit almost any of them):

    python tools/object-search/studio/find_bad_captures.py                 # just report
    python tools/object-search/studio/find_bad_captures.py --delete        # also clean up

--delete removes every file in every duplicate group (not keeping one "winner" - with a
stuck frame there's no way to tell from the files alone which, if any, member of a group
is actually correct, since the stuck picture is usually some earlier, unrelated object
that isn't even in the group's own class list), removes their matching lines from
studio_captures.jsonl, and deletes the matching assets/model-images-cutout and
assets/model-images-photo copies. Run make_capture_list.py afterwards (no --redo needed:
once a picture's file is gone and its jsonl line is gone, it's just back on the "not yet
captured" list) to re-photograph everything this clears out.
"""
import argparse
import collections
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = "assets/model-images-studio"
CUTOUT = "assets/model-images-cutout"
PHOTO = "assets/model-images-photo"
LOG = os.path.join(HERE, "studio_captures.jsonl")


def find_groups():
    by_hash = collections.defaultdict(list)
    for dirpath, _dirs, files in os.walk(STUDIO):
        for f in files:
            if not f.lower().endswith((".jpg", ".jpeg")):
                continue
            p = os.path.join(dirpath, f)
            with open(p, "rb") as fh:
                h = hashlib.md5(fh.read()).hexdigest()
            by_hash[h].append(os.path.relpath(p, STUDIO).replace("\\", "/"))
    return [sorted(v) for v in by_hash.values() if len(v) > 1]


def derived_paths(rel):
    stem = os.path.splitext(rel)[0] + ".webp"
    return [os.path.join(CUTOUT, stem), os.path.join(PHOTO, stem)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delete", action="store_true", help="remove the bad files and log lines (default: just report)")
    args = ap.parse_args()
    if not os.path.isdir(STUDIO):
        raise SystemExit(f"Can't find {STUDIO} - run this from the repo root, on the PC with the full studio pictures.")

    groups = find_groups()
    if not groups:
        print("No duplicate pictures found.")
        return
    groups.sort(key=len, reverse=True)
    total = sum(len(g) for g in groups)
    print(f"{total} pictures across {len(groups)} groups are byte-identical to some other object's picture:\n")
    for g in groups:
        sample = ", ".join(g[:4]) + (f", ... ({len(g)} total)" if len(g) > 4 else "")
        print(f"  [{len(g)}] {sample}")

    if not args.delete:
        print("\nThis was just a report - nothing was changed. Re-run with --delete to clean these up.")
        return

    bad = {rel for g in groups for rel in g}
    removed_files = 0
    for rel in bad:
        for p in [os.path.join(STUDIO, rel)] + derived_paths(rel):
            if os.path.exists(p):
                os.remove(p)
                removed_files += 1

    kept_lines = []
    removed_lines = 0
    if os.path.exists(LOG):
        with open(LOG, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                f = rec.get("file", "").replace("\\", "/")
                if f.startswith(STUDIO + "/"):
                    f = f[len(STUDIO) + 1:]
                if f in bad:
                    removed_lines += 1
                    continue
                kept_lines.append(line)
        with open(LOG, "w", encoding="utf-8") as fh:
            fh.write("\n".join(kept_lines) + ("\n" if kept_lines else ""))

    print(f"\nDeleted {removed_files} files (studio pictures plus their cutout/photo copies) and "
          f"removed {removed_lines} log lines. Run make_capture_list.py and a capture batch "
          f"to re-photograph them correctly.")


if __name__ == "__main__":
    main()
