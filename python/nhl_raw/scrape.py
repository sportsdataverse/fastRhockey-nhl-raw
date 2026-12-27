"""NHL raw scraper driver — Python port of ``scrape_nhl_raw.R``.

Fetches the four api-web endpoints + shifts, assembles ``raw/{game_id}.json``, overlays
the enriched PBP + parsed boxscore to produce ``final/{game_id}.json`` — the input the
``fastRhockey-nhl-data`` reshaper consumes.

``build_*_from_responses`` are pure (no network) so the whole pipeline is parity-testable
against the committed fixtures; ``fetch_responses`` / ``build_*_json`` add the live fetch.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import polars as pl

from nhl_raw.assemble import assemble_raw
from nhl_raw.boxscore import parse_boxscore
from nhl_raw.feed import build_pbp, parse_game_rosters
from nhl_raw.fetch import FetchError, fetch_endpoint
from nhl_raw.schedule import write_schedule_master
from nhl_raw.shifts import nhl_game_shifts
from nhl_raw.text import repair_shift_rows

_GAME_TYPE = {1: "PR", 2: "R", 3: "P", 4: "A"}


def feed_game_info(pbp_raw: dict, game_id: int) -> list[dict]:
    """The parsed one-row game_info ``nhl_game_feed`` overlays onto ``final`` (not the raw dict)."""
    home, away = pbp_raw.get("homeTeam") or {}, pbp_raw.get("awayTeam") or {}
    venue = pbp_raw.get("venue")
    return [
        {
            "game_id": int(game_id),
            "season": pbp_raw.get("season"),
            "game_type": _GAME_TYPE.get(pbp_raw.get("gameType")),
            "game_date": pbp_raw.get("gameDate"),
            "venue": venue.get("default") if isinstance(venue, dict) else venue,
            "home_team_abbr": home.get("abbrev"),
            "away_team_abbr": away.get("abbrev"),
            "home_score": home.get("score"),
            "away_score": away.get("score"),
            "game_state": pbp_raw.get("gameState"),
        }
    ]


def build_final_from_responses(
    pbp_raw: dict,
    box_raw: dict,
    landing: dict,
    rail: dict,
    shifts: list | None,
    game_id: int,
    *,
    xg: object | None = None,
    include_source_event_id: bool = False,
) -> dict | None:
    """Build the enriched payload. Only explicit callers can opt in to the NHL source event ID."""
    if pbp_raw is None:
        return None
    final = dict(assemble_raw(pbp_raw, box_raw, landing, rail, shifts))
    pbp = build_pbp(pbp_raw, int(game_id), shifts=shifts, xg=xg, include_source_event_id=include_source_event_id)
    final["all_plays"] = pbp.to_dicts() if pbp.height else []
    final["game_info"] = feed_game_info(pbp_raw, game_id)
    final["rosters"] = parse_game_rosters(pbp_raw).to_dicts()
    box = parse_boxscore(box_raw)
    final["team_box_parsed"] = box["team_box"].to_dicts()
    final["skater_stats"] = box["skater_stats"].to_dicts()
    final["goalie_stats"] = box["goalie_stats"].to_dicts()
    return final


def fetch_responses(game_id: int, *, session: object | None = None) -> dict:
    """Fetch the four endpoints + shifts for one game (the live inputs to assembly)."""
    # strict on all four: these Nones get WRITTEN into the payload, and the resume
    # is presence-based, so a fetch failure that arrives as None banks a permanently
    # incomplete game that is never refetched. A real 404 still returns None -- that
    # component genuinely does not exist for this game -- and is written as null.
    pbp_raw = fetch_endpoint(game_id, "play-by-play", session=session, strict=True)
    if pbp_raw is None:
        # Play-by-play 404'd, so the game is ABSENT and nothing will be written.
        # Short-circuit: fetching the other four strictly would let a 503 on any of
        # them raise, and scrape_season would then count a genuinely absent game as
        # a FAILURE -- misclassifying it in the one direction that matters, since
        # `failed` is what turns the job red. It also spares four requests per
        # absent game.
        return {"pbp_raw": None, "box_raw": None, "landing": None, "rail": None, "shifts": None}
    return {
        "pbp_raw": pbp_raw,
        "box_raw": fetch_endpoint(game_id, "boxscore", session=session, strict=True),
        "landing": fetch_endpoint(game_id, "landing", session=session, strict=True),
        "rail": fetch_endpoint(game_id, "right-rail", session=session, strict=True),
        "shifts": nhl_game_shifts(game_id, session=session),
    }


def build_raw_json(game_id: int, *, session: object | None = None) -> dict | None:
    r = fetch_responses(game_id, session=session)
    if r["pbp_raw"] is None:
        return None
    return assemble_raw(r["pbp_raw"], r["box_raw"], r["landing"], r["rail"], r["shifts"])


def build_final_json(game_id: int, *, xg: object | None = None, session: object | None = None) -> dict | None:
    r = fetch_responses(game_id, session=session)
    if r["pbp_raw"] is None:
        return None
    return build_final_from_responses(r["pbp_raw"], r["box_raw"], r["landing"], r["rail"], r["shifts"], game_id, xg=xg)


def _write_json(obj: object, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


def download_game(
    game_id: int,
    *,
    out_dir: str | Path = "nhl/json",
    process: bool = True,
    xg: object | None = None,
    session: object | None = None,
) -> bool:
    """Port of ``download_game`` — write ``raw/{gid}.json`` and (if process) ``final/{gid}.json``."""
    out = Path(out_dir)
    r = fetch_responses(game_id, session=session)
    if r["pbp_raw"] is None:
        return False
    raw = assemble_raw(r["pbp_raw"], r["box_raw"], r["landing"], r["rail"], r["shifts"])
    _write_json(raw, out / "raw" / f"{game_id}.json")
    if process:
        final = build_final_from_responses(
            r["pbp_raw"], r["box_raw"], r["landing"], r["rail"], r["shifts"], game_id, xg=xg
        )
        _write_json(final, out / "final" / f"{game_id}.json")
    return True


def rebuild_final_from_raw(game_id: int, *, out_dir: str | Path = "nhl/json", xg: object | None = None) -> bool:
    """Rebuild ``final/{gid}.json`` from the committed ``raw/{gid}.json`` -- no network.

    The raw JSON keeps all five API responses (``pbp_raw``, ``boxscore_raw``, ``landing_raw``,
    ``right_rail_raw``, ``shifts``), so the final is reproducible from it with the current
    parser and xG models. Returns False when the raw file or its play-by-play is missing.
    """
    out = Path(out_dir)
    src = out / "raw" / f"{game_id}.json"
    if not src.is_file():
        return False
    raw = json.loads(src.read_text(encoding="utf-8"))
    if raw is None or raw.get("pbp_raw") is None:
        return False
    final = build_final_from_responses(
        raw["pbp_raw"],
        raw.get("boxscore_raw"),
        raw.get("landing_raw"),
        raw.get("right_rail_raw"),
        # captures taken before the ingestion repair hold shiftcharts' double-encoded names
        repair_shift_rows(raw.get("shifts")),
        int(game_id),
        xg=xg,
    )
    _write_json(final, out / "final" / f"{game_id}.json")
    return True


def rebuild_season(season: int, *, out_dir: str | Path = "nhl/json", xg: object | None = None, limit: int = 0) -> dict:
    """Rebuild every final of a season (end-year) from the raw JSONs on disk -- no API traffic."""
    ids = sorted(int(p.stem) for p in (Path(out_dir) / "raw").glob(f"{season - 1}*.json"))
    if limit:
        ids = ids[:limit]
    rebuilt = failed = absent = 0
    for gid in ids:
        try:
            if rebuild_final_from_raw(gid, out_dir=out_dir, xg=xg):
                rebuilt += 1
            else:
                absent += 1
        except Exception as exc:  # pragma: no cover - historical payload shapes
            # counted, not raised: one odd game must not stop the season (scrape_season's contract)
            failed += 1
            print(f"  game {gid} REBUILD FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
    return {"season": season, "to_rebuild": len(ids), "rebuilt": rebuilt, "failed": failed, "absent": absent}


def scrape_season(
    season: int,
    *,
    out_dir: str | Path = "nhl/json",
    xg: object | None = None,
    rescrape: bool = True,
    limit: int = 0,
    session: object | None = None,
) -> dict:
    """Port of ``scrape_nhl_raw.R``'s season loop — scrape every completed game in a season.

    Fetches the season schedule, downloads each ``game_state == 'OFF'`` game to raw + final
    JSON. ``rescrape=False`` skips games already on disk; ``limit`` caps the count.
    """
    from nhl_raw.schedule import nhl_schedule, write_schedule_parquet

    schedule = nhl_schedule(season, session=session)
    # fastRhockey-nhl-data's Python compile enumerates games from THIS file
    # (nhl/schedules/parquet/nhl_schedule_{end_year}.parquet, game_id column
    # only -- a directory listing hits GitHub's 1000-entry API cap) and
    # raises FileNotFoundError if it's missing. The R original always wrote
    # it; this port never did, which is exactly the gap that would have
    # broken the downstream compile the day this scraper went live on a
    # schedule. Written unfiltered (the whole season, not just completed
    # games) and BEFORE the per-game loop below, so an enumeration consumer
    # sees upcoming games too and a partially-failed scrape still leaves a
    # correct, current schedule file behind.
    # Beside out_dir (default nhl/json -> nhl/schedules/parquet), never relative to
    # the CWD: a test run from the repo root overwrote the committed schedule.
    sched_path = Path(out_dir).parent / "schedules" / "parquet" / f"nhl_schedule_{season}.parquet"
    final_dir = Path(out_dir) / "final"

    def finals() -> set[int]:
        return {int(p.stem) for p in final_dir.glob("*.json")} if final_dir.exists() else set()

    existing = finals()
    write_schedule_parquet(schedule, sched_path, season, existing)

    completed = schedule.filter(pl.col("game_state") == "OFF")
    ids = completed["game_id"].to_list()
    if not rescrape:
        ids = [g for g in ids if g not in existing]
    if limit:
        ids = ids[:limit]
    scraped = failed = absent = 0
    for gid in ids:
        try:
            if download_game(gid, out_dir=out_dir, xg=xg, session=session):
                scraped += 1
            else:
                # download_game returns False only when play-by-play 404s, which
                # under strict means the game genuinely has no pbp -- absent, not
                # broken. Counted separately so scraped + failed + absent always
                # equals to_scrape: an uncounted outcome is a gap nobody can see,
                # but calling it a failure would redden the job over real 404s.
                absent += 1
                print(f"  game {gid}: no play-by-play (404) -- skipped", file=sys.stderr)
        except FetchError as exc:
            # One unreachable game must not abort the season -- but it must be
            # COUNTED, so the caller's exit code can tell a quiet season from a
            # broken one. Nothing was written, so the resume retries it.
            failed += 1
            print(f"  game {gid} FAILED: {exc}", file=sys.stderr)
        except Exception as exc:  # pragma: no cover - upstream payload shapes
            # Anything else (a schema drift raising ColumnNotFoundError, an OSError
            # on write) would otherwise propagate and abort the whole season: no
            # summary, no exit code, remaining games never attempted. The player
            # stage already counts-and-continues; these two now agree, and the
            # scraped + failed + absent == to_scrape invariant is actually true.
            failed += 1
            print(f"  game {gid} FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
    # Only meaningful when the run ATTEMPTED a full season. On --no-rescrape the
    # remainder is whatever never succeeded, so one permanently-404 game would make
    # this fire forever and turn the weekly cron permanently red -- self-reinforcing,
    # since an absent game is never written and so never leaves the list. --limit
    # slices arbitrarily. A handful of ids also carries no outage evidence.
    # R's STEP 3: re-link game_json / game_json_url to the finals this run wrote.
    write_schedule_parquet(schedule, sched_path, season, finals())
    full_season_attempt = rescrape and not limit and len(ids) >= 100
    if full_season_attempt and absent == len(ids):
        # Per game a 404 is genuinely absent; a season where EVERY game 404s is an
        # outage wearing absence as a costume (a gid-scheme change, a season
        # api-web stopped serving). Without this it reports scraped=0 absent=1312
        # and exits 0 having written nothing -- the same silent total outage the
        # schedule path already refuses.
        raise FetchError(
            f"season {season}: all {len(ids)} game(s) returned 404 for play-by-play -- "
            "refusing to call that a quiet season"
        )
    return {
        "season": season,
        "completed": completed.height,
        "to_scrape": len(ids),
        "scraped": scraped,
        "failed": failed,
        "absent": absent,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m nhl_raw.scrape",
        description="Scrape NHL game(s) to raw + final JSON: one game (positional) or a season range (-s/-e).",
    )
    ap.add_argument("game_id", type=int, nargs="?", help="single NHL game id, e.g. 2024020001")
    ap.add_argument("-s", "--start", type=int, help="start season end-year (e.g. 2025 = 2024-25)")
    ap.add_argument("-e", "--end", type=int, help="end season end-year (default: --start)")
    ap.add_argument("--out-dir", default="nhl/json")
    ap.add_argument(
        "--models",
        default=None,
        help="dir holding the shot model's files; omit to download the released models on first use",
    )
    ap.add_argument(
        "--xg-model",
        choices=("v2", "v1"),
        default="v2",
        help="shot model behind xg. Published seasons must all use one: change it only with a full rebuild",
    )
    ap.add_argument("--no-xg", action="store_true", help="skip xG (no model download / computation)")
    ap.add_argument("--no-rescrape", action="store_true", help="season mode: skip games already on disk")
    ap.add_argument("--limit", type=int, default=0, help="season mode: cap games scraped (0 = all)")
    ap.add_argument("--no-process", action="store_true", help="single-game: write raw only (skip final)")
    ap.add_argument(
        "--from-raw",
        action="store_true",
        help="season mode: rebuild final JSONs from the committed raw JSONs (no API calls)",
    )
    args = ap.parse_args(argv)

    xg = None
    if not args.no_xg:
        from nhl_raw.xg import load_shot_model, load_xg_models

        # args.models=None -> download-on-first-use
        xg = (load_shot_model if args.xg_model == "v2" else load_xg_models)(args.models)

    if args.game_id is not None:
        try:
            ok = download_game(args.game_id, out_dir=args.out_dir, process=not args.no_process, xg=xg)
        except FetchError as exc:
            # download_game now raises on a non-404 endpoint failure; without this
            # the CLI prints a traceback instead of its normal FAILED line.
            print(f"FAILED game {args.game_id}: {exc}", file=sys.stderr)
            return 1
        print(f"{'wrote' if ok else 'FAILED'} game {args.game_id} -> {args.out_dir}")
        return 0 if ok else 1

    if args.start is None:
        ap.error("provide a game_id, or -s/--start for season mode")
    failures = 0
    for season in range(args.start, (args.end or args.start) + 1):
        try:
            if args.from_raw:
                summary = rebuild_season(season, out_dir=args.out_dir, xg=xg, limit=args.limit)
            else:
                summary = scrape_season(
                    season, out_dir=args.out_dir, xg=xg, rescrape=not args.no_rescrape, limit=args.limit
                )
        except FetchError as exc:
            # Not always the schedule: the all-404 game guard raises here too, and
            # labelling that "SCHEDULE FAILED" sends an operator to the wrong endpoint.
            print(f"season {season}: FAILED: {exc}", file=sys.stderr)
            failures += 1
            continue
        except Exception as exc:  # pragma: no cover - upstream payload shapes
            # nhl_schedule runs INSIDE scrape_season, outside the per-game try, so a
            # polars/schema error there propagated past `except FetchError` and killed
            # every remaining season in the range -- the exact abort the per-game broad
            # except was added to prevent, one level up.
            print(f"season {season}: FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
            failures += 1
            continue
        print(f"season {season}: {summary}")
        failures += summary["failed"]
    # R's last step: rebuild the cross-season master from every per-season schedule on
    # disk. The Python port skipped it, so the committed master froze at the last R run
    # (2025-26) while the cron kept writing nhl_schedule_2027.parquet beside it.
    # --from-raw writes no schedule, so it leaves the master alone too.
    if not args.from_raw:
        nhl_dir = Path(args.out_dir).parent
        master = nhl_dir / "nhl_schedule_master.parquet"
        try:
            n = write_schedule_master(nhl_dir / "schedules" / "parquet", master)
            print(f"schedule master: {n} rows -> {master}")
        except Exception as exc:  # a stale master must turn the run red, not pass silently
            print(f"schedule master: FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
            failures += 1
    # Season mode used to return 0 unconditionally, so a total outage exited green.
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
