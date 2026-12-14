#!/usr/bin/env python3
"""leyes-pe: agent-first, read-only CLI over the leyes-pe SPIJ index.

Commands (run `leyes-pe schema` for the machine-readable contract):

  leyes-pe lint <file|-> [--preset ID] [--strict]   six deterministic checks, same engine as /lint
  leyes-pe ref <LAW> <ARTICLE>                       is this article in force? (alias: cite)
  leyes-pe congreso [--pl ID] [--ley LAW] [--sev S] [--cat C]
  leyes-pe schema

Reads only the committed `web/lint-index.json` and `web/congreso.json` (or the copies packaged in
`leyes_pe/data/`). No network, no writes, no credentials, Python 3.11+ standard library only.
The lint engine is a line-by-line port of `web/lint.js` (checks 1-6); `py/test_lint_cli.py`
diffs both engines on every preset and fixture.

Legacy form kept for old docs and scripts: `python3 py/lint.py --file proyecto.txt [--json]`.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import shutil
import sys
import textwrap
import time
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

__version__ = "0.5.0"
SCHEMA_VERSION = "1.0"
PROG = "leyes-pe"

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_FINDINGS = 2
EXIT_DATA = 3

DATA_ENV = "LEYES_PE_DATA_DIR"
INDEX_FILE = "lint-index.json"
CONGRESO_FILE = "congreso.json"
TC_FILE = "tc.json"
MAX_INPUT_BYTES = 2 * 1024 * 1024

SITE = "https://leyes-pe.crafter.ing"
LINT_URL = f"{SITE}/lint"
SPIJ = "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/"


class CliError(Exception):
    def __init__(self, code: str, message: str, hint: str = "", exit_code: int = EXIT_USAGE, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.exit_code = exit_code
        self.extra = extra
        self.next_steps: list[str] = list(extra.pop("next_steps", []) or [])


# ---------------------------------------------------------------------------
# Data bundle: env override, then the repo checkout, then the packaged copy.
# ---------------------------------------------------------------------------


def data_candidates() -> list[tuple[str, Path]]:
    env = os.environ.get(DATA_ENV, "").strip()
    if env:
        return [("env", Path(env).expanduser())]
    here = Path(__file__).resolve().parent
    out: list[tuple[str, Path]] = []
    if here.name == "py" and (here.parent / "web").is_dir():
        out.append(("repo", here.parent / "web"))
    out.append(("package", here / "data"))
    return out


def locate_data(name: str) -> tuple[str, Path]:
    tried = []
    for origin, folder in data_candidates():
        path = folder / name
        tried.append(str(path))
        if path.is_file():
            return origin, path
    raise CliError(
        "DATA_NOT_FOUND",
        f"{name} not found in: {', '.join(tried)}",
        hint=f"reinstall leyes-pe, or point {DATA_ENV} at a folder holding {INDEX_FILE} and {CONGRESO_FILE}",
        exit_code=EXIT_DATA,
    )


def load_json(name: str) -> tuple[dict, str, Path]:
    origin, path = locate_data(name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CliError("DATA_CORRUPT", f"cannot read {path}: {exc}", exit_code=EXIT_DATA) from exc
    if not isinstance(data, dict):
        raise CliError("DATA_CORRUPT", f"{path} is not a JSON object", exit_code=EXIT_DATA)
    return data, origin, path


# ---------------------------------------------------------------------------
# JavaScript regex semantics on top of stdlib `re`.
#
# web/lint.js compiles with the `u` flag: `\d`, `\w`, `\b` are ASCII, `\s` is the ECMAScript
# whitespace set, `\p{L}` is any letter, `$` is end of input. Python's defaults differ on every one
# of those, so each pattern (ours and the regexes shipped inside lint-index.json) goes through
# `js_compile`, which rewrites the source before compiling.
# ---------------------------------------------------------------------------

JS_WS = "\t\n\x0b\x0c\r \xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
JS_WS_CHARS = "\t\n\x0b\x0c\r \xa0\u1680" + "".join(map(chr, range(0x2000, 0x200B))) + "\u2028\u2029\u202f\u205f\u3000\ufeff"
# BMP characters that Python counts as alphanumeric but are neither letters nor decimal digits
# (superscripts, fractions, roman numerals...). Removing them from [^\W\d_] leaves exactly \p{L}.
_NUMERIC_NOT_LETTER = (
    "\u00b2-\u00b3\u00b9\u00bc-\u00be\u09f4-\u09f9\u0b72-\u0b77\u0bf0-\u0bf2\u0c78-\u0c7e\u0d58-\u0d5e"
    "\u0d70-\u0d78\u0f2a-\u0f33\u1369-\u137c\u16ee-\u16f0\u17f0-\u17f9\u19da\u2070\u2074-\u2079"
    "\u2080-\u2089\u2150-\u2182\u2185-\u2189\u2460-\u249b\u24ea-\u24ff\u2776-\u2793\u2cfd\u3007"
    "\u3021-\u3029\u3038-\u303a\u3192-\u3195\u3220-\u3229\u3248-\u324f\u3251-\u325f\u3280-\u3289"
    "\u32b1-\u32bf\ua6e6-\ua6ef\ua830-\ua835"
)
_LETTER = f"(?:(?![{_NUMERIC_NOT_LETTER}])[^\\W\\d_])"
_ASCII_W = "A-Za-z0-9_"
# Python's \s minus \x1c-\x1f and \x85, plus \ufeff, is exactly the ECMAScript \s set.
_JS_SPACE = "(?:(?![\\x1c-\\x1f\\x85])\\s|\\ufeff)"
_JS_NOT_SPACE = "(?:(?!\\ufeff)[^\\s]|[\\x1c-\\x1f\\x85])"


@lru_cache(maxsize=1)
def _upper_class() -> str:
    out: list[str] = []
    start = None
    for cp in range(0x10000):
        ch = chr(cp)
        ok = ch.isupper() and ch.isalpha()
        if ok and start is None:
            start = cp
        elif not ok and start is not None:
            out.append(f"\\u{start:04x}" if start == cp - 1 else f"\\u{start:04x}-\\u{cp - 1:04x}")
            start = None
    return "".join(out)


def _prop(name: str) -> tuple[str, str]:
    if name == "L":
        return "", _LETTER
    if name == "Lu":
        return _upper_class(), ""
    raise ValueError(f"unsupported unicode property \\p{{{name}}}")


def _class_escape(src: str, i: int, items: list[str], extras: list[str]) -> int:
    nxt = src[i + 1]
    if nxt == "p" and src.startswith("{", i + 2):
        end = src.index("}", i)
        inner, alt = _prop(src[i + 3 : end])
        if inner:
            items.append(inner)
        if alt:
            extras.append(alt)
        return end + 1
    if nxt == "d":
        items.append("0-9")
    elif nxt == "w":
        items.append(_ASCII_W)
    elif nxt == "s":
        items.append("\\ufeff")
        extras.append("(?![\\x1c-\\x1f\\x85])\\s")
    elif nxt == "b":
        items.append("\\x08")
    elif nxt == "/":
        items.append("/")
    elif nxt in "DWSP":
        raise ValueError(f"unsupported escape \\{nxt} inside a character class")
    elif nxt == "u" and src.startswith("{", i + 2):
        end = src.index("}", i)
        items.append(f"\\U{int(src[i + 3 : end], 16):08x}")
        return end + 1
    else:
        items.append("\\" + nxt)
    return i + 2


def _char_class(src: str, i: int) -> tuple[str, int]:
    j = i + 1
    negated = src.startswith("^", j)
    if negated:
        j += 1
    if src.startswith("]", j):
        return ("(?s:.)" if negated else "(?!)"), j + 1
    items: list[str] = []
    extras: list[str] = []
    while j < len(src) and src[j] != "]":
        c = src[j]
        if c == "\\":
            j = _class_escape(src, j, items, extras)
            continue
        items.append("\\" + c if c in "[&~|" else c)
        j += 1
    body = "".join(items)
    if extras:
        if negated:
            return f"(?:(?!{'|'.join(extras)}){f'[^{body}]' if body else '(?s:.)'})", j + 1
        alts = ([f"[{body}]"] if body else []) + extras
        return f"(?:{'|'.join(alts)})", j + 1
    return f"[{'^' if negated else ''}{body}]", j + 1


def js_source(src: str) -> str:
    out: list[str] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            nxt = src[i + 1]
            if nxt == "p" and src.startswith("{", i + 2):
                end = src.index("}", i)
                inner, alt = _prop(src[i + 3 : end])
                out.append(alt or f"[{inner}]")
                i = end + 1
                continue
            if nxt == "u" and src.startswith("{", i + 2):
                end = src.index("}", i)
                out.append(f"\\U{int(src[i + 3 : end], 16):08x}")
                i = end + 1
                continue
            if nxt == "k" and src.startswith("<", i + 2):
                end = src.index(">", i)
                out.append(f"(?P={src[i + 3 : end]})")
                i = end + 1
                continue
            out.append(
                {
                    "d": "[0-9]",
                    "D": "[^0-9]",
                    "w": "(?a:\\w)",
                    "W": "(?a:\\W)",
                    "s": _JS_SPACE,
                    "S": _JS_NOT_SPACE,
                    "b": "(?a:\\b)",
                    "B": "(?a:\\B)",
                    "/": "/",
                }.get(nxt, "\\" + nxt)
            )
            i += 2
            continue
        if c == "[":
            tok, i = _char_class(src, i)
            out.append(tok)
            continue
        if c == ".":
            out.append("[^\\n\\r\\u2028\\u2029]")
        elif c == "$":
            out.append("\\Z")
        elif c == "(" and src.startswith("(?<", i) and i + 3 < n and src[i + 3] not in "=!":
            out.append("(?P<")
            i += 3
            continue
        else:
            out.append(c)
        i += 1
    return "".join(out)


@lru_cache(maxsize=None)
def js_compile(src: str, flags: str = "") -> re.Pattern:
    if "m" in flags or "s" in flags or "y" in flags:
        raise ValueError(f"unsupported regex flags {flags!r}")
    return re.compile(js_source(src), re.IGNORECASE if "i" in flags else 0)


def compile_re(src: str, flags: str) -> re.Pattern | None:
    try:
        return js_compile(src, flags)
    except (re.error, ValueError, IndexError, OverflowError):
        return None


class LazyRe:
    """Module-level pattern compiled on first use, so `schema` and `congreso` skip the engine cost."""

    __slots__ = ("src", "flags", "_rx")

    def __init__(self, src: str, flags: str = ""):
        self.src, self.flags, self._rx = src, flags, None

    @property
    def rx(self) -> re.Pattern:
        if self._rx is None:
            self._rx = js_compile(self.src, self.flags)
        return self._rx

    def search(self, *a):
        return self.rx.search(*a)

    def finditer(self, *a):
        return self.rx.finditer(*a)

    def split(self, *a):
        return self.rx.split(*a)

    def sub(self, *a):
        return self.rx.sub(*a)


def jsre(src: str, flags: str = "") -> LazyRe:
    return LazyRe(src, flags)


# ---------------------------------------------------------------------------
# Small JavaScript built-ins the engine relies on.
# ---------------------------------------------------------------------------

_JS_FLOAT = re.compile(r"[+-]?(?:Infinity|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)")
_JS_INT = re.compile(r"[+-]?[0-9]+")
_COMBINING = re.compile("[\u0300-\u036f]")


def js_trim(s: str) -> str:
    return s.strip(JS_WS_CHARS)


def parse_float(s: str) -> float:
    m = _JS_FLOAT.match(str(s).lstrip(JS_WS_CHARS))
    if not m:
        return math.nan
    t = m.group(0)
    if t.endswith("Infinity"):
        return -math.inf if t.startswith("-") else math.inf
    return float(t)


def parse_int(s: str) -> float:
    m = _JS_INT.match(str(s).lstrip(JS_WS_CHARS))
    return int(m.group(0)) if m else math.nan


def fold(s) -> str:
    return _COMBINING.sub("", unicodedata.normalize("NFD", str(s if s is not None else ""))).lower()


def fmt_int(n: int) -> str:
    return f"{n:,}"


def decf(v: float) -> str:
    if isinstance(v, float) and math.isnan(v):
        return "NaN"
    if v in (math.inf, -math.inf):
        return "∞" if v > 0 else "-∞"
    d = Decimal(repr(float(v))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = f"{d:,.2f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def n_word(n: int, one: str, many: str) -> str:
    return f"{fmt_int(n)} {one if n == 1 else many}"


def re_esc(s: str) -> str:
    return re.sub(r"[.*+?^${}()|[\]\\]", lambda m: "\\" + m.group(0), str(s))


def cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def spij_url(spij_id) -> str:
    s = str(spij_id if spij_id is not None else "")
    return f"{SPIJ}{s}" if re.fullmatch(r"H[0-9]{3,9}", s) else ""


_SAFE_ABS = jsre(r"^https:\/\/[^\s\"'<>]+$")
_SAFE_REL = jsre(r"^\/(?!\/)[^\s\"'<>]*$")


def safe_url(u) -> str:
    s = str(u if u is not None else "")
    return s if (_SAFE_ABS.search(s) or _SAFE_REL.search(s)) else ""


def abs_url(u: str) -> str:
    return f"{SITE}{u}" if u.startswith("/") else u


# ---------------------------------------------------------------------------
# Index normalization (web/lint.js: normLaw, normRepealed, normAgency, normPreset).
# ---------------------------------------------------------------------------

B0 = r"(?<![\p{L}\d])"
B1 = r"(?![\p{L}\d])"
NUM_OPT = r"(?:N(?:\.?\s*[°º]|ro\.?|o\.|\.)?\s*)?"

FLEX = {"a": "[aá]", "á": "[aá]", "e": "[eé]", "é": "[eé]", "i": "[ií]", "í": "[ií]",
        "o": "[oó]", "ó": "[oó]", "u": "[uúü]", "ú": "[uúü]", "ü": "[uúü]"}


def flex(t: str) -> str:
    return "".join(FLEX.get(c.lower(), re_esc(c)) for c in str(t))


def num_src(t: str) -> str:
    m = re.fullmatch(r"([0-9]+)(-[0-9]{2,4}-[A-Za-z]{2,6})", t)
    return f"0*{int(m.group(1))}{re_esc(m.group(2).upper())}" if m else re_esc(t)


KIND_RES = [
    (re.compile(r"LEY-([0-9]{3,6})"), lambda m: rf"\bLey\s+(?:Org[aá]nica\s+)?{NUM_OPT}{m[1]}\b"),
    (re.compile(r"DL-([0-9]{2,5})"), lambda m: rf"\b(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s*{NUM_OPT}{m[1]}\b"),
    (re.compile(r"DS-([0-9]{1,4})-([0-9]{2,4})-([A-Z]{2,6})"),
     lambda m: rf"\b(?:Decreto\s+Supremo|D\.?\s?S\.?)\s*{NUM_OPT}0*{int(m[1])}-{m[2]}-{m[3]}\b"),
    (re.compile(r"RM-([0-9]{1,4})-([0-9]{2,4})-([A-Z]{2,6})"),
     lambda m: rf"\b(?:Resoluci[oó]n\s+Ministerial|R\.?\s?M\.?)\s*{NUM_OPT}0*{int(m[1])}-{m[2]}-{m[3]}\b"),
    (re.compile(r"CON-1993"), lambda m: r"\bConstituci[oó]n\b"),
]

_AL_LEY = jsre(r"^Ley(?:\s+Org[aá]nica)?\s+(?:N\S*\s*)?(\d{3,6})$", "iu")
_AL_DL = jsre(r"^(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s+(?:N\S*\s*)?(\d{2,5})$", "iu")
_AL_DS = jsre(r"^(?:Decreto\s+Supremo|D\.?\s?S\.?)\s+(?:N\S*\s*)?(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$", "iu")
_AL_RM = jsre(r"^(?:Resoluci[oó]n\s+Ministerial|R\.?\s?M\.?)\s+(?:N\S*\s*)?(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$", "iu")
_AL_CODE = jsre(r"^(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$", "iu")
_AL_ACRO = jsre(r"^[A-ZÁÉÍÓÚÑ]{2,8}$", "u")
_AL_NTOK = jsre(r"^N(?:\.?[°º]|ro\.?|o\.|\.)$", "iu")
_WS_RUN = jsre(r"\s+", "u")


def alias_src(alias) -> dict | None:
    a = _WS_RUN.sub(" ", js_trim(str(alias if alias is not None else "")))
    if len(a) < 3:
        return None
    m = _AL_LEY.search(a)
    if m:
        return {"src": rf"\bLey\s+(?:Org[aá]nica\s+)?{NUM_OPT}{m[1]}\b", "cs": False}
    m = _AL_DL.search(a)
    if m:
        return {"src": rf"\b(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s*{NUM_OPT}{m[1]}\b", "cs": False}
    m = _AL_DS.search(a)
    if m:
        return {"src": rf"\b(?:Decreto\s+Supremo|D\.?\s?S\.?)\s*{NUM_OPT}0*{int(m[1])}-{m[2]}-{m[3].upper()}\b", "cs": False}
    m = _AL_RM.search(a)
    if m:
        return {"src": rf"\b(?:Resoluci[oó]n\s+Ministerial|R\.?\s?M\.?)\s*{NUM_OPT}0*{int(m[1])}-{m[2]}-{m[3].upper()}\b", "cs": False}
    m = _AL_CODE.search(a)
    if m:
        return {"src": rf"(?<![\d-])0*{int(m[1])}-{m[2]}-{m[3].upper()}\b", "cs": False}
    if _AL_ACRO.search(a):
        return {"src": f"{B0}{re_esc(a)}{B1}", "cs": True}
    parts = []
    for tok in a.split(" "):
        if _AL_NTOK.search(tok):
            continue
        parts.append(f"{NUM_OPT}{num_src(tok)}" if tok[:1].isascii() and tok[:1].isdigit() else flex(tok))
    if not parts:
        return None
    return {"src": B0 + r"\s+".join(parts) + B1, "cs": False}


def expand_list(v) -> list[str]:
    if isinstance(v, list):
        return [s for s in (js_trim(x if isinstance(x, str) else str(x)).upper() for x in v) if s]
    out: list[str] = []
    for tok in str(v if v is not None else "").split(","):
        t = js_trim(tok)
        if not t:
            continue
        m = re.fullmatch(r"([0-9]+)-([0-9]+)", t)
        if m:
            lo, hi = int(m[1]), min(int(m[2]), int(m[1]) + 5000)
            out.extend(str(n) for n in range(lo, hi + 1))
        else:
            out.append(t.upper())
    return out


ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50}


def roman_val(r: str) -> int:
    s = str(r).upper()
    v = 0
    for i, ch in enumerate(s):
        a = ROMAN.get(ch, 0)
        b = ROMAN.get(s[i + 1], 0) if i + 1 < len(s) else 0
        v += -a if a < b else a
    return v


def _num_pos(v) -> float:
    if isinstance(v, bool) or v is None:
        return float(v is True)
    if isinstance(v, (int, float)):
        return float(v)
    s = js_trim(str(v))
    if not s:
        return 0.0
    try:
        return float(s)
    except ValueError:
        return math.nan


def norm_law(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not re.fullmatch(r"[A-Z0-9-]{3,40}", raw["id"]):
        return None
    arts_list = expand_list(raw["articles"] if raw.get("articles") is not None else raw.get("a"))
    arts = set(arts_list)
    repealed = set(expand_list(raw["repealed"] if raw.get("repealed") is not None else raw.get("r")))
    max_int = suf_max = 0
    tp_max = ""
    for a in arts:
        if a.isascii() and a.isdigit():
            max_int = max(max_int, int(a))
        elif a.startswith("TP-") and len(a) > 3 and not a[3:].strip("IVXL"):
            if not tp_max or roman_val(a[3:]) > roman_val(tp_max):
                tp_max = a[3:]
        else:
            head, sep, _ = a.partition("-")
            if sep and head.isascii() and head.isdigit():
                suf_max = max(suf_max, int(head))
    ints = sum(1 for n in range(1, max_int + 1) if str(n) in arts)
    mn = _num_pos(raw.get("max_num"))
    max_num = int(mn) if mn > 0 else max_int
    title = str(raw.get("title") or raw["id"])
    law = {
        "id": raw["id"],
        "title": title,
        "short": str(raw.get("short") or title),
        "spij": str(raw.get("spij_id") or ""),
        "url": spij_url(raw.get("spij_id")),
        "status": "repealed" if re.search(r"repeal|derog", str(raw.get("status") if raw.get("status") is not None else ""), re.I) else "in_force",
        "replaced_by": str(raw.get("replaced_by") or ""),
        "aliases": [str(a) for a in raw.get("aliases") or [] if isinstance(a, str)],
        "arts": arts,
        "repealed": repealed,
        "max_num": max_num,
        "max_int": max_int,
        "tp_max": tp_max,
        "complete": max_int > 0 and ints == max_int and suf_max <= max_int and max_num == max_int,
        "res": None,
        "res_src": [],
    }
    ci: dict[str, bool] = {}
    cs: dict[str, bool] = {}
    for rx, mk in KIND_RES:
        m = rx.fullmatch(law["id"])
        if m:
            ci.setdefault(mk(m), False)
    for al in raw.get("aliases") if isinstance(raw.get("aliases"), list) else []:
        s = alias_src(al)
        if s:
            (cs if s["cs"] else ci).setdefault(s["src"], True)
    if ci:
        law["res_src"].append((sorted(ci.items(), key=lambda x: -len(x[0])), "iu"))
    if cs:
        law["res_src"].append((list(cs.items()), "u"))
    return law


def law_res(law: dict) -> list[re.Pattern]:
    """Compile a law's citation regexes on first use; ref and congreso rarely need them.

    lint.js drops an alias whose regex does not compile before joining the alternation. Joining first
    and filtering only when the join fails gives the same pattern without compiling each alias twice.
    """
    if law["res"] is None:
        law["res"] = []
        for parts, flags in law["res_src"]:
            rx = compile_re("|".join(f"(?:{src})" for src, _ in parts), flags)
            if rx is None:
                kept = [src for src, is_alias in parts if not is_alias or compile_re(src, "u")]
                rx = compile_re("|".join(f"(?:{src})" for src in kept), flags) if kept else None
            if rx:
                law["res"].append(rx)
    return law["res"]


def norm_repealed(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("regex"), str):
        return None
    rx = compile_re(raw["regex"], "giu")
    if not rx:
        return None
    return {
        "id": str(raw.get("id") or ""),
        "re": rx,
        "label": str(raw.get("label") or raw.get("id") or "Norma derogada"),
        "replaced_by": str(raw.get("replaced_by") or ""),
        "url": spij_url(raw.get("spij_id")),
        "new_url": spij_url(raw.get("replaced_spij")),
    }


def norm_agency(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("regex"), str):
        return None
    rx = compile_re(raw["regex"], "giu")
    if not rx:
        return None
    return {
        "re": rx,
        "old": str(raw.get("old") or ""),
        "current": str(raw.get("current") or ""),
        "note": str(raw.get("note") or ""),
        "url": spij_url(raw.get("spij_id")),
    }


def norm_preset(raw) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not re.fullmatch(r"[a-z0-9-]{1,40}", raw["id"]):
        return None
    if not isinstance(raw.get("text"), str) or not isinstance(raw.get("label"), str):
        return None
    return {
        "id": raw["id"],
        "label": raw["label"],
        "tag": str(raw.get("tag") or ""),
        "url": safe_url(raw.get("source_url")),
        "note": str(raw.get("note") or ""),
        "note_url": safe_url(raw.get("note_url")),
        "text": re.sub(r"\r\n?", "\n", raw["text"]),
    }


class Index:
    def __init__(self, raw: dict, origin: str, path: Path):
        laws = [x for x in map(norm_law, raw.get("laws") if isinstance(raw.get("laws"), list) else []) if x]
        if not laws:
            raise CliError("DATA_CORRUPT", f"{path} has no valid laws", exit_code=EXIT_DATA)
        self.laws = laws
        self.by_id = {law["id"]: law for law in laws}
        self.repealed = [x for x in map(norm_repealed, raw.get("repealed_laws") or []) if x]
        self.agencies = [x for x in map(norm_agency, raw.get("stale_agencies") or []) if x]
        self.presets = [x for x in map(norm_preset, raw.get("presets") or []) if x]
        self.tc = raw.get("tc") if isinstance(raw.get("tc"), dict) else {}
        gen = str(raw.get("generated_at") or "")
        self.generated_at = gen if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", gen) else "1970-01-01"
        stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
        self.stats = {k: int(stats[k]) for k in ("laws", "articles", "repealed", "agencies") if _num_pos(stats.get(k)) > 0}
        self.origin = origin
        self.path = path

    def snap_short(self) -> str:
        y, m, d = self.generated_at.split("-")
        return f"{d}/{m}/{y}"

    def preset(self, pid: str) -> dict | None:
        return next((p for p in self.presets if p["id"] == pid), None)

    def meta(self) -> dict:
        return {
            "snapshot": self.generated_at,
            "laws": len(self.laws),
            "articles": self.stats.get("articles"),
            "origin": self.origin,
            "path": str(self.path),
        }


@lru_cache(maxsize=1)
def load_index() -> Index:
    raw, origin, path = load_json(INDEX_FILE)
    return Index(raw, origin, path)


# ---------------------------------------------------------------------------
# Engine regexes (web/lint.js "regexes" block), sources copied verbatim.
# ---------------------------------------------------------------------------

ORDINALS = {
    "DECIMO PRIMERO": 11, "DECIMOPRIMERO": 11, "UNDECIMO": 11, "DECIMO SEGUNDO": 12, "DECIMOSEGUNDO": 12,
    "DUODECIMO": 12, "DECIMO TERCERO": 13, "DECIMOTERCERO": 13, "DECIMO CUARTO": 14, "DECIMOCUARTO": 14,
    "DECIMO QUINTO": 15, "DECIMOQUINTO": 15, "DECIMO SEXTO": 16, "DECIMOSEXTO": 16, "DECIMO SEPTIMO": 17,
    "DECIMOSEPTIMO": 17, "DECIMO OCTAVO": 18, "DECIMOCTAVO": 18, "DECIMO NOVENO": 19, "DECIMONOVENO": 19,
    "VIGESIMO": 20, "PRIMERO": 1, "PRIMERA": 1, "SEGUNDO": 2, "SEGUNDA": 2, "TERCERO": 3, "TERCERA": 3,
    "CUARTO": 4, "CUARTA": 4, "QUINTO": 5, "QUINTA": 5, "SEXTO": 6, "SEXTA": 6, "SEPTIMO": 7, "SEPTIMA": 7,
    "OCTAVO": 8, "OCTAVA": 8, "NOVENO": 9, "NOVENA": 9, "DECIMO": 10, "DECIMA": 10,
}
ORD_ALT = "|".join(r"[ \t]+".join(flex(w) for w in k.split(" ")) for k in sorted(ORDINALS, key=lambda k: -len(k)))

MD_LEAD = r"^[ \t]*(?:>[ \t]*)?(?:#{1,6}[ \t]*)?(?:\*{1,2}|_{1,2})?"
HDR_NUM_RE = jsre(
    MD_LEAD
    + r'(?:\(\d+\)[ \t]*)?([“"«][ \t]*)?((?:[Aa]rt[ií]culo|ART[IÍ]CULO|Art\.|ART\.)[ \t]+)(\d{1,4})(?:[ \t]*-[ \t]*([A-Z])(?![\p{L}])|[ \t]*[°º]?[ \t]*(bis|ter|qu[aá]ter)(?![\p{L}]))?[ \t]*(?:\.?[°º])?[ \t]*(?:\*{1,2}|_{1,2})?[ \t]*(?:\.-|\.\u2013|\.\u2014|-|\u2013|\u2014|\.|:|(?=[ \t]+[\p{Lu}“"«(])|$)',
    "u",
)
HDR_WORD_RE = jsre(
    MD_LEAD
    + r'([“"«][ \t]*)?(art[ií]culo[ \t]+)('
    + ORD_ALT
    + r"|[uú]nico|[IVXL]{1,6})(?![\p{L}\d])[ \t]*(?:[°º])?[ \t]*(?:\*{1,2}|_{1,2})?[ \t]*(?:\.-|\.\u2013|-|\u2013|\.|:|$)",
    "iu",
)
FORMULA_RE = jsre(
    r"^(?:[IVX]+[.)-]?\s*|\d+[.)-]?\s*)?(?:F[ÓO]RMULA\s+LEGAL|TEXTO\s+SUSTITUTORIO|TEXTO\s+APROBADO)"
    + B1
    + r"|^EL\s+CONGRESO\s+DE\s+LA\s+REP[ÚU]BLICA"
    + B1
    + r"|^Ha\s+dado\s+la\s+Ley\s+siguiente",
    "iu",
)
EXPO_RE = jsre(r"^(?:[IVX]+[.)-]?\s*|\d+[.)-]?\s*)?EXPOSICI[ÓO]N\s+DE\s+MOTIVOS" + B1, "iu")

ART_NUM = r"\d{1,4}(?:-[A-Za-z](?![\p{L}]))?(?:\.?\s?[°º])?(?:\.\d{1,3})*"
ART_CONN = r"(?:\s*,\s*(?:y\s+|e\s+)?|\s+(?:y|e|o|u|al|a|hasta)\s+)"
ART_RE = jsre(B0 + r"(art[ií]culos?|arts?\.)\s*(?:N(?:\.?\s*[°º]|ro\.?|o\.)\s*)?(" + ART_NUM + "(?:" + ART_CONN + ART_NUM + ")*)", "giu")
ART_TOK_RE = jsre(r"(\d{1,4})(?:-([A-Za-z])(?![\p{L}]))?(?:\.?\s?[°º])?(?:\.\d{1,3})*", "gu")
TP_RE = jsre(B0 + r"art[ií]culo\s+([IVXL]{1,6})\s+del\s+T[ií]tulo\s+Preliminar" + B1, "giu")
ROMAN_OK = re.compile(r"X{0,2}(?:IX|IV|V?I{0,3})")

CTX_SKIP = jsre(
    r"\(\s*Texto\s+(?:seg[uú]n|modificado|incorporado)|" + B0 + r"(?:anterior\s+Ley|texto\s+anterior|de\s+acuerdo\s+al\s+derogado)" + B1,
    "iu",
)
CTX_NEW = jsre(
    B0
    + r"(?:incorp[oó]r(?:a|an|ase|anse|ese|ense|ar|ó)|adici[oó]n(?:a|an|ase|anse|ese|ar|ó)|agr[eé]g(?:a|an|ase|anse|uese|ar|ó)|insert(?:a|an|ase|ese|ar|ó)|der[oó]g(?:a|an|ase|anse|uese|uense|ar|ó))"
    + B1,
    "iu",
)
PREFIX_RE = jsre(
    r"^[\s,]*(?:(?:y\s+\d+[\w.-]*|numerales?\s+[\d.]+\)?|incisos?\s+[\w.]+\)?|literal(?:es)?\s+[a-zñ]\)?|p[aá]rrafos?(?:\s+[\d.]+)?|primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|quint[oa]|[uú]ltimo)[\s,]*)*",
    "iu",
)
DE_RE = jsre(r"^(?:de\s+(?:la|las|los)\s+|del\s+|de\s+)", "iu")
SELF_RE = jsre(
    r"^(?:de(?:l|\s+la)?\s+presente\s+(?:ley|c[oó]digo|reglamento|texto|decreto|norma|proyecto|dispositivo|ordenanza|resoluci[oó]n|t[ií]tulo|cap[ií]tulo)|de\s+(?:esta|la\s+presente)\s+(?:ley|norma|ordenanza|constituci[oó]n)|de\s+este\s+(?:c[oó]digo|reglamento|decreto|t[ií]tulo|cap[ií]tulo|proyecto|dispositivo))"
    + B1,
    "iu",
)
EXTERNAL_RE = jsre(
    r"^(?:de\s+(?:la|las|los|este|esta|su)\s+|del\s+|de\s+|al\s+|a\s+la\s+)?(?:Ley\s+(?:N(?:\.?\s*[°º]|ro\.?|o\.|\.)?\s*\d|Org[aá]nica|General|Marco|de|del|que|para|sobre|\d)|Decreto|D\.?\s?(?:S|L|U|Leg)\.?\s*(?:N|\d)|C[oó]digo|Resoluci[oó]n|R\.?\s?M\.?\s*(?:N|\d)|Ordenanza|Reglamento|Pacto|Convenci[oó]n|Convenio|Tratado|Estatuto|Texto\s+[UÚ]nico|TUO|Proyecto\s+de\s+Ley|Acuerdo|Directiva|Constituci[oó]n|Anexo|referid[oa]|citad[oa]|mencionad[oa]|Carta|ley\s+de\s+la\s+materia|norma"
    + B1
    + ")",
    "iu",
)
WIDE_EXT_RE = jsre(r"\b(?:Ley\s+N|Decreto\s+(?:Legislativo|Supremo|Ley|de\s+Urgencia)|C[oó]digo\s+|Reglamento\s+de|Texto\s+[UÚ]nico)", "iu")
C1979_RE = jsre(r"^\s*(?:Pol[ií]tica\s+)?(?:del\s+Per[uú]\s+)?de\s+19(?:79|33)\b", "iu")
REPEAL_CTX = jsre(
    B0
    + r"(?:derogad[oa]s?|der[oó]g(?:a|ase|uese|uense|ó)|abrogad[oa]s?|reemplazad[oa]s?|sustituid[oa]s?|anterior|antigu[oa]|hasta\s+la\s+entrada\s+en\s+vigencia|vigente\s+hasta)"
    + B1,
    "iu",
)
AGENCY_CTX = jsre(
    B0
    + r"(?:ex|antes|antigu[oa]|anterior(?:mente)?|extint[oa]|extinguid[oa]|hoy|reemplaz\p{L}*|sustitu\p{L}*|fusi[oó]n|fusionad[oa]|absorb\p{L}*|absorci[oó]n|desactivad[oa]|transferid[oa]s?)"
    + B1,
    "iu",
)
REGLAMENTO_RE = jsre(r"reglamento", "iu")
BLOCKER_RE = jsre(r"\b(?:Decreto|Resoluci[oó]n|Ordenanza|Directiva|Acuerdo|Convenio|Tratado|Proyecto)\b", "iu")
CLAUSE_SPLIT = jsre(r"[;\n]|\.\s", "u")
QUOTE_OPEN_LINE = jsre(r'^[\s>*_#]*[“"«]', "u")
QUOTE_TAIL = jsre(r'[“"«]\s*$', "u")
PLURAL_RE = jsre(r"s\.?$", "i")
TAIL_CUT = re.compile(r"[;\n]")
WS_ANY = jsre(r"\s", "u")
AGENCY_ACRO = jsre(r"^[A-ZÑ]{3,}s?$", "u")


# ---------------------------------------------------------------------------
# Structure (web/lint.js: matchHeading, quoteBalance, parseStructure).
# ---------------------------------------------------------------------------


def match_heading(line: str) -> dict | None:
    m = HDR_NUM_RE.search(line)
    if m:
        num = re.sub(r"^0+(?=[0-9])", "", m[3])
        plain = not m[4] and not m[5]
        if m[4]:
            num += f"-{m[4].upper()}"
        elif m[5]:
            num += f"-{fold(m[5]).upper()}"
        return {"num": num, "int": int(num) if plain else None, "quoted": bool(m[1]), "idx": m[0].index(m[2])}
    m = HDR_WORD_RE.search(line)
    if not m:
        return None
    idx = m[0].index(m[2])
    w = _WS_RUN.sub(" ", fold(m[3]).upper())
    if w in ORDINALS:
        return {"num": str(ORDINALS[w]), "int": ORDINALS[w], "quoted": bool(m[1]), "idx": idx}
    if w == "UNICO":
        return {"num": "UNICO", "int": None, "quoted": bool(m[1]), "idx": idx}
    r = m[3].upper()
    if ROMAN_OK.fullmatch(r):
        return {"num": f"TP-{r}", "int": None, "quoted": bool(m[1]), "idx": idx}
    return None


def quote_balance(s: str) -> tuple[int, int]:
    curly = straight = 0
    for ch in s:
        if ch in "“«":
            curly += 1
        elif ch in "”»":
            curly -= 1
        elif ch == '"':
            straight += 1
    return curly, straight


def parse_structure(text: str) -> dict:
    lines: list[dict] = []
    pos = 0
    while pos <= len(text):
        nl = text.find("\n", pos)
        if nl == -1:
            nl = len(text)
        lines.append({"start": pos, "end": nl, "s": text[pos:nl]})
        pos = nl + 1
    formula = -1
    expos: list[int] = []
    heads: list[dict] = []
    quote_spans: list[tuple[int, int]] = []
    in_quote = False
    quote_start = 0
    for ln in lines:
        trimmed = js_trim(ln["s"])
        if not trimmed:
            continue
        if formula < 0 and FORMULA_RE.search(trimmed):
            formula = ln["start"]
        if EXPO_RE.search(trimmed):
            expos.append(ln["start"])
        quoted_line = in_quote
        if not in_quote and QUOTE_OPEN_LINE.search(ln["s"]):
            quoted_line = True
            curly, straight = quote_balance(ln["s"])
            if curly > 0 or (curly == 0 and straight % 2 == 1):
                in_quote = True
                quote_start = ln["start"]
            else:
                quote_spans.append((ln["start"], ln["end"]))
        elif in_quote:
            curly, straight = quote_balance(ln["s"])
            if curly < 0 or straight % 2 == 1:
                in_quote = False
                quote_spans.append((quote_start, ln["end"]))
        h = match_heading(ln["s"])
        if h:
            heads.append({
                "num": h["num"],
                "int": h["int"],
                "start": ln["start"] + h["idx"],
                "line_start": ln["start"],
                "line_end": ln["end"],
                "quoted": quoted_line or h["quoted"],
            })
    if in_quote:
        quote_spans.append((quote_start, len(text)))

    rs, re_ = 0, len(text)
    if formula >= 0:
        rs = formula
        after = next((p for p in expos if p > formula), None)
        if after is not None:
            re_ = after
    elif expos and expos[0] > 0 and any(not h["quoted"] and h["start"] < expos[0] for h in heads):
        re_ = expos[0]
    bill_heads = [h for h in heads if not h["quoted"] and rs <= h["start"] < re_]
    ints = [h["int"] for h in bill_heads if h["int"] is not None]
    min_int = min(ints) if ints else 0
    max_int = max(ints) if ints else 0
    return {
        "lines": lines,
        "heads": heads,
        "bill_heads": bill_heads,
        "region": (rs, re_),
        "has_markers": formula >= 0 or len(expos) > 0,
        "first_expo": expos[0] if expos else -1,
        "quote_spans": quote_spans,
        "min_int": min_int,
        "max_int": max_int,
        "excerpt": min_int > 1,
        "head_set": {h["num"] for h in bill_heads},
        "head_starts": {h["start"] for h in heads},
    }


def in_spans(spans, p: int) -> bool:
    return any(s <= p < e for s, e in spans)


def in_region(doc: dict, p: int) -> bool:
    return doc["region"][0] <= p < doc["region"][1]


def section_of(doc: dict, p: int) -> str:
    if not doc["has_markers"]:
        return ""
    if in_region(doc, p):
        return "en la fórmula legal"
    if doc["first_expo"] >= 0 and p >= doc["first_expo"]:
        return "en la exposición de motivos"
    return ""


# ---------------------------------------------------------------------------
# Findings (web/lint.js: add, addLive and checks 1-6).
# ---------------------------------------------------------------------------

CHECKS = ["", "Remisiones", "Normas derogadas", "Entidades", "Integridad interna", "Aritmética y tramos", "Riesgo legislativo", "Tribunal Constitucional"]
FAMILIES = ["", "citations", "repealed_norms", "stale_agencies", "structure", "arithmetic", "legislative_risk", "constitutional_court"]
SEV_RANK = {"alta": 0, "media": 1, "ok": 2}
LEVEL = {"alta": "critical", "media": "warning", "ok": "live"}


def cat_of(check: int, sev: str) -> str:
    if sev == "ok":
        return "vivas"
    if check <= 2 or check == 7:
        return "citas"
    if check == 3:
        return "entidades"
    return "estructura"


def art_label(num: str) -> str:
    if num.startswith("TP-"):
        return f"art. {num[3:]} del Título Preliminar"
    if num == "UNICO":
        return "artículo único"
    return f"art. {num}"


def law_link(law: dict) -> list[dict]:
    return [{"label": f"{law['short']} en el SPIJ", "url": law["url"]}] if law["url"] else []


_FEM_RE = jsre(r"^(?:Constituci|Ley\b|Resoluci|Ordenanza|Directiva)", "iu")


def de_n(t: str) -> str:
    return f"de la {t}" if _FEM_RE.search(t) else f"del {t}"


def en_n(t: str) -> str:
    return f"en la {t}" if _FEM_RE.search(t) else f"en el {t}"


class Ctx:
    def __init__(self, text: str, index: Index):
        self.text = text
        self.index = index
        self.findings: list[dict] = []
        self.live: dict[str, dict] = {}
        self.internal: list[dict] = []
        self.covered: list[tuple[int, int]] = []
        self.unverifiable: list[dict] = []
        self.cited_tc: list[dict] = []
        self.outside = 0
        self.citations = 0
        self.seq = 0

    def add(self, f: dict) -> dict:
        self.seq += 1
        item = {"links": [], "explain": "", "fix": "", "occ": 1, "law_id": None, "article": None, **f, "id": str(self.seq)}
        item["spans"] = item.get("spans") or [[item["start"], item["end"]]]
        item["cat"] = cat_of(item["check"], item["sev"])
        self.findings.append(item)
        return item

    def add_live(self, key: str, f: dict) -> None:
        prev = self.live.get(key)
        if prev:
            prev["spans"].append([f["start"], f["end"]])
            prev["occ"] += 1
            return
        self.live[key] = self.add({**f, "sev": "ok"})


def clause_ctx(text: str, s: int, e: int, n: int) -> str:
    before = CLAUSE_SPLIT.split(text[max(0, s - n) : s])[-1]
    after = CLAUSE_SPLIT.split(text[e : e + n])[0]
    return f"{before} {after}"


def eval_ref(law: dict, num: str) -> str:
    if law["status"] == "repealed":
        return "lawRepealed"
    if num in law["repealed"]:
        return "repealed"
    if num in law["arts"]:
        return "ok"
    if num.startswith("TP-"):
        return "missing" if law["tp_max"] and roman_val(num[3:]) > roman_val(law["tp_max"]) else "unverifiable"
    if not law["complete"]:
        return "unverifiable"
    if re.fullmatch(r"[0-9]+", num):
        return "missing"
    return "missing" if parse_int(num) > law["max_num"] else "unregistered"


def resolve_tail(ctx: Ctx, tail: str, abs_: int) -> dict:
    pm = PREFIX_RE.search(tail)
    off = len(pm[0]) if pm else 0
    rest = tail[off:]
    self_m = SELF_RE.search(rest)
    if self_m:
        return {"kind": "self", "len": off + len(self_m[0])}
    if DE_RE.search(rest):
        near = tail[:95]
        best = None
        for law in ctx.index.laws:
            for rx in law_res(law):
                m = rx.search(near)
                if not m or m.start() >= 60 or m.start() < off:
                    continue
                if not best or m.start() < best["index"] or (m.start() == best["index"] and len(m[0]) > best["len"]):
                    best = {"law": law, "index": m.start(), "len": len(m[0]), "text": m[0]}
        if best:
            between = near[off : best["index"]]
            after = tail[best["index"] + best["len"] : best["index"] + best["len"] + 40]
            blocked = (
                (REGLAMENTO_RE.search(between) and not REGLAMENTO_RE.search(best["text"]))
                or BLOCKER_RE.search(between)
                or (best["law"]["id"] == "CON-1993" and C1979_RE.search(after))
            )
            if blocked:
                return {"kind": "external"}
            return {"kind": "law", "law": best["law"], "m_start": abs_ + best["index"], "m_end": abs_ + best["index"] + best["len"]}
    if EXTERNAL_RE.search(rest):
        return {"kind": "external"}
    return {"kind": "bare"}


def report_law_ref(ctx: Ctx, law: dict, num: str, status: str, span: tuple[int, int], is_new: bool) -> None:
    al = art_label(num)
    start, end = span
    target = {"law_id": law["id"], "article": num}
    ctx.cited_tc.append({"lawId": law["id"], "art": num, "start": start, "end": end})
    if status == "ok":
        ctx.add_live(f"{law['id']}|{num}", {
            "check": 1, "kind": "liveRef", "start": start, "end": end, **target,
            "badge": "Viva · Referencia confirmada",
            "title": f"{cap(al)} {de_n(law['title'])}",
            "explain": f"Existe y está vigente en el texto consolidado del SPIJ (snapshot del {ctx.index.snap_short()}).",
            "links": law_link(law),
        })
        return
    if is_new and status != "lawRepealed":
        return
    if status == "unverifiable":
        ctx.unverifiable.append({"label": f"{al} {de_n(law['short'])}", "start": start, "end": end, **target})
        return
    if status == "missing":
        tp = num.startswith("TP-")
        explain = (
            f"El Título Preliminar de esta norma llega hasta el art. {law['tp_max']}."
            if tp
            else f"El texto consolidado vigente del SPIJ termina en el art. {law['max_num']}: ninguna disposición lleva el número {num}."
        )
        if law["id"] == "CON-1993" and not tp:
            explain += " Las remisiones por encima del art. 206 suelen arrastrar la numeración de la Constitución de 1979, que tenía 307 artículos."
        ctx.add({
            "check": 1, "sev": "alta", "kind": "missingArt", "start": start, "end": end, **target,
            "badge": "Alta · Artículo inexistente",
            "title": f"El {al} no existe {en_n(law['title'])}",
            "explain": explain,
            "fix": "Actualiza la remisión al artículo que hoy regula la materia en el texto vigente o corrige el número citado.",
            "links": law_link(law),
        })
        return
    if status == "repealed":
        ctx.add({
            "check": 1, "sev": "alta", "kind": "repealedArt", "start": start, "end": end, **target,
            "badge": "Alta · Remisión a artículo derogado",
            "title": f"El {al} {de_n(law['title'])} está derogado",
            "explain": "El SPIJ registra ese artículo como derogado: la remisión ya no tiene contenido normativo vigente.",
            "fix": "Remite a la disposición vigente que regula la materia o suprime la remisión.",
            "links": law_link(law),
        })
        return
    if status == "lawRepealed":
        ctx.add({
            "check": 1, "sev": "alta", "kind": "repealedLawRef", "start": start, "end": end, **target,
            "badge": "Alta · Remisión a norma derogada",
            "title": f"Remite al {al} {de_n(law['title'])}, una norma derogada",
            "explain": f"La norma fue derogada. Hoy rige: {law['replaced_by']}." if law["replaced_by"] else "El SPIJ registra la norma como derogada.",
            "fix": "Cita la norma vigente que la reemplazó y verifica el artículo equivalente.",
            "links": law_link(law),
        })
        return
    ctx.add({
        "check": 1, "sev": "media", "kind": "unregisteredArt", "start": start, "end": end, **target,
        "badge": "Media · Artículo no registrado",
        "title": f"El {al} no figura {en_n(law['title'])}",
        "explain": f"El snapshot del SPIJ registra el articulado del 1 al {law['max_num']}, pero no un {al}. Puede ser un artículo incorporado después del {ctx.index.snap_short()} o un error de número.",
        "fix": "Confirma en el SPIJ que el artículo exista antes de citarlo.",
        "links": law_link(law),
    })


def cut_tail(text: str, end: int) -> str:
    tail = text[end : end + 115]
    m = TAIL_CUT.search(tail)
    return tail[: m.start()] if m else tail


def check_citations(ctx: Ctx, doc: dict) -> None:
    text = ctx.text
    for m in ART_RE.finditer(text):
        start = m.start()
        if start in doc["head_starts"]:
            continue
        before = text[max(0, start - 55) : start]
        if CTX_SKIP.search(before) or QUOTE_TAIL.search(before):
            continue
        is_new = bool(CTX_NEW.search(text[max(0, start - 45) : start]))
        plural = bool(PLURAL_RE.search(m[1]))
        list_at = m.start(2)
        toks = []
        for t in ART_TOK_RE.finditer(m[2]):
            num = f"{int(t[1])}-{t[2].upper()}" if t[2] else str(int(t[1]))
            toks.append({"num": num, "s": list_at + t.start(), "e": list_at + t.end()})
            if not plural:
                break
        if not toks:
            continue
        end = m.end()
        tail = cut_tail(text, end)
        ctx.citations += len(toks)
        res = resolve_tail(ctx, tail, end)
        if res["kind"] == "external":
            ctx.outside += len(toks)
            continue
        if res["kind"] == "law":
            if res["law"]["status"] == "repealed":
                ctx.covered.append((res["m_start"], res["m_end"]))
            for t in toks:
                span = (start, res["m_end"]) if len(toks) == 1 else (t["s"], t["e"])
                report_law_ref(ctx, res["law"], t["num"], eval_ref(res["law"], t["num"]), span, is_new)
            continue
        if res["kind"] == "bare" and WIDE_EXT_RE.search(text[end : end + 140]):
            ctx.outside += len(toks)
            continue
        ctx.internal.append({"kind": res["kind"], "toks": toks, "start": start, "end": end + res["len"] if res["kind"] == "self" else end, "is_new": is_new})
    for m in TP_RE.finditer(text):
        roman = m[1].upper()
        if not ROMAN_OK.fullmatch(roman):
            continue
        start, end = m.start(), m.end()
        ctx.citations += 1
        res = resolve_tail(ctx, cut_tail(text, end), end)
        if res["kind"] != "law":
            if res["kind"] == "external":
                ctx.outside += 1
            continue
        num = f"TP-{roman}"
        is_new = bool(CTX_NEW.search(text[max(0, start - 45) : start]))
        report_law_ref(ctx, res["law"], num, eval_ref(res["law"], num), (start, res["m_end"]), is_new)


def check_repealed(ctx: Ctx) -> None:
    text = ctx.text
    n = 0
    for rl in ctx.index.repealed:
        for m in rl["re"].finditer(text):
            if n >= 40:
                return
            s, e = m.start(), m.end()
            if e == s or any(s < b and a < e for a, b in ctx.covered):
                continue
            if REPEAL_CTX.search(clause_ctx(text, s, e, 55)):
                continue
            n += 1
            links = []
            if rl["url"]:
                links.append({"label": "Norma derogada en el SPIJ", "url": rl["url"]})
            if rl["new_url"]:
                links.append({"label": "Norma vigente en el SPIJ", "url": rl["new_url"]})
            ctx.add({
                "check": 2, "sev": "alta", "kind": "repealedLaw", "start": s, "end": e, "law_id": rl["id"] or None,
                "badge": "Alta · Norma derogada",
                "title": f"{rl['label']}: norma derogada citada como vigente",
                "explain": f"Esa norma está derogada. Hoy rige: {rl['replaced_by']}." if rl["replaced_by"] else "Esa norma está derogada.",
                "fix": (
                    f"Sustituye la referencia por {rl['replaced_by']} y verifica la numeración del artículo citado."
                    if rl["replaced_by"]
                    else "Sustituye la referencia por la norma vigente."
                ),
                "links": links,
            })


def check_agencies(ctx: Ctx) -> None:
    text = ctx.text
    n = 0
    for ag in ctx.index.agencies:
        for m in ag["re"].finditer(text):
            hit = m[0]
            if not hit or (not WS_ANY.search(hit) and not AGENCY_ACRO.search(hit)):
                continue
            s, e = m.start(), m.start() + len(hit)
            if AGENCY_CTX.search(clause_ctx(text, s, e, 40)):
                continue
            if n >= 40:
                return
            n += 1
            ctx.add({
                "check": 3, "sev": "media", "kind": "staleAgency", "start": s, "end": e,
                "badge": "Media · Entidad extinta o renombrada",
                "title": f"«{_WS_RUN.sub(' ', hit)}» ya no existe con ese nombre",
                "explain": f"{ag['note'] + ' ' if ag['note'] else ''}Entidad vigente: {ag['current']}.",
                "fix": f"Reemplaza la mención por {ag['current']} o precisa que se trata de una referencia histórica.",
                "links": [{"label": "Norma vigente en el SPIJ", "url": ag["url"]}] if ag["url"] else [],
            })


PAREN_SEP = set(" \t\u00a0,;:\"“«[")


def is_enum_ch(c: str) -> bool:
    return ("0" <= c <= "9") or ("a" <= c <= "z") or ("A" <= c <= "Z") or c in "ñÑ."


def paren_issue(s: str) -> dict | None:
    depth = 0
    after_sep = True
    tok = 0
    opens: list[int] = []
    for i, c in enumerate(s):
        if c == "(":
            depth += 1
            opens.append(i)
            after_sep = True
            tok = 0
        elif c == ")":
            if depth == 0:
                if after_sep and 1 <= tok <= 7:
                    after_sep = False
                    tok = 0
                else:
                    return {"pos": i, "open": False}
            else:
                depth -= 1
                opens.pop()
                after_sep = False
                tok = 0
        elif c in PAREN_SEP:
            after_sep = True
            tok = 0
        elif after_sep and is_enum_ch(c):
            tok += 1
        else:
            after_sep = False
            tok = 0
    return {"pos": opens[-1], "open": True} if depth > 0 else None


def head_span(h: dict) -> list[int]:
    return [h["start"], min(h["line_end"], h["start"] + 90)]


def check_structure(ctx: Ctx, doc: dict) -> None:
    text = ctx.text
    by_num: dict[str, list[dict]] = {}
    for h in doc["bill_heads"]:
        by_num.setdefault(h["num"], []).append(h)
    for num, arr in by_num.items():
        if len(arr) < 2:
            continue
        s, e = head_span(arr[1])
        ctx.add({
            "check": 4, "sev": "alta", "kind": "duplicateArt", "start": s, "end": e, "article": num,
            "spans": [head_span(h) for h in arr],
            "badge": "Alta · Artículo duplicado",
            "title": f"El {art_label(num)} aparece {len(arr)} veces",
            "explain": "Dos encabezados con el mismo número hacen ambigua cualquier remisión a ese artículo y desordenan la numeración siguiente.",
            "fix": "Renumera el articulado de forma correlativa y actualiza las remisiones internas.",
        })

    full = not doc["excerpt"] and len(doc["bill_heads"]) >= 2
    if full:
        ints = sorted(dict.fromkeys(h["int"] for h in doc["bill_heads"] if h["int"] is not None))
        gaps = 0
        i = 0
        while i + 1 < len(ints) and gaps < 10:
            a, b = ints[i], ints[i + 1]
            i += 1
            if b - a < 2:
                continue
            gaps += 1
            h = next(x for x in doc["bill_heads"] if x["int"] == b)
            s, e = head_span(h)
            missing = f"falta el {a + 1}" if b - a == 2 else f"faltan del {a + 1} al {b - 1}"
            ctx.add({
                "check": 4, "sev": "media", "kind": "skippedArt", "start": s, "end": e, "article": str(a + 1),
                "badge": "Media · Salto de numeración",
                "title": f"Del artículo {a} se pasa al {b} ({missing})",
                "explain": "La numeración no es correlativa. Si un artículo se suprimió en comisión conviene dejar constancia; si no, las remisiones posteriores pueden apuntar al artículo equivocado.",
                "fix": "Renumera el articulado de forma correlativa.",
            })

        for r in ctx.internal:
            if in_spans(doc["quote_spans"], r["start"]):
                continue
            if r["kind"] == "bare" and not in_region(doc, r["start"]):
                continue
            for t in r["toks"]:
                s, e = (r["start"], r["end"]) if len(r["toks"]) == 1 else (t["s"], t["e"])
                if t["num"] in doc["head_set"]:
                    if r["kind"] == "self":
                        ctx.add_live(f"self|{t['num']}", {
                            "check": 4, "kind": "liveSelf", "start": s, "end": e, "article": t["num"],
                            "badge": "Viva · Remisión interna",
                            "title": f"{cap(art_label(t['num']))} del propio texto",
                            "explain": "El artículo citado existe en el articulado pegado.",
                        })
                    continue
                if r["is_new"]:
                    continue
                if r["kind"] == "self":
                    ctx.add({
                        "check": 4, "sev": "alta", "kind": "brokenSelfRef", "start": s, "end": e, "article": t["num"],
                        "badge": "Alta · Remisión interna rota",
                        "title": f"Remite al {art_label(t['num'])} de la presente ley, que no existe",
                        "explain": f"El articulado pegado tiene {n_word(len(doc['bill_heads']), 'artículo', 'artículos')} y termina en el art. {doc['max_int']}.",
                        "fix": "Corrige el número de la remisión o incorpora el artículo que falta.",
                    })
                elif re.fullmatch(r"[0-9]+", t["num"]) and int(t["num"]) > doc["max_int"]:
                    ctx.add({
                        "check": 4, "sev": "media", "kind": "dubiousSelfRef", "start": s, "end": e, "article": t["num"],
                        "badge": "Media · Remisión interna dudosa",
                        "title": f"Remite al {art_label(t['num'])} sin indicar norma, y el texto termina en el art. {doc['max_int']}",
                        "explain": "Sin una norma identificada, la remisión se entiende hecha al propio texto, que no tiene ese artículo.",
                        "fix": "Indica la norma de destino (por ejemplo, «de la Ley N.° …») o corrige el número.",
                    })

    pn = 0
    for ln in doc["lines"]:
        if pn >= 20:
            break
        if "(" not in ln["s"] and ")" not in ln["s"]:
            continue
        p = paren_issue(ln["s"])
        if not p:
            continue
        pn += 1
        at = ln["start"] + p["pos"]
        ctx.add({
            "check": 4, "sev": "media", "kind": "unbalancedParen", "start": at, "end": at + 1,
            "badge": "Media · Paréntesis sin cerrar" if p["open"] else "Media · Paréntesis sin abrir",
            "title": "Se abre un paréntesis que no se cierra en el mismo párrafo" if p["open"] else "Se cierra un paréntesis que nunca se abrió",
            "explain": "Los marcadores de lista como a), I) o 1.1) se ignoran. Un paréntesis desbalanceado suele delatar texto cortado o una remisión incompleta.",
            "fix": "Cierra el paréntesis o elimina la apertura sobrante." if p["open"] else "Elimina el cierre sobrante o agrega la apertura que falta.",
        })

    stack: list[int] = []
    straight = -1
    q_issues: list[dict] = []
    for i, c in enumerate(text):
        if c in "“«":
            stack.append(i)
        elif c in "”»":
            if stack:
                stack.pop()
            else:
                q_issues.append({"pos": i, "open": False})
        elif c == '"':
            straight = i if straight < 0 else -1
    q_issues.extend({"pos": p, "open": True} for p in stack)
    if straight >= 0:
        q_issues.append({"pos": straight, "open": True})
    q_issues.sort(key=lambda q: q["pos"])
    for q in q_issues[:6]:
        ctx.add({
            "check": 4, "sev": "media", "kind": "unbalancedQuote", "start": q["pos"], "end": q["pos"] + 1,
            "badge": "Media · Comillas sin cerrar" if q["open"] else "Media · Comillas sin abrir",
            "title": "Se abren comillas que no se cierran" if q["open"] else "Se cierran comillas que nunca se abrieron",
            "explain": "En una modificación legal, las comillas delimitan el texto nuevo: si quedan abiertas, no se sabe dónde termina la norma modificada.",
            "fix": "Cierra las comillas al final del texto citado." if q["open"] else "Elimina el cierre sobrante o agrega la apertura que falta.",
        })


# check 5: arithmetic contradictions and overlapping brackets (after PeLaw.Logic)

NUMW = r"\d+(?:[.,]\d+)?|una?|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte|cincuenta|cien"
WORDNUM = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
           "ocho": 8, "nueve": 9, "diez": 10, "quince": 15, "veinte": 20, "cincuenta": 50, "cien": 100}
UIT_SRC = r"(?:UIT|Unidad(?:es)?\s+Impositivas?\s+Tributarias?)"
MODAL = r"(?:(?:puede|podr[aá]|debe|deber[aá])\s+(?:ser\s+)?|(?:es|ser[aá]|ser)\s+)?"
PAREN_NUM = r"(?:\(\s*\d+(?:[.,]\d+)?\s*\)\s*)?"
FLOOR_RE = jsre(
    B0 + r"(?:(?:no|ni)\s+" + MODAL + r"|en\s+ning[uú]n\s+caso\s+" + MODAL + r"|nunca\s+" + MODAL
    + r")(?:menor|inferior)(?:es)?\s+(?:de|a)\s+(?:la\s+suma\s+de\s+)?(" + NUMW + r")\s*" + PAREN_NUM + UIT_SRC + B1
    + "|" + B0 + r"(?:como\s+)?m[ií]nim[oa]\s+(?:de\s+)?(" + NUMW + r")\s*" + PAREN_NUM + UIT_SRC + B1,
    "giu",
)
CEIL_RE = jsre(
    B0 + r"(?:(?:no|ni)\s+" + MODAL
    + r"(?:mayor|superior)(?:es)?\s+(?:del?|al?)\s+|(?:no\s+(?:puede|podr[aá])\s+)?(?:exceder|superar)\s+(?:del?\s+|el\s+)?|como\s+m[aá]ximo\s+(?:el\s+)?|hasta\s+un\s+m[aá]ximo\s+del?\s+)(\d+(?:[.,]\d+)?)\s*(?:%|por\s+ciento)",
    "giu",
)
BASE_NOUN_RE = jsre(r"^[^.;\n]{0,60}?(?:monto|oferta|contrato|valor|importe|ingresos|ventas|precio)", "iu")
CONTRATOS_MENORES = jsre(r"contratos?\s+menores", "iu")


def word_num(s: str) -> float:
    k = fold(s)
    return WORDNUM[k] if k in WORDNUM else parse_float(k.replace(",", ".", 1))


def penalty_check(ctx: Ctx, block: str, base: int) -> None:
    floors = []
    for m in FLOOR_RE.finditer(block):
        v = word_num(m[1] if m[1] is not None else m[2])
        if v > 0:
            floors.append({"v": v, "s": base + m.start(), "e": base + m.end()})
    if not floors:
        return
    floor = floors[0]
    for f in floors[1:]:
        if f["v"] > floor["v"]:
            floor = f
    F = floor["v"]
    L = 8 if CONTRATOS_MENORES.search(block) else 0
    seen: set[float] = set()
    for m in CEIL_RE.finditer(block):
        p = parse_float(m[1].replace(",", ".", 1))
        if not (p > 0 and p < 100) or p in seen:
            continue
        after = block[m.end() : m.end() + 90]
        if not BASE_NOUN_RE.search(after):
            continue
        seen.add(p)
        U = (100 * F) / p
        if U <= L:
            continue
        ex = (L + U) / 2 if L > 0 else U / 2
        s = base + m.start()
        title = (
            f"Multa imposible para montos de más de {decf(L)} UIT y menos de {decf(U)} UIT"
            if L > 0
            else f"Multa imposible para montos menores a {decf(U)} UIT"
        )
        menores = " Se excluyen los contratos menores (hasta 8 UIT), donde la norma permite bajar del piso." if L > 0 else ""
        ctx.add({
            "check": 5, "sev": "alta", "kind": "impossibleRange", "start": s, "end": s + len(m[0]),
            "spans": [[s, s + len(m[0])], [floor["s"], floor["e"]]],
            "badge": "Alta · Rango imposible",
            "title": title,
            "explain": (
                f"El tope de {decf(p)} % no alcanza el piso de {decf(F)} UIT cuando el monto base es menor que {decf(U)} UIT. "
                f"Con {decf(ex)} UIT, el tope es {decf((ex * p) / 100)} UIT y el piso {decf(F)} UIT: ninguna multa cumple ambas reglas."
                f"{menores} Comprobación aritmética determinista, en la línea de los teoremas PeLaw.Logic de leyes-pe."
            ),
            "fix": "Declara qué límite prevalece cuando chocan o fija un piso proporcional al monto.",
        })


AMT = r"(\d{1,3}(?:[.,\u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?:\s*(mil(?:l[oó]n|lones)?)(?![\p{L}]))?"
UNIT = (
    r"(?:\s*(?:de\s+)?(conexiones|UIT|%|por\s+ciento|soles|hect[aá]reas|toneladas|TM|habitantes|usuarios|trabajadores|metros|km|d[ií]as|meses|a[nñ]os|horas)"
    + B1 + ")?"
)
CUR = r"(S\/\s*)?"
INT_A = jsre(B0 + r"de\s+" + CUR + AMT + UNIT + r"\s+(?:a|hasta)\s+" + CUR + AMT + UNIT, "giu")
INT_D = jsre(B0 + r"entre\s+" + CUR + AMT + UNIT + r"\s+y\s+" + CUR + AMT + UNIT, "giu")
INT_B = jsre(B0 + r"hasta\s+" + CUR + AMT + UNIT, "giu")
INT_C = jsre(B0 + r"(?:m[aá]s\s+de|mayor(?:es)?\s+(?:a|de)|superior(?:es)?\s+a)\s+" + CUR + AMT + UNIT, "giu")
INT_E = jsre(B0 + r"menos\s+de\s+" + CUR + AMT + UNIT, "giu")
TIME_UNITS = {"dias", "meses", "anos", "horas"}
MONEY_UNITS = {"uit", "%", "soles", ""}
CLASS_CUE = jsre(r"se\s+agrupan|se\s+clasifican|clasificaci[oó]n|categor[ií]a|estrato|tramo|escala|ventas|ingresos|facturaci[oó]n", "iu")
CONSEQ_CUE = jsre(r"multa|sanci[oó]n|pena\b", "iu")


def amount(raw: str, mult: str | None) -> float:
    s = re.sub("[\u00a0\u202f]", ",", str(raw))
    if re.fullmatch(r"[0-9]{1,3}([.,])[0-9]{3}(?:\1[0-9]{3})*", s):
        s = re.sub(r"[.,]", "", s)
    elif re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+\.[0-9]+", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+,[0-9]+", s):
        s = s.replace(".", "").replace(",", ".", 1)
    else:
        s = s.replace(",", ".", 1)
    v = parse_float(s)
    if mult:
        v *= 1e6 if fold(mult).startswith("mill") else 1e3
    return v


def unit_of(u: str | None, cur: str | None) -> str:
    k = _WS_RUN.sub(" ", fold(u or ""))
    if k == "por ciento":
        return "%"
    return k or ("soles" if cur else "")


def is_year(s: str | None) -> bool:
    return bool(s) and bool(re.fullmatch(r"(?:19|20)[0-9]{2}", s))


def fmt_amt(v: float) -> str:
    return "sin tope" if v == math.inf else decf(v)


def bracket_check(ctx: Ctx) -> None:
    text = ctx.text
    ivs: list[dict] = []
    taken: list[tuple[int, int]] = []

    def push(iv: dict) -> None:
        if not math.isfinite(iv["lo"]) or math.isnan(iv["hi"]) or iv["lo"] > iv["hi"]:
            return
        if any(iv["s"] < b and a < iv["e"] for a, b in taken):
            return
        taken.append((iv["s"], iv["e"]))
        ivs.append(iv)

    for rx in (INT_A, INT_D):
        for m in rx.finditer(text):
            unit = unit_of(m[8] or m[4], m[1] or m[5])
            if not unit and not m[3] and not m[7] and is_year(m[2]) and is_year(m[6]):
                continue
            disp = _WS_RUN.sub(" ", m[8] or m[4] or ("S/" if (m[1] or m[5]) else ""))
            push({"lo": amount(m[2], m[3]), "hi": amount(m[6], m[7]), "lo_inc": True, "hi_inc": True, "unit": unit,
                  "disp": disp, "s": m.start(), "e": m.end(), "raw": m[0]})
    for m in INT_B.finditer(text):
        push({"lo": 0.0, "hi": amount(m[2], m[3]), "lo_inc": True, "hi_inc": True, "unit": unit_of(m[4], m[1]),
              "disp": m[4] or "", "s": m.start(), "e": m.end(), "raw": m[0]})
    for m in INT_C.finditer(text):
        push({"lo": amount(m[2], m[3]), "hi": math.inf, "lo_inc": False, "hi_inc": False, "unit": unit_of(m[4], m[1]),
              "disp": m[4] or "", "s": m.start(), "e": m.end(), "raw": m[0]})
    for m in INT_E.finditer(text):
        push({"lo": 0.0, "hi": amount(m[2], m[3]), "lo_inc": True, "hi_inc": False, "unit": unit_of(m[4], m[1]),
              "disp": m[4] or "", "s": m.start(), "e": m.end(), "raw": m[0]})
    if len(ivs) < 2:
        return
    ivs.sort(key=lambda iv: iv["s"])
    clusters: list[list[dict]] = []
    cur: list[dict] = []
    for iv in ivs:
        prev = cur[-1] if cur else None
        if prev and iv["s"] - prev["e"] <= 240 and (not iv["unit"] or not prev["unit"] or iv["unit"] == prev["unit"]):
            cur.append(iv)
        else:
            if len(cur) > 1:
                clusters.append(cur)
            cur = [iv]
    if len(cur) > 1:
        clusters.append(cur)

    def has(iv: dict, x: float) -> bool:
        return (x > iv["lo"] or (x == iv["lo"] and iv["lo_inc"])) and (x < iv["hi"] or (x == iv["hi"] and iv["hi_inc"]))

    n = 0
    for cl in clusters:
        with_unit = next((iv for iv in cl if iv["unit"]), None)
        unit = with_unit["unit"] if with_unit else ""
        s0 = cl[0]["s"]
        lb = max(text.rfind("\n", 0, s0 + 1), text.rfind(". ", 0, s0 + 2))
        win = text[max(lb + 1, s0 - 250) : cl[-1]["e"] + 40]
        if unit in TIME_UNITS and not CLASS_CUE.search(win):
            continue
        if unit in MONEY_UNITS and CONSEQ_CUE.search(win) and not CLASS_CUE.search(win):
            continue
        u_label = f" {_WS_RUN.sub(' ', with_unit['disp'])}" if with_unit and with_unit["disp"] else ""
        for i in range(len(cl)):
            for j in range(i + 1, len(cl)):
                if n >= 8:
                    return
                a, b = cl[i], cl[j]
                lo, hi = max(a["lo"], b["lo"]), min(a["hi"], b["hi"])
                title = ""
                if lo < hi:
                    title = f"Dos tramos se superponen entre {fmt_amt(lo)} y {fmt_amt(hi)}{u_label}"
                elif lo == hi and has(a, lo) and has(b, lo):
                    title = f"{fmt_amt(lo)}{u_label} encaja en dos tramos a la vez"
                if not title:
                    continue
                n += 1
                ctx.add({
                    "check": 5, "sev": "alta", "kind": "overlappingBrackets", "start": b["s"], "end": b["e"],
                    "spans": [[a["s"], a["e"]], [b["s"], b["e"]]],
                    "badge": "Alta · Tramos superpuestos",
                    "title": title,
                    "explain": f"«{js_trim(a['raw'])}» y «{js_trim(b['raw'])}» comparten ese valor. Si el tramo decide la categoría (y el monto), el texto no dice cuál aplica en el límite.",
                    "fix": "Usa intervalos que no se toquen: «más de 40,000 hasta 100,000» o «de 40,001 a 100,000».",
                })


def check_arithmetic(ctx: Ctx, doc: dict) -> None:
    text = ctx.text
    bounds = sorted(b for b in dict.fromkeys(h["line_start"] for h in doc["heads"]) if b > 0)
    cuts = [0, *bounds, len(text)]
    for i in range(len(cuts) - 1):
        if cuts[i + 1] > cuts[i]:
            penalty_check(ctx, text[cuts[i] : cuts[i + 1]], cuts[i])
    bracket_check(ctx)


# check 6: legislative risk signals

RISK_SPEND = [
    jsre(B0 + r"iniciativa\s+de\s+gasto" + B1, "giu"),
    jsre(
        B0 + r"exon[eé]r(?:a|an|ase|anse|ese|ense|ar)?" + B1
        + r"[^.;]{0,160}?(?:restricci[oó]n(?:es)?|prohibici[oó]n(?:es)?|limitaci[oó]n(?:es)?|l[ií]mites?)" + B1
        + r"[^.;]{0,200}?(?:presupuest\p{L}*|Leyes?\s+de\s+Presupuesto)",
        "giu",
    ),
    jsre(B0 + r"sin\s+demandar\s+recursos\s+adicionales" + B1, "giu"),
]
RISK_STAFF = jsre(
    B0
    + r"(?:plazas?|remuneraci[oó]n(?:es)?|remunerativ[oa]s?|bonificaci[oó]n(?:es)?|escalas?\s+(?:salariales?|remunerativas?)|reajustes?|incrementos?\s+(?:salariales?|remunerativos?)|nombramientos?|nuevos?\s+cargos|contrataci[oó]n\s+de\s+personal|asignaci[oó]n\s+(?:econ[oó]mica|especial)|homologaci[oó]n)"
    + B1,
    "iu",
)
RISK_CONTRACT = jsre(
    B0
    + r"(?:modif[ií]c(?:a|an|ase|anse|uese|uense|ar)\p{L}*\s+(?:de\s+)?(?:los\s+|las\s+)?(?:t[eé]rminos\s+de\s+los\s+)?contratos?\s+(?:vigentes|suscritos|en\s+ejecuci[oó]n|celebrados)|adecuaci[oó]n\s+de\s+(?:los\s+)?contratos?\s+(?:vigentes|suscritos|en\s+ejecuci[oó]n)|contratos?\s+(?:vigentes|suscritos|en\s+ejecuci[oó]n|celebrados)\s+(?:se\s+adec[uú]an|deben\s+adecuarse|quedan\s+modificados|se\s+modifican|ser[aá]n\s+adecuados))"
    + B1,
    "giu",
)
CON_LINK = [{"label": "Constitución de 1993 en el SPIJ", "url": f"{SPIJ}H682678"}]


def clip(s: str, n: int) -> str:
    t = js_trim(_WS_RUN.sub(" ", s))
    return f"{t[:n].rstrip(JS_WS_CHARS)}…" if len(t) > n else t


def check_risk(ctx: Ctx, doc: dict) -> None:
    text = ctx.text
    staff = RISK_STAFF.search(text)
    if staff:
        n = 0
        for rx in RISK_SPEND:
            for m in rx.finditer(text):
                if n >= 3:
                    break
                n += 1
                where = section_of(doc, m.start())
                ctx.add({
                    "check": 6, "sev": "media", "kind": "spendingInitiative", "start": m.start(), "end": m.end(),
                    "law_id": "CON-1993", "article": "79",
                    "spans": [[m.start(), m.end()], [staff.start(), staff.end()]],
                    "badge": "Media · Iniciativa de gasto",
                    "title": "Posible iniciativa de gasto: cláusula presupuestal junto a plazas o remuneraciones",
                    "explain": (
                        f"El texto combina «{clip(m[0], 120)}»{' ' + where if where else ''} con «{staff[0]}». "
                        "Si la iniciativa es de congresistas, el art. 79 de la Constitución les prohíbe crear o aumentar gasto público, salvo en lo que se refiere a su presupuesto."
                    ),
                    "fix": "Verifica el origen de la iniciativa y el informe del MEF; suprime la exoneración o condiciona la medida a la disponibilidad presupuestal del pliego, sin demandar recursos adicionales al Tesoro Público.",
                    "links": CON_LINK,
                })
    k = 0
    for m in RISK_CONTRACT.finditer(text):
        if k >= 3:
            break
        k += 1
        where = section_of(doc, m.start())
        ctx.add({
            "check": 6, "sev": "media", "kind": "contractModification", "start": m.start(), "end": m.end(),
            "law_id": "CON-1993", "article": "62",
            "badge": "Media · Contratos vigentes",
            "title": "La norma altera contratos ya celebrados",
            "explain": (
                f"El texto dispone «{_WS_RUN.sub(' ', m[0])}»{' ' + where if where else ''}. "
                "El art. 62 de la Constitución establece que los términos contractuales no pueden ser modificados por leyes u otras disposiciones de cualquier clase."
            ),
            "fix": "Limita la medida a contratos futuros o a la renegociación voluntaria entre las partes.",
            "links": CON_LINK,
        })


def _tc_cli():
    import importlib
    import importlib.util
    cached = sys.modules.get("leyes_pe._tc_cli")
    if cached is not None:
        return cached
    try:
        return importlib.import_module("leyes_pe._tc_cli")
    except ImportError:
        pass
    src = Path(__file__).resolve().parent / "tc" / "cli_cmd.py"
    spec = importlib.util.spec_from_file_location("leyes_pe._tc_cli", src)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def check_tc(ctx: Ctx) -> None:
    for item in _tc_cli().check_tc_findings(ctx.text, ctx.index.tc, ctx.cited_tc):
        ctx.add(item)


def lint(text: str, index: Index) -> dict:
    t0 = time.perf_counter()
    ctx = Ctx(text, index)
    doc = parse_structure(text)
    if js_trim(text):
        check_citations(ctx, doc)
        check_repealed(ctx)
        check_agencies(ctx)
        check_structure(ctx, doc)
        check_arithmetic(ctx, doc)
        check_risk(ctx, doc)
        check_tc(ctx)
    ctx.findings.sort(key=lambda f: (SEV_RANK[f["sev"]], f["start"]))
    counts = {"alta": 0, "media": 0, "ok": 0}
    for f in ctx.findings:
        counts[f["sev"]] += 1
    return {
        "text": text,
        "doc": doc,
        "findings": ctx.findings,
        "unverifiable": ctx.unverifiable,
        "outside": ctx.outside,
        "citations": ctx.citations,
        "counts": counts,
        "ms": (time.perf_counter() - t0) * 1000,
    }


# ---------------------------------------------------------------------------
# Machine contract: envelopes for lint, ref, congreso and schema.
# ---------------------------------------------------------------------------

BILL_ID_RE = re.compile(r"(?<![0-9])([0-9]{5}-20[0-9]{2}-20[0-9]{2}-(?:CD|CR|S))(?![0-9A-Za-z])")


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, max(0, pos)) + 1


def snippet(text: str, s: int, e: int, pad: int = 70, max_hit: int = 180) -> dict:
    ls = 0 if s == 0 else text.rfind("\n", 0, s) + 1
    le = text.find("\n", e)
    if le == -1:
        le = len(text)
    a = max(ls, s - pad)
    b = max(e, min(le, e + pad))
    hit_end = min(e, s + max_hit)
    return {
        "pre": _WS_RUN.sub(" ", ("…" if a > ls else "") + text[a:s]),
        "hit": _WS_RUN.sub(" ", text[s:hit_end] + ("…" if hit_end < e else "")),
        "post": _WS_RUN.sub(" ", text[e:b] + ("…" if b < le else "")),
    }


def finding_json(f: dict, text: str) -> dict:
    return {
        "id": f["id"],
        "check": f["check"],
        "check_name": CHECKS[f["check"]],
        "family": FAMILIES[f["check"]],
        "category": f["cat"],
        "severity": f["sev"],
        "level": LEVEL[f["sev"]],
        "kind": f["kind"],
        "label": f["badge"],
        "title": f["title"],
        "quote": text[f["start"] : f["end"]],
        "line": line_of(text, f["start"]),
        "start": f["start"],
        "end": f["end"],
        "occurrences": f["occ"],
        "law_id": f["law_id"],
        "article": f["article"],
        "explanation": f["explain"],
        "suggestion": f["fix"],
        "links": [{"label": l["label"], "url": abs_url(u)} for l in f["links"] if (u := safe_url(l["url"]))],
        "spans": [list(s) for s in f["spans"]],
    }


def source_arg(source: dict) -> str:
    if source["kind"] == "preset":
        return f"--preset {source['preset']}"
    if source["kind"] == "stdin":
        return "-"
    p = source["path"] or ""
    return p if re.fullmatch(r"[A-Za-z0-9_./~+-]+", p) else "'" + p.replace("'", "'\\''") + "'"


def lint_next_steps(result: dict, source: dict, strict: bool, findings: list[dict], unverifiable: list[dict]) -> list[str]:
    steps: list[str] = []

    def push(cmd: str) -> None:
        if cmd not in steps:
            steps.append(cmd)

    for f in findings:
        if f["check"] == 1 and f["law_id"] and f["article"] and len(steps) < 3:
            push(f"{PROG} ref {f['law_id']} {f['article']}")
    for u in unverifiable[:2]:
        push(f"{PROG} ref {u['law_id']} {u['article']}")
    try:
        cg = load_congreso()
        flagged = {pl for x in cg["findings"] for pl in x.get("pls") or []}
        for pl in dict.fromkeys(BILL_ID_RE.findall(result["text"][:4000])):
            if pl in flagged:
                push(f"{PROG} congreso --pl {pl}")
    except CliError:
        pass
    counts = result["counts"]
    arg = source_arg(source)
    if counts["media"] and not counts["alta"] and not strict:
        push(f"{PROG} lint {arg} --strict")
    if not counts["alta"] and not counts["media"]:
        push(f"{PROG} lint {arg} --strict --json")
    if source["kind"] == "preset" and len(steps) < 4:
        others = [p["id"] for p in load_index().presets if p["id"] != source["preset"]]
        if others:
            push(f"{PROG} lint --preset {others[0]}")
    return steps


def lint_notes(result: dict, index: Index) -> list[str]:
    notes = []
    doc = result["doc"]
    if doc["excerpt"]:
        notes.append(f"Fragmento detectado: el articulado empieza en el art. {doc['min_int']}. No se evalúan saltos de numeración ni remisiones internas.")
    if result["unverifiable"]:
        labels = list(dict.fromkeys(u["label"] for u in result["unverifiable"]))
        more = f"; y {len(labels) - 6} más" if len(labels) > 6 else ""
        notes.append(f"No verificable con el índice: {'; '.join(labels[:6])}{more}. El snapshot no registra ese número; revísalo en el SPIJ.")
    if result["outside"]:
        notes.append(f"{n_word(result['outside'], 'remisión apunta', 'remisiones apuntan')} a normas fuera del índice o sin norma identificable: no se evalúan.")
    notes.append(f"Índice: {n_word(len(index.laws), 'norma', 'normas')} del SPIJ (snapshot del {index.snap_short()}).")
    return notes


def lint_envelope(result: dict, source: dict, index: Index, strict: bool) -> tuple[dict, int]:
    text = result["text"]
    counts = result["counts"]
    issues = [finding_json(f, text) for f in result["findings"] if f["sev"] != "ok"]
    live = [
        {
            "id": f["id"],
            "kind": f["kind"],
            "law_id": f["law_id"],
            "article": f["article"],
            "title": f["title"],
            "quote": text[f["start"] : f["end"]],
            "line": line_of(text, f["start"]),
            "start": f["start"],
            "end": f["end"],
            "occurrences": f["occ"],
            "links": [{"label": l["label"], "url": abs_url(u)} for l in f["links"] if (u := safe_url(l["url"]))],
        }
        for f in result["findings"]
        if f["sev"] == "ok"
    ]
    unverifiable = [
        {"label": u["label"], "law_id": u["law_id"], "article": u["article"], "quote": text[u["start"] : u["end"]],
         "line": line_of(text, u["start"]), "start": u["start"], "end": u["end"]}
        for u in result["unverifiable"]
    ]
    code = EXIT_FINDINGS if counts["alta"] or (strict and counts["media"]) else EXIT_OK
    env = {
        "ok": code == EXIT_OK,
        "command": "lint",
        "schema_version": SCHEMA_VERSION,
        "cli_version": __version__,
        "elapsed_ms": round(result["ms"], 2),
        "source": source,
        "index": index.meta(),
        "summary": {
            "critical": counts["alta"],
            "warnings": counts["media"],
            "live_citations": counts["ok"],
            "unverifiable": len(unverifiable),
            "articles_detected": len(result["doc"]["bill_heads"]),
            "citations": result["citations"],
            "out_of_index": result["outside"],
            "excerpt": result["doc"]["excerpt"],
            "strict": strict,
            "exit_code": code,
        },
        "findings": issues,
        "live_citations": live,
        "unverifiable": unverifiable,
        "notes": lint_notes(result, index),
        "nextSteps": lint_next_steps(result, source, strict, issues, unverifiable),
    }
    return env, code


# ref ----------------------------------------------------------------------

ART_PREFIX_RE = re.compile(r"^(?:art[ií]culos?|arts?\.?)\s*(?:N(?:\.?\s*[°º]|ro\.?|o\.)\s*)?", re.I)
TP_A_RE = re.compile(r"(?:TP|T\.\s?P\.|T[ií]tulo\s+Preliminar)[\s.,\-]*(?:art[ií]culo\s+)?([IVXL]{1,6})\.?", re.I)
TP_B_RE = re.compile(r"([IVXL]{1,6})\.?\s*(?:del\s+)?(?:T[ií]tulo\s+Preliminar|TP)\.?", re.I)
ROMAN_ONLY_RE = re.compile(r"([IVXL]{1,6})\.?", re.I)
NUM_SUFFIX_RE = re.compile(r"0*([0-9]{1,4})\s*[°º]?\s*(?:-?\s*([A-Za-z]))?\.?")
NUM_BIS_RE = re.compile(r"0*([0-9]{1,4})\s*[°º]?\s*-?\s*(bis|ter|qu[aá]ter)\.?", re.I)


def norm_article(q: str) -> str | None:
    s = _WS_RUN.sub(" ", js_trim(unicodedata.normalize("NFC", str(q))))
    s = js_trim(ART_PREFIX_RE.sub("", s, count=1))
    if not s:
        return None
    for rx in (TP_A_RE, TP_B_RE, ROMAN_ONLY_RE):
        m = rx.fullmatch(s)
        if m:
            roman = m[1].upper()
            return f"TP-{roman}" if ROMAN_OK.fullmatch(roman) else None
    if fold(s) == "unico":
        return "UNICO"
    m = NUM_SUFFIX_RE.fullmatch(s)
    if m:
        return f"{int(m[1])}-{m[2].upper()}" if m[2] else str(int(m[1]))
    m = NUM_BIS_RE.fullmatch(s)
    if m:
        return f"{int(m[1])}-{fold(m[2]).upper()}"
    return None


def _key(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[.,;:°º()\"“”«»']", " ", fold(s))).strip()


def _pseudo_law(rl: dict) -> dict:
    return {
        "id": rl["id"], "title": rl["label"], "short": rl["label"], "spij": "", "url": rl["url"],
        "status": "repealed", "replaced_by": rl["replaced_by"], "aliases": [], "arts": set(), "repealed": set(),
        "max_num": 0, "max_int": 0, "tp_max": "", "complete": False, "res": [], "res_src": [], "pseudo": True,
    }


def resolve_law(index: Index, query: str, article: str | None = None) -> tuple[dict, str]:
    art = norm_article(article) if article else None
    art = art or "1"
    q = js_trim(str(query))
    if not q:
        raise CliError("UNKNOWN_LAW", "empty law identifier", hint=f"try `{PROG} ref CON-1993 2`")
    rep_by_id = {rl["id"]: rl for rl in index.repealed if rl["id"]}
    up = re.sub(r"[\s_]+", "-", q.upper())
    for k in (up, re.sub(r"-+", "-", re.sub(r"[.°º]", "", up)).strip("-"), re.sub(r"[.°º]|N-", "", up).strip("-")):
        if k in index.by_id:
            return index.by_id[k], "id"
        if k in rep_by_id:
            return _pseudo_law(rep_by_id[k]), "id"

    def pick(cands: list[dict], how: str) -> tuple[dict, str] | None:
        uniq = list({c["id"]: c for c in cands}.values())
        if len(uniq) > 1:
            live = [c for c in uniq if c["status"] == "in_force"]
            uniq = live if len(live) == 1 else uniq
        if len(uniq) == 1:
            return uniq[0], how
        if len(uniq) > 1:
            raise CliError(
                "AMBIGUOUS_LAW",
                f"{q!r} matches {len(uniq)} laws: {', '.join(c['id'] for c in uniq[:8])}",
                hint="pass the canonical id",
                candidates=[c["id"] for c in uniq[:8]],
                next_steps=[f"{PROG} ref {c['id']} {art}" for c in uniq[:3]],
            )
        return None

    key = _key(q)
    by_alias = [law for law in index.laws if key in {_key(law["short"]), _key(law["title"]), _key(law["id"]), *map(_key, law["aliases"])}]
    hit = pick(by_alias, "alias")
    if hit:
        return hit
    by_pattern = [law for law in index.laws if any(rx.fullmatch(q) for rx in law_res(law))]
    by_pattern += [_pseudo_law(rl) for rl in index.repealed if rl["id"] and rl["re"].fullmatch(q) and rl["id"] not in index.by_id]
    hit = pick(by_pattern, "pattern")
    if hit:
        return hit
    names: dict[str, str] = {}
    for law in index.laws:
        for name in (law["short"], law["title"], *law["aliases"]):
            names.setdefault(_key(name), law["id"])
    close = difflib.get_close_matches(up, list(index.by_id), n=3, cutoff=0.6)
    close += [names[k] for k in difflib.get_close_matches(key, list(names), n=3, cutoff=0.6)]
    sugg = list(dict.fromkeys(close))[:5]
    raise CliError(
        "UNKNOWN_LAW",
        f"{q!r} is not in the index ({len(index.laws)} laws, snapshot {index.snap_short()})",
        hint="use a canonical id such as CON-1993, DL-295, DS-006-2026-JUS, LEY-32069, or a common name such as LPAG or Código Civil",
        suggestions=sugg,
        next_steps=[f"{PROG} ref {s} {art}" for s in sugg[:3]] or [f"{PROG} ref CON-1993 {art}"],
    )


def ref_lookup(index: Index, law_q: str, art_q: str) -> tuple[dict, int]:
    law, how = resolve_law(index, law_q, art_q)
    num = norm_article(art_q)
    if num is None:
        raise CliError(
            "INVALID_ARTICLE",
            f"cannot read {art_q!r} as an article number",
            hint="use forms like 252, Art. 252, 7-A, 7 bis, TP-I or único",
            next_steps=[f"{PROG} ref {law['id']} 1"],
        )
    raw = eval_ref(law, num)
    al = art_label(num)
    snap = index.snap_short()
    if raw == "ok":
        status, reason = "in_force", "in_index"
        explain = f"Existe y está vigente en el texto consolidado del SPIJ (snapshot del {snap})."
    elif raw == "repealed":
        status, reason = "repealed", "article_repealed"
        explain = "El SPIJ registra ese artículo como derogado: la remisión ya no tiene contenido normativo vigente."
    elif raw == "lawRepealed":
        status, reason = "repealed", "law_repealed"
        explain = f"La norma fue derogada. Hoy rige: {law['replaced_by']}." if law["replaced_by"] else "El SPIJ registra la norma como derogada."
    elif raw == "missing":
        status = "missing"
        if num.startswith("TP-"):
            reason = "beyond_preliminary_title"
            explain = f"El Título Preliminar de esta norma llega hasta el art. {law['tp_max']}."
        else:
            reason = "beyond_last_article" if parse_int(num) > law["max_num"] else "absent_from_complete_index"
            explain = f"El texto consolidado vigente del SPIJ termina en el art. {law['max_num']}: ninguna disposición lleva el número {num}."
            if law["id"] == "CON-1993":
                explain += " Las remisiones por encima del art. 206 suelen arrastrar la numeración de la Constitución de 1979, que tenía 307 artículos."
    elif raw == "unregistered":
        status, reason = "unverifiable", "unregistered_suffix"
        explain = (
            f"El snapshot del SPIJ registra el articulado del 1 al {law['max_num']}, pero no un {al}. "
            f"Puede ser un artículo incorporado después del {snap} o un error de número."
        )
    else:
        status = "unverifiable"
        if num.startswith("TP-"):
            reason = "preliminary_title_not_indexed"
            explain = "El índice no registra el Título Preliminar completo de esta norma; revísalo en el SPIJ."
        else:
            reason = "index_partial"
            explain = (
                f"El índice de {law['short']} es parcial ({fmt_int(len(law['arts']))} designaciones registradas, último art. {law['max_num']}): "
                "el snapshot no registra ese número; revísalo en el SPIJ."
            )
    code = EXIT_FINDINGS if status in ("missing", "repealed") else EXIT_OK
    steps: list[str] = []
    if status == "repealed" and reason == "law_repealed" and law["replaced_by"]:
        repl = _replacement_id(index, law["replaced_by"])
        if repl:
            steps.append(f"{PROG} ref {repl} {num}")
    if status == "missing" and reason == "beyond_last_article" and law["max_num"]:
        steps.append(f"{PROG} ref {law['id']} {law['max_num']}")
    if status == "unverifiable" and "-" in num and not num.startswith("TP-"):
        steps.append(f"{PROG} ref {law['id']} {num.split('-', 1)[0]}")
    try:
        if any(f["law"]["id"] == law["id"] for f in load_congreso()["findings"]):
            steps.append(f"{PROG} congreso --ley {law['id']}")
    except CliError:
        pass
    tc_hits: list[dict] = []
    try:
        tc_hits = _tc_cli().tc_refs_for_article(load_tc(), law["id"], num)
    except CliError:
        pass
    env = {
        "ok": code == EXIT_OK,
        "command": "ref",
        "schema_version": SCHEMA_VERSION,
        "cli_version": __version__,
        "query": {"law": law_q, "article": art_q},
        "status": status,
        "reason": reason,
        "law_id": law["id"],
        "resolved_by": how,
        "title": law["title"],
        "short": law["short"],
        "law_status": law["status"],
        "replaced_by": law["replaced_by"] or None,
        "article": num,
        "article_label": al,
        "spij_id": law["spij"] or None,
        "spij_url": law["url"] or None,
        "max_num": law["max_num"] or None,
        "index_complete": bool(law["complete"]),
        "tp_max": law["tp_max"] or None,
        "explanation": explain,
        "tc": tc_hits,
        "index": index.meta(),
        "nextSteps": steps,
    }
    return env, code


def _replacement_id(index: Index, text: str) -> str | None:
    for law in index.laws:
        if law["status"] == "in_force" and any(rx.search(text) for rx in law_res(law)):
            return law["id"]
    return None


# congreso -----------------------------------------------------------------

PL_FULL_RE = re.compile(r"0*([0-9]{1,5})-(20[0-9]{2})-(20[0-9]{2})-([A-Z]{1,2})")
PL_NUM_RE = re.compile(r"0*([0-9]{1,5})(?:-([A-Z]{1,2}))?")


@lru_cache(maxsize=1)
def load_congreso() -> dict:
    raw, origin, path = load_json(CONGRESO_FILE)
    if not isinstance(raw.get("findings"), list):
        raise CliError("DATA_CORRUPT", f"{path} has no findings list", exit_code=EXIT_DATA)
    raw["_origin"], raw["_path"] = origin, str(path)
    return raw


@lru_cache(maxsize=1)
def load_tc() -> dict:
    raw, origin, path = load_json(TC_FILE)
    if not isinstance(raw.get("rulings"), list):
        raise CliError("DATA_CORRUPT", f"{path} has no rulings list", exit_code=EXIT_DATA)
    raw["_origin"], raw["_path"] = origin, str(path)
    return raw


def tc_query(index: Index, exp: str | None, law_q: str | None, art_q: str | None) -> tuple[dict, int]:
    tc_doc = load_tc()
    law_id = None
    if law_q:
        law, _ = resolve_law(index, law_q, art_q or "1")
        law_id = law["id"]
    res = _tc_cli().tc_query_data(tc_doc, exp=exp, law_id=law_id, art=art_q)
    if "error" in res:
        code_s, msg = res["error"]
        extra = {}
        if res.get("canonical_id"):
            extra["canonical_id"] = res["canonical_id"]
        raise CliError(
            code_s,
            msg,
            hint=res.get("notice") or "usa `leyes-pe tc` sin filtros para listar las sentencias verificadas",
            next_steps=[f"{PROG} tc", f"{PROG} tc 00026-2021-PI"],
            **extra,
        )
    env = {
        "ok": True,
        "command": "tc",
        "schema_version": SCHEMA_VERSION,
        "cli_version": __version__,
        **res,
        "source": {"origin": tc_doc["_origin"], "path": tc_doc["_path"]},
    }
    return env, EXIT_OK


def render_tc(env: dict, st: Style) -> str:
    lines = [st.bold("Tribunal Constitucional · leyes-pe")]
    rulings = env.get("rulings") or []
    precs = env.get("precedents") or []
    if rulings:
        lines.append(st.dim(f"{len(rulings)} sentencia(s) verificada(s)"))
        for r in rulings:
            cita = r.get("cita") or r.get("id")
            caso = r.get("caso") or ""
            ef = r.get("badge") or r.get("efectoLabel") or r.get("efecto") or ""
            pub = r.get("elPeruano") or "sin fecha"
            lines.append(f"  {st.bold(cita)}  [{ef}]  El Peruano: {pub}")
            if caso:
                lines.append(f"    {caso}")
            if r.get("url"):
                lines.append(f"    {st.dim(r['url'])}")
    if precs:
        lines.append(st.dim(f"{len(precs)} precedente(s) catalogado(s)"))
        for p in precs[:10]:
            lines.append(f"  {p['cita']}  ({p['pub_date']})  [{p['status']}]")
    if env.get("notice"):
        lines.append(st.dim(env["notice"]))
    return "\n".join(lines)


def pl_matcher(q: str):
    s = re.sub(r"^(?:PL|P\.L\.|PROYECTO(?:\s+DE\s+LEY)?)[\s_.\-]*(?:N[°º.]*\s*)?", "", js_trim(q).upper())
    s = re.sub(r"\s+", "", s)
    m = PL_FULL_RE.fullmatch(s)
    if m:
        target = f"{int(m[1]):05d}-{m[2]}-{m[3]}-{m[4]}"
        return lambda bid: bid == target
    m = PL_NUM_RE.fullmatch(s)
    if m:
        num, ch = int(m[1]), m[2]

        def match(bid: str) -> bool:
            parts = bid.split("-")
            return len(parts) == 4 and parts[0].isdigit() and int(parts[0]) == num and (ch is None or parts[3] == ch)

        return match
    raise CliError("INVALID_PL", f"cannot read {q!r} as a bill id", hint="use 00040-2026-2031-S, 00040-S or 40")


def congreso_issue_json(f: dict) -> dict | None:
    issue = f.get("issue")
    if not isinstance(issue, dict):
        return None
    return {
        "no": issue.get("no"),
        "state": issue.get("state"),
        "label": issue.get("label"),
        "since": issue.get("since"),
        "history": [
            {"date": h.get("date"), "from": h.get("from"), "to": h.get("to"), "reason": h.get("reason")}
            for h in issue.get("history") or [] if isinstance(h, dict)
        ],
    }


def congreso_finding_json(f: dict) -> dict:
    law = f.get("law") or {}
    return {
        "id": f.get("id"),
        "n": f.get("n"),
        "issue": congreso_issue_json(f),
        "pls": f.get("pls") or [],
        "category": f.get("cat"),
        "category_label": f.get("catLabel"),
        "severity": f.get("sev"),
        "severity_label": f.get("sevLabel"),
        "title": f.get("title"),
        "agreement": f.get("agreement"),
        "independent": bool(f.get("independent")),
        "models": f.get("models") or [],
        "sides": [
            {
                "bill_id": (sd.get("bill") or {}).get("id"),
                "camara": (sd.get("bill") or {}).get("camaraFull"),
                "estado": (sd.get("bill") or {}).get("estadoLabel"),
                "stage": (sd.get("bill") or {}).get("stage"),
                "ref": sd.get("ref"),
                "quote": sd.get("quote"),
                "spley_url": safe_url((sd.get("bill") or {}).get("portal")) or None,
                "pdf_url": safe_url((sd.get("bill") or {}).get("pdf")) or None,
            }
            for sd in f.get("sides") or []
        ],
        "law": {
            "id": law.get("id"),
            "name": law.get("name"),
            "short": law.get("short"),
            "article": law.get("art"),
            "article_label": law.get("artLabel"),
            "spij_id": law.get("spij"),
            "spij_url": safe_url(law.get("url")) or None,
        },
        "law_quote": f.get("lawQuote"),
        "explanation": f.get("explanation"),
        "impact": f.get("impact"),
        "verification": f.get("check"),
        "theorems": [
            {"name": t.get("name"), "file": t.get("file"), "line": t.get("line"), "url": safe_url(t.get("url")) or None}
            for t in f.get("theorems") or []
        ],
        "url": f"{SITE}/congreso?id={f.get('id')}",
    }


def bill_json(b: dict) -> dict:
    return {
        "id": b.get("id"),
        "camara": b.get("camaraFull") or b.get("camara"),
        "estado": b.get("estadoLabel") or b.get("estado"),
        "titulo": b.get("titulo"),
        "fecha": b.get("fecha"),
        "review": b.get("review", "clean"),
        "findings": b.get("findings", 0),
        "note": b.get("note"),
        "spley_url": safe_url(b.get("portal")) or None,
        "pdf_url": safe_url(b.get("pdf")) or None,
    }


def resolve_congreso_law(cg: dict, q: str) -> str:
    ids = {f["law"]["id"] for f in cg["findings"] if f.get("law")}
    up = re.sub(r"[\s_]+", "-", js_trim(q).upper())
    if up in ids:
        return up
    law, _ = resolve_law(load_index(), q)
    return law["id"]


def congreso_query(pl: str | None, ley: str | None, sev: str | None, cat: str | None) -> tuple[dict, int]:
    cg = load_congreso()
    cats = dict((cg.get("labels") or {}).get("category") or {})
    cat_id = None
    if cat:
        k = _key(cat).replace(" ", "_")
        cat_id = next((c for c, label in cats.items() if k in (c, _key(label).replace(" ", "_"))), None)
        if not cat_id:
            raise CliError("INVALID_CATEGORY", f"unknown category {cat!r}", hint=f"use one of: {', '.join(cats)}", valid=list(cats))
    law_id = resolve_congreso_law(cg, ley) if ley else None
    match_pl = pl_matcher(pl) if pl else None
    rows = []
    for f in cg["findings"]:
        if match_pl and not any(match_pl(x) for x in f.get("pls") or []):
            continue
        if law_id and (f.get("law") or {}).get("id") != law_id:
            continue
        if sev and f.get("sev") != sev:
            continue
        if cat_id and f.get("cat") != cat_id:
            continue
        rows.append(congreso_finding_json(f))
    bills: list[dict] = []
    notes: list[str] = []
    if match_pl:
        seen = set()
        for b in [*(cg.get("bills") or []), *(cg.get("clean") or [])]:
            if match_pl(b.get("id", "")) and b["id"] not in seen:
                seen.add(b["id"])
                bills.append(bill_json(b))
        note = cg.get("note") or {}
        if note.get("bill") and match_pl(note["bill"].get("id", "")):
            notes.append(note.get("sentence", ""))
        for b in cg.get("clean") or []:
            if match_pl(b.get("id", "")) and b.get("note"):
                notes.append(f"{b['id']}: {b['note']}")
        if not bills:
            notes.append(
                f"{pl} no está entre los {cg['stats'].get('scanned')} proyectos auditados del corte {cg['meta'].get('corteCorto')}: "
                "ausencia de hallazgos no implica que el proyecto esté limpio."
            )
    stats = cg.get("stats") or {}
    steps: list[str] = []
    index = load_index()
    for r in rows:
        lid, art = r["law"]["id"], r["law"]["article"]
        if lid in index.by_id and art and len(steps) < 3:
            cmd = f"{PROG} ref {lid} {art}"
            if cmd not in steps:
                steps.append(cmd)
    presets = {BILL_ID_RE.search(p["text"][:200])[1]: p["id"] for p in index.presets if BILL_ID_RE.search(p["text"][:200])}
    for r in rows:
        for x in r["pls"]:
            if x in presets and f"{PROG} lint --preset {presets[x]}" not in steps:
                steps.append(f"{PROG} lint --preset {presets[x]}")
    if not match_pl and rows:
        steps.append(f"{PROG} congreso --pl {rows[0]['pls'][0]}")
    if not rows and (pl or ley or sev or cat):
        steps.append(f"{PROG} congreso")
    env = {
        "ok": True,
        "command": "congreso",
        "schema_version": SCHEMA_VERSION,
        "cli_version": __version__,
        "filters": {"pl": pl, "ley": law_id, "sev": sev, "cat": cat_id},
        "meta": {
            "periodo": cg["meta"].get("periodo"),
            "corte": cg["meta"].get("corte"),
            "corte_corto": cg["meta"].get("corteCorto"),
            "scanned_at_utc": cg["meta"].get("scannedAtUtc"),
            "method": cg["meta"].get("method"),
            "disclaimer": cg["meta"].get("disclaimer"),
            "page": cg["meta"].get("page"),
            "data_path": cg["_path"],
        },
        "summary": {
            "findings": len(rows),
            "alta": sum(1 for r in rows if r["severity"] == "alta"),
            "media": sum(1 for r in rows if r["severity"] == "media"),
            "bills": len({x for r in rows for x in r["pls"]}),
            "findings_total": len(cg["findings"]),
            "bills_flagged": stats.get("flagged"),
            "clean_bills": len(cg.get("clean") or []),
            "scanned": stats.get("scanned"),
            "deep_reviewed": stats.get("deepReviewed"),
            "census_total": (cg.get("census") or {}).get("total"),
        },
        "bills": bills,
        "findings": rows,
        "notes": [n for n in notes if n],
        "nextSteps": steps,
    }
    return env, EXIT_OK


# schema -------------------------------------------------------------------

MODE_FLAGS = {
    "--json": "force JSON on stdout (default whenever stdout is not a TTY)",
    "--human": "force the human report even when piped (no ANSI unless FORCE_COLOR is set)",
}
FINDING_FIELDS = {
    "id": "string", "check": "int 1-6", "check_name": "string", "family": "citations|repealed_norms|stale_agencies|structure|arithmetic|legislative_risk",
    "category": "citas|entidades|estructura", "severity": "alta|media", "level": "critical|warning", "kind": "string",
    "label": "string", "title": "string", "quote": "string", "line": "int (1-based)", "start": "int", "end": "int",
    "occurrences": "int", "law_id": "string|null", "article": "string|null", "explanation": "string",
    "suggestion": "string", "links": "[{label, url}]", "spans": "[[start, end]]",
}


def schema_doc() -> dict:
    return {
        "ok": True,
        "command": "schema",
        "schema_version": SCHEMA_VERSION,
        "cli_version": __version__,
        "name": PROG,
        "read_only": True,
        "network": False,
        "description": "Agent-first, read-only CLI over the leyes-pe SPIJ index and the Congreso 2026-2031 collision monitor. Same lint engine as https://leyes-pe.crafter.ing/lint.",
        "output": {
            "default": "JSON on stdout when stdout is not a TTY, human report when it is",
            "mode_flags": MODE_FLAGS,
            "streams": "data on stdout; header, progress and diagnostics on stderr",
            "color": "only on a TTY in human mode; NO_COLOR disables it, FORCE_COLOR enables it when piped",
            "offsets": "start/end are Unicode code point offsets into the normalized input (BOM stripped, CRLF and CR turned into LF)",
            "ok": "true exactly when the exit code is 0",
        },
        "exit_codes": {
            "0": "success: no critical findings (lint), article in force or unverifiable (ref), query answered (congreso, schema)",
            "1": "usage or input error: bad flags, missing/empty/binary/non-UTF-8/oversized input, unknown preset, unknown law, invalid article",
            "2": "lint found critical findings (or warnings with --strict); ref found the article missing or repealed",
            "3": "data bundle missing or corrupt (installation problem)",
        },
        "data": {
            "lookup_order": [f"${DATA_ENV} (only that folder when set)", "web/ next to py/lint.py in a repo checkout", "leyes_pe/data/ inside the installed package"],
            "files": [INDEX_FILE, CONGRESO_FILE, TC_FILE],
        },
        "error_envelope": {
            "ok": "false",
            "command": "string|null",
            "error": {"code": "string", "message": "string", "hint": "string", "...": "code-specific fields (suggestions, candidates, valid)"},
            "nextSteps": "[string]",
        },
        "error_codes": ["USAGE", "MISSING_COMMAND", "MISSING_INPUT", "FILE_NOT_FOUND", "NOT_A_FILE", "FILE_UNREADABLE",
                        "STDIN_IS_TTY", "EMPTY_INPUT", "BINARY_INPUT", "NOT_UTF8", "INPUT_TOO_LARGE", "UNKNOWN_PRESET",
                        "SPIJ_LIVE_REMOVED", "UNKNOWN_LAW", "AMBIGUOUS_LAW", "INVALID_ARTICLE", "INVALID_PL",
                        "INVALID_EXP", "TC_NOT_IN_CATALOG", "INVALID_CATEGORY", "DATA_NOT_FOUND", "DATA_CORRUPT"],
        "commands": {
            "lint": {
                "usage": f"{PROG} lint <file|-> [--preset ID] [--strict] [--json|--human]",
                "summary": "Run the six checks of web/lint.js on a bill or norm: citations, repealed norms, stale agencies, internal structure, impossible penalty ranges and overlapping brackets, Art. 79/62 risk signals.",
                "arguments": {"input": "path to a UTF-8 .txt/.md file, or - for stdin (max 2 MiB)"},
                "flags": {
                    "--preset ID": "lint a bundled example instead of a file: " + "|".join(p["id"] for p in _safe_presets()),
                    "--strict": "exit 2 on warnings too (CI gate)",
                    "--file PATH": "legacy alias of the positional input",
                    "--stdin": "legacy alias of -",
                    **MODE_FLAGS,
                },
                "exit_codes": {"0": "no critical findings", "1": "input error", "2": "critical findings, or warnings with --strict"},
                "output": {
                    "ok": "bool", "command": "\"lint\"", "schema_version": "string", "cli_version": "string", "elapsed_ms": "float",
                    "source": "{kind: file|stdin|preset, path, preset, label, url, chars, lines}",
                    "index": "{snapshot, laws, articles, origin, path}",
                    "summary": "{critical, warnings, live_citations, unverifiable, articles_detected, citations, out_of_index, excerpt, strict, exit_code}",
                    "findings": [FINDING_FIELDS],
                    "live_citations": "[{id, kind, law_id, article, title, quote, line, start, end, occurrences, links}]",
                    "unverifiable": "[{label, law_id, article, quote, line, start, end}]",
                    "notes": "[string]",
                    "nextSteps": "[string]",
                },
            },
            "ref": {
                "usage": f"{PROG} ref <LAW> <ARTICLE> [--json|--human]",
                "aliases": ["cite"],
                "summary": "Check whether one article of an indexed law exists and is in force in the SPIJ snapshot.",
                "arguments": {
                    "LAW": "canonical id (CON-1993, DL-295, DS-006-2026-JUS, LEY-32069) or a common name (LPAG, TUO LPAG 2026, Código Civil, Ley 32069, Constitución)",
                    "ARTICLE": "252, Art. 252, 7-A, 7 bis, TP-I, IV del Título Preliminar, único",
                },
                "flags": dict(MODE_FLAGS),
                "exit_codes": {"0": "in_force or unverifiable", "1": "unknown or ambiguous law, invalid article", "2": "missing or repealed"},
                "output": {
                    "ok": "bool", "command": "\"ref\"", "query": "{law, article}",
                    "status": "in_force|repealed|missing|unverifiable",
                    "reason": "in_index|article_repealed|law_repealed|beyond_last_article|absent_from_complete_index|beyond_preliminary_title|index_partial|unregistered_suffix|preliminary_title_not_indexed",
                    "law_id": "string", "resolved_by": "id|alias|pattern", "title": "string", "short": "string",
                    "law_status": "in_force|repealed", "replaced_by": "string|null", "article": "string", "article_label": "string",
                    "spij_id": "string|null", "spij_url": "string|null", "max_num": "int|null", "index_complete": "bool",
                    "tp_max": "string|null", "explanation": "string", "index": "object", "nextSteps": "[string]",
                },
            },
            "cite": {"alias_of": "ref"},
            "congreso": {
                "usage": f"{PROG} congreso [--pl ID] [--ley LAW] [--sev alta|media] [--cat CAT] [--json|--human]",
                "summary": "Query the verbatim-verified collisions between 2026-2031 bills and laws in force (web/congreso.json).",
                "flags": {
                    "--pl ID": "bill id: 00040-2026-2031-S, 00040-S or 40",
                    "--ley LAW": "law id or common name, same resolver as ref",
                    "--sev": "alta|media",
                    "--cat": "|".join(_safe_categories()),
                    **MODE_FLAGS,
                },
                "exit_codes": {"0": "query answered (also when nothing matches)", "1": "invalid filter or unknown law"},
                "output": {
                    "ok": "bool", "command": "\"congreso\"", "filters": "{pl, ley, sev, cat}",
                    "meta": "{periodo, corte, corte_corto, scanned_at_utc, method, disclaimer, page, data_path}",
                    "summary": "{findings, alta, media, bills, findings_total, bills_flagged, clean_bills, scanned, deep_reviewed, census_total}",
                    "bills": "[{id, camara, estado, titulo, fecha, review: flagged|clean|scan|note, findings, note, spley_url, pdf_url}] (only with --pl)",
                    "findings": "[{id, n, issue: {no, state: abierto|cambio_texto_revisar|aprobado_con_error|archivado|corregido_verificado, label, since, history: [{date, from, to, reason}]}, pls, category, category_label, severity, severity_label, title, agreement, independent, models, sides: [{bill_id, camara, estado, stage, ref, quote, spley_url, pdf_url}], law: {id, name, short, article, article_label, spij_id, spij_url}, law_quote, explanation, impact, verification, theorems: [{name, file, line, url}], url}]",
                    "notes": "[string]", "nextSteps": "[string]",
                },
            },
            "tc": {
                "usage": f"{PROG} tc [EXP] [--ley LAW] [--art N] [--json|--human]",
                "summary": "Query the curated offline catalog of verified Tribunal Constitucional rulings and binding precedents.",
                "arguments": {"exp": "optional TC docket id (e.g. 00026-2021-PI, 20-2015-PI/TC, 03741-2004-AA)"},
                "flags": {
                    "--ley LAW": "filter verified TC rulings and precedents by law id or common name",
                    "--art N": "optional article number when filtering by --ley",
                    **MODE_FLAGS,
                },
                "exit_codes": {"0": "query answered", "1": "invalid expediente/law or TC_NOT_IN_CATALOG"},
            },
            "schema": {
                "usage": f"{PROG} schema",
                "summary": "Print this contract as JSON (always JSON, always exit 0).",
                "exit_codes": {"0": "always"},
            },
        },
    }


def _safe_presets() -> list[dict]:
    try:
        return load_index().presets
    except CliError:
        return []


def _safe_categories() -> list[str]:
    try:
        return list(((load_congreso().get("labels") or {}).get("category") or {}).keys())
    except CliError:
        return []


# ---------------------------------------------------------------------------
# Human output. One place decides color; every width uses the visible width.
# ---------------------------------------------------------------------------

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def visible_width(s: str) -> int:
    return len(ANSI_RE.sub("", s))


def pad_visible(s: str, width: int) -> str:
    return s + " " * max(0, width - visible_width(s))


def color_enabled(stream) -> bool:
    if os.environ.get("NO_COLOR", ""):
        return False
    if os.environ.get("FORCE_COLOR", "") not in ("", "0"):
        return True
    if os.environ.get("TERM") == "dumb":
        return False
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


class Style:
    CODES = {"danger": "38;5;161", "warn": "38;5;172", "ok": "38;5;35", "info": "38;5;67"}

    def __init__(self, on: bool):
        self.on = on

    def paint(self, s: str, *codes: str) -> str:
        return f"\x1b[{';'.join(codes)}m{s}\x1b[0m" if self.on and s and codes else s

    def bold(self, s: str) -> str:
        return self.paint(s, "1")

    def dim(self, s: str) -> str:
        return self.paint(s, "2")

    def tone(self, s: str, tone: str, bold: bool = False) -> str:
        return self.paint(s, *(("1",) if bold else ()), self.CODES[tone])


SEV_TONE = {"alta": ("danger", "✗"), "media": ("warn", "!"), "ok": ("ok", "✓")}
STATUS_TONE = {"in_force": ("ok", "✓", "IN FORCE"), "repealed": ("danger", "✗", "REPEALED"),
               "missing": ("danger", "✗", "MISSING"), "unverifiable": ("warn", "?", "UNVERIFIABLE")}


def term_width() -> int:
    return max(60, min(100, shutil.get_terminal_size((100, 24)).columns))


def wrap(text: str, width: int) -> list[str]:
    return textwrap.wrap(text, width=max(24, width), break_long_words=True, break_on_hyphens=False) or [""]


def wrap_highlight(pre: str, hit: str, post: str, width: int, st: Style, tone: str) -> list[str]:
    plain = pre + hit + post
    hs, he = len(pre), len(pre) + len(hit)
    out = []
    cursor = 0
    for line in wrap(plain, width):
        i = plain.find(line, cursor)
        if i < 0:
            out.append(line)
            continue
        cursor = i + len(line)
        a, b = i, i + len(line)
        parts = []
        for s, e, kind in ((a, min(b, hs), "ctx"), (max(a, hs), min(b, he), "hit"), (max(a, he), b, "ctx")):
            if e > s:
                seg = plain[s:e]
                parts.append(st.tone(seg, tone, bold=True) if kind == "hit" else st.dim(seg))
        out.append("".join(parts))
    return out


def count_chip(n: int, label: str, st: Style, tone: str) -> str:
    return f"{st.tone(fmt_int(n), tone, bold=True)} {label}" if n else st.dim(f"{n} {label}")


def render_lint(env: dict, text: str, st: Style) -> str:
    width = term_width()
    src, s = env["source"], env["summary"]
    out: list[str] = []
    out.append(st.bold(src.get("label") or src.get("path") or "stdin"))
    where = {"preset": f"preset {src.get('preset')}", "file": src.get("path") or "", "stdin": "stdin"}[src["kind"]]
    out.append(st.dim(" · ".join([
        where,
        n_word(s["articles_detected"], "article", "articles"),
        n_word(s["citations"], "citation", "citations"),
        n_word(src["chars"], "char", "chars"),
        f"{env['elapsed_ms']:.1f} ms",
    ])))
    out.append("")
    out.append("  " + "    ".join([
        count_chip(s["critical"], "critical", st, "danger"),
        count_chip(s["warnings"], "warnings", st, "warn"),
        count_chip(s["live_citations"], "live", st, "ok"),
        count_chip(s["unverifiable"], "unverifiable", st, "warn"),
    ]))
    body = "       "
    findings = env["findings"]
    num_w = len(str(len(findings))) if findings else 1
    for sev, heading in (("alta", "CRITICAL"), ("media", "WARNINGS")):
        items = [f for f in findings if f["severity"] == sev]
        if not items:
            continue
        tone, glyph = SEV_TONE[sev]
        out += ["", "  " + st.tone(f"{heading}  {len(items)}", tone, bold=True)]
        for f in items:
            num = str(findings.index(f) + 1).rjust(num_w)
            left = f"  {st.tone(glyph, tone, bold=True)} {st.dim(num)}  {st.bold(f['label'].split(' · ', 1)[-1])}"
            right = st.dim(f"{f['check_name']} · line {f['line']}")
            gap = width - visible_width(left) - visible_width(right)
            out.append(left + " " * max(2, gap) + right if gap >= 2 else left + "  " + right)
            for line in wrap(f["title"], width - len(body)):
                out.append(body + line)
            sn = snippet(text, f["start"], f["end"], pad=60, max_hit=160)
            for line in wrap_highlight(sn["pre"], sn["hit"], sn["post"], width - len(body) - 2, st, tone):
                out.append(body + st.dim("│ ") + line)
            for line in wrap(f["explanation"], width - len(body)):
                out.append(body + line)
            if f["suggestion"]:
                fix = wrap(f["suggestion"], width - len(body) - 5)
                out.append(body + st.tone("fix", "info", bold=True) + "  " + fix[0])
                out += [body + "     " + line for line in fix[1:]]
            for link in f["links"]:
                out.append(body + st.dim(f"↗ {link['label']}  {link['url']}"))
    live = env["live_citations"]
    if live:
        out += ["", "  " + st.tone(f"LIVE  {len(live)}", "ok", bold=True)]
        for c in live:
            occ = f"  ×{c['occurrences']}" if c["occurrences"] > 1 else ""
            left = f"  {st.tone('✓', 'ok', bold=True)} {c['title']}"
            right = st.dim(f"line {c['line']}{occ}")
            out.append(pad_visible(left, max(visible_width(left) + 2, width - visible_width(right))) + right)
    unv = env["unverifiable"]
    if unv:
        out += ["", "  " + st.tone(f"UNVERIFIABLE  {len(unv)}", "warn", bold=True)]
        for u in unv:
            left = f"  {st.tone('?', 'warn', bold=True)} {u['label']}"
            right = st.dim(f"line {u['line']}")
            out.append(pad_visible(left, max(visible_width(left) + 2, width - visible_width(right))) + right)
        out.append(body + st.dim("Not provable with the index (partial or newer than the snapshot). Check it in the SPIJ."))
    notes = [n for n in env["notes"] if not n.startswith("No verificable")]
    if notes:
        out.append("")
        for n in notes:
            lines = wrap(n, width - 4)
            out.append("  " + st.dim("· " + lines[0]))
            out += ["    " + st.dim(x) for x in lines[1:]]
    out += next_steps_block(env["nextSteps"], st)
    code = s["exit_code"]
    if s["critical"]:
        verdict = st.tone(f"✗ {n_word(s['critical'], 'critical finding', 'critical findings')} · exit {code}", "danger", bold=True)
    elif s["warnings"]:
        tail = " · --strict" if s["strict"] else ""
        verdict = st.tone(f"! {n_word(s['warnings'], 'warning', 'warnings')}{tail} · exit {code}", "warn", bold=True)
    else:
        verdict = st.tone(f"✓ clean · exit {code}", "ok", bold=True)
    out += ["", "  " + verdict]
    return "\n".join(out)


def next_steps_block(steps: list[str], st: Style) -> list[str]:
    if not steps:
        return []
    return ["", "  " + st.dim("next")] + ["  " + st.tone("→", "info") + " " + cmd for cmd in steps]


def render_ref(env: dict, st: Style) -> str:
    width = term_width()
    tone, glyph, word = STATUS_TONE[env["status"]]
    out = [f"{st.tone(glyph + ' ' + word, tone, bold=True)}  {st.bold(env['article_label'])} {st.dim('·')} {env['title']}"]
    for line in wrap(env["explanation"], width - 2):
        out.append("  " + line)
    facts = [env["law_id"]]
    if env["spij_id"]:
        facts.append(f"SPIJ {env['spij_id']}")
    facts.append("complete index" if env["index_complete"] else "partial index")
    if env["max_num"]:
        facts.append(f"last article {env['max_num']}")
    if env["replaced_by"]:
        facts.append(f"replaced by {env['replaced_by']}")
    facts.append(f"resolved by {env['resolved_by']}")
    out.append("  " + st.dim(" · ".join(facts)))
    if env["spij_url"]:
        out.append("  " + st.dim(f"↗ {env['spij_url']}"))
    out += next_steps_block(env["nextSteps"], st)
    return "\n".join(out)


def render_congreso(env: dict, st: Style) -> str:
    width = term_width()
    s, meta = env["summary"], env["meta"]
    out = [st.bold(f"Congreso {meta['periodo']} · corte {meta['corte_corto']}")]
    active = {k: v for k, v in env["filters"].items() if v}
    scope = " · ".join(f"--{k} {v}" for k, v in active.items()) or "all collisions"
    out.append(st.dim(scope))
    out.append("")
    out.append("  " + "    ".join([
        count_chip(s["findings"], "collisions", st, "danger"),
        count_chip(s["alta"], "alta", st, "danger"),
        count_chip(s["media"], "media", st, "warn"),
        st.dim(f"{s['scanned']} scanned · {s['deep_reviewed']} deep-read · {s['clean_bills']} clean · {fmt_int(s['census_total'] or 0)} in census"),
    ]))
    for b in env["bills"]:
        status = {"flagged": f"{n_word(b['findings'], 'collision', 'collisions')}", "clean": "deep-read, 0 collisions",
                  "scan": "scanned, not deep-read", "note": "citation note only"}.get(b["review"], b["review"])
        out += ["", f"  {st.bold(b['id'])}  {st.dim(b['camara'] or '')} {st.dim('·')} {st.dim(b['estado'] or '')}"]
        for line in wrap(b["titulo"] or "", width - 4):
            out.append("    " + st.dim(line))
        out.append("    " + status + (f"  {st.dim('↗ ' + b['spley_url'])}" if b["spley_url"] else ""))
    rows = env["findings"]
    detailed = len(rows) <= 6
    ref_w = max((len(f"{r['law']['id']} art. {r['law']['article']}") for r in rows), default=0)
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(" + ".join(r["pls"]), []).append(r)
    for bill, items in groups.items():
        side = items[0]["sides"][0] if items[0]["sides"] else {}
        if not env["bills"]:
            out += ["", f"  {st.bold(bill)}  {st.dim(side.get('camara') or '')} {st.dim('·')} {st.dim(side.get('estado') or '')}"]
        else:
            out.append("")
        for r in items:
            tone, glyph = SEV_TONE[r["severity"]]
            num = f"#{r['n']}" if r["n"] else ""
            state = (r.get("issue") or {}).get("label") or ""
            if not detailed:
                lawref = f"{r['law']['id']} art. {r['law']['article']}"
                left = f"    {st.tone(glyph, tone, bold=True)} {st.dim(num)}  "
                room = width - visible_width(left) - ref_w - 2
                title = r["title"] if len(r["title"]) <= room else r["title"][: max(10, room - 1)].rstrip() + "…"
                out.append(pad_visible(left + title, visible_width(left) + room + 2) + st.dim(lawref))
                continue
            head = " · ".join(x for x in (r["severity_label"].upper(), r["category_label"], num, state, r["id"]) if x)
            out.append(f"  {st.tone(glyph + ' ' + head, tone, bold=True)}")
            for line in wrap(r["title"], width - 4):
                out.append("    " + st.bold(line))
            for sd in r["sides"]:
                head_lines = wrap(f"{sd['bill_id']} · {sd['ref'] or ''}", width - 10)
                out.append("    " + st.tone("bill", "info", bold=True) + "  " + head_lines[0])
                out += ["          " + line for line in head_lines[1:]]
                for line in wrap(f"“{sd['quote']}”", width - 12):
                    out.append("          " + st.dim("│ ") + line)
            law = r["law"]
            law_lines = wrap(f"{law['id']} · {law['article_label'] or ''}", width - 10)
            out.append("    " + st.tone("law ", "info", bold=True) + "  " + law_lines[0])
            out += ["          " + line for line in law_lines[1:]]
            for line in wrap(f"“{r['law_quote']}”", width - 12):
                out.append("          " + st.dim("│ ") + line)
            why = wrap(r["explanation"] or "", width - 10)
            out.append("    " + st.tone("why ", "info", bold=True) + "  " + why[0])
            out += ["          " + line for line in why[1:]]
            links = []
            for sd in r["sides"]:
                if sd["spley_url"]:
                    links.append(("SPLey", sd["spley_url"]))
                if sd["pdf_url"]:
                    links.append(("PDF", sd["pdf_url"]))
            if law["spij_url"]:
                links.append(("SPIJ", law["spij_url"]))
            for t in r["theorems"]:
                if t["url"]:
                    links.append(("Lean", f"{t['name']}  {t['url']}"))
            links.append(("Ficha", r["url"]))
            for label, url in links:
                out.append("    " + st.dim(f"↗ {label:<7}{url}"))
            out.append("")
    if not rows:
        out += ["", "  " + st.dim("No collisions match these filters.")]
    for n in env["notes"]:
        lines = wrap(n, width - 4)
        out.append("  " + st.dim("· " + lines[0]))
        out += ["    " + st.dim(x) for x in lines[1:]]
    if not detailed and rows:
        out += ["", "  " + st.dim("Quotes, law text, SPIJ/SPLey and Lean links: narrow with --pl, or use --json.")]
    out += next_steps_block(env["nextSteps"], st)
    out.append("")
    out.append("  " + st.dim(meta.get("disclaimer") or ""))
    return "\n".join(line.rstrip() for line in out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

COMMANDS = ("lint", "ref", "cite", "congreso", "tc", "schema")
LEGACY_FLAGS = ("--file", "--stdin", "--spij-id")

HELP = f"""\
Agent-first, read-only CLI over the leyes-pe SPIJ index (85 laws, 11,032 articles) and the
Congreso 2026-2031 collision monitor. Same engine as https://leyes-pe.crafter.ing/lint.

