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
