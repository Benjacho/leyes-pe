"""Canonical Tribunal Constitucional (TC) expediente IDs, calendar math and host allowlist."""

from __future__ import annotations

import re
from urllib.parse import urlparse

ALLOWED_TC_HOSTS = frozenset({
    "tc.gob.pe",
    "www.tc.gob.pe",
    "jurisprudencia.sedetc.gob.pe",
    "diariooficial.elperuano.pe",
    "busquedas.elperuano.pe",
    "spij.minjus.gob.pe",
    "spijweb.minjus.gob.pe",
    "datosabiertos.gob.pe",
})

# Historical TC docket abbreviations map to modern Ley 28237 / Ley 31307 codes.
PROC_MAP = {
    "AI": "PI",
    "PI": "PI",
    "I": "PI",
    "AA": "PA",
    "PA": "PA",
    "HC": "PHC",
    "PHC": "PHC",
    "HD": "PHD",
    "PHD": "PHD",
    "AC": "PC",
    "PC": "PC",
    "CC": "PCC",
    "PCC": "PCC",
    "Q": "Q",
}

EXP_RE = re.compile(
    r"^\s*(?:(?:STC|EXP\.?|EXPEDIENTE)\s*(?:N\.?[°ºo]?\s*)?)?"
    r"([0-9]{1,5})\s*[-–—]\s*([0-9]{4})\s*[-–—]\s*"
    r"(PI|AI|PA|AA|PHC|HC|PHD|HD|PC|AC|PCC|CC|Q|I)"
    r"(?:\s*[/\-]\s*TC)?\s*$",
    re.IGNORECASE | re.ASCII,
)

EXP_FIND_RE = re.compile(
    r"(?:(?:STC|Exp\.?|Expediente)\s*(?:N\.?[°ºo]?\s*)?)?"
    r"([0-9]{1,5})-([0-9]{4})-(PI|AI|PA|AA|PHC|HC|PHD|HD|PC|AC|PCC|CC)(?:/TC|-TC)?",
    re.IGNORECASE | re.ASCII,
)


def canonical_exp_id(raw: str) -> tuple[str, str]:
    """Normalize any Peruvian TC docket string to `(canonical_id, original_code)`.

    Examples:
      '20-2005-PI'        -> ('00020-2005-PI', 'PI')
      '0020-2015-PI/TC'   -> ('00020-2015-PI', 'PI')
      '00020-2015-AI'     -> ('00020-2015-PI', 'AI')
      '3741-2004-AA/TC'   -> ('03741-2004-PA', 'AA')
    """
    m = EXP_RE.match(raw or "")
    if not m:
        raise ValueError(f"Unrecognized TC expediente format: {raw!r}")
    num = int(m.group(1))
    year = int(m.group(2))
    if num <= 0 or not (1996 <= year <= 2100):
        raise ValueError(f"TC expediente number/year out of range: {raw!r}")
    orig = m.group(3).upper()
    modern = PROC_MAP[orig]
    return f"{num:05d}-{year:04d}-{modern}", orig


def try_canonical_exp_id(raw: str) -> str | None:
    try:
        cid, _ = canonical_exp_id(raw)
        return cid
    except ValueError:
        return None


def format_exp_cita(canonical_id: str, acumulados: list[str] | None = None) -> str:
    """Render standard Peruvian legal citation, e.g. `STC 00020-2005-PI/TC y 00021-2005-PI/TC (acumulados)`."""
    if not acumulados:
        return f"STC {canonical_id}/TC"
    parts = [f"{canonical_id}/TC"] + [f"{a}/TC" for a in acumulados]
    if len(parts) == 2:
        joined = f"{parts[0]} y {parts[1]}"
    else:
        joined = ", ".join(parts[:-1]) + f" y {parts[-1]}"
    return f"STC {joined} (acumulados)"


def is_allowed_host(url: str) -> bool:
    parsed = urlparse(url or "")
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return host in ALLOWED_TC_HOSTS


def is_leap(y: int) -> bool:
    return (y % 4 == 0 and y % 100 != 0) or (y % 400 == 0)


def month_len(y: int, m: int) -> int:
    if m == 2:
        return 29 if is_leap(y) else 28
    if m in (4, 6, 9, 11):
        return 30
    return 31


def valid_date(d: int) -> bool:
    if d < 19000101 or d > 21991231:
        return False
    y = d // 10000
    m = (d // 100) % 100
    dd = d % 100
    return 1 <= m <= 12 and 1 <= dd <= month_len(y, m)


def next_day(d: int) -> int:
    if not valid_date(d):
        raise ValueError(f"Invalid YYYYMMDD date: {d}")
    y = d // 10000
    m = (d // 100) % 100
    dd = d % 100
    if dd < month_len(y, m):
        return d + 1
    if m < 12:
        return y * 10000 + (m + 1) * 100 + 1
    return (y + 1) * 10000 + 101


def parse_iso_yyyymmdd(iso: str) -> int:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", (iso or "").strip())
    if not m:
        raise ValueError(f"Expected YYYY-MM-DD date, got {iso!r}")
    val = int(m.group(1)) * 10000 + int(m.group(2)) * 100 + int(m.group(3))
    if not valid_date(val):
        raise ValueError(f"Invalid calendar date: {iso!r}")
    return val


def yyyymmdd_to_iso(d: int) -> str:
    if not valid_date(d):
        raise ValueError(f"Invalid YYYYMMDD date: {d}")
    return f"{d // 10000:04d}-{(d // 100) % 100:02d}-{d % 100:02d}"
