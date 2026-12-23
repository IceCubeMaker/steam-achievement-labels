#!/usr/bin/env python3
"""Fetch each labelled game's plot from Wikipedia, as source text for the
story/ recaps.

For every game in data/ with story steps: search Wikipedia for its article
(must sit in a "video games" category), take the Plot / Story / Synopsis
section as plain text, and save it with the article title, URL and revision
id (the recap's attribution, CC BY-SA) to work/story-src/<appid>.json.
Games without a usable article get {"plot": null} so they are not retried
on every run (delete the file to retry).

Usage: tools/story_sources.py [appid ...]
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "work" / "story-src"
API = "https://en.wikipedia.org/w/api.php"
UA = "steam-achievement-labels/0.1 (https://github.com/IceCubeMaker/steam-achievement-labels)"
SECTIONS = re.compile(r"^(plot|story|synopsis|setting and plot|plot and setting|narrative|premise|storyline|plot summary)$", re.I)
MIN_PLOT_CHARS = 400


def api(**params):
    params.update(format="json", formatversion="2")
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    time.sleep(1)  # be polite
    return data


def story_steps(appid):
    data = json.loads((ROOT / "data" / f"{appid}.json").read_text())
    finish = set(data.get("finish", []))
    return [a for a, v in data["achievements"].items() if {"story", "finish"} & set(v["labels"]) and a not in finish]


def clean_name(name):
    name = re.sub(r"[™®©]", "", name)
    return re.sub(r"\s+", " ", name).strip()


def is_game_article(title):
    page = api(action="query", prop="categories", titles=title, cllimit="max")["query"]["pages"][0]
    return any("video games" in c["title"].lower() for c in page.get("categories", []))


def same_title(title, name):
    """The article is about this game, not a sequel or sibling: its title,
    without a "(video game)"-style suffix, has exactly the game's words
    (Frostpunk is not Frostpunk 2)."""
    norm = lambda s: re.findall(r"[a-z0-9]+", re.sub(r"\s*\([^)]*\)\s*$", "", s).lower())
    edition = r"\b((complete|definitive|valhalla|deluxe|enhanced|game of the year|goty)\s+)?edition\b|\bthe (final|pristine) cut\b"
    return norm(title) == norm(re.sub(edition, "", name, flags=re.I))


def find_article(name):
    for query in (f"{name} video game", name):
        hits = api(action="query", list="search", srsearch=query, srlimit=5)["query"]["search"]
        for hit in hits:
            if same_title(hit["title"], name) and is_game_article(hit["title"]):
                return hit["title"]
    return None


def plot_section(title):
    page = api(action="query", prop="extracts|revisions|info", explaintext=1, rvprop="ids",
               inprop="url", titles=title, redirects=1)["query"]["pages"][0]
    text = page.get("extract", "")
    parts = re.split(r"^(={2,})\s*(.+?)\s*\1\s*$", text, flags=re.M)
    # parts: [lead, "==", heading, body, "==", heading, body, ...]
    plot = []
    i = 1
    while i + 2 < len(parts):
        level, heading, body = len(parts[i]), parts[i + 1], parts[i + 2]
        if level == 2 and SECTIONS.match(heading):
            plot.append(body.strip())
            # keep its subsections (=== ... ===)
            j = i + 3
            while j < len(parts) and len(parts[j]) > 2:
                plot.append(f"{parts[j + 1]}:\n{parts[j + 2].strip()}")
                j += 3
        i += 3
    return {
        "title": page["title"],
        "url": page.get("fullurl", f"https://en.wikipedia.org/wiki/{urllib.parse.quote(page['title'])}"),
        "revid": page["revisions"][0]["revid"] if page.get("revisions") else None,
        "plot": "\n\n".join(p for p in plot if p) or None,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ids = sys.argv[1:] or sorted(p.stem for p in (ROOT / "data").glob("*.json"))
    for appid in ids:
        out = OUT / f"{appid}.json"
        if out.exists() or not story_steps(appid):
            continue
        name = clean_name(json.loads((ROOT / "raw" / f"{appid}.json").read_text())["name"])
        try:
            title = find_article(name)
            src = plot_section(title) if title else {"plot": None}
        except Exception as e:  # network trouble: retry on the next run
            print(f"{appid} {name}: {e}", file=sys.stderr)
            continue
        if src.get("plot") and len(src["plot"]) < MIN_PLOT_CHARS:
            src["plot"] = None
        out.write_text(json.dumps({"appid": int(appid), "name": name, **src}, ensure_ascii=False, indent=1))
        print(appid, name, "->", src.get("title"), len(src.get("plot") or ""), flush=True)


if __name__ == "__main__":
    main()
