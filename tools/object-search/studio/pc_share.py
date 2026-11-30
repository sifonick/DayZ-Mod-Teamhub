"""Split the studio work between several PCs, so no object is photographed twice.

Each PC is told once which one it is (Set_Up_This_PC.bat writes this_pc.txt, e.g. "1 of 2").
Every object then belongs to exactly one PC, decided from its name alone, so the PCs need no
contact with each other and can run batches at the same time. this_pc.txt stays on the PC
(it's in .gitignore); without it the PC does everything, as before.
"""
import hashlib
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE_FILE = os.path.join(HERE, "this_pc.txt")


def read_share():
    """(this PC's number, how many PCs), e.g. (1, 2); (1, 1) when this PC works alone."""
    try:
        text = open(SHARE_FILE, encoding="utf-8").read()
    except OSError:
        return 1, 1
    m = re.search(r"(\d+)\s*(?:of|/)\s*(\d+)", text)
    if not m:
        return 1, 1
    k, n = int(m.group(1)), int(m.group(2))
    return (k, n) if 1 <= k <= n else (1, 1)


def write_share(k, n):
    with open(SHARE_FILE, "w", encoding="utf-8") as fh:
        fh.write(f"{k} of {n}\n")


def owner(spawn, n):
    """Which PC (1..n) photographs this object. Stable: the same name always gives the same PC."""
    h = int(hashlib.md5(spawn.strip().lower().encode("utf-8")).hexdigest()[:8], 16)
    return h % n + 1


def is_mine(spawn, share=None):
    k, n = share or read_share()
    return n == 1 or owner(spawn, n) == k


def describe(share=None):
    k, n = share or read_share()
    return "this PC does everything" if n == 1 else f"this is PC {k} of {n}"


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3:                       # python pc_share.py 1 2
        write_share(int(sys.argv[1]), int(sys.argv[2]))
    print(describe())
