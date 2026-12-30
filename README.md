# **fastRhockey-nhl-raw** <a href='https://fastRhockey.sportsdataverse.org/'><img alt="fastRhockey hex logo" src='https://raw.githubusercontent.com/sportsdataverse/fastRhockey/main/logo.png' align="right" width="20%" min-width="100px"/></a>

**Raw NHL data: one JSON file per game plus season schedules, saved daily in season from the NHL API and built into tables by `fastRhockey-nhl-data`.**

<!-- badges: start -->

[![daily scrape](https://img.shields.io/github/actions/workflow/status/sportsdataverse/fastRhockey-nhl-raw/scrape_nhl_raw.yml?branch=main&label=daily%20scrape&logo=github&style=for-the-badge)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/scrape_nhl_raw.yml?query=branch%3Amain)
[![tests](https://img.shields.io/github/actions/workflow/status/sportsdataverse/fastRhockey-nhl-raw/tests.yml?branch=main&label=tests&logo=github&style=for-the-badge)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/tests.yml?query=branch%3Amain)
[![orphan scripts](https://img.shields.io/github/actions/workflow/status/sportsdataverse/fastRhockey-nhl-raw/orphan_scripts.yml?branch=main&label=orphan%20scripts&logo=github&style=for-the-badge)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/actions/workflows/orphan_scripts.yml?query=branch%3Amain)
[![License: CC BY 4.0](https://img.shields.io/badge/License-CC%20BY%204.0-blue.svg?style=for-the-badge)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/blob/main/LICENSE)
[![Contributors](https://img.shields.io/github/contributors/sportsdataverse/fastRhockey-nhl-raw?style=for-the-badge)](https://github.com/sportsdataverse/fastRhockey-nhl-raw/graphs/contributors)
[![GitHub stars](https://img.shields.io/github/stars/sportsdataverse/fastRhockey-nhl-raw?logo=github&style=for-the-badge)](https://github.com/sportsdataverse/fastRhockey-nhl-raw)
[![X Follow](https://img.shields.io/twitter/follow/SportsDataverse?color=blue&label=%40SportsDataverse&logo=x&style=for-the-badge)](https://x.com/SportsDataverse)

<!-- badges: end -->

## **fastRhockey NHL workflow diagram**

This repository saves what the NHL API returns, one JSON file per game. [`fastRhockey-nhl-data`](https://github.com/sportsdataverse/fastRhockey-nhl-data)
compiles those files into one table per season and publishes them as GitHub releases on
[`sportsdataverse-data`](https://github.com/sportsdataverse/sportsdataverse-data/releases).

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

## **What it produces**

The files are committed here. This repository publishes no releases. A season is the year it ends in: 2027 is
2026-27. Seasons start in 2009-10.

| Folder or file | What it holds |
|---|---|
| `nhl/nhl_schedule_master.parquet` | Every game of every season, in one table |
| `nhl/schedules/` | One schedule per season |
| `nhl/json/raw/` | Each game's responses from four NHL API pages plus its shift chart, put together in one file per game id |
| `nhl/json/final/` | Each game after cleaning. The build reads these |
| `nhl/players/` | One file per player |
| `nhl/nhl_player_bio.parquet` | Player details from those files, in one table |
| `nhl/pregame/` | Probable goalies and injuries before each game |

### **Checking native play IDs offline**

Python callers of `nhl_raw.feed.build_pbp` and `nhl_raw.scrape.build_final_from_responses` can pass
`include_source_event_id=True` to keep the NHL's original `eventId` in a separate nullable Int64
column, `source_event_id`. Pair it with `game_id`. The parser checks the game ID and requires distinct
positive signed 64-bit integer IDs for feed plays. Inserted shift changes have no NHL play ID and get
null. The existing `event_idx` and `event_id` still count rows after shifts are interleaved.

The scraper leaves this option off, so the stored games and the released files have no such column. Everything
that reads them is ready: fastRhockey and sportsdataverse-py have the same option, fastRhockey-nhl-data writes
the column once every play of a season has it and stops if only some do, and the database adds a new column by
itself. Turning it on means passing the option through `scrape.py`'s download and rebuild functions, then building all 18
seasons again and releasing them together, which needs approval.

### **Pregame snapshots**

Probable goalies and injuries are only ever shown as they stand now, so what was known before a game is gone once it is
played. `scripts/nhl_pregame_snapshot.sh` keeps it. On NHL game days it checks ESPN's scoreboard and injury list every 30
minutes and saves a capture when a goalie, a goalie's status or an injury changed. Capture started on November 25, 2026, and
earlier dates can't be recovered.

| Path | Content |
|---|---|
| `nhl/pregame/{END_YEAR}/{YYYY-MM-DD}.json` | `date`; `probed` (every check, UTC); `events` (ESPN event id, start time, both teams); `captures` (`captured_at`, `probables`, `injuries`), one per change |

Run one check by hand with `bash scripts/nhl_pregame_snapshot.sh`; add `COMMIT=1` to commit it.
`fastRhockey-nhl-data` turns the files into the `nhl_pregame_snapshots` release.

## **Usage**

### **Use the data**

Most people want the finished tables, not these files. [`fastRhockey`](https://fastRhockey.sportsdataverse.org/) loads them in R, and
[`sportsdataverse`](https://py.sportsdataverse.org/) loads them in Python. To read one stored game yourself:

```python
import requests

base = "https://raw.githubusercontent.com/sportsdataverse/fastRhockey-nhl-raw/main"
game = requests.get(f"{base}/nhl/json/final/2026020600.json").json()
```

Other game ids are in `nhl/nhl_schedule_master.parquet`.

### **Run the scrapers**

| Command | What it does |
|---|---|
| `bash scripts/daily_nhl_scraper.sh -s 2027 -e 2027` | Scrapes the season's schedule and games, commits and **pushes** |
| `bash scripts/daily_nhl_scraper.sh -s 2027 -e 2027 -r FALSE` | The same, skipping games already saved |
| `NHL_RAW_ARGS="-s 2027 -e 2027" bash scripts/nhl_raw.sh 01` | Runs the numbered stages you name and commits nothing |

- **Reprocess or recreate:** `-r TRUE`, the default, fetches every game of the season again. Use `-r FALSE` to resume a run that stopped.
- **A push to `main` starts the NHL data build** through `fastRhockey_nhl_data_trigger.yml`. A push that changes only `nhl/pregame/` doesn't: the next daily build picks those files up. Put `[skip ci]` in the message of a commit that changes no data.

## **Repository layout**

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

## **Reports & explainers**

<!-- BEGIN GENERATED: reports -->

| Report | What it is | Last updated |
|---|---|---|
| _none yet_ | — | — |

<!-- END GENERATED: reports -->

## **Automation & status**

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

## **Consumers**

The packages that read what this repo produces:

- **R:** [fastRhockey](https://fastRhockey.sportsdataverse.org): docs at <https://fastRhockey.sportsdataverse.org>
- **Python:** [`sportsdataverse.nhl`](https://github.com/sportsdataverse/sportsdataverse-py): docs at <https://py.sportsdataverse.org>

Related repositories:

- [fastRhockey-nhl-data repository (source: NHL API)](https://github.com/sportsdataverse/fastRhockey-nhl-data)
- [fastRhockey-pwhl-raw data repository (source: HockeyTech API)](https://github.com/sportsdataverse/fastRhockey-pwhl-raw)
- [fastRhockey-pwhl-data repository (source: HockeyTech API)](https://github.com/sportsdataverse/fastRhockey-pwhl-data)
- [fastRhockey-data legacy repository (archived; sources: NHL Stats API + PHF)](https://github.com/sportsdataverse/fastRhockey-data)

## **Stage inventory**

Every numbered pipeline stage in `python/` (auto-listed; run subsets with the `scripts/*.sh` drivers by number or name):

- `python/nhl_raw_01_scrape.py`
- `python/nhl_raw_02_players_scrape.py`
- `python/nhl_raw_03_pregame_snapshot.py` (driver: `scripts/nhl_pregame_snapshot.sh`)

## **Maintainer setup**

- **Python 3 with [uv](https://docs.astral.sh/uv/).** These are the checks `tests.yml` runs:

  ```sh
  uv sync --frozen --all-groups
  uv run --no-sync pytest -q
  uv run --no-sync ruff check python tests
  (for f in scripts/*.sh; do bash -n "$f" || exit 1; done)
  ```

- **Secrets (names only):** `SDV_GH_TOKEN` lets the trigger workflow start the build in `fastRhockey-nhl-data`; the built-in `GITHUB_TOKEN` commits to this repository.
- Contributions are welcome: open an issue or a pull request.

## **The SportsDataverse**

`fastRhockey-nhl-raw` is part of the [SportsDataverse](https://sportsdataverse.org/), a set of
open-source packages for sports data. It stores the raw NHL data behind the tables that `fastRhockey` and the Python package load.

| Package | Sport / Scope |
|---|---|
| [**cfbfastR**](https://cfbfastR.sportsdataverse.org/) | College football |
| [**hoopR**](https://hoopR.sportsdataverse.org/) | Men's basketball (NBA and NCAA) |
| [**wehoop**](https://wehoop.sportsdataverse.org/) | Women's basketball (WNBA and NCAA) |
| [**fastRhockey**](https://fastRhockey.sportsdataverse.org/) | Hockey (NHL and PWHL) |
| [**baseballr**](https://billpetti.github.io/baseballr/) | Baseball (MLB, MiLB, NCAA) |
| [**softballR**](https://github.com/sportsdataverse/softballR) | College softball |
| [**oddsapiR**](https://oddsapiR.sportsdataverse.org/) | Sports betting odds |
| [**recruitR**](https://recruitR.sportsdataverse.org/) | College football recruiting |
| [**usfootballR**](https://usfootballR.sportsdataverse.org/) | US soccer |
| [**cfbseedR**](https://cfbseedR.sportsdataverse.org/) · [**cfb4th**](https://cfb4th.sportsdataverse.org/) | CFB playoff simulation · fourth-down decisions |
| [**cfbplotR**](https://cfbplotR.sportsdataverse.org/) · [**sdvplotR**](https://sdvplotR.sportsdataverse.org/) · [**sportyR**](https://sportyR.sportsdataverse.org/) | Logos, colors, tables · playing surfaces |
| [**sportsdataverse-R**](https://r.sportsdataverse.org/) | Umbrella R metapackage |
| [**sportsdataverse-py**](https://py.sportsdataverse.org/) · [**sportsdataverse.js**](https://js.sportsdataverse.org/) | Python and Node.js |

See the full ecosystem at [sportsdataverse.org](https://sportsdataverse.org/).

## **Follow the [SportsDataverse](https://x.com/SportsDataverse) on X and star this repo**

[![X Follow](https://img.shields.io/twitter/follow/SportsDataverse?color=blue&label=%40SportsDataverse&logo=x&style=for-the-badge)](https://x.com/SportsDataverse)

[![GitHub stars](https://img.shields.io/github/stars/sportsdataverse/fastRhockey-nhl-raw.svg?color=eee&logo=github&style=for-the-badge&label=Star%20fastRhockey--nhl--raw&maxAge=2592000)](https://github.com/sportsdataverse/fastRhockey-nhl-raw)

## **Our Authors**

- [Ben Howell](https://x.com/BenHowell71)
  <a href="https://x.com/BenHowell71" target="blank"><img src="https://img.shields.io/twitter/follow/BenHowell71?color=blue&label=%40BenHowell71&logo=x&style=for-the-badge" alt="@BenHowell71" /></a>
  <a href="https://github.com/BenHowell71" target="blank"><img src="https://img.shields.io/github/followers/BenHowell71?color=eee&logo=Github&style=for-the-badge" alt="@BenHowell71" /></a>

- [Saiem Gilani](https://x.com/saiemgilani)
  <a href="https://x.com/saiemgilani" target="blank"><img src="https://img.shields.io/twitter/follow/saiemgilani?color=blue&label=%40saiemgilani&logo=x&style=for-the-badge" alt="@saiemgilani" /></a>
  <a href="https://github.com/saiemgilani" target="blank"><img src="https://img.shields.io/github/followers/saiemgilani?color=eee&logo=Github&style=for-the-badge" alt="@saiemgilani" /></a>

Contributor: [Alyssa Longmuir](https://x.com/alyssastweeting).

## **Citations**

To cite this data in publications, please use:

```bibtex
@misc{fastRhockey_nhl_raw,
  author = {Howell, Ben and Gilani, Saiem},
  title = {fastRhockey-nhl-raw: raw NHL data for the SportsDataverse},
  url = {https://github.com/sportsdataverse/fastRhockey-nhl-raw},
  year = {2026}
}
```

## **License**

The data in this repository and its releases is licensed under the [Creative Commons Attribution 4.0 International license (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/); see [LICENSE](LICENSE). You may share and adapt SportsDataverse's part of it for any purpose, including commercially, as long as you give credit. Suggested credit: "Data: SportsDataverse (sportsdataverse.org), CC BY 4.0."

The license covers SportsDataverse's rights in the data: how it was collected, cleaned, joined and modeled. It doesn't grant rights a source holds itself, such as league or team names and logos or a provider's own terms, and it doesn't cover betting lines or odds that appear in the data.

How this applies to private research, commercial use and upstream providers' terms: see [DATA-USE.md](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DATA-USE.md).
