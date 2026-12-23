"""Split raw games into batch files for model sub-agents, and merge results.

  batch.py make RAW_DIR OUT_DIR [--size 15] [--only APPID,...] [--skip-done DATA_DIR]
      writes OUT_DIR/batch-NNN.txt: the label rules once, then each game's
      achievements (id | name | description | hidden | % | dlc)
  batch.py merge RESULT_DIR DATA_DIR RAW_DIR --model NAME
      reads RESULT_DIR/batch-NNN.json ({appid: {"has_story", "achievements"}}),
      checks every game against its raw file (every id once, known labels),
      writes DATA_DIR/<appid>.json (ids and labels only: publishable)

Same rules and output shape as classify.py, which calls an API instead.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from classify import LABELS, PROMPT  # noqa: E402

RULES = PROMPT.split("Achievements (id |")[0].replace("Game: {name} (Steam app {appid}).", "Several games follow.")


def rows(raw):
    achievements = sorted(raw["achievements"], key=lambda a: -(a.get("global_percent") or 0))
    return "\n".join(
        f"{a['id']} | {a['name']} | {(a['description'] or '').replace(chr(10), ' ')} | "
        f"{'yes' if a['hidden'] else 'no'} | "
        f"{'' if a.get('global_percent') is None else round(a['global_percent'], 1)} | "
        f"{'DLC ' + str(a['dlc']) if a.get('dlc') else 'base'}"
        for a in achievements)


def make(raw_dir, out_dir, size, only, done_dir):
    os.makedirs(out_dir, exist_ok=True)
    names = sorted(f for f in os.listdir(raw_dir) if f.endswith(".json"))
    if only:
        names = [n for n in names if n[:-5] in only]
    if done_dir:
        names = [n for n in names if not os.path.exists(os.path.join(done_dir, n))]
    for b in range(0, len(names), size):
        parts = [RULES, "Achievements from DLC groups are never \"finish\" for the base game.",
                 "Answer with ONE JSON object mapping each appid (as a string) to "
                 '{"has_story": true|false, "achievements": {"<id>": {"labels": [...], "confidence": 0.0-1.0}}}. '
                 "Every game and every id exactly once.", ""]
        for name in names[b : b + size]:
            raw = json.load(open(os.path.join(raw_dir, name)))
            parts.append(f"=== GAME {raw['appid']}: {raw.get('name') or '?'} ===\n"
                         "id | name | description | hidden | % of players | group\n" + rows(raw) + "\n")
        path = os.path.join(out_dir, f"batch-{b // size:03d}.txt")
        open(path, "w").write("\n".join(parts))
        print(path, len(names[b : b + size]), "games")


def merge(result_dir, data_dir, raw_dir, model):
    os.makedirs(data_dir, exist_ok=True)
    ok = bad = 0
    for name in sorted(f for f in os.listdir(result_dir) if f.endswith(".json")):
        try:
            result = json.load(open(os.path.join(result_dir, name)))
        except json.JSONDecodeError as e:
            print(f"{name}: not JSON ({e})")
            bad += 1
            continue
        for appid, game in result.items():
            raw_path = os.path.join(raw_dir, f"{appid}.json")
            if not os.path.exists(raw_path):
                print(f"{name}: unknown appid {appid}")
                bad += 1
                continue
            ids = [a["id"] for a in json.load(open(raw_path))["achievements"]]
            got = game.get("achievements", {})
            missing = [i for i in ids if i not in got]
            if missing:
                print(f"{name}: {appid} missing {len(missing)} ids, skipped")
                bad += 1
                continue
            labels = {}
            for aid in ids:
                item = got[aid] if isinstance(got[aid], dict) else {}
                ls = [l for l in item.get("labels", []) if l in LABELS] or ["other"]
                labels[aid] = {"labels": ls, "confidence": round(float(item.get("confidence", 0.5)), 2)}
            finish = [aid for aid, v in labels.items() if "finish" in v["labels"]]
            json.dump({"appid": int(appid), "schema": 1, "has_story": bool(game.get("has_story", True)),
                       "finish": finish, "achievements": labels, "model": model,
                       "labelled": int(time.time()), "reviewed": False},
                      open(os.path.join(data_dir, f"{appid}.json"), "w"), indent=1, sort_keys=True)
            ok += 1
    print(f"merged {ok} games, {bad} problems")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "make":
        size = int(a[a.index("--size") + 1]) if "--size" in a else 15
        only = set(a[a.index("--only") + 1].split(",")) if "--only" in a else None
        done = a[a.index("--skip-done") + 1] if "--skip-done" in a else None
        make(a[1], a[2], size, only, done)
    elif len(a) >= 4 and a[0] == "merge" and "--model" in a:
        merge(a[1], a[2], a[3], a[a.index("--model") + 1])
    else:
        sys.exit(__doc__)