Output is JSON whenever stdout is not a TTY; --json and --human force a mode.
Exit codes: 0 ok, 1 usage or input error, 2 critical findings / article missing or repealed,
3 data bundle missing. Run `{PROG} schema` for the full machine contract.

examples:
  {PROG} lint --preset ley-32069          impossible penalty range in Ley 32069, art. 89
  {PROG} lint proyecto.txt --strict       CI gate: warnings fail too
  cat proyecto.md | {PROG} lint - --json
  {PROG} ref DS-006-2026-JUS 252          missing article in the TUO LPAG 2026 (exit 2)
  {PROG} cite "Código Civil" TP-I
  {PROG} congreso --pl 00040-2026-2031-S
  {PROG} schema
"""


class Parser(argparse.ArgumentParser):
    def error(self, message: str):
        raise CliError("USAGE", message, hint=f"run `{self.prog} --help` or `{PROG} schema`",
                       next_steps=[f"{PROG} schema"])


def build_parser() -> Parser:
    p = Parser(prog=PROG, description=HELP, formatter_class=argparse.RawDescriptionHelpFormatter, add_help=True)
    p.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sub = p.add_subparsers(dest="command", metavar="<command>", parser_class=Parser)
    lp = sub.add_parser("lint", help="lint a bill or norm (file, - for stdin, or --preset)",
                        description="Run the six checks of web/lint.js on a Peruvian bill or norm.")
    lp.add_argument("input", nargs="?", help="UTF-8 .txt/.md file, or - for stdin")
    lp.add_argument("--preset", metavar="ID", help="lint a bundled example: " + ", ".join(p["id"] for p in _safe_presets()))
    lp.add_argument("--strict", action="store_true", help="exit 2 on warnings too")
    lp.add_argument("--file", dest="file", metavar="PATH", help=argparse.SUPPRESS)
    lp.add_argument("--stdin", action="store_true", help=argparse.SUPPRESS)
    lp.add_argument("--spij-id", dest="spij_id", help=argparse.SUPPRESS)
    for name in ("ref", "cite"):
        rp = sub.add_parser(name, help="is this article in force?" if name == "ref" else "alias of ref",
                            description="Check one article of an indexed law against the SPIJ snapshot.")
        rp.add_argument("law", help="CON-1993, DL-295, DS-006-2026-JUS, LEY-32069, LPAG, Código Civil...")
        rp.add_argument("article", help="252, Art. 252, 7-A, TP-I, único...")
    cp = sub.add_parser("congreso", help="query the Congreso 2026-2031 collision monitor",
                        description="Filter the verbatim-verified collisions between 2026-2031 bills and laws in force.")
    cp.add_argument("--pl", metavar="ID", help="bill id: 00040-2026-2031-S, 00040-S or 40")
    cp.add_argument("--ley", metavar="LAW", help="law id or common name")
    cp.add_argument("--sev", choices=("alta", "media"), help="severity")
    cp.add_argument("--cat", metavar="CAT", help="choque_constitucional, colision_ley_vigente, tecnica_legislativa, colision_entre_proyectos")
    tp = sub.add_parser("tc", help="query verified Tribunal Constitucional rulings and precedents",
                        description="Query the curated offline catalog of verified TC rulings and binding precedents.")
    tp.add_argument("exp", nargs="?", help="TC docket id: 00026-2021-PI, 20-2015-PI/TC, 03741-2004-AA...")
    tp.add_argument("--ley", metavar="LAW", help="filter by law id or common name")
    tp.add_argument("--art", metavar="ART", help="optional article number when filtering by --ley")
    sub.add_parser("schema", help="print the machine-readable contract (JSON)")
    return p


def split_mode_flags(argv: list[str]) -> tuple[list[str], bool, bool]:
    rest, as_json, human, passthrough = [], False, False, False
    for a in argv:
        if passthrough:
            rest.append(a)
        elif a == "--":
            passthrough = True
            rest.append(a)
        elif a == "--json":
            as_json = True
        elif a == "--human":
            human = True
        else:
            rest.append(a)
    return rest, as_json, human


def rewrite_legacy(argv: list[str]) -> list[str]:
    if not argv or argv[0] in COMMANDS or argv[0] in ("-h", "--help", "--version"):
        return argv
    if any(a == f or a.startswith(f + "=") for a in argv for f in LEGACY_FLAGS):
        return ["lint", *argv]
    return argv


def decode_input(data: bytes, label: str) -> str:
    if len(data) > MAX_INPUT_BYTES:
        raise CliError("INPUT_TOO_LARGE", f"{label} is {len(data):,} bytes; the limit is {MAX_INPUT_BYTES:,}",
                       hint="lint the bill text only, without annexes")
    if b"\x00" in data:
        raise CliError("BINARY_INPUT", f"{label} looks binary (NUL bytes)",
                       hint="export the document to UTF-8 .txt or .md first (PDF and DOCX are not read)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CliError("NOT_UTF8", f"{label} is not valid UTF-8 (byte {exc.start})",
                       hint="re-save the file as UTF-8, e.g. `iconv -f latin1 -t utf-8 in.txt > out.txt`") from exc
    if text.startswith("\ufeff"):
        text = text[1:]
    text = re.sub(r"\r\n?", "\n", text)
    if not js_trim(text):
        raise CliError("EMPTY_INPUT", f"{label} is empty", hint=f"pass a file with the bill text, or try `{PROG} lint --preset limpio`",
                       next_steps=[f"{PROG} lint --preset ley-32069"])
    return text


def read_lint_source(args, index: Index) -> tuple[str, dict]:
    if args.spij_id:
        hit = next((law for law in index.laws if law["spij"] == args.spij_id), None)
        raise CliError(
            "SPIJ_LIVE_REMOVED",
            "live SPIJ fetching was removed: leyes-pe is read-only and makes no network calls",
            hint="save the norm text to a .txt file and run `leyes-pe lint <file>`, or check single articles with `leyes-pe ref`",
            next_steps=[f"{PROG} ref {hit['id']} 1"] if hit else [f"{PROG} lint --preset ley-32069"],
        )
    picks = [x for x in (args.input, args.file, "-" if args.stdin else None) if x]
    if args.preset and picks:
        raise CliError("USAGE", "pass either an input or --preset, not both")
    if len(picks) > 1:
        raise CliError("USAGE", "pass a single input (file path or -)")
    if args.preset:
        p = index.preset(args.preset)
        if not p:
            ids = [x["id"] for x in index.presets]
            raise CliError("UNKNOWN_PRESET", f"unknown preset {args.preset!r}", hint=f"use one of: {', '.join(ids)}",
                           valid=ids, next_steps=[f"{PROG} lint --preset {i}" for i in ids[:2]])
        text = p["text"]
        return text, {"kind": "preset", "path": None, "preset": p["id"], "label": p["label"], "url": abs_url(p["url"]) if p["url"] else None,
                      "chars": len(text), "lines": text.count("\n") + 1}
    if not picks:
        raise CliError("MISSING_INPUT", "no input given", hint="pass a file path, - to read stdin, or --preset ID",
                       next_steps=[f"{PROG} lint --preset ley-32069", f"{PROG} lint --preset limpio"])
    target = picks[0]
    if target == "-":
        stream = sys.stdin
        if stream is None:
            raise CliError("EMPTY_INPUT", "stdin is closed")
        try:
            tty = stream.isatty()
        except (AttributeError, ValueError):
            tty = False
        if tty:
            raise CliError("STDIN_IS_TTY", "refusing to wait for typed input on a terminal", hint=f"pipe the text: `cat proyecto.txt | {PROG} lint -`")
        data = stream.buffer.read(MAX_INPUT_BYTES + 1) if hasattr(stream, "buffer") else stream.read().encode("utf-8")
        text = decode_input(data, "stdin")
        return text, {"kind": "stdin", "path": None, "preset": None, "label": "stdin", "url": None, "chars": len(text), "lines": text.count("\n") + 1}
    path = Path(target).expanduser()
    if not path.exists():
        raise CliError("FILE_NOT_FOUND", f"{target} does not exist", hint="check the path, or use - to read stdin")
    if not path.is_file():
        raise CliError("NOT_A_FILE", f"{target} is not a regular file")
    try:
        if path.stat().st_size > MAX_INPUT_BYTES:
            raise CliError("INPUT_TOO_LARGE", f"{target} is {path.stat().st_size:,} bytes; the limit is {MAX_INPUT_BYTES:,}",
                           hint="lint the bill text only, without annexes")
        data = path.read_bytes()
    except OSError as exc:
        raise CliError("FILE_UNREADABLE", f"cannot read {target}: {exc.strerror or exc}") from exc
    text = decode_input(data, target)
    return text, {"kind": "file", "path": target, "preset": None, "label": path.name, "url": None, "chars": len(text), "lines": text.count("\n") + 1}


def emit_json(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def emit_error(err: CliError, mode: str, command: str | None) -> None:
    if mode == "json":
        emit_json({
            "ok": False,
            "command": command,
            "schema_version": SCHEMA_VERSION,
            "cli_version": __version__,
            "error": {"code": err.code, "message": err.message, "hint": err.hint, **err.extra},
            "nextSteps": err.next_steps,
        })
        sys.stderr.write(f"{PROG}: error[{err.code}]: {err.message}\n")
        return
    st = Style(color_enabled(sys.stderr))
    lines = [f"{st.tone('error', 'danger', bold=True)} {st.dim(err.code)}  {err.message}"]
    for key in ("suggestions", "candidates", "valid"):
        if err.extra.get(key):
            lines.append("  " + st.dim(f"{key}: {', '.join(map(str, err.extra[key]))}"))
    if err.hint:
        lines.append("  " + st.dim(err.hint))
    for cmd in err.next_steps:
        lines.append("  " + st.tone("→", "info") + " " + cmd)
    sys.stderr.write("\n".join(lines) + "\n")


def stderr_header(mode: str, index: Index | None) -> None:
    try:
        if mode != "human" or not sys.stderr.isatty():
            return
    except (AttributeError, ValueError):
        return
    st = Style(color_enabled(sys.stderr))
    bits = [f"{PROG} {__version__}"]
    if index:
        bits += [f"SPIJ snapshot {index.snap_short()}", n_word(len(index.laws), "law", "laws")]
    bits.append("read-only")
    sys.stderr.write(st.dim(" · ".join(bits)) + "\n\n")
    sys.stderr.flush()


def run(args, mode: str) -> int:
    cmd = args.command
    if cmd == "schema":
        emit_json(schema_doc())
        return EXIT_OK
    index = load_index()
    stderr_header(mode, index)
    out_style = Style(mode == "human" and color_enabled(sys.stdout))
    if cmd == "lint":
        text, source = read_lint_source(args, index)
        result = lint(text, index)
        env, code = lint_envelope(result, source, index, args.strict)
        if mode == "json":
            emit_json(env)
        else:
            sys.stdout.write(render_lint(env, text, out_style) + "\n")
        return code
    if cmd in ("ref", "cite"):
        env, code = ref_lookup(index, args.law, args.article)
        if mode == "json":
            emit_json(env)
        else:
            sys.stdout.write(render_ref(env, out_style) + "\n")
        return code
    if cmd == "congreso":
        env, code = congreso_query(args.pl, args.ley, args.sev, args.cat)
        if mode == "json":
            emit_json(env)
        else:
            sys.stdout.write(render_congreso(env, out_style) + "\n")
        return code
    if cmd == "tc":
        env, code = tc_query(index, args.exp, args.ley, args.art)
        if mode == "json":
            emit_json(env)
        else:
            sys.stdout.write(render_tc(env, out_style) + "\n")
        return code
    raise CliError("USAGE", f"unknown command {cmd!r}")


def _setup_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if (stream.encoding or "").lower().replace("-", "") != "utf8":
                stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _setup_streams()
    argv = list(sys.argv[1:] if argv is None else argv)
    argv, as_json, human = split_mode_flags(argv)
    argv = rewrite_legacy(argv)
    command = argv[0] if argv and argv[0] in COMMANDS else None
    command = "ref" if command == "cite" else command
    try:
        auto = "human" if sys.stdout.isatty() else "json"
    except (AttributeError, ValueError):
        auto = "json"
    mode = "json" if as_json else "human" if human else auto
    if command == "schema":
        mode = "json"
    try:
        if as_json and human:
            raise CliError("USAGE", "--json and --human are mutually exclusive")
        if not argv:
            if mode == "human":
                build_parser().print_help(sys.stderr)
                sys.stderr.write("\n")
            raise CliError("MISSING_COMMAND", "no command given", hint=f"run `{PROG} --help` or `{PROG} schema`",
                           next_steps=[f"{PROG} schema", f"{PROG} lint --preset ley-32069"])
        args = build_parser().parse_args(argv)
        if not args.command:
            raise CliError("MISSING_COMMAND", "no command given", hint=f"run `{PROG} --help` or `{PROG} schema`",
                           next_steps=[f"{PROG} schema", f"{PROG} lint --preset ley-32069"])
        code = run(args, mode)
        sys.stdout.flush()
        return code
    except CliError as err:
        emit_error(err, mode, command)
        return err.exit_code
    except BrokenPipeError:
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except OSError:
            pass
        return EXIT_OK
    except KeyboardInterrupt:
        sys.stderr.write("\n")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
