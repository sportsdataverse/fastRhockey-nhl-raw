"""Repair text the NHL shiftcharts endpoint serves double-encoded.

``api.nhle.com/stats/rest/en/shiftcharts`` returns some names as UTF-8 that was read as
cp1252 / latin-1 and encoded again: ``"Montréal Canadiens"`` arrives as
``"MontrÃ©al Canadiens"`` and ``"Slafkovský"`` as ``"SlafkovskÃ½"``. A string is repaired only
when every character maps back to one byte (latin-1, or cp1252 for 0x80-0x9F) and those bytes
decode as UTF-8 holding a non-ASCII character. A correctly accented name fails that round trip and
is returned unchanged, as is a string mixing correct and broken text. Port of fastRhockey's
``.fix_mojibake()`` (``R/nhl_game_shifts.R``).
"""

from __future__ import annotations

# cp1252's characters at bytes 0x80-0x9F (latin-1 puts C1 controls there)
_CP1252 = {
    0x20AC: 0x80, 0x201A: 0x82, 0x0192: 0x83, 0x201E: 0x84, 0x2026: 0x85, 0x2020: 0x86,
    0x2021: 0x87, 0x02C6: 0x88, 0x2030: 0x89, 0x0160: 0x8A, 0x2039: 0x8B, 0x0152: 0x8C,
    0x017D: 0x8E, 0x2018: 0x91, 0x2019: 0x92, 0x201C: 0x93, 0x201D: 0x94, 0x2022: 0x95,
    0x2013: 0x96, 0x2014: 0x97, 0x02DC: 0x98, 0x2122: 0x99, 0x0161: 0x9A, 0x203A: 0x9B,
    0x0153: 0x9C, 0x017E: 0x9E, 0x0178: 0x9F,
}  # fmt: skip

# shift-row fields holding a comma-joined list of names: repaired name by name, so one name the
# round trip refuses (a correct accent) does not keep its neighbours broken
_NAME_LISTS = ("players_on", "players_off")


def _undo(s: str) -> str | None:
    """One round trip, or None when ``s`` does not map back to UTF-8 bytes cleanly."""
    if s.isascii():
        return None
    b = bytearray()
    for ch in s:
        o = ord(ch)
        if 0 < o < 256:
            b.append(o)
        elif o in _CP1252:
            b.append(_CP1252[o])
        else:
            return None
    try:
        out = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return None if out.isascii() else out


def fix_mojibake(value: object) -> object:
    """Repair one double-encoded string (repeated, at most three times); anything else is returned as is."""
    if not isinstance(value, str):
        return value
    for _ in range(3):
        fixed = _undo(value)
        if fixed is None:
            break
        value = fixed
    return value


def repair_shift_rows(rows: list[dict] | None) -> list[dict] | None:
    """Repair the text of stored shift CHANGE rows (``raw/{game_id}.json``'s ``shifts`` block)."""
    if not rows:
        return rows
    out = []
    for r in rows:
        r = dict(r)
        for k, v in r.items():
            if not isinstance(v, str):
                continue
            if k in _NAME_LISTS:
                r[k] = ", ".join(fix_mojibake(n) for n in v.split(", "))
            else:
                r[k] = fix_mojibake(v)
        out.append(r)
    return out
