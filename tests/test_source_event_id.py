"""NHL api-web event identity, checked against the captured play feed and shifts."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import polars as pl
import pytest
from nhl_raw.feed import build_pbp
from nhl_raw.scrape import build_final_from_responses
from nhl_raw.xg import load_xg_models

FIX = Path(__file__).parent / "fixtures" / "nhl_raw"


def capture() -> dict:
    return json.loads((FIX / "raw_2024020001.json").read_bytes())


@pytest.mark.parametrize("game_id", [2009020136, 2012020333, 2023020001, 2026020101])
def test_ids_follow_their_play_across_interleaved_shifts(game_id):
    raw = json.loads(gzip.decompress((FIX / f"pbp_shifts_{game_id}.json.gz").read_bytes()))
    payload, shifts = raw["pbp_raw"], raw["shifts"]
    plain = build_pbp(payload, game_id, shifts=shifts)
    actual = build_pbp(payload, game_id, shifts=shifts, include_source_event_id=True)
    assert "source_event_id" not in plain
    assert actual.drop("source_event_id").equals(plain)
    assert actual.schema["source_event_id"] == pl.Int64
    assert actual["event_idx"].to_list() == actual["event_id"].to_list() == list(range(actual.height))
    feed = actual.filter(pl.col("event_type") != "CHANGE")
    expected = sorted((p["sortOrder"], p["eventId"]) for p in payload["plays"])
    assert sorted(feed.select("sort_order", "source_event_id").rows()) == expected
    changes = actual.filter(pl.col("event_type") == "CHANGE")
    assert changes.height and changes["source_event_id"].null_count() == changes.height


def test_final_payload_opt_in_only():
    raw = capture()
    args = [raw[k] for k in ("pbp_raw", "boxscore_raw", "landing_raw", "right_rail_raw", "shifts")]
    models = load_xg_models(FIX.parent / "models")
    legacy = build_final_from_responses(*args, 2024020001, xg=models)
    enriched = build_final_from_responses(*args, 2024020001, xg=models, include_source_event_id=True)
    assert any(row["xg"] is not None for row in enriched["all_plays"])
    expected = {p["sortOrder"]: p["eventId"] for p in raw["pbp_raw"]["plays"]}
    for row in enriched["all_plays"]:
        assert row.pop("source_event_id") == expected.get(row["sort_order"])
    assert enriched == legacy


@pytest.mark.parametrize("invalid", [None, False, True, 1.5, "5", 0, -1, 2**63])
def test_invalid_id_rejected_before_inference(invalid):
    payload = capture()["pbp_raw"]
    payload["plays"][0]["eventId"] = invalid
    with pytest.raises(ValueError, match="invalid eventId"):
        build_pbp(payload, 2024020001, include_source_event_id=True)


def test_no_row_number_fallback():
    payload = capture()["pbp_raw"]
    first, second = payload["plays"][:2]
    first["eventId"] = second["eventId"]
    with pytest.raises(ValueError, match="duplicate eventId"):
        build_pbp(payload, 2024020001, include_source_event_id=True)
    del first["eventId"]
    with pytest.raises(ValueError, match="missing"):
        build_pbp(payload, 2024020001, include_source_event_id=True)
    assert "source_event_id" not in build_pbp(payload, 2024020001)


def test_empty_feed_distinct_from_missing_plays():
    payload = json.loads((FIX / "raw_2009020714.json").read_bytes())["pbp_raw"]
    frame = build_pbp(payload, 2009020714, include_source_event_id=True)
    assert frame.is_empty() and frame.schema["source_event_id"] == pl.Int64
    del payload["plays"]
    with pytest.raises(ValueError, match="plays list"):
        build_pbp(payload, 2009020714, include_source_event_id=True)


def test_wrong_game_rejected_and_shift_cannot_supply_id():
    raw = capture()
    payload = raw["pbp_raw"]
    with pytest.raises(ValueError, match="mismatched"):
        build_pbp(payload, 2009020714, include_source_event_id=True)
    raw["shifts"][0]["source_event_id"] = payload["plays"][0]["eventId"]
    frame = build_pbp(payload, 2024020001, shifts=raw["shifts"], include_source_event_id=True)
    assert frame["source_event_id"].null_count() == len(raw["shifts"])


def test_without_shifts():
    payload = json.loads((FIX / "plays_2012020300.json").read_bytes())
    frame = build_pbp(payload, 2012020300, include_shifts=False, include_source_event_id=True)
    assert frame["source_event_id"].to_list() == [p["eventId"] for p in payload["plays"]]


def test_reserved_column_cannot_enter_either_mode():
    raw = capture()
    payload, shifts = raw["pbp_raw"], raw["shifts"]
    legacy = build_pbp(payload, 2024020001, shifts=shifts)
    checked = build_pbp(payload, 2024020001, shifts=shifts, include_source_event_id=True)
    # Mixed shapes must never reach pandas or Polars inference.
    for rows in (payload["plays"], shifts):
        rows[0]["source_event_id"] = payload["plays"][1]["eventId"]
        rows[1]["source_event_id"] = payload["homeTeam"]
    assert build_pbp(payload, 2024020001, shifts=shifts).equals(legacy)
    assert build_pbp(payload, 2024020001, shifts=shifts, include_source_event_id=True).equals(checked)
    assert payload["plays"][1]["source_event_id"] == shifts[1]["source_event_id"] == payload["homeTeam"]


def test_float_game_id_is_not_the_native_key():
    payload = capture()["pbp_raw"]
    payload["id"] = float(payload["id"])
    with pytest.raises(ValueError, match="game id"):
        build_pbp(payload, 2024020001, include_source_event_id=True)


@pytest.mark.parametrize("block", ["plays", "shifts"])
def test_legacy_null_rows_are_preserved(block):
    raw = capture()
    payload, shifts = raw["pbp_raw"], raw["shifts"]
    rows = payload["plays"] if block == "plays" else shifts
    rows[1] = None
    expected = build_pbp(payload, 2024020001, shifts=shifts)
    assert expected.height == len(payload["plays"]) + len(shifts)
    rows[0]["source_event_id"] = payload["plays"][2]["eventId"]
    assert build_pbp(payload, 2024020001, shifts=shifts).equals(expected)
    if block == "plays":
        with pytest.raises(ValueError, match="play object"):
            build_pbp(payload, 2024020001, shifts=shifts, include_source_event_id=True)
    else:
        checked = build_pbp(payload, 2024020001, shifts=shifts, include_source_event_id=True)
        assert checked["source_event_id"].null_count() == len(shifts)
        assert checked.drop("source_event_id").equals(expected)
