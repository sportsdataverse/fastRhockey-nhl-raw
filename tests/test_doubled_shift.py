"""A shift the league's chart lists twice counts once: the players on the ice agree with the feed's own skater count.

2026020101 (2026-27): the chart has the home goalie's opening shift twice with different ends, so one row brought
them on and another took them off. Counting rows left the net empty to the end of the game.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import polars as pl
import pytest
from nhl_raw.feed import build_pbp
from nhl_raw.scrape import repair_shift_rows

FIX = Path(__file__).parent / "fixtures" / "nhl_raw"


@pytest.fixture(scope="module")
def plays() -> pl.DataFrame:
    raw = json.loads(gzip.decompress((FIX / "pbp_shifts_2026020101.json.gz").read_bytes()))
    pbp = build_pbp(raw["pbp_raw"], 2026020101, shifts=repair_shift_rows(raw["shifts"]))
    return pbp.filter((pl.col("event_type") != "CHANGE") & pl.col("home_skaters").is_not_null())


@pytest.mark.parametrize(("side", "agree", "no_goalie"), [("home", 289, 4), ("away", 290, 4)])
def test_a_doubled_shift_counts_once(plays: pl.DataFrame, side: str, agree: int, no_goalie: int) -> None:
    """Counting each row once gives 134 and 209 for the home team, and the same 290 and 4 for the away team."""
    on_ice = pl.sum_horizontal(pl.col(f"{side}_on_{i}_id").is_not_null().cast(pl.Int64) for i in range(1, 8))
    assert plays.height == 295
    assert plays.select((on_ice == pl.col(f"{side}_skaters")).sum()).item() == agree
    assert plays[f"{side}_goalie_id"].null_count() == no_goalie
