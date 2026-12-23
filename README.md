# steam-achievement-labels

Open labels for Steam achievements: which achievement means **"you beat the
game"**, which ones belong to the main story, which are collectibles,
difficulty challenges, multiplayer, grind and so on.

Steam itself has no such flag. With it, a backlog tool can tell when a game
is actually finished, show real story progress ("6 of 9 story steps"), the
next story step, and how many players ever reach the end.

## Data

`data/<appid>.json`, one file per game:

```json
{
  "appid": 504230,
  "schema": 1,
  "has_story": true,
  "finish": ["CH7"],
  "achievements": {
    "CH1": {"labels": ["story", "chapter"], "confidence": 0.95},
    "CH7": {"labels": ["finish", "story", "chapter"], "confidence": 0.9},
    "STRB1": {"labels": ["collectible"], "confidence": 0.9}
  },
  "model": "claude-haiku-5-5",
  "labelled": 1797990000,
  "reviewed": false
}
```

- Keys are Steam's internal achievement names (`api_name`), the same ids the
  Steam client and Web API use. No achievement names, descriptions or icons
  are stored here: look those up from Steam.
- `finish`: earning **any one** of these means the main story is beaten
  (several when a game has several main endings). Empty for games without a
  story to finish (sandboxes, party games, most roguelites without an ending).
- `confidence`: how sure the labeller was. Tools should act on `finish`
  automatically only at **0.8 or higher** and ask the player otherwise.
- `reviewed`: `true` once a human checked the file.

### Labels

| label | meaning |
| --- | --- |
| `finish` | beating the main story / reaching the main credits |
| `story` | guaranteed to unlock while playing through the main story |
| `chapter` | completing a numbered chapter, level, act, world or mission |
| `ending` | one specific ending of several |
| `collectible` | finding or collecting items, secrets, "all X" |
| `difficulty` | difficulty levels, speedruns, no-damage, deathless |
| `missable` | easy to miss permanently in a playthrough |
| `multiplayer` | needs online, co-op or versus play |
| `grind` | repetition counts (kill 1000, play 100 hours, level 50) |
| `completionist` | 100%, post-game, true endings beyond the credits |
| `other` | none of the above |

## How it is made

1. `tools/collect.py` reads each game's achievements from Steam's public
   achievements page and the public global unlock percentages (no API key).
   That raw data stays local and is not published.
2. A language model labels every achievement of a game at once
   (`tools/batch.py` for model sub-agents, `tools/classify.py` for an
   OpenAI-compatible API), using the rules in `tools/classify.py`.
3. `tools/batch.py merge` validates every result (each achievement exactly
   once, known labels only) before it lands in `data/`.

### Quality

`gold/finish.json` holds hand-made labels for the `finish` question on 24
varied games (single and multiple endings, chapter chains, roguelikes, games
without a story). `tools/score.py data` scores a labelling run against it.
First run (Claude Haiku): every `finish` pick with confidence ≥ 0.8 was
right (18/18); all wrong picks were below 0.8.

## Coverage

Games are added from popular titles downward. Corrections are welcome: open
an issue or a pull request that edits a `data/<appid>.json` file and sets
`"reviewed": true` for the games you checked.

## Licence

- Data (`data/`, `gold/`): [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), see `LICENSE-DATA`.
- Code (`tools/`): MIT, see `LICENSE`.

Not affiliated with Valve. Steam and the Steam logo are trademarks of Valve
Corporation.
