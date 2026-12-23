"""Collect the achievements of a list of Steam games (raw, private).

Needs no Steam client and no API key:
- steamcommunity.com/stats/<appid>/achievements/ (Steam's public
  achievements page) embeds its data as JSON: per group (base game or a
  DLC, `dlcappid`) each achievement's api_name, name, description, hidden.
- ISteamUserStats/GetGlobalAchievementPercentagesForApp gives the share of
  players who have each one.

Writes OUT/<appid>.json. These files hold Valve's text and stay private:
only the labels made from them get published. About one game per second.

usage: collect.py APPID_LIST_FILE OUT_DIR [--force]
"""
import json
import os
import sys
import time
import urllib.request

PAGE = "https://steamcommunity.com/stats/{}/achievements/?l=english"
GLOBAL = "https://api.steampowered.com/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/?gameid={}"
HEADERS = {"User-Agent": "steam-achievement-labels/0.1 (+https://github.com/IceCubeMaker/steam-achievement-labels)",
           "Accept-Language": "en"}


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def escaped(text, pos):
    """True if the character at pos is preceded by an odd number of backslashes."""
    n = 0
    while pos - n - 1 >= 0 and text[pos - n - 1] == "\\":
        n += 1
    return n % 2 == 1


def find_app(node, appid):
    if isinstance(node, dict):
        if node.get("appid") == appid and isinstance(node.get("groups"), list):
            return node
        node = node.values()
    if isinstance(node, (list, type({}.values()))):
        for child in node:
            found = find_app(child, appid)
            if found:
                return found
    return None


def extract(html, appid):
    """The page's state is JSON inside a JS string literal: find that literal
    around the app's data, decode it twice (string, then JSON)."""
    at = html.find('{\\"appid\\":%d,\\"language\\"' % appid)
    if at < 0:
        return None
    start = at
    while start > 0 and not (html[start] == '"' and not escaped(html, start)):
        start -= 1
    end = at
    while True:
        end = html.find('"', end + 1)
        if end < 0:
            return None
        if not escaped(html, end):
            break
    state = json.loads(json.loads(html[start : end + 1]))
    return find_app(state, appid)


def global_percent(appid):
    try:
        data = json.loads(fetch(GLOBAL.format(appid)))
        return {a["name"]: float(a["percent"]) for a in data["achievementpercentages"]["achievements"]}
    except Exception:
        return {}


def main(list_file, out_dir, force):
    os.makedirs(out_dir, exist_ok=True)
    appids = [int(x) for x in open(list_file).read().split() if x.strip()]
    found = skipped = 0
    for n, appid in enumerate(appids, 1):
        target = os.path.join(out_dir, f"{appid}.json")
        if os.path.exists(target) and not force:
            continue
        try:
            html = fetch(PAGE.format(appid))
            app = extract(html, appid)
            if app and not app.get("name"):
                # "Steam Community :: Celeste :: Achievements"
                title = html.split("<title>", 1)[-1].split("</title>", 1)[0].split(" :: ")
                app["name"] = title[1] if len(title) >= 3 else None
        except Exception as e:
            print(f"[{n}/{len(appids)}] {appid}: page failed: {e}", flush=True)
            app = None
        achievements = []
        if app:
            percent = global_percent(appid)
            for group in app["groups"]:
                for a in group.get("achievements", []):
                    if a.get("archived"):
                        continue
                    achievements.append({"id": a["api_name"], "name": a.get("name"), "description": a.get("description"),
                                         "hidden": bool(a.get("hidden")), "dlc": group.get("dlcappid") or 0,
                                         "global_percent": percent.get(a["api_name"])})
        if achievements:
            with open(target, "w") as f:
                json.dump({"appid": appid, "name": app.get("name"), "collected": int(time.time()),
                           "achievements": achievements}, f, ensure_ascii=False, indent=1)
            found += 1
        else:
            skipped += 1
        if n % 10 == 0 or n == len(appids):
            print(f"{n}/{len(appids)} checked: {found} with achievements, {skipped} without", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    main(a[0], a[1], "--force" in a)
