#!/usr/bin/env python3
"""Batches for the story/ recaps, and merging the results.

  story_batch.py make [--size N]   pack games with a plot (work/story-src) and
                                   story steps (data/) into
                                   work/story-batches/batch-NNN.json
  story_batch.py merge FILE...     check results (every story step of every
                                   game exactly once, non-empty text) and write
                                   story/<appid>.json

A result file maps appid -> {"steps": {achievement id: recap}}. The recap of
a step tells the story up to and including that step, never past it.
Steps are ordered like Time Left orders them: by share of players, most first.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from story_sources import same_title  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "work" / "story-src"
BATCHES = ROOT / "work" / "story-batches"
STORY = ROOT / "story"
REVIEWS = ROOT / "work" / "story-reviews"
MODEL = "claude-haiku-5-5"
MAX_RECAP_CHARS = 700


def steps_of(appid):
    """The game's story steps in play order: [{id, name, description, percent}]."""
    data = json.loads((ROOT / "data" / f"{appid}.json").read_text())
    raw = {a["id"]: a for a in json.loads((ROOT / "raw" / f"{appid}.json").read_text())["achievements"]}
    finish = set(data.get("finish", []))
    ids = [a for a, v in data["achievements"].items() if {"story", "finish"} & set(v["labels"]) and a not in finish]
    ids.sort(key=lambda a: -(raw.get(a, {}).get("global_percent") or 0))
    return [
        {
            "id": a,
            "name": raw.get(a, {}).get("name", a),
            "description": raw.get(a, {}).get("description", ""),
            "percent": raw.get(a, {}).get("global_percent"),
        }
        for a in ids
    ]


def make(size):
    BATCHES.mkdir(parents=True, exist_ok=True)
    done = {p.stem for p in STORY.glob("*.json")}
    games = []
    for p in sorted(SRC.glob("*.json")):
        src = json.loads(p.read_text())
        if not src.get("plot") or p.stem in done:
            continue
        steps = steps_of(p.stem)
        if steps:
            games.append({"appid": src["appid"], "name": src["name"], "steps": steps, "plot": src["plot"]})
    for n, i in enumerate(range(0, len(games), size), start=1):
        out = BATCHES / f"batch-{n:03d}.json"
        out.write_text(json.dumps(games[i : i + size], ensure_ascii=False, indent=1))
        print(out.relative_to(ROOT), len(games[i : i + size]), "games")


def merge(files):
    STORY.mkdir(exist_ok=True)
    for f in files:
        result = json.loads(Path(f).read_text())
        for appid, entry in result.items():
            expected = [s["id"] for s in steps_of(appid)]
            # {"text", "basis": "wiki" (placed from a source page) | "fallback"}
            got = {a: v if isinstance(v, dict) else {"text": v, "basis": "fallback"} for a, v in entry.get("steps", {}).items()}
            text = lambda a: str(got.get(a, {}).get("text", "")).strip()
            missing = [a for a in expected if not text(a)]
            extra = [a for a in got if a not in expected]
            long = [a for a in expected if len(text(a)) > MAX_RECAP_CHARS]
            if missing or extra or long:
                print(f"{f}: {appid} skipped (missing {missing}, extra {extra}, too long {long})", file=sys.stderr)
                continue
            # Only AI-approved recaps are published: a second model reviews each
            # game (work/story-reviews/game-<appid>.json) and per step approves,
            # revises (its text is used) or rejects (the step is left out).
            review_path = REVIEWS / f"game-{appid}.json"
            if not review_path.exists():
                print(f"{f}: {appid} skipped (not reviewed yet)", file=sys.stderr)
                continue
            verdicts = json.loads(review_path.read_text()).get(str(appid), {}).get("steps", {})
            approved = {}
            for a in expected:
                v = verdicts.get(a) or {}
                if v.get("verdict") == "approve":
                    approved[a] = text(a)
                elif v.get("verdict") == "revise" and str(v.get("text", "")).strip():
                    approved[a] = str(v["text"]).strip()
            if not approved:
                print(f"{f}: {appid} skipped (no step approved)", file=sys.stderr)
                continue
            sources = list(entry.get("sources", []))
            src_path = SRC / f"{appid}.json"
            src = json.loads(src_path.read_text()) if src_path.exists() else {}
            if src.get("plot") and not same_title(src["title"], src["name"]):
                # the plot came from another game's article (Hades for Hades II)
                print(f"{f}: {appid} skipped (plot from '{src['title']}', not this game)", file=sys.stderr)
                continue
            if src.get("plot"):  # the Wikipedia plot was given as background
                sources.insert(0, f"{src['url']} (revision {src['revid']})")
            (STORY / f"{appid}.json").write_text(
                json.dumps(
                    {
                        "appid": int(appid),
                        "schema": 1,
                        "model": MODEL,
                        "generated": int(time.time()),
                        "reviewed": False,  # by a person
                        "ai_review": {"model": MODEL, "approved": len(approved), "rejected": len(expected) - len(approved)},
                        "license": "CC BY-SA 4.0",
                        "sources": sources,
                        "steps": {
                            a: {"text": approved[a], "basis": "wiki" if got[a].get("basis") == "wiki" else "fallback"}
                            for a in expected
                            if a in approved
                        },
                    },
                    ensure_ascii=False,
                    indent=1,
                )
                + "\n"
            )
            print("story/", appid, len(expected), "steps")


if __name__ == "__main__":
    if sys.argv[1:2] == ["make"]:
        make(int(sys.argv[3]) if sys.argv[2:3] == ["--size"] else 8)
    elif sys.argv[1:2] == ["merge"]:
        merge(sys.argv[2:])
    else:
        sys.exit(__doc__)
