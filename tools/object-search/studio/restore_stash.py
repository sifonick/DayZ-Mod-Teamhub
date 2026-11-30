"""Take a batch's new pictures back out of a GitHub Desktop stash, then upload them.

When GitHub Desktop can't pull because this PC has changed files that GitHub also changed, click
"Stash changes and continue", let the pull finish, and DON'T restore the stash in Desktop
(restoring would clash over the same files). Instead run this (Restore_Batch_From_Stash.bat). It
- puts back every picture the stash holds that isn't here yet (the batch's new pictures);
- adds the stash's extra lines to studio_captures.jsonl (the batch's log);
- leaves out the stash's versions of files that already exist, which are only re-made copies
  (cut-outs, Finder copies, PA_ copies, catalogue) and are rebuilt anyway;
- then remakes cut-outs and the catalogue and uploads (run_batch.py --no-photos --push).
The stash itself is kept as a backup; delete it in GitHub Desktop once everything looks right.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = "tools/object-search/studio/studio_captures.jsonl"
PICTURES = ("assets/model-images-studio/", "assets/model-images-cutout/", "assets/model-images-photo/",
            "assets/model-images-pa/")
LOCAL = ("tools/object-search/studio/this_pc.txt",)


def git(*args, binary=False):
    r = subprocess.run(["git", *args], capture_output=True)
    return r.returncode, (r.stdout if binary else r.stdout.decode("utf-8", "replace"))


def find_stash():
    code, out = git("stash", "list", "--format=%gd%x09%gs")
    rows = [l.split("\t", 1) for l in out.splitlines() if "\t" in l]
    for ref, subject in rows:                       # GitHub Desktop's own stash first
        if "GitHub_Desktop" in subject:
            return ref
    return rows[0][0] if rows else None


def files_in(rev):
    code, out = git("ls-tree", "-r", "--name-only", rev)
    return out.splitlines() if code == 0 else []


def main():
    if not os.path.isdir("assets") or not os.path.isdir(os.path.join("tools", "object-search")):
        sys.exit("Run this from the repo root (Restore_Batch_From_Stash.bat does that for you).")
    stash = find_stash()
    if not stash:
        sys.exit("There's no stash on this PC, so there's nothing to restore.")
    print(f"Using {stash}.")

    # new pictures: in the stash (as new, untracked files or as changes) but not here yet
    sources = [stash]
    if git("rev-parse", "--verify", "-q", stash + "^3")[0] == 0:
        sources.insert(0, stash + "^3")                 # the files that were new when stashed
    restored = 0
    for rev in sources:
        for path in files_in(rev):
            if not (path.startswith(PICTURES) or path in LOCAL) or os.path.exists(path):
                continue
            code, data = git("show", f"{rev}:{path}", binary=True)
            if code:
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
            restored += 1

    # the batch's log lines: whatever the stash's log has that ours doesn't, in its order
    code, theirs = git("show", f"{stash}:{LOG}")
    added = 0
    if code == 0:
        ours = open(LOG, encoding="utf-8").read().splitlines() if os.path.exists(LOG) else []
        have = set(ours)
        extra = [l for l in theirs.splitlines() if l.strip() and l not in have]
        if extra:
            with open(LOG, "a", encoding="utf-8") as fh:
                if ours and not open(LOG, encoding="utf-8").read().endswith("\n"):
                    fh.write("\n")
                fh.write("\n".join(extra) + "\n")
            added = len(extra)
    print(f"Put back {restored} pictures and {added} log lines from the stash.")
    if not restored and not added:
        print("Nothing from the stash was missing here, so there's nothing to upload.")
        return
    if "--no-upload" in sys.argv:
        return
    r = subprocess.run([sys.executable, os.path.join(HERE, "run_batch.py"), "--no-photos", "--push"])
    if r.returncode == 0:
        print(f"\nDone. The stash ({stash}) is still there as a backup: once the pictures show up,\n"
              "delete it in GitHub Desktop (Stashed Changes > Discard).")
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
