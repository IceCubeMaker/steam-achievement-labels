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

## Story so far

`story/<appid>.json` holds, for each story step of a game (its `story`
achievements that are not `finish`, ordered by share of players), a short
recap of the story **up to and including that step**, for a returning
player. A tool shows the recap of the latest story step earned, so it never
tells what comes next.

```json
{
  "appid": 2679460,
  "schema": 1,
  "license": "CC BY-SA 4.0",
  "sources": ["https://en.wikipedia.org/wiki/... (revision 1392080772)", "https://..."],
  "steps": {
    "ACHIEVEMENT_1": {"text": "You've made it through ...", "basis": "wiki"}
  },
  "model": "claude-haiku-5-5",
  "generated": 1797990000,
  "ai_review": {"model": "claude-haiku-5-5", "approved": 9, "rejected": 1},
  "reviewed": false
}
```

- `basis`: `wiki` when a walkthrough or wiki page placed that step in the
  story; `fallback` when no source could, and the recap then keeps to the
  places already visited and the events before the previous step.
- Written by a language model in its own words from the listed sources
  (`tools/story_sources.py` fetches the Wikipedia plot; walkthroughs and
  wikis are found per game), then checked by the same model against those
  sources for anything that happens after the step.
- **Every published recap is AI-approved**: a separate reviewer model reads
  all of a game's recaps in order next to its achievements and plot, and
  approves, revises (removing what may spoil or isn't supported) or rejects
  each one. Only approved or revised recaps are published (`ai_review` counts
  them); a rejected step simply has no recap. Not yet reviewed by a person:
  report a spoiler as an issue and it will be cut.
- `next` (optional, per step): a short "next goal", what to do now to reach
  the next story step, never its outcome. Same rule: only reviewer-approved
  goals are published (`next_review` counts them).
- Length: recaps aim for one or two lines (at most ~170 characters) and
  next goals for one line (at most 48), so a TV panel can show them without
  scrolling. Longer ones are rewritten shorter by a model and published only
  when a separate reviewer approves the rewrite (`story_batch.py merge-short`).

## Character art

`characters/index.json` points to one piece of official character art per
game, for a launcher that shows a character beside the selected game. Keys
are `steam:<appid>`, or `title:<slug>` for non-Steam games (the name in
lower case, runs of other characters as `-`). Each entry: `game`,
`character`, `url` (a transparent PNG/WebP where it is hosted), `page` (where
it was found), optional `flip` (true: mirror it so the character faces left)
and `crop` (`[left, top, right, bottom]` as fractions: the figure's box when
the image has a large empty canvas) and `layout`, placement hints for where
the default placement doesn't look composed: `scale` (character height,
0.5-1.6), `x`/`y` (offset in em, + is right/down), `logo` (`head`: the game
logo beside the character's head, the default; `legs`; `title`: the logo as
the panel title instead; `none`: plain text title), `logoScale` (0.4-2) and
`logoX`/`logoY` (em). A launcher may ignore any of them.

Only links: the images are not copied here and stay with their owners.
Picked for fun, expressive poses; never the game's cover or capsule art.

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
- Story recaps (`story/`): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/),
  since they draw on Wikipedia and fan wikis; credit the sources listed in
  each file.
- Character art index (`characters/`): the list itself is CC0; the linked
  images belong to their rights holders and are not licensed by this repo.
- Code (`tools/`): MIT, see `LICENSE`.

Not affiliated with Valve. Steam and the Steam logo are trademarks of Valve
Corporation.
