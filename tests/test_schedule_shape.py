"""The Python schedule file must keep the R-written shape (2011-2026): the same 19
columns, int32 integers, plain (not large) strings, and R's playoff context values.
Expected values below are copied from the R-built ``nhl_schedule_2026.parquet`` /
``nhl_schedule_2020.parquet``."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from nhl_raw import schedule, scrape
from nhl_raw.schedule import (
    _SCHEDULE_SCHEMA,
    _playoff_context_exprs,
    strip_r_metadata,
    write_schedule_master,
    write_schedule_parquet,
)

R_SCHEMA = [
    ("game_id", pa.int32()),
    ("season_full", pa.string()),
    ("game_type", pa.string()),
    ("game_date", pa.string()),
    ("game_time", pa.string()),
    ("home_team_abbr", pa.string()),
    ("away_team_abbr", pa.string()),
    ("home_team_name", pa.string()),
    ("away_team_name", pa.string()),
    ("home_score", pa.int32()),
    ("away_score", pa.int32()),
    ("game_state", pa.string()),
    ("venue", pa.string()),
    ("series_letter", pa.string()),
    ("playoff_round", pa.int32()),
    ("series_game_number", pa.int32()),
    ("season", pa.int32()),
    ("game_json", pa.bool_()),
    ("game_json_url", pa.string()),
]

# (game_id, game_type) -> R's (series_letter, playoff_round, series_game_number)
R_PLAYOFF = {
    (2025020001, "R"): (None, None, None),
    (2025030131, "P"): ("C", 1, 1),
    (2025030223, "P"): ("J", 2, 3),
    (2025030311, "P"): ("M", 3, 1),
    (2025030415, "P"): ("O", 4, 5),
    (2019030031, "P"): ("T", 0, 1),  # 2020 bubble qualifying round
    (2019030001, "P"): (None, 0, None),  # 2020 round robin: a playoff game of no series
    (2019030016, "P"): (None, 0, None),
}


def _frame() -> pl.DataFrame:
    rows = [
        {k: None for k in _SCHEDULE_SCHEMA} | {"game_id": g, "game_type": t, "game_state": "OFF"} for g, t in R_PLAYOFF
    ]
    return pl.DataFrame(rows, schema=_SCHEDULE_SCHEMA).with_columns(_playoff_context_exprs())


def test_playoff_context_matches_r() -> None:
    got = _frame()
    for row in got.iter_rows(named=True):
        want = R_PLAYOFF[(row["game_id"], row["game_type"])]
        assert (row["series_letter"], row["playoff_round"], row["series_game_number"]) == want, row["game_id"]


def test_written_schedule_has_r_schema(tmp_path) -> None:
    path = tmp_path / "nhl_schedule_2026.parquet"
    write_schedule_parquet(_frame(), path, 2026, {2025030131})
    t = pq.read_table(path)
    assert [(f.name, f.type) for f in t.schema] == R_SCHEMA
    rows = {r["game_id"]: r for r in t.to_pylist()}
    assert rows[2025030131]["game_json"] is True
    assert rows[2025030131]["game_json_url"] == (
        "https://raw.githubusercontent.com/sportsdataverse/fastRhockey-nhl-raw/main/nhl/json/final/2025030131.json"
    )
    assert rows[2025020001]["game_json"] is False and rows[2025020001]["game_json_url"] is None
    assert rows[2025020001]["season"] == 2026


FIXTURES = Path(__file__).parent / "fixtures" / "nhl_raw"


def test_club_schedule_games_get_full_names_and_the_league_date(monkeypatch) -> None:
    """Real club schedules (trimmed): "Boston Bruins", not "Boston", as R writes it, and
    the league's own date where the UTC start falls on the next day."""
    clubs = json.loads((FIXTURES / "club_schedule_trimmed.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(schedule, "get_json", lambda url, **_: clubs["/".join(url.split("/")[-2:])])

    bos = schedule.nhl_schedule(2020, teams=["BOS"])
    cols = ("game_id", "game_date", "away_team_name", "home_team_name", "playoff_round", "series_letter")
    assert bos.select(cols).rows() == [
        (2019020010, "2019-10-03", "Boston Bruins", "Dallas Stars", None, None),
        (2019030001, "2020-08-02", "Philadelphia Flyers", "Boston Bruins", 0, None),
        (2019030003, "2020-08-05", "Tampa Bay Lightning", "Boston Bruins", 0, None),
        (2019030005, "2020-08-09", "Boston Bruins", "Washington Capitals", 0, None),
    ]
    uta = schedule.nhl_schedule(2025, teams=["UTA"])
    assert uta.select("game_date", "away_team_name", "home_team_name").rows() == [
        ("2024-10-08", "Chicago Blackhawks", "Utah Hockey Club"),
        ("2024-10-10", "Utah Hockey Club", "New York Islanders"),
    ]


def _seasons_dir(tmp_path: Path) -> Path:
    d = tmp_path / "nhl" / "schedules" / "parquet"
    d.mkdir(parents=True)
    for y in (2026, 2027):
        shutil.copy(FIXTURES / f"nhl_schedule_{y}.parquet", d / f"nhl_schedule_{y}.parquet")
    return d


def test_master_reads_in_polars_from_an_r_arrow11_season(tmp_path) -> None:
    # The committed R/arrow-11 season is the shape polars cannot read; the master built
    # from it must be readable directly, with the R schema and no metadata blobs.
    with pytest.raises(pl.exceptions.ComputeError):
        pl.read_parquet(FIXTURES / "nhl_schedule_2026.parquet")
    master = tmp_path / "nhl" / "nhl_schedule_master.parquet"
    n = write_schedule_master(_seasons_dir(tmp_path), master)
    df = pl.read_parquet(master)
    assert n == df.height == 1394 + 1344
    assert [(f.name, f.type) for f in pq.read_schema(master)] == R_SCHEMA
    assert all(not f.metadata for f in pq.read_schema(master))
    assert set(pq.read_metadata(master).metadata) == {b"ARROW:schema"}
    counts = {(s, t): n for s, t, n in df.group_by("season", "game_type").len().iter_rows()}
    assert counts == {(2026, "R"): 1312, (2026, "P"): 82, (2027, "R"): 1344}
    # the current season (2026-27) is in, every captured game linked
    linked = df.filter(pl.col("game_json") == True)["game_id"]
    assert set(range(2026020001, 2026020536)) <= set(linked)


def test_master_is_newest_first_and_stable_within_a_date(tmp_path) -> None:
    master = tmp_path / "master.parquet"
    write_schedule_master(_seasons_dir(tmp_path), master)
    df = pl.read_parquet(master)
    assert df["game_date"].to_list() == sorted(df["game_date"].to_list(), reverse=True)
    # R's arrange(desc(game_date)) is stable: same-date rows keep the season file's order
    src = pl.read_parquet(FIXTURES / "nhl_schedule_2027.parquet")
    day = src["game_date"][0]
    assert df.filter(pl.col("game_date") == day)["game_id"].equals(src.filter(pl.col("game_date") == day)["game_id"])


def test_master_refuses_an_empty_or_mismatched_season_dir(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        write_schedule_master(tmp_path, tmp_path / "m.parquet")
    d = _seasons_dir(tmp_path)
    pq.write_table(
        pq.read_table(d / "nhl_schedule_2027.parquet").drop_columns(["venue"]), d / "nhl_schedule_2028.parquet"
    )
    with pytest.raises(ValueError, match="nhl_schedule_2026"):
        write_schedule_master(d, tmp_path / "m.parquet")


def test_season_mode_rebuilds_the_master(tmp_path, monkeypatch) -> None:
    _seasons_dir(tmp_path)
    monkeypatch.setattr(scrape, "scrape_season", lambda season, **kw: {"season": season, "failed": 0})
    assert scrape.main(["-s", "2027", "--no-xg", "--out-dir", str(tmp_path / "nhl" / "json")]) == 0
    assert pl.read_parquet(tmp_path / "nhl" / "nhl_schedule_master.parquet").height == 1394 + 1344


def test_season_mode_fails_when_the_master_cannot_be_built(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(scrape, "scrape_season", lambda season, **kw: {"season": season, "failed": 0})
    assert scrape.main(["-s", "2027", "--no-xg", "--out-dir", str(tmp_path / "nhl" / "json")]) == 1


SEASON_FILES = sorted((Path(__file__).parents[1] / "nhl" / "schedules" / "parquet").glob("nhl_schedule_*.parquet"))


@pytest.mark.parametrize("path", SEASON_FILES, ids=lambda p: p.name)
def test_every_committed_season_file_reads_in_polars(path) -> None:
    df = pl.read_parquet(path)
    assert [(f.name, f.type) for f in pq.read_schema(path)] == R_SCHEMA
    assert df.height > 0 and df["season"].n_unique() == 1


def test_committed_season_files_exist() -> None:
    assert len(SEASON_FILES) >= 18  # 2010 .. 2027


def test_committed_master_covers_every_season_file() -> None:
    master = pl.read_parquet(SEASON_FILES[0].parents[2] / "nhl_schedule_master.parquet")
    seasons = pl.concat([pl.read_parquet(p, columns=["season", "game_id"]) for p in SEASON_FILES])
    assert master.height == seasons.height
    assert set(master["game_id"].to_list()) == set(seasons["game_id"].to_list())


def test_strip_r_metadata_keeps_every_value(tmp_path) -> None:
    path = tmp_path / "nhl_schedule_2026.parquet"
    shutil.copy(FIXTURES / "nhl_schedule_2026.parquet", path)
    old = pq.read_table(path)
    strip_r_metadata(path)
    new = pq.read_table(path)
    assert new.schema.names == old.schema.names and [f.type for f in new.schema] == [f.type for f in old.schema]
    assert new.to_pylist() == old.to_pylist()
    assert all(not f.metadata for f in new.schema) and pl.read_parquet(path).height == 1394


def test_a_write_killed_midway_leaves_the_old_file_and_no_temp(tmp_path, monkeypatch) -> None:
    path = tmp_path / "nhl_schedule_2026.parquet"
    shutil.copy(FIXTURES / "nhl_schedule_2026.parquet", path)
    before = path.read_bytes()

    def torn_write(table, where, **kw):
        Path(where).write_bytes(b"PAR1 truncated")
        raise KeyboardInterrupt  # a kill mid-write

    monkeypatch.setattr(pq, "write_table", torn_write)
    with pytest.raises(KeyboardInterrupt):
        strip_r_metadata(path)
    assert path.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["nhl_schedule_2026.parquet"]
