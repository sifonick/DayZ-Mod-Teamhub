"""Give every Object Finder object extra search words: other names for it, British and American
words, what DayZ players call it, what it's used for and where you'd find it.

It works from text only (the AI description, object type, file name and category), not the
pictures, so it is much quicker than describe_images.py. Several objects go to the AI at once.

Run from the repo root after describe_images.py (or let studio/Add_Search_Words.bat do it all):
    python tools/object-search/add_search_words.py --limit 40      # try a few first
    python tools/object-search/add_search_words.py

It saves after every batch to tools/object-search/search_words.jsonl, so you can stop it and
start it again at any time. An object is redone only if its description changes.
build_catalogue.py puts the words in catalogue.json ("alsoCalled"), and build_text_index.py
adds them to the description search data.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_catalogue import CZECH, JUNK_TAGS  # noqa: E402

OUT = os.path.join(HERE, "search_words.jsonl")
PROMPT_VERSION = 1
# describe_images.py doesn't describe these, their names say what they are; here the name is enough
NAME_ONLY = {"Characters", "Weapons", "Gear"}
SKIP = {"Water", "Effects & data"}
BAD_WORDS = JUNK_TAGS | {"dayz", "dayz standalone", "game item", "prop", "structure", "item", "thing", "other"}

SCHEMA = {
    "type": "object",
    "properties": {"objects": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "words": {"type": "array", "maxItems": 15,
                                                  "items": {"type": "string", "maxLength": 40}}},
        "required": ["id", "words"]}}},
    "required": ["objects"],
}

PROMPT = """Below are objects from a survival game set in a post-Soviet country. For each one, list
10 to 15 different words or short phrases (1 to 3 words each) that someone might type into a search
box to find it, and that are NOT already in its details:
- other names and synonyms, including British and American words (lorry/truck, petrol station/gas station);
- casual or slang names, and what survival game players would call it (e.g. "loot spot", "base wall");
- what it is used for or what you could do with it;
- where you would find it (e.g. farm, village, military base, railway, coast, forest);
- the kind of thing it is (e.g. furniture, ruin, fence, firearm, clothing).
Lower case, no full sentences, no brand names, no repeats, no vague words like "object" or "structure".
Never mention video games, DayZ, 3D models or map making.

Reply in JSON: {{"objects": [{{"id": <id>, "words": [...]}}, ...]}}, one entry for every object.

