# fastRhockey-nhl-raw

Raw NHL game JSON data scraped from the NHL API via [fastRhockey](https://github.com/sportsdataverse/fastRhockey).

```mermaid
  graph LR;
    A[fastRhockey-nhl-raw]-->B[fastRhockey-nhl-data];
    B[fastRhockey-nhl-data]-->C1[nhl_pbp_full];
    B[fastRhockey-nhl-data]-->C2[nhl_pbp_lite];
    B[fastRhockey-nhl-data]-->C3[nhl_team_boxscores];
    B[fastRhockey-nhl-data]-->C4[nhl_player_boxscores];
    B[fastRhockey-nhl-data]-->C5[nhl_rosters];
    B[fastRhockey-nhl-data]-->C6[nhl_schedules];

```

## fastRhockey NHL workflow diagram

```mermaid
flowchart TB;
    subgraph A[fastRhockey-nhl-raw];
        direction TB;
        A1[scripts/daily_nhl_scraper.sh]-->A2[python -m nhl_raw_01_scrape];
        A3[scripts/nhl_raw.sh]-->A4[python/nhl_raw_01_scrape.py];
    end;

    subgraph B[fastRhockey-nhl-data];
        direction TB;
        B1[scripts/daily_nhl_python_processor.sh]-->B2[python -m nhl_data_build.season];
        B3[scripts/daily_nhl_R_processor.sh]-.unscheduled twin.->B4[R/nhl_data_creation.R];
    end;

    subgraph C[sportsdataverse Releases];
        direction TB;
        C1[nhl_pbp_full];
        C2[nhl_pbp_lite];
        C3[nhl_team_boxscores];
        C4[nhl_player_boxscores];
        C5[nhl_rosters];
        C6[nhl_schedules];
    end;

    A-->B;
    B-->C1;
    B-->C2;
    B-->C3;
    B-->C4;
    B-->C5;
    B-->C6;

    click C1 "https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_pbp_full" _blank;
    click C2 "https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_pbp_lite" _blank;
    click C3 "https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_team_boxscores" _blank;
    click C4 "https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_player_boxscores" _blank;
    click C5 "https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_rosters" _blank;
    click C6 "https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_schedules" _blank;

```

## sportsdataverse-data releases

| Release tag | Content |
|-----|---------|
| [`nhl_pbp_full`](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_pbp_full) | NHL play-by-play data (full, includes shifts) |
| [`nhl_pbp_lite`](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_pbp_lite) | NHL play-by-play data (lite, no shift CHANGE events) |
| [`nhl_team_boxscores`](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_team_boxscores) | NHL team box scores |
| [`nhl_player_boxscores`](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_player_boxscores) | NHL player box scores (skaters + goalies) |
| [`nhl_rosters`](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_rosters) | NHL rosters |
| [`nhl_schedules`](https://github.com/sportsdataverse/sportsdataverse-data/releases/tag/nhl_schedules) | NHL schedules |

## Repository layout

<!-- BEGIN GENERATED: layout -->

```
fastRhockey-nhl-raw/
├── R/   # R pipeline stages and publish toolchain
│   └── scrape_nhl_raw.R
├── logs/   # per-run logs (gitignored where large)
├── nhl/
│   ├── json/
│   └── schedules/
├── python/   # Python pipeline stages, numbered in build order
│   ├── nhl_raw/
│   └── nhl_raw_01_scrape.py
├── scripts/   # bash drivers (the daily/weekly entry points)
│   ├── daily_nhl_scraper.sh
│   └── nhl_raw.sh
└── tests/   # test suite
    ├── fixtures/
    ├── test_assemble_parity.py
    ├── test_boxscore_parity.py
    ├── test_feed_parity.py
    └── test_scrape_parity.py
```

<!-- END GENERATED: layout -->

`nhl/nhl_schedule_master.parquet` is the canonical cross-season schedule, rebuilt by every season run; `nhl/nhl_schedule_master.rds` is R-legacy and frozen at 2025-26.

## Reports & explainers

<!-- BEGIN GENERATED: reports -->

| Report | What it is | Last updated |
|---|---|---|
| _none yet_ | — | — |

<!-- END GENERATED: reports -->

## Automation & status

<!-- BEGIN GENERATED: status -->

| workflow | schedule | last run |
|---|---|---|
| [![fastRhockey_nhl_data_trigger.yml](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/fastRhockey_nhl_data_trigger.yml/badge.svg)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/fastRhockey_nhl_data_trigger.yml) | on push / dispatch | 2026-07-22 |
| [![orphan_scripts.yml](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/orphan_scripts.yml/badge.svg)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/orphan_scripts.yml) | on push / PR / dispatch | 2026-08-19 |
| [![scrape_nhl_raw.yml](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/scrape_nhl_raw.yml/badge.svg)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/scrape_nhl_raw.yml) | daily 08:00 UTC in Oct-Dec; daily 08:00 UTC in Jan-Apr; daily 08:00 UTC in May-Jun | 2026-07-18 |
| [![tests.yml](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/tests.yml/badge.svg)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/tests.yml) | on push / PR / dispatch | 2026-08-19 |

<!-- END GENERATED: status -->
- **Scraping workflow** runs daily during the NHL season
- On push, triggers the [fastRhockey-nhl-data](https://github.com/sportsdataverse/fastRhockey-nhl-data) repo to compile datasets

## Pregame snapshots

Probable goalies and the league injury list are current-state feeds: once a game is played,
what was known before puck drop is gone. Stage 03 keeps it. Every 30 minutes from 11:00 to
03:00 UTC on NHL game days (October to June) it fetches the ESPN Site v2 scoreboard for the
ET game date and the league injury list, and keeps the capture only if a goalie, a goalie's
Expected / Confirmed status, or an injury status changed.

| Path | Content |
|---|---|
| `nhl/pregame/{END_YEAR}/{YYYY-MM-DD}.json` | `date`; `probed` (every probe time, UTC); `events` (ESPN event id, start time, both teams); `captures` (`captured_at`, `probables`, `injuries`), one per state change |

Scheduled on the droplet by [sdv-orch](https://github.com/sportsdataverse/sdv-orch) (Prefect),
the orchestrator that already runs the daily scrape (`run-pipeline/daily-nhl`). There is no cron
line. The `nhl-pregame` flow has two deployments (UTC):

| Deployment | Schedule | Does |
|---|---|---|
| `nhl-pregame/nhl-pregame-probe` | `*/30 11-23,0-2 * 10-12,1-6 *` | one probe; commits nothing |
| `nhl-pregame/nhl-pregame-commit` | `0 3 * 10-12,1-6 *` | last probe, then commits + pushes `nhl/pregame` only (`COMMIT=1`) |

Both hold the same repo-writer slot as the daily scrape, so neither touches the checkout while
the scrape commits. A probe that waits more than 25 minutes for it skips (the next probe takes
the sample); the commit run waits up to 4 hours. A pregame commit does not trigger the nhl-data
season build. fastRhockey-nhl-data's pregame compile turns the files into the
`nhl_pregame_snapshots` release, one row per state with `valid_from` / `valid_to`, on its daily run.

Run one probe by hand with `bash scripts/nhl_pregame_snapshot.sh` (add `COMMIT=1` to commit), or
through the orchestrator with `prefect deployment run 'nhl-pregame/nhl-pregame-probe'`. Scheduled
runs log to Prefect: watch them with `journalctl -u sdv-orch-flows -f | grep -i pregame`, or read
one run with `prefect flow-run logs <id>`.

## Related repositories

[fastRhockey-nhl-raw data repository (source: NHL API)](https://github.com/sportsdataverse/fastRhockey-nhl-raw)

[fastRhockey-nhl-data repository (source: NHL API)](https://github.com/sportsdataverse/fastRhockey-nhl-data)

[fastRhockey-pwhl-raw data repository (source: HockeyTech API)](https://github.com/sportsdataverse/fastRhockey-pwhl-raw)

[fastRhockey-pwhl-data repository (source: HockeyTech API)](https://github.com/sportsdataverse/fastRhockey-pwhl-data)

[fastRhockey-data legacy repository (archived; sources: NHL Stats API + PHF)](https://github.com/sportsdataverse/fastRhockey-data)

## Part of the [SportsDataverse](https://sportsdataverse.org/)

## Consumers

The packages that read what this repo produces:

- **R:** [fastRhockey](https://fastRhockey.sportsdataverse.org) — docs at <https://fastRhockey.sportsdataverse.org>
- **Python:** [`sportsdataverse.nhl`](https://github.com/sportsdataverse/sportsdataverse-py) — docs at <https://py.sportsdataverse.org>

## Stage inventory

Every numbered pipeline stage in `python/` (auto-listed; run subsets with the `scripts/*.sh` drivers by number or name):

- `python/nhl_raw_01_scrape.py`
- `python/nhl_raw_02_players_scrape.py`
- `python/nhl_raw_03_pregame_snapshot.py` (driver: `scripts/nhl_pregame_snapshot.sh`)

## License

The data in this repository and its releases is licensed under the [Creative Commons Attribution 4.0 International license (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/); see [LICENSE](LICENSE). You may share and adapt SportsDataverse's part of it for any purpose, including commercially, as long as you give credit. Suggested credit: "Data: SportsDataverse (sportsdataverse.org), CC BY 4.0."

The license covers SportsDataverse's rights in the data: how it was collected, cleaned, joined and modeled. It doesn't grant rights a source holds itself, such as league or team names and logos or a provider's own terms, and it doesn't cover betting lines or odds that appear in the data.

How this applies to private research, commercial use and upstream providers' terms: see [DATA-USE.md](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md).
