# NHL raw/final parity fixtures

Hermetic oracle for the Python port of the NHL enrichment pipeline. Each game has:

- `raw_{gid}.json`  — the committed `nhl/json/raw/{gid}.json` (stores the four raw
  api-web responses `pbp_raw`/`boxscore_raw`/`landing_raw`/`right_rail_raw` + parsed
  `shifts`). This is the **input**.
- `final_{gid}.json` — the committed `nhl/json/final/{gid}.json` (R's enriched output:
  `all_plays`, `game_info`, `rosters`, `team_box_parsed`, `skater_stats`,
  `goalie_stats`). This is the **oracle**.

Because the raw responses are stored alongside the enriched output, parity tests feed
the Python port the *same* `pbp_raw`/`shifts` the R `nhl_game_feed` saw and assert it
reproduces `final.all_plays` — no live fetch, fully deterministic.

| game | season | note |
|---|---|---|
| `2024020001` | 2024-25 | modern game, 850 enriched plays (incl. 501 CHANGE), full coords/strength/on-ice/xG — the enrichment oracle |
| `2009020714` | 2009-10 | api-web has **no** PBP this far back (`all_plays` empty) — boxscore/roster/raw-assembly parity only |

Provenance: copied verbatim from `sportsdataverse/fastRhockey-nhl-raw@main`
(`nhl/json/{raw,final}/`). R producer: `fastRhockey::nhl_game_feed` / `nhl_game_boxscore`.

`boxscore_2026020305.json` (BUF at CHI, 2025-26) is not a raw/final pair: it is the
`boxscore_raw` block of the committed `nhl/json/raw/2026020305.json`, trimmed to the game
header, both teams' ids/names/score, two forwards and one defenseman a side (one of them the
unspaced `"J.Kulich"` the API sends) and all four goalies. `test_boxscore_player_names.py`
parses it. The same file is fastRhockey's `tests/testthat/fixtures/nhl/boxscore_2026020305.json`.

## Play text and blocks (`tests/test_play_text.py`)

- `text_plays.json`: 43 real plays, one of each goal, miss, penalty and rare kind, 2009-10 to 2025-26, from
  `nhl/json/raw/<game_id>.json` here, with the game's `home_id` and `away_id` added. Copied from fastRhockey's
  `tests/testthat/fixtures/nhl/text_plays.json`, so both languages are tested on the same plays.
- `blocked_shots.json`: 9 real blocks from the `pbp_raw` of games 2023020096, 2023020124 and 2023020127, with only the
  players involved kept in `rosterSpots`: 3 `blocked`, 5 `teammate-blocked` and the feed's `other-block`, which names no
  blocker. The feed gives all of them the shooter's team. `event_team_abbr` is the team that blocked the shot: the
  opponent, or the shooter's own for `teammate-blocked` (a reason the feed writes from 2023-24 on).

`final_2024020001.json` was written before misses named where the shot went and before a teammate's block kept its
team: its 38 misses all say "wide of net", and its 2 teammate blocks carry the opponent.

## The feed's own fields (`tests/test_feed_fields.py`)

- `plays_2012020300.json`: 13 real plays, the first of each kind, from the `pbp_raw` of `nhl/json/raw/2012020300.json`,
  with the two teams' ids and abbreviations and an empty `rosterSpots`. The feed has no `homeTeamDefendingSide` key
  before 2019-20, which is what this game tests. The other tests there use `raw_2024020001.json` and `blocked_shots.json`.

## Double-encoded shift names (game 2025020004, TOR at MTL, 2025-10-08)

- `shiftcharts_2025020004.json.gz`: the `api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId=2025020004`
  response captured 2026-11-30, gzipped. The endpoint serves Montreal's team name and some player
  names double-encoded (UTF-8 read as cp1252 / latin-1 and encoded again).
- `shifts_stored_2025020004.json.gz`: the `shifts` block of `nhl/json/raw/2025020004.json` as committed
  on 2026-05-29 (`44cd0765b`), gzipped: the stored CHANGE rows a `--from-raw` rebuild repairs.

`tests/test_shift_text_repair.py` uses both.

## Per-season schedules (schedule master inputs)

- `nhl_schedule_2026.parquet`: `nhl/schedules/parquet/nhl_schedule_2026.parquet` as committed at
  `76b864424` (last written 2026-07-21 by the R scraper with arrow 11.0.0). 1,394 rows (1,312 R + 82 P).
  arrow 11 stored the `game_json_url` `arrow.r.vctrs` extension metadata and the schema-level `r` blob in
  R's binary XDR format, so `pl.read_parquet` raises on it: the input shape that froze the master.
- `nhl_schedule_2027.parquet`: `nhl/schedules/parquet/nhl_schedule_2027.parquet` as committed at
  `76b864424` (written by the Python scraper, pyarrow). 1,344 R rows, 535 with `game_json`.

`tests/test_schedule_shape.py` builds the cross-season master from both.

## Overtime in the time-on-ice reports

Captured 2026-12-24 from `www.nhl.com/scores/htmlreports/{season}/TH{game}.HTM` (home side), gzipped as served:

- `toi_home_2025020305.html.gz`: a regular-season overtime game (MTL at CBJ). Its overtime rows say `OT`.
- `toi_home_2022030312.html.gz`: a playoff overtime game (FLA at CAR). Its overtime rows say `4`.
- `shiftcharts_ot_2025020305.json`: Columbus's 14 overtime shifts of the first game from the league's
  `shiftcharts` endpoint, five fields each, to check the report against.

`tests/test_fetch_failure_semantics.py` uses all three.
- `club_schedule_trimmed.json`: `club-schedule-season/BOS/20192020` (one regular-season game and
  Boston's three round-robin games of August 2020) and `club-schedule-season/UTA/20242025` (two
  games) from `api-web.nhle.com`, fetched 2026-12-25. Every other game is left out; nothing else changed.

## Shot model v2 (`tests/test_xg_v2.py`)

- `pbp_shifts_2012020333.json.gz`, `pbp_shifts_2023020001.json.gz`: the `pbp_raw` and `shifts` blocks of
  `nhl/json/raw/<game_id>.json`, copied 2026-12-26. The first is from the model's early era and has a shootout, the
  second is from the recent era and has a goal on a penalty shot in play.
- `pbp_shifts_2009020136.json.gz`: the same two blocks of a 2009-10 game whose feed gives three goals no coordinates.
- `player_bio.parquet`: those three games' 120 players from `nhl/nhl_player_bio.parquet` of the same day.
- `../models_v2/`: sportsdataverse-py's `tests/fixtures/nhl_player_impact/xg_v2_models`. Boosters stopped at 40 rounds:
  they test the wiring, not the published values.

## A shift listed twice (`tests/test_doubled_shift.py`)

- `pbp_shifts_2026020101.json.gz`: the `pbp_raw` and `shifts` blocks of `nhl/json/raw/2026020101.json`, copied
  2026-12-26. The league's chart had a home player's shift twice with different ends when it was read.
