"""Label each game's achievements with a cheap model (OpenCode Go endpoint).

Reads RAW/<appid>.json (from collect.py), sends one request per game with
every achievement (id, name, description, hidden, global unlock %), and
writes DATA/<appid>.json: only ids, labels and confidences, no Valve text,
so DATA can be published. Token usage goes to work/usage.jsonl for cost
estimates.

usage: classify.py RAW_DIR DATA_DIR --model MODEL [--only APPID,...] [--force]
Auth: the "opencode" key in ~/.local/share/opencode/auth.json.
"""
import json
import os
import sys
import time
import urllib.request
import uuid

ENDPOINT = "https://opencode.ai/inference/go/v1/chat/completions"
LABELS = ["finish", "story", "chapter", "ending", "collectible", "difficulty",
          "missable", "multiplayer", "grind", "completionist", "other"]
SESSION = str(uuid.uuid4())

PROMPT = """You label a video game's achievements. Game: {name} (Steam app {appid}).

Labels (an achievement can have several):
- finish: earned by beating the main story / reaching the main credits. Exactly
  what a player would call "I finished the game". If the game has several
  endings, every ending that rolls the main credits is "finish" (and "ending").
- story: guaranteed to unlock while playing through the main story.
- chapter: completing a numbered chapter, level, act, world or mission.
- ending: one specific ending of several.
- collectible: find/collect items, secrets, all X of something.
- difficulty: tied to a difficulty level, speedrun, no-damage, deathless.
- missable: easy to miss permanently in a playthrough.
- multiplayer: needs online, co-op or versus play.
- grind: repetition counts (kill 1000, play 100 hours, reach level 50).
- completionist: 100%/all achievements, post-game, true ending beyond the credits.
- other: none of the above.

Games without a story (puzzle collections, sandboxes, roguelites without an
ending, sports, party games) usually have no "finish" achievement: say so by
not using the label. Use the global unlock percentages as a hint: the main
credits achievement usually unlocks for fewer players than early story ones and
more than completionist ones.

Achievements (id | name | description | hidden | % of players):
{rows}

Reply with JSON only, no prose:
{{"has_story": true|false,
  "achievements": {{"<id>": {{"labels": ["..."], "confidence": 0.0-1.0}}, ...}}}}
Include every id exactly once. confidence = how sure you are about the labels."""


def api_key():
    with open(os.path.expanduser("~/.local/share/opencode/auth.json")) as f:
        return json.load(f)["opencode"]["key"]


def ask(model, prompt):
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 8000,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, headers={
        "Authorization": "Bearer " + api_key(), "Content-Type": "application/json",
        "x-opencode-session": SESSION, "User-Agent": "opencode/1.0 (steam-achievement-labels)"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    if "choices" not in data:
        raise RuntimeError(str(data.get("error", data))[:300])
    return data["choices"][0]["message"].get("content") or "", data.get("usage", {})


def parse(text, ids):
    start, end = text.find("{"), text.rfind("}")
    reply = json.loads(text[start : end + 1])
    out = {}
    for aid in ids:
        item = reply.get("achievements", {}).get(aid)
        if not isinstance(item, dict):
            raise ValueError(f"missing {aid}")
        labels = [l for l in item.get("labels", []) if l in LABELS] or ["other"]
        out[aid] = {"labels": labels, "confidence": round(float(item.get("confidence", 0.5)), 2)}
    return bool(reply.get("has_story", True)), out


def classify(raw, model):
    achievements = sorted(raw["achievements"], key=lambda a: -(a.get("global_percent") or 0))
    rows = "\n".join(
        f"{a['id']} | {a['name']} | {a['description'] or ''} | {'yes' if a['hidden'] else 'no'} | "
        f"{'' if a.get('global_percent') is None else round(a['global_percent'], 1)}"
        for a in achievements)
    prompt = PROMPT.format(name=raw.get("name") or "?", appid=raw["appid"], rows=rows)
    ids = [a["id"] for a in achievements]
    last = None
    for attempt in range(2):
        text, usage = ask(model, prompt)
        try:
            has_story, labels = parse(text, ids)
            return has_story, labels, usage
        except (ValueError, json.JSONDecodeError) as e:
            last = e
    raise RuntimeError(f"bad reply twice: {last}")


def main(raw_dir, data_dir, model, only, force):
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs("work", exist_ok=True)
    files = sorted(f for f in os.listdir(raw_dir) if f.endswith(".json"))
    if only:
        files = [f for f in files if f[:-5] in only]
    for n, name in enumerate(files, 1):
        target = os.path.join(data_dir, name)
        if os.path.exists(target) and not force:
            continue
        with open(os.path.join(raw_dir, name)) as f:
            raw = json.load(f)
        try:
            has_story, labels, usage = classify(raw, model)
        except Exception as e:
            print(f"[{n}/{len(files)}] {raw['appid']}: FAILED {e}", flush=True)
            continue
        finish = [aid for aid, v in labels.items() if "finish" in v["labels"]]
        with open(target, "w") as f:
            json.dump({"appid": raw["appid"], "schema": 1, "has_story": has_story, "finish": finish,
                       "achievements": labels, "model": model, "labelled": int(time.time()),
                       "reviewed": False}, f, indent=1, sort_keys=True)
        with open("work/usage.jsonl", "a") as f:
            f.write(json.dumps({"appid": raw["appid"], "model": model, "n": len(labels), **usage}) + "\n")
        print(f"[{n}/{len(files)}] {raw['appid']} {raw.get('name')}: {len(labels)} achievements, "
              f"finish={finish}", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2 or "--model" not in a:
        sys.exit(__doc__)
    only = set(a[a.index("--only") + 1].split(",")) if "--only" in a else None
    main(a[0], a[1], a[a.index("--model") + 1], only, "--force" in a)
