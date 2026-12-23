#!/usr/bin/env python3
"""Batches for the story/ recaps, and merging the results.

  story_batch.py make [--size N]   pack games with a plot (work/story-src) and
                                   story steps (data/) into
                                   work/story-batches/batch-NNN.json
  story_batch.py merge FILE...     check results (every story step of every
                                   game exactly once, non-empty text) and write
                                   story/<appid>.json
  story_batch.py merge-next APPID...
                                   add reviewed "next goal" hints
                                   (work/story-next, work/story-next-reviews)
                                   to story/<appid>.json
  story_batch.py merge-short APPID...
                                   replace over-long recaps / next goals with
                                   reviewed shorter rewrites (work/story-short,
                                   work/story-short-reviews)

merge and merge-next take --model NAME: the model that wrote and reviewed
the run, recorded in the story file (default claude-haiku-5-5).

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


NEXT = ROOT / "work" / "story-next"
NEXT_REVIEWS = ROOT / "work" / "story-next-reviews"
MAX_NEXT_CHARS = 450


def merge_next(appids):
    """Add AI-approved "next goal" hints to published story files: per step,
    what to do now to reach the next story step. Same rule as the recaps:
    only steps a separate reviewer approved or revised."""
    for appid in appids:
        story_path, res_path = STORY / f"{appid}.json", NEXT / f"game-{appid}.json"
        rev_path = NEXT_REVIEWS / f"game-{appid}.json"
        if not (story_path.exists() and res_path.exists() and rev_path.exists()):
            print(f"{appid} skipped (needs story file, next goals and their review)", file=sys.stderr)
            continue
        story = json.loads(story_path.read_text())
        got = json.loads(res_path.read_text()).get(str(appid), {})
        verdicts = json.loads(rev_path.read_text()).get(str(appid), {}).get("steps", {})
        added = 0
        for a, step in story["steps"].items():
            step.pop("next", None)
            v = verdicts.get(a) or {}
            text = (
                str(got.get("steps", {}).get(a, {}).get("next", "")).strip() if v.get("verdict") == "approve"
                else str(v.get("text", "")).strip() if v.get("verdict") == "revise" else ""
            )
            if text and len(text) <= MAX_NEXT_CHARS:
                step["next"] = text
                added += 1
        story["sources"] = list(dict.fromkeys(story["sources"] + got.get("sources", [])))
        story["next_review"] = {"model": MODEL, "approved": added, "rejected": len(story["steps"]) - added}
        story_path.write_text(json.dumps(story, ensure_ascii=False, indent=1) + "\n")
        print("story/", appid, f"{added}/{len(story['steps'])} next goals")


SHORT = ROOT / "work" / "story-short"
SHORT_REVIEWS = ROOT / "work" / "story-short-reviews"
# what fits Time Left's TV panel without scrolling: next goal on one line,
# recap in one or two lines after "Last time:"
FIT_CHARS = {"text": 170, "next": 48}


def merge_short(appids):
    """Replace over-long recaps / next goals with shorter rewrites, only where
    a separate reviewer approved or revised the rewrite and it fits."""
    for appid in appids:
        story_path, res_path = STORY / f"{appid}.json", SHORT / f"game-{appid}.json"
        rev_path = SHORT_REVIEWS / f"game-{appid}.json"
        if not (story_path.exists() and res_path.exists() and rev_path.exists()):
            print(f"{appid} skipped (needs story file, rewrites and their review)", file=sys.stderr)
            continue
        story = json.loads(story_path.read_text())
        got = json.loads(res_path.read_text()).get(str(appid), {}).get("steps", {})
        verdicts = json.loads(rev_path.read_text()).get(str(appid), {}).get("steps", {})
        counts = {"text": 0, "next": 0, "kept": 0}
        for a, fields in got.items():
            step = story["steps"].get(a)
            for field, new in fields.items():
                if not step or field not in FIT_CHARS or not step.get(field):
                    continue
                v = (verdicts.get(a) or {}).get(field) or {}
                text = (
                    str(new).strip() if v.get("verdict") == "approve"
                    else str(v.get("text", "")).strip() if v.get("verdict") == "revise" else ""
                )
                if text and len(text) <= FIT_CHARS[field] and len(text) < len(step[field]):
                    step[field] = text
                    counts[field] += 1
                else:
                    counts["kept"] += 1
        story_path.write_text(json.dumps(story, ensure_ascii=False, indent=1) + "\n")
        print("story/", appid, f"{counts['text']} recaps, {counts['next']} next goals shortened, {counts['kept']} kept")


if __name__ == "__main__":
    if "--model" in sys.argv:  # the model that wrote and reviewed this run
        i = sys.argv.index("--model")
        MODEL = sys.argv[i + 1]
        del sys.argv[i : i + 2]
    if sys.argv[1:2] == ["make"]:
        make(int(sys.argv[3]) if sys.argv[2:3] == ["--size"] else 8)
    elif sys.argv[1:2] == ["merge"]:
        merge(sys.argv[2:])
    elif sys.argv[1:2] == ["merge-next"]:
        merge_next(sys.argv[2:])
    elif sys.argv[1:2] == ["merge-short"]:
        merge_short(sys.argv[2:])
    else:
        sys.exit(__doc__)
