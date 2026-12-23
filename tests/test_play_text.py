"""Play text, penalty severity and goal credit on real plays, one of each kind.

``text_plays.json`` is fastRhockey's fixture of the same name, so these are the Python half of its
``test-play_text.R``; ``blocked_shots.json`` holds each kind of block. Provenance: the fixtures' README.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import polars as pl
import pytest
from nhl_raw.feed import _EVENT_LABELS, add_descriptions, build_pbp, parse_plays

FIX = Path(__file__).parent / "fixtures" / "nhl_raw"


@pytest.fixture(scope="module")
def pbp() -> pl.DataFrame:
    """Every play of text_plays.json, described with player ids standing in for names."""
    games = defaultdict(list)
    for p in json.loads((FIX / "text_plays.json").read_text(encoding="utf-8")):
        games[p["game_id"]].append(p)
    frames = []
    for gid, plays in games.items():
        home_id, away_id = plays[0]["home_id"], plays[0]["away_id"]
        df = parse_plays(plays, "HOM", "AWY", home_id, away_id, gid, "20252026").with_columns(
            *[pl.col(f"event_player_{i}_id").cast(pl.Utf8).alias(f"event_player_{i}_name") for i in (1, 2, 3)],
            event_goalie_name=pl.col("event_player_4_id").cast(pl.Utf8),
        )
        raw = pl.DataFrame(
            {
                "event_id": [p["eventId"] for p in plays],
                "owner": ["HOM" if p["details"].get("eventOwnerTeamId") == home_id else "AWY" for p in plays],
                "first_assist": [p["details"].get("assist1PlayerId") for p in plays],
                "goalie": [p["details"].get("goalieInNetId") for p in plays],
                "code": [p["details"].get("typeCode") for p in plays],
            },
            schema_overrides={"first_assist": pl.Int64, "goalie": pl.Int64, "code": pl.Utf8},
        )
        assert df.height == len(plays)
        frames.append(add_descriptions(pl.concat([df, raw.drop("event_id")], how="horizontal"), "HOM", "AWY"))
    return pl.concat(frames, how="diagonal_relaxed")


def _kind(pbp: pl.DataFrame, event_type: str) -> list[dict]:
    rows = pbp.filter(pl.col("event_type") == event_type).to_dicts()
    assert rows
    return rows


def test_unassisted_goal_does_not_credit_the_goalie(pbp: pl.DataFrame) -> None:
    goals = _kind(pbp, "GOAL")
    assert {g["first_assist"] is None for g in goals} == {True, False}
    for g in goals:
        assert g["event_player_2_id"] == g["first_assist"]
        assert g["event_player_2_type"] == (None if g["first_assist"] is None else "Assist")
        assert g["event_player_4_id"] == g["goalie"]


def test_goal_text_names_the_shot_and_every_assist(pbp: pl.DataFrame) -> None:
    goals = _kind(pbp, "GOAL")
    assert {(g["event_player_2_id"] is not None) + (g["event_player_3_id"] is not None) for g in goals} == {0, 1, 2}
    assert any(g["secondary_type"] is None for g in goals)  # a goal without a shot type
    for g in goals:
        scored = " ".join(filter(None, [g["event_player_1_name"], g["secondary_type"]]))
        helpers = ", ".join(filter(None, [g["event_player_2_name"], g["event_player_3_name"]]))
        assert g["description"] == f"{scored}, " + (f"assists: {helpers}" if helpers else "unassisted")


def test_missed_shot_says_where_it_went(pbp: pl.DataFrame) -> None:
    got = {
        m["reason"]: m["description"].removeprefix(f"{m['event_player_1_name']} ") for m in _kind(pbp, "MISSED_SHOT")
    }
    assert got == {
        None: "shot missed",
        "wide-of-net": "shot missed wide of net",
        "wide-left": "shot missed wide left",
        "wide-right": "shot missed wide right",
        "high-and-wide-left": "shot missed high and wide left",
        "high-and-wide-right": "shot missed high and wide right",
        "over-net": "shot missed over net",
        "above-crossbar": "shot missed above crossbar",
        "goalpost": "shot missed off the goalpost",
        "hit-crossbar": "shot missed off the crossbar",
        "hit-left-post": "shot missed off the left post",
        "hit-right-post": "shot missed off the right post",
        "short": "shot missed short of net",
        "failed-bank-attempt": "shot missed on a failed bank attempt",
    }


def test_a_miss_reason_the_feed_adds_later_is_spelled_out(pbp: pl.DataFrame) -> None:
    miss = pbp.filter(pl.col("event_type") == "MISSED_SHOT").head(1).with_columns(reason=pl.lit("a-new-code"))
    row = add_descriptions(miss, "HOM", "AWY").to_dicts()[0]
    assert row["description"] == f"{row['event_player_1_name']} shot missed a new code"


def test_every_penalty_code_has_a_severity(pbp: pl.DataFrame) -> None:
    assert {p["code"]: p["penalty_severity"] for p in _kind(pbp, "PENALTY")} == {
        "BEN": "Minor",
        "MIN": "Minor",
        "MAJ": "Major",
        "MIS": "Misconduct",
        "MAT": "Match",
        "GAM": "Game Misconduct",
        "PS": "Penalty Shot",
    }


def test_delayed_penalty_and_bench_minor_name_the_penalized_team(pbp: pl.DataFrame) -> None:
    delayed = _kind(pbp, "DELAYED_PENALTY")
    assert {p["owner"] for p in delayed} == {"HOM", "AWY"}
    assert all(p["description"] == f"Delayed penalty on {p['owner']}" for p in delayed)
    bench = [p for p in _kind(pbp, "PENALTY") if p["event_player_1_id"] is None]
    assert {p["owner"] for p in bench} == {"HOM", "AWY"}
    assert all(p["description"] == f"{p['owner']} {p['secondary_type']}" for p in bench)


def test_shot_text_with_and_without_a_goalie(pbp: pl.DataFrame) -> None:
    shots = _kind(pbp, "SHOT")
    assert {s["goalie"] is None for s in shots} == {True, False}
    for s in shots:
        saved = "" if s["goalie"] is None else f" saved by {s['goalie']}"
        assert s["description"] == f"{s['event_player_1_name']} shot on goal{saved}"


def test_every_play_has_a_text_and_a_label(pbp: pl.DataFrame) -> None:
    assert pbp["description"].null_count() == 0
    assert not pbp["description"].str.contains(r"\b(None|NA|null)\b").any()
    assert set(pbp["event_type"]) <= set(_EVENT_LABELS)
    assert pbp.filter(pl.col("event") == pl.col("event_type")).height == 0


def test_a_block_belongs_to_the_blockers_team() -> None:
    """The feed gives every block the shooter's team; the team that blocked it is the event's."""
    seen = defaultdict(int)
    for game in json.loads((FIX / "blocked_shots.json").read_text(encoding="utf-8")):
        abbr = {game[side]["id"]: game[side]["abbrev"] for side in ("homeTeam", "awayTeam")}
        team = {r["playerId"]: abbr[r["teamId"]] for r in game["rosterSpots"]}
        rows = build_pbp(game, game["id"]).to_dicts()
        assert len(rows) == len(game["plays"])
        for r in rows:
            seen[r["reason"]] += 1
            shooter = team[r["event_player_1_id"]]
            if r["event_player_2_id"] is None:  # the feed names no blocker, and it was not a teammate
                assert r["event_team_abbr"] in set(abbr.values()) - {shooter}
                assert r["description"] == f"{r['event_player_1_name']} shot blocked"
            else:
                assert r["event_team_abbr"] == team[r["event_player_2_id"]]
                assert r["description"] == f"{r['event_player_1_name']} shot blocked by {r['event_player_2_name']}"
                assert (r["event_team_abbr"] == shooter) == (r["reason"] == "teammate-blocked")
            assert r["event_team_type"] == ("home" if r["event_team_abbr"] == r["home_abbr"] else "away")
            # measured to the net the SHOOTER attacks: home at x=+89, away at x=-89
            net = 89 if shooter == r["home_abbr"] else -89
            want = ((r["x_fixed"] - net) ** 2 + r["y_fixed"] ** 2) ** 0.5
            assert r["shot_distance"] == pytest.approx(want, abs=0.05)
    assert dict(seen) == {"blocked": 3, "teammate-blocked": 5, "other-block": 1}
