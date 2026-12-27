"""Shot model v2 behind the plays' ``xg``: equal to sportsdataverse-py's own scorer on real games, offline.

One game per era of the model, 2012020333 (2012-13, with a shootout) and 2023020001 (2023-24, a goal on a penalty
shot in play), and 2009020136 (2009-10), whose feed has no location for three goals. The boosters are sportsdataverse-py's small test set, so the values are not the published ones.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import polars as pl
import pytest
from nhl_raw import scrape
from nhl_raw.feed import build_pbp, parse_game_rosters
from nhl_raw.scrape import repair_shift_rows
from nhl_raw.xg import _shooters, load_shot_model, load_xg_models

FIX = Path(__file__).parent / "fixtures"
MODELS, BIO = FIX / "models_v2", FIX / "nhl_raw" / "player_bio.parquet"
GAMES = (2012020333, 2023020001)
UNBLOCKED = pl.col("event_type").is_in(["SHOT", "MISSED_SHOT", "GOAL"])
SHOOTOUT = pl.col("period_type") == "SHOOTOUT"
PENALTY_SHOT = pl.col("home_skaters") + pl.col("away_skaters") == 1


@pytest.fixture(scope="module")
def model() -> dict:
    return load_shot_model(MODELS, BIO)


def _raw(gid: int) -> dict:
    return json.loads(gzip.decompress((FIX / "nhl_raw" / f"pbp_shifts_{gid}.json.gz").read_bytes()))


def _build(gid: int, xg: dict | None) -> pl.DataFrame:
    raw = _raw(gid)
    return build_pbp(raw["pbp_raw"], gid, shifts=repair_shift_rows(raw["shifts"]), xg=xg)


@pytest.mark.parametrize("gid", GAMES)
def test_xg_equals_nhl_shot_quality(gid: int, model: dict) -> None:
    from sportsdataverse.nhl import nhl_shot_quality

    built = _build(gid, model)
    players = _shooters(model["bio"], parse_game_rosters(_raw(gid)["pbp_raw"]))
    package = nhl_shot_quality(built.drop("xg"), players, model_dir=MODELS)
    assert built["xg"].count() > 70
    assert built["xg"].equals(package["xg"], null_equal=True)


@pytest.mark.parametrize("gid", GAMES)
def test_only_xg_changes(gid: int, model: dict) -> None:
    """No row, order, column or type moves when the model behind ``xg`` does."""
    v1, v2 = _build(gid, load_xg_models(FIX / "models")), _build(gid, model)
    assert v1.schema == v2.schema
    assert v1.drop("xg").equals(v2.drop("xg"), null_equal=True)


@pytest.mark.parametrize(("gid", "penalty_shots", "shootout"), [(2012020333, 0, 8), (2023020001, 1, 0)])
def test_every_shot_outside_a_shootout_is_scored(gid: int, penalty_shots: int, shootout: int, model: dict) -> None:
    df = _build(gid, model)
    assert df.filter(UNBLOCKED & ~SHOOTOUT)["xg"].null_count() == 0
    assert df.filter(~UNBLOCKED | SHOOTOUT)["xg"].count() == 0
    assert df.filter(UNBLOCKED & SHOOTOUT).height == shootout
    alone = df.filter(UNBLOCKED & ~SHOOTOUT & PENALTY_SHOT)["xg"].to_list()
    assert alone == [model["boosters"]["ps"]] * penalty_shots


def test_a_goal_without_a_location_stays_empty(model: dict) -> None:
    """2009020136 has three goals the feed gives no location. They are not penalty shots, and get no value at all."""
    df = _build(2009020136, model)
    shots = df.filter(UNBLOCKED & ~SHOOTOUT)
    empty = shots.filter(pl.col("xg").is_null())
    assert empty["event_type"].to_list() == ["GOAL"] * 3
    assert empty["x_fixed"].null_count() == empty.height == shots["x_fixed"].null_count()
    assert (shots.height, shots["xg"].count()) == (57, 54)


def test_the_games_roster_wins_over_the_index_for_position() -> None:
    bio = pl.DataFrame({"player_id": [1, 2], "shoots_catches": ["L", "R"], "position_code": ["C", "D"]})
    roster = pl.DataFrame({"player_id": [1, 3], "position_code": ["D", "L"]})
    assert _shooters(bio, roster).sort("player_id").rows() == [(1, "L", "D"), (2, "R", "D"), (3, None, "L")]
    assert _shooters(bio, None).equals(bio)


def test_a_missing_player_index_raises(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_shot_model(MODELS, tmp_path / "none.parquet")


@pytest.mark.parametrize(("flags", "expected"), [([], "v2"), (["--xg-model", "v1"], "v1"), (["--no-xg"], None)])
def test_the_command_line_scores_with_v2_unless_told_otherwise(flags, expected, monkeypatch) -> None:
    seen: list[object] = []
    monkeypatch.setattr("nhl_raw.xg.load_shot_model", lambda d: "v2")
    monkeypatch.setattr("nhl_raw.xg.load_xg_models", lambda d: "v1")
    monkeypatch.setattr(scrape, "download_game", lambda *a, xg, **k: seen.append(xg) or True)
    assert scrape.main(["2024020001", *flags]) == 0
    assert seen == [expected]
