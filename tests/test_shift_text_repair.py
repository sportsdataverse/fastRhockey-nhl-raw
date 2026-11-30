"""Shift names the NHL shiftcharts endpoint serves double-encoded are repaired, and CHANGE rows carry game_id.

``api.nhle.com/stats/rest/en/shiftcharts`` returns some names as UTF-8 read as cp1252 / latin-1 and
encoded again ("MontrÃ©al Canadiens"), so every Montreal shift was dropped downstream by a team-name
join. Ingestion repairs them (``shifts._normalize_json``); ``rebuild_final_from_raw`` repairs the
captures taken before that (``text.repair_shift_rows``). Fixtures, for game 2025020004 (TOR at MTL,
2025-10-08): ``shiftcharts_2025020004.json.gz``, the shiftcharts response captured 2026-11-30, and
``shifts_stored_2025020004.json.gz``, the ``shifts`` block of ``nhl/json/raw/2025020004.json`` as
committed on 2026-05-29. Provenance: ``tests/fixtures/nhl_raw/README.md``.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from nhl_raw import shifts
from nhl_raw.feed import build_pbp
from nhl_raw.text import _CP1252, fix_mojibake, repair_shift_rows

FIX = Path(__file__).parent / "fixtures" / "nhl_raw"
_BYTE_TO_CP1252 = {b: cp for cp, b in _CP1252.items()}


def _double_encode(s: str) -> str:
    """What the endpoint does: UTF-8 bytes read back as cp1252 (latin-1 where cp1252 has none)."""
    return "".join(chr(_BYTE_TO_CP1252.get(b, b)) for b in s.encode("utf-8"))


def _gz_json(name: str) -> object:
    return json.loads(gzip.decompress((FIX / name).read_bytes()).decode("utf-8"))


NAMES = [
    "Montréal Canadiens",
    "Juraj Slafkovský",
    "Oskar Bäck",
    "Šimon Nemec",
    "Nečas",
    "Pastrňák",
    "Jiří Kulich",
    "Łukasz",
    "Демидов",
    "Tim Stützle",
    "O’Reilly",
]


@pytest.mark.parametrize("name", NAMES)
def test_double_and_triple_encoded_names_are_repaired(name):
    assert fix_mojibake(_double_encode(name)) == name
    assert fix_mojibake(_double_encode(_double_encode(name))) == name


@pytest.mark.parametrize(
    "value",
    [*NAMES, "São Paulo", "Toronto", "", "Ã alone", "Ãx", "Montréal MontrÃ©al", None, 3]
    # correct strings that do round-trip, but only to IPA / Hebrew / N'Ko
    + ["CAFÉ’S", "Ö’Brien", "Straß–Weg"],
)
def test_text_that_does_not_round_trip_is_left_alone(value):
    # correct accents, ASCII, mixed correct + broken text and non-strings are fixed points
    assert fix_mojibake(value) == value


def test_the_recorded_shiftcharts_response_is_double_encoded_and_ingestion_repairs_it():
    api = _gz_json("shiftcharts_2025020004.json.gz")["data"]
    assert {r["teamName"] for r in api} == {"MontrÃ©al Canadiens", "Toronto Maple Leafs"}
    rows = shifts._aggregate(shifts._normalize_json(api)).to_dicts()
    assert {r["event_team"] for r in rows} == {"Montréal Canadiens", "Toronto Maple Leafs"}
    names = {n for r in rows for n in (r["players_on"] or "").split(", ")}
    assert "Juraj Slafkovský" in names
    assert all(fix_mojibake(n) == n for n in names)


def test_stored_captures_are_repaired_in_the_rebuild():
    stored = _gz_json("shifts_stored_2025020004.json.gz")
    assert any(r["event_team"] == "MontrÃ©al Canadiens" for r in stored)
    fixed = repair_shift_rows(stored)
    assert len(fixed) == len(stored)
    assert {r["event_team"] for r in fixed} == {"Montréal Canadiens", "Toronto Maple Leafs"}
    for r in fixed:
        for k, v in r.items():
            if isinstance(v, str):
                assert fix_mojibake(v) == v, (k, v)
    # the accented names now match what today's ingestion produces for the same game (the NHL has
    # renamed one ASCII-named player since the capture, so only the accented ones are compared)
    fresh = shifts._aggregate(shifts._normalize_json(_gz_json("shiftcharts_2025020004.json.gz")["data"])).to_dicts()

    def accented(rows):
        return {
            n for r in rows for c in ("players_on", "players_off") for n in (r[c] or "").split(", ") if not n.isascii()
        }

    assert accented(fixed) == accented(fresh) == {"Juraj Slafkovský"}
    # numbers and the non-text fields are untouched
    assert [(r["game_seconds"], r["ids_on"]) for r in fixed] == [(r["game_seconds"], r["ids_on"]) for r in stored]


def test_change_rows_carry_the_game_id():
    raw = json.loads((FIX / "raw_2024020001.json").read_text(encoding="utf-8"))
    pbp = build_pbp(raw["pbp_raw"], 2024020001, shifts=raw["shifts"])
    change = pbp.filter(pbp["event_type"] == "CHANGE")
    assert change.height > 0
    assert change["game_id"].null_count() == 0
    assert set(pbp["game_id"].unique().to_list()) == {2024020001}
