"""Score labelled games against the hand-made reference (gold/finish.json).

A story game passes when the model marked at least one real finish
achievement and nothing outside finish + also_ok. A game without a story
passes when the model marked nothing, or only also_ok ones.

usage: score.py DATA_DIR [GOLD_FILE]
"""
import json
import os
import sys


def matches(aid, patterns):
    return any(aid.startswith(p[:-1]) if p.endswith("*") else aid == p for p in patterns)


def main(data_dir, gold_file):
    gold = {k: v for k, v in json.load(open(gold_file)).items() if not k.startswith("_")}
    passed = picked = picked_ok = found = story_games = 0
    rows = []
    for appid, g in gold.items():
        path = os.path.join(data_dir, f"{appid}.json")
        if not os.path.exists(path):
            rows.append((g["name"], "MISSING", []))
            continue
        pred = json.load(open(path)).get("finish", [])
        ok_set = g["finish"] + g["also_ok"]
        wrong = [p for p in pred if not matches(p, ok_set)]
        picked += len(pred)
        picked_ok += len(pred) - len(wrong)
        if g["has_story"]:
            story_games += 1
            hit = any(matches(p, g["finish"]) for p in pred)
            found += hit
            good = hit and not wrong
        else:
            good = not wrong
        passed += good
        rows.append((g["name"], "ok" if good else "WRONG", wrong if wrong else ([] if good else ["(finish not found)"])))
    for name, verdict, detail in rows:
        print(f"  {verdict:7} {name}{'  ' + ', '.join(detail) if detail else ''}")
    n = len(gold)
    print(f"games passed: {passed}/{n} ({100 * passed / n:.0f}%)")
    print(f"finish precision (picked ids that are acceptable): {picked_ok}/{picked}"
          f" ({100 * picked_ok / picked:.0f}%)" if picked else "finish precision: nothing picked")
    print(f"finish recall (story games where a real finish was found): {found}/{story_games}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    main(a[0], a[1] if len(a) > 1 else os.path.join(os.path.dirname(__file__), "..", "gold", "finish.json"))