{objects}"""


def readable(name):
    words = name.lower().replace("land_", "").replace("staticobj_", "")
    return " ".join(w for w in re.split(r"[_\-\s]+", words) if w and not w.isdigit())


def details(it, d):
    """What the AI is told about one object, and a fingerprint of it (to know when to redo it)."""
    parts = [f'name "{readable(it["name"])}"', f'category {it["category"]}' + (f' / {it["sub"]}' if it.get("sub") else "")]
    words = re.split(r"[^a-z]+", it["name"].lower())
    meanings = sorted({f"{w} = {CZECH[w]}" for w in words if w in CZECH})
    if meanings:
        parts.append("name words mean " + ", ".join(meanings))
    if d:
        if d.get("objectType"):
            parts.append(f'it is a {d["objectType"].strip().lower()}')
        if d.get("description"):
            parts.append(re.sub(r"\b(an? )?(3d|three-dimensional) (model|render|rendering) of ", "", d["description"].strip(), flags=re.I))
        if d.get("tags"):
            parts.append("already tagged " + ", ".join(t.lower() for t in d["tags"][:8]))
    text = "; ".join(parts)
    return text, hashlib.sha1(text.encode()).hexdigest()[:12]


def clean(words, it, d):
    have = set(readable(it["name"]).split())
    if d:
        have |= {(d.get("objectType") or "").strip().lower()} | {t.lower().strip() for t in d.get("tags", [])}
    out = []
    for w in words:
        w = re.sub(r"\s+", " ", str(w).lower().strip(" .,;:-\"'"))
        if not w or len(w) > 30 or len(w.split()) > 3 or w in BAD_WORDS or w in have or w in out:
            continue
        if "dayz" in w or "video game" in w or "3d" in w.split():
            continue
        out.append(w)
    return out[:15]


def load_done():
    done = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    if r.get("v") == PROMPT_VERSION:
                        done[r["img"]] = r
                except (json.JSONDecodeError, KeyError):
                    pass
    return done


def load_descriptions():
    desc = {}
    path = os.path.join(HERE, "descriptions.jsonl")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    if r.get("v"):
                        desc[r["img"]] = r
                except (json.JSONDecodeError, KeyError):
                    pass
    return desc


def ask(host, model, prompt, num_ctx, size, timeout=600):
    # num_predict caps the reply: sometimes the AI gets stuck repeating words and never closes the
    # JSON, which used to run on for thousands of words and then fail anyway.
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "format": SCHEMA,
            "stream": False, "keep_alive": "30m",
            "options": {"temperature": 0.3, "num_ctx": num_ctx, "num_predict": 120 + 110 * size,
                        "repeat_penalty": 1.05}}
    if model.startswith("qwen3"):
        body["think"] = False
    req = urllib.request.Request(host.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(json.loads(r.read())["message"]["content"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5vl:7b")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many objects (0 = all)")
    ap.add_argument("--batch", type=int, default=8, help="objects per AI request (default 8)")
    ap.add_argument("--ctx", type=int, default=4096, help="AI working memory in tokens (default 4096)")
    args = ap.parse_args()

    items = json.load(open(os.path.join(HERE, "catalogue.json"), encoding="utf-8"))["items"]
    desc, done = load_descriptions(), load_done()
    todo, waiting = [], 0
    for it in items:
        if it["category"] in SKIP or it.get("pairOf") is not None:
            continue
        d = desc.get(it["img"])
        if not d and it["category"] not in NAME_ONLY:
            waiting += 1          # describe_images.py hasn't described it yet: do it after that
            continue
        text, fp = details(it, d)
        r = done.get(it["img"])
        if r and r.get("fp") == fp:
            continue
        todo.append((it, d, text, fp))
    if args.limit:
        todo = todo[: args.limit]
    # (describe_forever.py reads this line to know how many are left)
    print(f"{len(done)} already described, {len(todo)} to go with {args.model}."
          + (f" {waiting} wait for a picture description first." if waiting else ""))
    try:
        urllib.request.urlopen(args.host.rstrip("/") + "/api/tags", timeout=5)
    except (urllib.error.URLError, OSError):
        sys.exit(f"Can't reach Ollama at {args.host}. Start the Ollama app, then run this again.")

    def run(batch):
        """Ask about a batch. If the reply is broken, ask about each half, down to single objects.
        Returns {position in batch: words}."""
        listing = "\n".join(f"{i + 1}. {text}" for i, (_, _, text, _) in enumerate(batch))
        try:
            res = ask(args.host, args.model, PROMPT.format(objects=listing), args.ctx, len(batch))
            return {int(o["id"]) - 1: o.get("words", []) for o in res.get("objects", []) if "id" in o}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                sys.exit(f'Model "{args.model}" isn\'t installed. Run:  ollama pull {args.model}')
            err = e
        except Exception as e:  # timeout, broken JSON
            err = e
        if len(batch) == 1:
            print(f"\n  skipped {batch[0][0]['name']}: {err}")
            return {}
        half = len(batch) // 2
        got = run(batch[:half])
        got.update({k + half: v for k, v in run(batch[half:]).items()})
        return got

    start, failed, n = time.time(), 0, 0
    with open(OUT, "a", encoding="utf-8") as out:
        for s in range(0, len(todo), args.batch):
            batch = todo[s:s + args.batch]
            got = run(batch)
            for i, (it, d, _, fp) in enumerate(batch):
                words = clean(got.get(i, []), it, d)
                if len(words) < 3:
                    failed += 1
                    continue
                out.write(json.dumps({"img": it["img"], "words": words, "fp": fp, "v": PROMPT_VERSION},
                                     ensure_ascii=False) + "\n")
            out.flush()
            n += len(batch)
            rate = (time.time() - start) / n
            print(f"\r{n}/{len(todo)}  {rate:.1f}s each, about {(len(todo) - n) * rate / 3600:.1f} h left   ",
                  end="", flush=True)
    print(f"\nDone. {failed} skipped (run again to retry them).")


if __name__ == "__main__":
    main()
