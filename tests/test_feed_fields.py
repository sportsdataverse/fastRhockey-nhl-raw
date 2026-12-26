"""The feed's own fields reach the released play-by-play unchanged (``feed.add_feed_fields``)."""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
from nhl_raw.feed import _FEED_FIELDS, build_pbp

FIX = Path(__file__).parent / "fixtures" / "nhl_raw"
TEAM_IDS = ["home_team_id", "away_team_id"]


def _json(name: str) -> dict | list:
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def _feed_row(play: dict) -> dict:
    """The fields as the feed sends them, straight from one raw play."""
    d = play.get("details") or {}
    return {
        "zone_code": d.get("zoneCode"),
        "situation_code": play.get("situationCode"),
        "event_owner_team_id": d.get("eventOwnerTeamId"),
        "home_team_defending_side": play.get("homeTeamDefendingSide"),
        "winning_player_id": d.get("winningPlayerId"),
        "losing_player_id": d.get("losingPlayerId"),
        "penalty_type_code": d.get("typeCode"),
        "shot_type": d.get("shotType"),
        "sort_order": play["sortOrder"],
    }


def _assert_matches_feed(df: pl.DataFrame, payload: dict) -> None:
    got = df.filter(pl.col("event_type") != "CHANGE").sort("sort_order").select(list(_FEED_FIELDS)).to_dicts()
    assert got == [_feed_row(p) for p in payload["plays"]]
    assert df.select(TEAM_IDS).unique().rows() == [(payload["homeTeam"]["id"], payload["awayTeam"]["id"])]


def test_every_play_carries_the_feeds_own_values() -> None:
    raw = _json("raw_2024020001.json")
    df = build_pbp(raw["pbp_raw"], 2024020001, shifts=raw["shifts"])
    _assert_matches_feed(df, raw["pbp_raw"])
    # every field is exercised by this game, and a line change carries none of them
    changes = df.filter(pl.col("event_type") == "CHANGE")
    assert changes.height == 501
    for col in _FEED_FIELDS:
        assert df[col].null_count() < df.height, col
        assert changes[col].null_count() == changes.height, col


def test_feed_fields_agree_with_the_columns_already_released() -> None:
    raw = _json("raw_2024020001.json")
    df = build_pbp(raw["pbp_raw"], 2024020001, shifts=raw["shifts"])
    faceoffs = df.filter(pl.col("event_type") == "FACEOFF")
    assert faceoffs["winning_player_id"].to_list() == faceoffs["event_player_1_id"].to_list()
    assert faceoffs["losing_player_id"].to_list() == faceoffs["event_player_2_id"].to_list()
    shots = df.filter(pl.col("event_type").is_in(["SHOT", "GOAL", "MISSED_SHOT"]))
    assert shots["shot_type"].to_list() == shots["secondary_type"].to_list()


def test_a_blocks_owner_is_the_shooter_and_its_zone_is_the_blockers() -> None:
    seen = set()
    for game in _json("blocked_shots.json"):
        df = build_pbp(game, game["id"])
        _assert_matches_feed(df, game)
        for row in df.filter(pl.col("event_type") == "BLOCKED_SHOT").to_dicts():
            event_team_id = row[f"{row['event_team_type']}_team_id"]
            if row["reason"] == "blocked":
                assert event_team_id != row["event_owner_team_id"] and row["zone_code"] == "D"
            elif row["reason"] == "teammate-blocked":
                assert event_team_id == row["event_owner_team_id"]
            seen.add(row["reason"])
    assert {"blocked", "teammate-blocked"} <= seen


def test_a_season_without_the_defending_side_still_has_the_column() -> None:
    """The feed names the home team's end from 2019-20 on; 2012-13 has no such key."""
    payload = _json("plays_2012020300.json")
    df = build_pbp(payload, 2012020300)
    _assert_matches_feed(df, payload)
    assert df.schema["home_team_defending_side"] == pl.Utf8
    assert df["home_team_defending_side"].null_count() == df.height
