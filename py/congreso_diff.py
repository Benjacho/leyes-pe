#!/usr/bin/env python3
"""Deterministic (zero-LLM) legislative diff engine for Peruvian Congress bills.

Computes three strictly factual, reproducible views from official SPLey PDFs
and the pinned SPIJ catalog (data/parsed/):

  Mode 1: Antes (SPIJ vigente) vs. Propuesta (SPLey) for operative amendment
          and repeal clauses ("Se modifica", "Modifícase", "Se incorpora",
          "Incorpórase", "Se deroga", "Derógase").
  Mode 2: Version-to-version evolution within the same bill (Proyecto original
          -> Dictamen -> Texto Sustitutorio -> Autógrafa), aligned by composite
          (section, ordinal) keys + token-LCS fallback on renumbering.
  Mode 3: Deterministic impact signals (ISO dates, numeric deadlines, UIT
          amounts, Reglamento/Decreto Supremo delegations, express repeals,
          and a closed dictionary of Peruvian public entities), each pinned to
          a verbatim span.

Also validates hand-curated public-debate Q&A entries in data/congreso_qa.json
by enforcing exact normalized substring presence against the pinned official
PDF (same gate philosophy as py/congreso_issues.py and py/tc/gate.py).

CLI:
  python3 py/congreso_diff.py detect [--max-bills 20]
  python3 py/congreso_diff.py build [--max-bills 16] [--cache-dir /tmp/spley_diff_cache]
  python3 py/congreso_diff.py check
"""

from __future__ import annotations

import argparse
import base64
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PARSED = DATA / "parsed"
CATALOG_PATH = ROOT / "catalog" / "pilot.json"
WEB = ROOT / "web"
DIFFS_DIR = WEB / "diffs"
MD_DIFFS_DIR = WEB / "md" / "congreso" / "diffs"

CI_PATH = DATA / "congreso_ci.json"
ISSUES_PATH = DATA / "congreso_issues.json"
VERSIONS_PATH = DATA / "congreso_versions.json"
QA_PATH = DATA / "congreso_qa.json"
INDEX_OUT = WEB / "congreso-diffs.json"

SCHEMA = 1
MAX_DIFF_BYTES = 48 * 1024
MAX_INDEX_BYTES = 16 * 1024
MAX_TOTAL_BYTES = 1536 * 1024
MIN_USABLE_FORMULA_CHARS = 300

sys.path.insert(0, str(ROOT / "py"))
import congreso_ci  # noqa: E402
import congreso_issues  # noqa: E402

STAGE_ORDER = {
    "original": 1,
    "dictamen": 2,
    "sustitutorio": 3,
    "autografa": 4,
    "publicada": 5,
}
STAGE_LABELS = {
    "original": "Texto inicial / Diputados",
    "dictamen": "Dictamen",
    "sustitutorio": "Texto sustitutorio",
    "autografa": "Autógrafa",
    "publicada": "Ley publicada",
}

NOISE_FILE_RE = re.compile(
    r"(?:ASISTENCIA|VOTACI[OÓ]N|PROVISIONAL|LICENCIA\d*|JUSTIFICACI[OÓ]N|"
    r"SUSTENTO|ANEXO|INHIBICI[OÓ]N|\bJPS\b|JUNTA\s+DE\s+PORTAVOCES|ACTA\s+DE|"
    r"LISTA\s+DE|CAR[AÁ]TULA|HOJA\s+DE\s+RUTA|RESUMEN\s+EJECUTIVO)",
    re.I,
)

MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "setiembre": 9, "septiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

ORDINALS = [
    "PRIMERA", "SEGUNDA", "TERCERA", "CUARTA", "QUINTA", "SEXTA", "SÉTIMA", "SÉPTIMA",
    "OCTAVA", "NOVENA", "DÉCIMA", "UNDÉCIMA", "DECIMOPRIMERA", "DUODÉCIMA",
    "DECIMOSEGUNDA", "DECIMOTERCERA", "DECIMOCUARTA", "DECIMOQUINTA",
    "ÚNICA", "UNICA",
]
ORDINAL_PAT = "|".join(ORDINALS)

PAGE_HEADER_RE = re.compile(
    r"(?:"
    r"P[áa]gina\s+\d+(?:\s+de\s+\d+)?|"
    r"COMISI[ÓO]N\s+DE\s+[A-ZÁÉÍÓÚÑ ,.-]{4,90}|"
    r"SENADO\s+DE\s+LA\s+REP[ÚU]BLICA|"
    r"C[ÁA]MARA\s+DE\s+DIPUTADOS|"
    r"CONGRESO\s+DE\s+LA\s+REP[ÚU]BLICA|"
    r"[\"“”']?Decenio\s+de\s+la\s+igualdad[^\"\n]{0,90}[\"“”']?|"
    r"[\"“”']?A[ñn]o\s+de\s+la\s+[^\"\n]{0,90}[\"“”']?|"
    r"Dictamen\s+reca[íi]do\s+en\s+la\s+Proposici[óo]n\s+Legislativa[^\n]{0,220}"
    r")",
    re.I,
)

# Closed dictionary of Peruvian public entities (Opus Mode 3 spec — no open NER)
ENTITY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("MINEM", re.compile(r"\b(?:MINEM|Ministerio\s+de\s+Energ[ií]a\s+y\s+Minas)\b", re.I)),
    ("Gobierno Regional", re.compile(r"\b(?:GORE|Gobiernos?\s+Regionales?)\b", re.I)),
    ("SUCAMEC", re.compile(r"\bSUCAMEC\b", re.I)),
    ("OEFA", re.compile(r"\bOEFA\b", re.I)),
    ("OSINERGMIN", re.compile(r"\bOSINERGMIN\b", re.I)),
    ("SUNAT", re.compile(r"\bSUNAT\b", re.I)),
    ("SUNARP", re.compile(r"\bSUNARP\b", re.I)),
    ("INGEMMET", re.compile(r"\bINGEMMET\b", re.I)),
    ("Banco de la Nación", re.compile(r"\bBanco\s+de\s+la\s+Naci[óo]n\b", re.I)),
    ("MEF", re.compile(r"\b(?:MEF|Ministerio\s+de\s+Econom[ií]a\s+y\s+Finanzas)\b", re.I)),
    ("MINAM", re.compile(r"\b(?:MINAM|Ministerio\s+del\s+Ambiente)\b", re.I)),
    ("MINSA", re.compile(r"\b(?:MINSA|Ministerio\s+de\s+Salud)\b", re.I)),
    ("MINEDU", re.compile(r"\b(?:MINEDU|Ministerio\s+de\s+Educaci[óo]n)\b", re.I)),
    ("MVCS", re.compile(r"\b(?:MVCS|Ministerio\s+de\s+Vivienda)\b", re.I)),
    ("MININTER", re.compile(r"\b(?:MININTER|Ministerio\s+del\s+Interior)\b", re.I)),
    ("PNP", re.compile(r"\b(?:PNP|Polic[ií]a\s+Nacional\s+del\s+Per[uú])\b", re.I)),
    ("Contraloría", re.compile(r"\bContralor[ií]a\s+General\s+de\s+la\s+Rep[uú]blica\b", re.I)),
    ("ESSALUD", re.compile(r"\bEsSalud\b", re.I)),
    ("RENIEC", re.compile(r"\bRENIEC\b", re.I)),
    ("ONPE", re.compile(r"\bONPE\b", re.I)),
    ("JNE", re.compile(r"\bJNE\b", re.I)),
    ("Poder Judicial", re.compile(r"\bPoder\s+Judicial\b", re.I)),
    ("Ministerio Público", re.compile(r"\bMinisterio\s+P[úu]blico\b", re.I)),
    ("Municipalidades", re.compile(r"\b(?:Municipalidad(?:es)?|Gobiernos?\s+Locales?)\b", re.I)),
]


def pl_slug(pl: str) -> str:
    s = unicodedata.normalize("NFKD", pl).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9-]+", "-", s).strip("-")
    return re.sub(r"-{2,}", "-", s)


def norm_slug(norm_id: str) -> str:
    return pl_slug(norm_id)


def pdf_url(archivo_id: int | str) -> str:
    b64 = base64.b64encode(str(archivo_id).encode("ascii")).decode("ascii")
    return f"https://api.congreso.gob.pe/spley-portal-service/archivo/{b64}/pdf"


def dump_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=False) + "\n"


def dump_pretty(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def is_ocr_method(method: str | None) -> bool:
    m = (method or "").lower()
    return m.startswith("vision_ocr") or m.startswith("tesseract") or "ocr" in m


def classify_version_entry(fecha: str, detalle: str, name: str, archivo_id: int | str) -> dict[str, Any] | None:
    """Filter non-legislative attachments and classify genuine bill text stages."""
    nm = (name or "").strip()
    det = (detalle or "").strip()
    if not nm or not archivo_id:
        return None
    if congreso_ci.is_cover_name(nm):
        return None
    up_nm = nm.upper()
    up_det = det.upper()
    if NOISE_FILE_RE.search(up_nm) or NOISE_FILE_RE.search(up_det):
        return None
    if "MINORÍA" in up_det or "MINORIA" in up_det or "(MIN)" in up_nm:
        return None

    stage = "original"
    if "LEY PUBLICADA" in up_det or "PUBLICADA EN EL DIARIO" in up_det:
        stage = "publicada"
    elif "AUTÓGRAFA" in up_det or "AUTOGRAFA" in up_det or "SOBRE N°" in up_det or "SOBRE N." in up_det or "AUTOGRAFA" in up_nm:
        stage = "autografa"
    elif (
        "TEXTO SUSTITUTORIO" in up_det
        or "TS PL" in up_nm
        or "SUSTITUTORIO" in up_nm
        or ("OFICIO" in up_det and "EXTORSI" in up_nm)
        or "TEXTO APROBADO" in up_det
    ):
        stage = "sustitutorio"
    elif (
        "DICTAMEN" in up_nm
        or "DICT." in up_nm
        or "(MAY)" in up_nm
        or "(U)" in up_nm
        or "EN MAYORÍA" in up_det
        or "POR UNANIMIDAD" in up_det
        or "FÓRMULA SUSTITUTORIA" in up_det
    ):
        stage = "dictamen"

    return {
        "archivo_id": int(archivo_id),
        "fecha": str(fecha or "")[:10],
        "stage": stage,
        "stage_label": STAGE_LABELS[stage],
        "stage_order": STAGE_ORDER[stage],
        "nombre": nm,
        "detalle": det[:160],
        "pdf_url": pdf_url(archivo_id),
    }


def collect_versions_from_detail(exp_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Return deduplicated legislative text versions in chronological order."""
    raw: list[dict[str, Any]] = []
    seen_aid: set[int] = set()
    for seg in exp_data.get("seguimientos") or []:
        fecha = str(seg.get("fecha") or "")[:10]
        det = seg.get("detalle") or ""
        for a in seg.get("archivos") or []:
            aid = a.get("proyectoArchivoId")
            if not aid or int(aid) in seen_aid:
                continue
            v = classify_version_entry(fecha, det, a.get("nombreArchivo") or "", aid)
            if v is not None:
                seen_aid.add(int(aid))
                raw.append(v)
    # SPLey lists seguimientos newest-first; sort chronologically (fecha asc, stage_order asc, archivo_id asc)
    raw.sort(key=lambda x: (x["fecha"] or "9999-99-99", x["stage_order"], x["archivo_id"]))
    return raw


def clean_pdf_lines(text: str) -> str:
    """Strip repeating congressional page headers/footers and isolated OCR junk lines."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            out.append("")
            continue
        # Drop standalone 1-2 digit page numbers ("3", "10") and pure symbol/OCR-speckle lines
        # NEVER drop real short Spanish words ("el", "de", "una", "y", "o", "no")!
        if re.fullmatch(r"\d{1,2}", s):
            continue
        if re.fullmatch(r"[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", s):
            continue
        if re.fullmatch(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]\s*['`~^/\\,]+", s):
            continue
        # Drop repeating page header/footer lines
        if re.match(r"^P[áa]gina\s+\d+", s, re.I):
            continue
        if re.match(r"^(?:COMISI[ÓO]N\s+DE\s+|SENADO\s+DE\s+LA\s+REP|C[ÁA]MARA\s+DE\s+DIPUTADOS|CONGRESO\s+DE\s+LA\s+REP)", s, re.I):
            continue
        if re.match(r'^["“”\']?(?:Decenio\s+de\s+la\s+igualdad|A[ñn]o\s+de\s+la\s+)', s, re.I):
            continue
        if re.match(r"^(?:Dictamen\s+reca[íi]do\s+en\s+la\s+Proposici[óo]n|(?:propuesta\s+)?legislativa\s+remitida\s+por\s+la)", s, re.I):
            continue
        # Strip inline header bleed from pdftotext column wrapping
        s = PAGE_HEADER_RE.sub(" ", s)
        s = re.sub(r"(?:propuesta\s+)?legislativa\s+remitida\s+por\s+la[^\n]{0,200}\)", " ", s, flags=re.I)
        s = re.sub(r"peque[ñn]a\s+miner[ií]a\s+y\s+miner[ií]a\s+artesanal\s*\(Proposiciones\s+Legislativas[^)]+\)", " ", s, flags=re.I)
        s = re.sub(r"\(Proposiciones\s+Legislativas\s+[\d,\s y-]+-CD\)", " ", s, flags=re.I)
        s = re.sub(r"\s{2,}", " ", s).strip()
        if s:
            out.append(s)
    return "\n".join(out)


def normalize_for_diff(text: str) -> str:
    """Normalize cosmetic formatting differences (Opus traps #5 & #6) without altering meaning."""
    s = text.replace("\u00a0", " ")
    # Strip multi-line wrapped Senate header fragments after lines are joined
    s = re.sub(
        r"peque[ñn]a\s+miner[ií]a\s+y\s+miner[ií]a\s+artesanal\s*\(Proposiciones\s+Legislativas[^)]+\)",
        " ",
        s,
        flags=re.I,
    )
    s = re.sub(r"\(Proposiciones\s+Legislativas\s+[\d,\s y-]+-CD\)", " ", s, flags=re.I)
    # Normalize curly quotes & stray OCR guillemets/quotes
    s = s.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    s = s.replace("«", '"').replace("»", '"')
    # Normalize "01 de enero" -> "1 de enero"
    s = re.sub(r"\b0([1-9])\s+de\s+(" + "|".join(MONTHS) + r")\b", r"\1 de \2", s, flags=re.I)
    # Normalize "13.9." -> "13.9"
    s = re.sub(r"\b(\d+\.\d+)\.(?=\s)", r"\1", s)
    # Normalize "N°" / "N.°" / "N º" -> "N.°"
    s = re.sub(r'\bN["*°º.]+\s*(?=\d)', "N.° ", s)
    # Fix common single-char OCR Spanish punctuation glitches (e.g. "¡legal" -> "ilegal")
    s = re.sub(r"¡(?=[a-z]{3,})", "i", s)
    # Collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()
    return s


def strip_accents_lower(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.lower())
        if not unicodedata.combining(c)
    )


def tokenize_words(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+(?:-[A-Za-z0-9]+)*|[.,;:()\"%°/]", text)


def _norm_token(tok: str) -> str:
    t = strip_accents_lower(tok)
    return t


def _is_single_char_ocr_noise(a_toks: list[str], b_toks: list[str]) -> bool:
    """Return True if a replacement is only punctuation or a 1-2 char scanner-layer typo."""
    # Pure punctuation swap (e.g. ":" vs ";", "," vs ".")
    if all(re.fullmatch(r"[.,;:()\"%°/]", t) for t in a_toks + b_toks):
        return True
    if len(a_toks) != 1 or len(b_toks) != 1:
        return False
    a, b = _norm_token(a_toks[0]), _norm_token(b_toks[0])
    if a == b:
        return True
    # Never ignore digit changes! ("30" vs "31", "2027" vs "2028", "5" vs "6")
    if any(ch.isdigit() for ch in a) or any(ch.isdigit() for ch in b):
        return False
    # Common scanner-layer OCR confusions in Spanish legal PDFs ("tas"/"las", "ios"/"los", "E"/"El")
    if (a, b) in {("tas", "las"), ("las", "tas"), ("ios", "los"), ("los", "ios"), ("e", "el"), ("el", "e"), ("de", "del"), ("del", "de")}:
        return True
    if len(a) < 4 or len(b) < 4:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.80


def _is_noise_del_ins(toks: list[str]) -> bool:
    """Return True if a standalone del/ins is only punctuation or a stray OCR/page-number artifact."""
    if not toks:
        return True
    if all(re.fullmatch(r"[.,;:()\"%°/]", t) for t in toks):
        return True
    if len(toks) == 1:
        t = toks[0]
        # Bare 1-2 digit page number bleed ("3", "10") — note dates/plazos have neighboring words changed too
        if re.fullmatch(r"\d{1,2}", t):
            return True
        if len(t) <= 2 and t.lower() not in ("no", "ni", "si", "sí"):
            return True
        # Garbled scanner token with mixed upper/lower/accents inside a single word ("BwÁ", "SffiPYíRA")
        if re.search(r"[a-z][A-ZÁÉÍÓÚ]", t):
            return True
    return False


def _ordinal_canonical(word: str) -> str:
    u = strip_accents_lower(word).upper()
    if u in ("SETIMA", "SEPTIMA"):
        return "SEPTIMA"
    if u == "DECIMA":
        return "DECIMA"
    return u


SECTION_RE = re.compile(
    r"^\s*DISPOSICI(?:O|Ó)N(?:ES)?\s+COMPLEMENTARIAS?\s+"
    r"(FINALES?|TRANSITORIAS?|MODIFICATORIAS?|DEROGATORIAS?)\b",
    re.I,
)
SINGLE_DISP_RE = re.compile(
    r"^\s*DISPOSICI(?:O|Ó)N\s+COMPLEMENTARIA\s+"
    r"(FINAL|TRANSITORIA|MODIFICATORIA|DEROGATORIA)\s+(?P<ord>" + ORDINAL_PAT + r")\b[.:—-]?\s*(?P<rest>.*)$",
    re.I,
)
ARTICLE_RE = re.compile(
    r"^\s*Art[ií]culo\s+(?P<num>\d+(?:-[A-Z])?|[ÚU]nico)\s*[°º.]?\s*[-.:—]?\s*(?P<rest>.*)$",
    re.I,
)
ORDINAL_HEAD_RE = re.compile(
    r"^\s*(?P<ord>" + ORDINAL_PAT + r")\s*[.:—-]\s+(?P<rest>.*)$",
    re.I,
)
SUBNUM_RE = re.compile(r"^\s*(?P<subnum>\d+\.\d+)\.?\s+(?P<rest>.+)$")
SUBNUM_SOLO_RE = re.compile(r"^\s*(?P<subnum>\d+\.\d+)\.?\s*$")


FORMULA_HEAD_RE = re.compile(
    r"(?:^|\n)\s*(?:"
    r"(?:\d+\.\s*)?F[ÓO]RMULA\s+LEGAL\b|"
    r"TEXTO\s+SUSTITUTORIO\b|"
    r"PROPUESTA\s+LEGISLATIVA\b|"
    r"PROYECTO\s+DE\s+LEY\b|"
    r"EL\s+CONGRESO\s+DE\s+LA\s+REP[ÚU]BLICA\s*;?\s*\n\s*Ha\s+dado\s+la\s+Ley\s+siguiente|"
    r"Ha\s+dado\s+la\s+Ley\s+siguiente\s*:"
    r")",
    re.I,
)
FIRST_ART_RE = re.compile(
    r"(?:^|\n)\s*(?:T[ÍI]TULO\s+[I1]\b|Art[ií]culo\s+(?:1|[ÚU]nico)\s*[°º.]?\s*[-.:—]?)",
    re.I,
)
FORMULA_END_RE = re.compile(
    r"(?:^|\n)\s*(?:"
    r"EXPOSICI[ÓO]N\s+DE\s+MOTIVOS\b|"
    r"Comun[íi]quese\s+a\s+la\s+se[ñn]ora\s+President|"
    r"Comun[íi]quese\s+al\s+se[ñn]or\s+President|"
    r"Dese\s+cuenta\b|"
    r"Sala\s+de\s+(?:Comisiones|Sesiones)\b"
    r")",
    re.I,
)


def extract_formula_legal(text: str, stage: str) -> str:
    """Extract the full uncapped operative Fórmula Legal / Texto Sustitutorio.

    Unlike congreso_ci.split_formula_legal (which caps at 12k/25k chars for fast
    linting), this preserves full multi-title laws (like Ley MAPE, ~65k chars)
    and verifies that the chosen marker actually precedes an operative Article 1
    or Artículo Único (never landing on a signature page).
    """
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    candidates: list[tuple[int, int]] = []
    for m in FORMULA_HEAD_RE.finditer(norm):
        tail = norm[m.start():]
        # Must contain an operative Article 1 / Artículo Único within 4,000 chars
        ma = FIRST_ART_RE.search(tail[:4500])
        if ma:
            art_pos = m.start() + ma.start()
            candidates.append((m.start(), art_pos))

    if candidates:
        # For dictamen / sustitutorio / autografa the operative formula is usually
        # the LAST valid block (after commission analysis); for original PL it is the FIRST.
        if stage in ("dictamen", "sustitutorio", "autografa", "publicada"):
            _hdr_pos, start_pos = candidates[-1]
        else:
            _hdr_pos, start_pos = candidates[0]
        body = norm[start_pos:]
    else:
        ma = FIRST_ART_RE.search(norm)
        if not ma:
            return ""
        body = norm[ma.start():]

    # Trim at closing / Exposición de Motivos AFTER at least 200 chars of operative text
    me = FORMULA_END_RE.search(body[200:])
    if me:
        body = body[:200 + me.start()]
    return body.strip()


def segment_formula_units(formula_text: str) -> list[dict[str, Any]]:
    """Segment operative Fórmula Legal into composite-keyed units (section, ordinal).

    Composite keys (e.g. ART:13.6, ART:13.9, DCF:PRIMERA, DCT:PRIMERA, DCM:PRIMERA,
    DCD:UNICA) guarantee that repeated ordinals across sections never collide.
    """
    cleaned = clean_pdf_lines(formula_text)
    lines = cleaned.split("\n")

    section = "ART"
    cur_art_num: str | None = None
    units: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    pending_subnum: str | None = None

    def flush() -> None:
        nonlocal cur
        if cur is not None:
            raw_body = " ".join(x for x in cur["lines"] if x).strip()
            if raw_body:
                cur["text"] = raw_body
                cur["norm"] = normalize_for_diff(raw_body)
                del cur["lines"]
                units.append(cur)
        cur = None

    def start_unit(sec: str, key: str, label: str, first_line: str) -> None:
        nonlocal cur
        flush()
        cur = {
            "id": f"{sec}:{key}",
            "section": sec,
            "key": key,
            "label": label,
            "lines": [first_line] if first_line else [],
        }

    for raw_ln in lines:
        s = raw_ln.strip()
        if not s:
            continue
        if re.match(r"^(?:Comun[íi]quese\s+a\s+la|Dese\s+cuenta|Sala\s+de\s+Comisiones|EXPOSICI[ÓO]N\s+DE\s+MOTIVOS)\b", s, re.I):
            if units:
                break

        # Section banners: DISPOSICIONES COMPLEMENTARIAS FINALES / TRANSITORIAS / MODIFICATORIAS / DEROGATORIAS
        ms = SECTION_RE.match(s)
        if ms:
            kind = strip_accents_lower(ms.group(1))
            if kind.startswith("final"):
                section = "DCF"
            elif kind.startswith("transitor"):
                section = "DCT"
            elif kind.startswith("modificator"):
                section = "DCM"
            elif kind.startswith("derogator"):
                section = "DCD"
            cur_art_num = None
            pending_subnum = None
            continue

        ms1 = SINGLE_DISP_RE.match(s)
        if ms1:
            kind = strip_accents_lower(ms1.group(1))
            sec_map = {"final": "DCF", "transitoria": "DCT", "modificatoria": "DCM", "derogatoria": "DCD"}
            section = sec_map[kind]
            ord_key = _ordinal_canonical(ms1.group("ord"))
            start_unit(section, ord_key, f"{ms1.group('ord').title()} {section}", s)
            cur_art_num = None
            pending_subnum = None
            continue

        # Article heading when in ART section (never split quoted amended articles starting with ")
        if section == "ART" and not s.startswith(('"', "“", "«")):
            ma = ARTICLE_RE.match(s)
            if ma:
                num = ma.group("num").upper()
                num = "UNICO" if num in ("UNICO", "ÚNICO") else num
                cur_art_num = num
                pending_subnum = None
                lbl = "Artículo Único" if num == "UNICO" else f"Artículo {num}"
                start_unit("ART", num, lbl, s)
                continue

            msolo = SUBNUM_SOLO_RE.match(s)
            if msolo and cur_art_num and msolo.group("subnum").startswith(f"{cur_art_num}."):
                pending_subnum = msolo.group("subnum")
                continue

            if pending_subnum:
                sub = pending_subnum
                pending_subnum = None
                start_unit("ART", sub, f"Artículo {cur_art_num}, numeral {sub}", f"{sub} {s}")
                continue

            msub = SUBNUM_RE.match(s)
            if msub and cur_art_num and msub.group("subnum").startswith(f"{cur_art_num}."):
                sub = msub.group("subnum")
                start_unit("ART", sub, f"Artículo {cur_art_num}, numeral {sub}", s)
                continue

        # Ordinal heading inside DCF/DCT/DCM/DCD (never split quoted text)
        if section in ("DCF", "DCT", "DCM", "DCD") and not s.startswith(('"', "“", "«")):
            mo = ORDINAL_HEAD_RE.match(s)
            if mo:
                ord_key = _ordinal_canonical(mo.group("ord"))
                sec_name = {
                    "DCF": "DCF",
                    "DCT": "DCT",
                    "DCM": "DCM",
                    "DCD": "Derogatoria",
                }[section]
                start_unit(section, ord_key, f"{mo.group('ord').title()} {sec_name}", s)
                continue

        if cur is not None:
            cur["lines"].append(s)

    flush()

    seen: dict[str, int] = {}
    for u in units:
        uid = u["id"]
        if uid in seen:
            seen[uid] += 1
            u["id"] = f"{uid}#{seen[uid]}"
        else:
            seen[uid] = 1
    return units


def _token_jaccard(a: list[str], b: list[str]) -> float:
    sa = {_norm_token(t) for t in a if len(t) >= 3}
    sb = {_norm_token(t) for t in b if len(t) >= 3}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _join_tokens(toks: list[str]) -> str:
    out = ""
    for i, t in enumerate(toks):
        if not out:
            out = t
        elif t in ".,;:)%°":
            out += t
        elif out.endswith("("):
            out += t
        elif out.endswith(".") and i >= 2 and toks[i - 2].isdigit() and t.isdigit():
            # Keep numerals like "5.2" and "13.9" intact without inserting a space
            out += t
        else:
            out += " " + t
    return out


def compute_word_ops(
    text_a: str,
    text_b: str,
    *,
    ocr_mode: bool = False,
    collapse_eq: int = 18,
) -> tuple[list[list[Any]], list[list[Any]], bool]:
    """Compute word-level SequenceMatcher ops.

    Returns (compact_ops, full_ops, has_meaningful_change).
    Applying full_ops to tokenized norm(text_a) reproduces tokenized norm(text_b) exactly.
    """
    na = normalize_for_diff(text_a)
    nb = normalize_for_diff(text_b)
    ta = tokenize_words(na)
    tb = tokenize_words(nb)
    kta = [_norm_token(t) for t in ta]
    ktb = [_norm_token(t) for t in tb]

    sm = difflib.SequenceMatcher(None, kta, ktb, autojunk=False)
    full_ops: list[list[Any]] = []
    meaningful = False

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            full_ops.append(["eq", tb[j1:j2]])
        elif tag == "replace":
            a_seg, b_seg = ta[i1:i2], tb[j1:j2]
            if _is_single_char_ocr_noise(a_seg, b_seg):
                full_ops.append(["eq", b_seg])
            else:
                meaningful = True
                full_ops.append(["del", a_seg])
                full_ops.append(["ins", b_seg])
        elif tag == "delete":
            a_seg = ta[i1:i2]
            if _is_noise_del_ins(a_seg):
                continue
            meaningful = True
            full_ops.append(["del", a_seg])
        elif tag == "insert":
            b_seg = tb[j1:j2]
            if _is_noise_del_ins(b_seg):
                full_ops.append(["eq", b_seg])
                continue
            meaningful = True
            full_ops.append(["ins", b_seg])

    # Coalesce adjacent equal ops produced by filtered scanner-layer noise
    merged: list[list[Any]] = []
    for kind, toks in full_ops:
        if not toks:
            continue
        if merged and merged[-1][0] == kind:
            merged[-1][1].extend(toks)
        else:
            merged.append([kind, list(toks)])
    full_ops = merged

    # Render compact UI ops (collapsing long unchanged spans)
    compact: list[list[Any]] = []
    for kind, toks in full_ops:
        if not toks:
            continue
        if kind == "eq" and collapse_eq > 0 and len(toks) > collapse_eq:
            head = _join_tokens(toks[:5])
            tail = _join_tokens(toks[-5:])
            mid_n = len(toks) - 10
            if head:
                compact.append(["eq", head])
            compact.append(["skip", mid_n])
            if tail:
                compact.append(["eq", tail])
        else:
            compact.append([kind, _join_tokens(toks)])

    return compact, full_ops, meaningful


def apply_full_ops(full_ops: list[list[Any]]) -> list[str]:
    """Reconstruct B tokens from full_ops (used by contract invariant tests)."""
    out: list[str] = []
    for kind, toks in full_ops:
        if kind in ("eq", "ins"):
            out.extend(toks)
    return out


def extract_impact_signals(formula_text: str) -> dict[str, list[dict[str, str]]]:
    """Extract strictly verbatim impact signals (Opus Mode 3 — zero paraphrase)."""
    cleaned = normalize_for_diff(clean_pdf_lines(formula_text))

    # 1. Dates -> ISO YYYY-MM-DD
    dates: list[dict[str, str]] = []
    seen_d: set[str] = set()
    for m in re.finditer(
        r"\b(?P<d>\d{1,2})\s+de\s+(?P<m>" + "|".join(MONTHS) + r")\s+(?:de|del)\s+(?P<y>20\d{2})\b",
        cleaned,
        re.I,
    ):
        day = int(m.group("d"))
        mon = MONTHS[m.group("m").lower()]
        yr = int(m.group("y"))
        if 1 <= day <= 31:
            iso = f"{yr:04d}-{mon:02d}-{day:02d}"
            if iso not in seen_d:
                seen_d.add(iso)
                span = cleaned[max(0, m.start() - 45):min(len(cleaned), m.end() + 45)].strip()
                dates.append({"iso": iso, "raw": m.group(0), "span": span})

    # 2. Plazos (numeric deadlines)
    plazos: list[dict[str, str]] = []
    seen_p: set[str] = set()
    for m in re.finditer(
        r"\b(?:plazo\s+(?:m[áa]ximo\s+|no\s+(?:menor|mayor)\s+)?(?:de\s+)?)?"
        r"(?:[a-zñáéíóú]+\s*\(\s*\d+\s*\)|\d+)\s+"
        r"(?:d[ií]as?\s+(?:h[áa]biles|calendario)|meses?|a[ñn]os?)\b",
        cleaned,
        re.I,
    ):
        raw = m.group(0).strip()
        key = strip_accents_lower(raw)
        if key not in seen_p:
            seen_p.add(key)
            span = cleaned[max(0, m.start() - 35):min(len(cleaned), m.end() + 45)].strip()
            plazos.append({"raw": raw, "span": span})

    # 3. UIT amounts
    uits: list[dict[str, str]] = []
    seen_u: set[str] = set()
    for m in re.finditer(
        r"\b(?:\d+(?:[.,]\d+)?\s*(?:a|hasta|-)\s*)?\d+(?:[.,]\d+)?\s*UIT\b",
        cleaned,
        re.I,
    ):
        raw = m.group(0).strip()
        key = raw.upper()
        if key not in seen_u:
            seen_u.add(key)
            span = cleaned[max(0, m.start() - 40):min(len(cleaned), m.end() + 45)].strip()
            uits.append({"raw": raw, "span": span})

    # 4. Delegations to Reglamento / Decreto Supremo
    delegaciones: list[dict[str, str]] = []
    seen_r: set[str] = set()
    for m in re.finditer(
        r"\b(?:mediante\s+[Dd]ecreto\s+[Ss]upremo|[Ee]l\s+[Rr]eglamento\s+(?:establece|aprueba|regula|determina|define|tipifica)|"
        r"conforme\s+al\s+[Rr]eglamento|en\s+el\s+[Rr]eglamento\s+de\s+la\s+presente\s+ley)\b",
        cleaned,
    ):
        span = cleaned[max(0, m.start() - 35):min(len(cleaned), m.end() + 65)].strip()
        key = strip_accents_lower(span[:70])
        if key not in seen_r and len(delegaciones) < 10:
            seen_r.add(key)
            delegaciones.append({"raw": m.group(0), "span": span})

    # 5. Express repeals
    derogatorias: list[dict[str, str]] = []
    seen_der: set[str] = set()
    for m in re.finditer(
        r"\b(?:Se\s+derogan?|Der[óo]gan?se)\s+[^.;]{10,220}",
        cleaned,
        re.I,
    ):
        span = m.group(0).strip()
        key = strip_accents_lower(span[:70])
        if key not in seen_der and len(derogatorias) < 8:
            seen_der.add(key)
            derogatorias.append({"raw": span[:120], "span": span})

    # 6. Closed-dictionary public entities
    entidades: list[dict[str, str]] = []
    for name, pat in ENTITY_PATTERNS:
        hits = list(pat.finditer(cleaned))
        if hits:
            m0 = hits[0]
            span = cleaned[max(0, m0.start() - 30):min(len(cleaned), m0.end() + 45)].strip()
            entidades.append({"entity": name, "count": str(len(hits)), "span": span})

    return {
        "dates": dates[:10],
        "plazos": plazos[:12],
        "uits": uits[:8],
        "delegaciones": delegaciones[:8],
        "derogatorias": derogatorias[:8],
        "entidades": entidades[:14],
    }


def diff_signals(sig_a: dict[str, list[dict[str, str]]], sig_b: dict[str, list[dict[str, str]]]) -> list[dict[str, str]]:
    """Highlight concrete signal changes between version A and version B."""
    changes: list[dict[str, str]] = []
    da = {d["iso"] for d in sig_a.get("dates") or []}
    db = {d["iso"] for d in sig_b.get("dates") or []}
    removed_d = sorted(da - db, reverse=True)
    added_d = sorted(db - da)
    if removed_d and added_d:
        changes.append({
            "kind": "fecha",
            "label": f"Fecha cambiada: {removed_d[0]} -> {added_d[0]}",
            "before": ", ".join(removed_d[:3]),
            "after": ", ".join(added_d[:3]),
        })
    elif added_d:
        changes.append({
            "kind": "fecha",
            "label": f"Fecha nueva: {', '.join(added_d[:3])}",
            "before": "",
            "after": ", ".join(added_d[:3]),
        })

    ea = {e["entity"]: int(e["count"]) for e in sig_a.get("entidades") or []}
    eb = {e["entity"]: int(e["count"]) for e in sig_b.get("entidades") or []}
    for ent in sorted(set(ea) | set(eb)):
        ca, cb = ea.get(ent, 0), eb.get(ent, 0)
        if ca == 0 and cb > 0:
            changes.append({"kind": "entidad", "label": f"Entidad agregada: {ent} ({cb})", "before": "0", "after": str(cb)})
        elif ca > 0 and cb == 0:
            changes.append({"kind": "entidad", "label": f"Entidad retirada: {ent} ({ca} -> 0)", "before": str(ca), "after": "0"})
        elif abs(cb - ca) >= 3:
            changes.append({"kind": "entidad", "label": f"Menciones de {ent}: {ca} -> {cb}", "before": str(ca), "after": str(cb)})

    ua = {u["raw"].upper() for u in sig_a.get("uits") or []}
    ub = {u["raw"].upper() for u in sig_b.get("uits") or []}
    if ua != ub:
        changes.append({
            "kind": "uit",
            "label": f"Montos UIT: {', '.join(sorted(ua)) or 'ninguno'} -> {', '.join(sorted(ub)) or 'ninguno'}",
            "before": ", ".join(sorted(ua)),
            "after": ", ".join(sorted(ub)),
        })
    return changes[:8]


def compute_version_diff(
    text_a: str,
    text_b: str,
    *,
    method_a: str = "pdftotext",
    method_b: str = "pdftotext",
    stage_a: str = "original",
    stage_b: str = "sustitutorio",
) -> dict[str, Any]:
    """Compute Mode 2 deterministic diff between version A and version B."""
    fa = extract_formula_legal(text_a, stage_a)
    fb = extract_formula_legal(text_b, stage_b)

    ocr_a = is_ocr_method(method_a)
    ocr_b = is_ocr_method(method_b)
    ocr_mode = ocr_a or ocr_b

    ua = segment_formula_units(fa)
    ub = segment_formula_units(fb)

    if len(fa.strip()) < MIN_USABLE_FORMULA_CHARS or len(fb.strip()) < MIN_USABLE_FORMULA_CHARS or not ua or not ub:
        return {
            "quality": "unusable",
            "summary": "Texto de fórmula legal insuficiente para comparación automática; consulte ambos PDFs oficiales.",
            "stats": {"modified": 0, "added": 0, "removed": 0, "unchanged": 0, "ocr_unconfirmed": 0},
            "signal_changes": [],
            "units": [],
            "truncated": False,
        }

    quality = "ocr" if ocr_mode else "native"
    map_a = {u["id"]: u for u in ua}
    map_b = {u["id"]: u for u in ub}
    matched_a: set[str] = set()
    matched_b: set[str] = set()
    pairs: list[tuple[dict[str, Any] | None, dict[str, Any] | None]] = []

    # Pass 1: exact composite (section, ordinal) key alignment
    for u_b in ub:
        if u_b["id"] in map_a:
            pairs.append((map_a[u_b["id"]], u_b))
            matched_a.add(u_b["id"])
            matched_b.add(u_b["id"])

    # Pass 2: token-Jaccard fallback within same section when renumbered
    rem_a = [u for u in ua if u["id"] not in matched_a]
    rem_b = [u for u in ub if u["id"] not in matched_b]
    for u_b in list(rem_b):
        tb_toks = tokenize_words(u_b["norm"])
        best_score = 0.0
        best_a = None
        for u_a in rem_a:
            if u_a["section"] != u_b["section"] or u_a["id"] in matched_a:
                continue
            sc = _token_jaccard(tokenize_words(u_a["norm"]), tb_toks)
            if sc > best_score:
                best_score = sc
                best_a = u_a
        if best_a is not None and best_score >= 0.58:
            pairs.append((best_a, u_b))
            matched_a.add(best_a["id"])
            matched_b.add(u_b["id"])

    # Unmatched B -> added; unmatched A -> removed (or ocr_unconfirmed if B is OCR!)
    for u_b in ub:
        if u_b["id"] not in matched_b:
            pairs.append((None, u_b))
    for u_a in ua:
        if u_a["id"] not in matched_a:
            pairs.append((u_a, None))

    # Order deterministically by B order then A order
    b_pos = {u["id"]: idx for idx, u in enumerate(ub)}
    a_pos = {u["id"]: idx for idx, u in enumerate(ua)}
    pairs.sort(key=lambda pr: (
        0 if pr[1] is not None else 1,
        b_pos.get(pr[1]["id"], 9999) if pr[1] is not None else a_pos.get(pr[0]["id"], 9999),
    ))

    stats = {"modified": 0, "added": 0, "removed": 0, "unchanged": 0, "ocr_unconfirmed": 0}
    diff_units: list[dict[str, Any]] = []

    for u_a, u_b in pairs:
        if u_a is not None and u_b is not None:
            compact_ops, _full_ops, meaningful = compute_word_ops(
                u_a["text"], u_b["text"], ocr_mode=ocr_mode
            )
            if not meaningful:
                stats["unchanged"] += 1
                continue
            stats["modified"] += 1
            renum = f" (antes {u_a['label']})" if u_a["id"] != u_b["id"] else ""
            diff_units.append({
                "id": u_b["id"],
                "label": u_b["label"] + renum,
                "op": "modified",
                "ops": compact_ops,
            })
        elif u_a is None and u_b is not None:
            stats["added"] += 1
            diff_units.append({
                "id": u_b["id"],
                "label": u_b["label"],
                "op": "added",
                "ops": [["ins", normalize_for_diff(u_b["text"])[:1400]]],
            })
        elif u_a is not None and u_b is None:
            if ocr_b:
                # Opus trap #9: OCR may truncate long PDFs — never claim removed under OCR
                stats["ocr_unconfirmed"] += 1
                diff_units.append({
                    "id": u_a["id"],
                    "label": u_a["label"],
                    "op": "ocr_unconfirmed",
                    "ops": [["eq", normalize_for_diff(u_a["text"])[:500]]],
                })
            else:
                stats["removed"] += 1
                diff_units.append({
                    "id": u_a["id"],
                    "label": u_a["label"],
                    "op": "removed",
                    "ops": [["del", normalize_for_diff(u_a["text"])[:1400]]],
                })

    # Extract signals strictly from segmented operative units (excludes cover/transmission dates)
    sig_a = extract_impact_signals("\n".join(u["text"] for u in ua))
    sig_b = extract_impact_signals("\n".join(u["text"] for u in ub))
    sig_changes = diff_signals(sig_a, sig_b)

    # Strictly deterministic template summary (zero LLM)
    parts: list[str] = []
    if stats["modified"]:
        parts.append(f"{stats['modified']} {'unidad modificada' if stats['modified'] == 1 else 'unidades modificadas'}")
    if stats["added"]:
        parts.append(f"{stats['added']} {'agregada' if stats['added'] == 1 else 'agregadas'}")
    if stats["removed"]:
        parts.append(f"{stats['removed']} {'eliminada' if stats['removed'] == 1 else 'eliminadas'}")
    if not parts:
        summary = "Sin cambios textuales en las unidades alineadas de la fórmula legal."
    else:
        summary = ", ".join(parts).capitalize()
        if stats["unchanged"]:
            summary += f" ({stats['unchanged']} sin cambios)"
        summary += "."
    if quality == "ocr":
        summary += " Comparación con texto OCR: las ausencias no se marcan como eliminadas."

    return {
        "quality": quality,
        "summary": summary,
        "stats": stats,
        "signal_changes": sig_changes,
        "units": diff_units,
        "truncated": False,
    }


# ---------------------------------------------------------------------------
# Mode 1: SPIJ vigente (Antes) vs. Propuesta (SPLey)
# ---------------------------------------------------------------------------

AMEND_CLAUSE_RE = re.compile(
    r"(?:(?:Se\s+(?P<verb1>modifican?|incorporan?|derogan?)|"
    r"(?P<verb2>Modif[íi]can?se|Incorp[óo]ran?se|Der[óo]gan?se))\s+)"
    r"(?P<target>(?:(?!(?:en\s+los\s+(?:siguientes\s+)?t[ée]rminos\s*:|con\s+el\s+siguiente\s+texto\s*:)).){8,260}?)"
    r"(?P<tail>en\s+los\s+(?:siguientes\s+)?t[ée]rminos\s*:|con\s+el\s+siguiente\s+texto\s*:|(?<!\bN)(?<!\bD)(?<!\bS)(?<!\bL)[.;])",
    re.I,
)

TARGET_LAW_RE = re.compile(
    r"(?:"
    r"C[óo]digo\s+Penal|"
    r"C[óo]digo\s+Civil|"
    r"C[óo]digo\s+Procesal\s+Penal|"
    r"C[óo]digo\s+Procesal\s+Civil|"
    r"C[óo]digo\s+Tributario|"
    r"C[óo]digo\s+de\s+los\s+Ni[ñn]os\s+y\s+Adolescentes|"
    r"Constituci[óo]n\s+Pol[íi]tica(?:\s+del\s+Per[úu])?|"
    r"Ley\s+(?:Org[áa]nica\s+)?(?:N\.?[°º]?\s*)?(?P<ley>\d{4,5})|"
    r"Decreto\s+Legislativo\s+(?:N\.?[°º]?\s*)?(?P<dl>\d{2,4})|"
    r"Decreto\s+Supremo\s+(?:N\.?[°º]?\s*)?(?P<ds>\d{3}-\d{4}-[A-Z]{2,5})"
    r")",
    re.I,
)

NAMED_CODES = {
    "codigo penal": "DL-635",
    "codigo civil": "DL-295",
    "codigo procesal penal": "DL-957",
    "codigo procesal civil": "DL-768",
    "codigo tributario": "DS-133-2013-EF",
    "codigo de los ninos y adolescentes": "LEY-27337",
    "constitucion politica": "CON-1993",
    "constitucion politica del peru": "CON-1993",
}


def load_spij_catalog() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, dict[str, Any]]]]:
    """Load catalog metadata and parsed SPIJ articles from data/parsed/."""
    meta: dict[str, dict[str, Any]] = {}
    if CATALOG_PATH.exists():
        cat = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        for n in cat.get("norms") or []:
            meta[n["id"]] = n
    arts: dict[str, dict[str, dict[str, Any]]] = {}
    if PARSED.exists():
        for p in sorted(PARSED.glob("*.json")):
            doc = json.loads(p.read_text(encoding="utf-8"))
            nid = doc.get("id") or p.stem
            by_num: dict[str, dict[str, Any]] = {}
            for a in doc.get("articles") or []:
                num = str(a.get("num") or "").strip().upper()
                if num and num not in by_num:
                    by_num[num] = a
            arts[nid] = by_num
    return meta, arts


def _resolve_target_norm(target_text: str) -> tuple[str | None, str]:
    m = TARGET_LAW_RE.search(target_text)
    if not m:
        return None, ""
    raw = m.group(0).strip()
    if m.group("ley"):
        return f"LEY-{m.group('ley')}", raw
    if m.group("dl"):
        return f"DL-{m.group('dl')}", raw
    if m.group("ds"):
        return f"DS-{m.group('ds').upper()}", raw
    key = re.sub(r"\s+", " ", strip_accents_lower(raw)).strip()
    return NAMED_CODES.get(key), raw


def _extract_quoted_replacement(formula_norm: str, pos: int) -> str:
    """Extract the quoted statutory block right after 'en los siguientes términos:'."""
    tail = formula_norm[pos:pos + 3500]
    m = re.search(r'"([^"]{25,2800})"', tail)
    if m:
        return m.group(1).strip()
    # Fallback: take until next ordinal/article heading if quotes were mangled by OCR
    m2 = re.match(r"\s*([^\n]{25,1000}?)(?=\s+(?:PRIMERA|SEGUNDA|TERCERA|CUARTA|QUINTA|Art[ií]culo\s+\d+\.-|$))", tail)
    return m2.group(1).strip() if m2 else ""


def extract_spij_amendments(
    formula_text: str,
    catalog_meta: dict[str, dict[str, Any]],
    catalog_arts: dict[str, dict[str, dict[str, Any]]],
    *,
    ocr_mode: bool = False,
) -> list[dict[str, Any]]:
    """Mode 1: extract operative amendments/repeals and match against live SPIJ text."""
    cleaned = normalize_for_diff(clean_pdf_lines(formula_text))
    results: list[dict[str, Any]] = []
    seen_key: set[tuple[str, str, str]] = set()

    for m in AMEND_CLAUSE_RE.finditer(cleaned):
        verb_raw = strip_accents_lower(m.group("verb1") or m.group("verb2") or "")
        target = m.group("target").strip()
        tail = m.group("tail").strip()

        # Opus trap #2: reject internal cross-references ("modificado por la Primera DCM de la presente ley")
        if re.search(r"\bmodificado\s+por\s+la\b", target, re.I):
            continue

        if "derog" in verb_raw:
            op = "repeal"
        elif "incorpor" in verb_raw:
            op = "add"
        else:
            op = "amend"

        # Amendments/additions must be operative ("en los siguientes términos:" or followed by quoted text)
        if op in ("amend", "add") and not tail.endswith(":"):
            after_peek = cleaned[m.end():m.end() + 80]
            if '"' not in after_peek:
                continue

        norm_id, norm_raw = _resolve_target_norm(target)
        if not norm_id:
            continue

        # Extract article numbers mentioned in target (supports 307-A, 19, 48-A, etc.)
        art_nums = re.findall(r"\bart[ií]culos?\s+(\d+(?:-[A-Z])?)\b", target, re.I)
        if not art_nums:
            # Check for "Única Disposición Complementaria..." (Opus trap #3)
            md = re.search(r"\b((?:[ÚU]nica|Primera|Segunda|Tercera)\s+Disposici[óo]n\s+Complementaria\s+\w+)\b", target, re.I)
            art_nums = [md.group(1)] if md else ["GENERAL"]

        # Opus trap #7: detect partial inciso/literal/numeral modification (including plural 'literales')
        partial_m = re.search(
            r"\b(literales?\s+[a-z]\)(?:\s*,\s*[a-z]\))*(?:\s+y\s+[a-z]\))?|"
            r"incisos?\s+\d+|numerales?\s+\d+(?:\.\d+)?|p[áa]rrafos?\s+\w+)\b",
            target,
            re.I,
        )
        partial_scope = partial_m.group(1) if partial_m else None

        proposed_text = ""
        if op in ("amend", "add"):
            proposed_text = _extract_quoted_replacement(cleaned, m.end())
            # Also detect partial amendment when proposed quoted block omits early literals (e.g. '… e) ...')
            if not partial_scope and proposed_text and re.search(r"^(?:Art[ií]culo\s+\d+[^a-z]{0,40}\s+)?(?:\[\.\.\.\]|…|\.\.\.)?\s*[b-z]\)", proposed_text):
                partial_scope = "inciso/literal parcial"
        else:
            proposed_text = m.group(0).strip()

        for anum in art_nums[:3]:
            anum_up = anum.upper()
            dedup = (op, norm_id, anum_up)
            if dedup in seen_key:
                continue
            seen_key.add(dedup)

            norm_info = catalog_meta.get(norm_id)
            art_rec = (catalog_arts.get(norm_id) or {}).get(anum_up)
            in_catalog = art_rec is not None
            before_text = normalize_for_diff(art_rec.get("text") or "") if art_rec else ""

            vault_url = None
            spij_url = "https://spij.minjus.gob.pe/"
            if norm_info:
                spij_id = norm_info.get("spij_id") or norm_info.get("spij_code") or ""
                if spij_id:
                    spij_url = f"https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/{spij_id}"
                vault_url = f"/vault?nota=normas/{norm_slug(norm_id)}"
                if re.match(r"^\d+(?:-[A-Z])?$", anum_up) and in_catalog:
                    vault_url += f"#articulo-{anum_up.lower()}"

            if in_catalog:
                note = ""
            elif op == "add":
                note = "Artículo nuevo (incorporación): no tiene versión previa en la norma vigente."
            elif norm_info is not None:
                spij_id = norm_info.get("spij_id") or norm_info.get("spij_code") or ""
                code_s = f" {spij_id}" if spij_id else ""
                note = f"Cobertura parcial de {norm_id} (SPIJ{code_s}): el artículo no está en el snapshot parseado; consulte la versión oficial en el SPIJ."
            else:
                note = "Norma fuera del catálogo piloto de 85 normas: se muestra el texto literal propuesto en el proyecto."

            entry: dict[str, Any] = {
                "op": op,
                "norm_id": norm_id,
                "norm_name": (norm_info or {}).get("short_name") or norm_raw,
                "article": anum,
                "partial_scope": partial_scope,
                "in_catalog": in_catalog,
                "vault_url": vault_url if in_catalog else None,
                "spij_url": spij_url,
                "clause": m.group(0).strip()[:260],
                "before": before_text[:1200] if in_catalog else "",
                "after": proposed_text[:1200],
                "note": note,
                "ops": [],
            }
            if in_catalog and op == "amend" and proposed_text and not partial_scope:
                # Guard against partial-literal amendments whose quoted block omits >55% of the live article
                if len(before_text) > 500 and len(proposed_text) < len(before_text) * 0.45:
                    entry["note"] = "Modificación parcial detectada: se muestra el artículo vigente completo frente al bloque propuesto."
                else:
                    compact_ops, _, _ = compute_word_ops(before_text, proposed_text, ocr_mode=ocr_mode)
                    # If >65% of live words appear deleted while <20% are equal, show side-by-side instead of noisy red wall
                    del_w = sum(len(o[1].split()) for o in compact_ops if o[0] == "del")
                    eq_w = sum(len(o[1].split()) for o in compact_ops if o[0] == "eq") + sum(o[1] for o in compact_ops if o[0] == "skip")
                    if del_w > 45 and eq_w < del_w * 0.5:
                        entry["note"] = "Modificación parcial de literales o redacción integral: se muestran ambos textos lado a lado."
                    else:
                        entry["ops"] = compact_ops
            elif in_catalog and op == "amend" and partial_scope:
                entry["note"] = f"Modificación parcial ({partial_scope}): se muestra texto vigente completo frente a la cláusula propuesta."
            elif in_catalog and op == "repeal":
                entry["ops"] = [["del", before_text[:1200]]]
            results.append(entry)

    return results[:12]


# ---------------------------------------------------------------------------
# PDF extraction (native pdftotext + optional tesseract-ocr-spa fallback)
# ---------------------------------------------------------------------------

def run_tesseract_ocr(pdf_bytes: bytes, max_pages: int = 24) -> tuple[str, str]:
    """Linux/macOS fallback using pdftoppm + tesseract (spa). Never trusted for absences."""
    if not shutil.which("tesseract") or not shutil.which("pdftoppm"):
        return "", "pdf_no_ocr"
    with tempfile.TemporaryDirectory() as td:
        pdf_p = Path(td) / "in.pdf"
        pdf_p.write_bytes(pdf_bytes)
        prefix = str(Path(td) / "pg")
        subprocess.run(
            ["pdftoppm", "-png", "-r", "180", "-f", "1", "-l", str(max_pages), str(pdf_p), prefix],
            capture_output=True,
            timeout=90,
        )
        imgs = sorted(Path(td).glob("pg-*.png"))
        if not imgs:
            return "", "tesseract_0p"
        chunks: list[str] = []
        for img in imgs:
            res = subprocess.run(
                ["tesseract", str(img), "stdout", "-l", "spa", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if res.returncode == 0 and res.stdout:
                chunks.append(res.stdout)
        return "\n".join(chunks), f"tesseract_{len(imgs)}p"


def extract_version_text(pdf_bytes: bytes, allow_ocr: bool = True, max_ocr_pages: int = 12) -> tuple[str, str]:
    text, err = congreso_ci.run_pdftotext(pdf_bytes)
    if len(text.strip()) >= 400 and err is None:
        return text, "pdftotext"
    if allow_ocr:
        if sys.platform == "darwin" and congreso_ci.OCR_BIN.exists():
            txt, method = congreso_ci.extract_pdf_text(pdf_bytes, max_ocr_pages=max_ocr_pages, allow_ocr=True)
            if len(txt.strip()) >= 200:
                return txt, method
        txt, method = run_tesseract_ocr(pdf_bytes, max_pages=max_ocr_pages)
        if len(txt.strip()) >= 200:
            return txt, method
    return text, err or "pdftotext_empty"


def fetch_or_cache_version(
    pl: str,
    ver: dict[str, Any],
    cache_dir: Path,
    *,
    allow_ocr: bool = True,
) -> tuple[str, str, str]:
    """Download/extract a bill PDF version once, cached by archivo_id."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    aid = ver["archivo_id"]
    meta_p = cache_dir / f"{pl}__{aid}.meta.json"
    txt_p = cache_dir / f"{pl}__{aid}.txt"
    if meta_p.exists() and txt_p.exists():
        m = json.loads(meta_p.read_text(encoding="utf-8"))
        return txt_p.read_text(encoding="utf-8"), m["sha256"], m["method"]

    req = urllib.request.Request(ver["pdf_url"], headers={"User-Agent": "leyes-pe/0.5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        pdf_bytes = r.read()
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    max_pages = 16 if ver.get("stage") in ("autografa", "sustitutorio") else 8
    text, method = extract_version_text(pdf_bytes, allow_ocr=allow_ocr, max_ocr_pages=max_pages)
    txt_p.write_text(text, encoding="utf-8")
    meta_p.write_text(dump_pretty({"sha256": sha, "method": method, "bytes": len(pdf_bytes)}), encoding="utf-8")
    return text, sha, method


# ---------------------------------------------------------------------------
# Citizen Debate Q&A verification gate (zero LLM, verbatim PDF substring gate)
# ---------------------------------------------------------------------------

def validate_qa(
    qa_doc: dict[str, Any],
    texts_by_aid: dict[int, tuple[str, str]],
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Verify every Q&A entry has a verbatim normalized substring in its pinned SPLey PDF."""
    by_pl: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []
    for item in qa_doc.get("items") or []:
        qid = item.get("id") or "?"
        pl = item.get("pl") or ""
        aid = int(item.get("archivo_id") or 0)
        want_sha = (item.get("pdf_sha256") or "").strip().lower()
        quote = (item.get("quote") or "").strip()
        if not pl or not aid or not quote:
            errors.append(f"{qid}: missing pl, archivo_id, or quote")
            continue
        if aid in texts_by_aid:
            raw_text, actual_sha = texts_by_aid[aid]
            if want_sha and actual_sha.lower() != want_sha:
                errors.append(f"{qid}: sha256 mismatch ({actual_sha[:12]} != {want_sha[:12]})")
            hay = congreso_issues.normalize_quote(raw_text)
            needle = congreso_issues.normalize_quote(quote)
            if needle not in hay:
                errors.append(f"{qid}: quote not found verbatim in archivo {aid}")
                continue
        by_pl.setdefault(pl, []).append({
            "id": qid,
            "question": item["question"],
            "article": item["article"],
            "answer": item["answer"],
            "quote": quote,
            "archivo_id": aid,
            "pdf_sha256": want_sha,
            "pdf_url": pdf_url(aid),
        })
    return by_pl, errors


# ---------------------------------------------------------------------------
# Markdown projection (/md/congreso/diffs/<slug>.md)
# ---------------------------------------------------------------------------

def render_diff_markdown(payload: dict[str, Any]) -> str:
    lines: list[str] = [
        "---",
        f"pl: {payload['pl']}",
        f"estado: {payload['estado']}",
        f"generado: {payload['generated_at']}",
        f"versiones: {len(payload['versions'])}",
        "---",
        "",
        f"# Antes vs. Después: {payload['pl']}",
        "",
        payload["titulo"],
        "",
        f"- **Cámara:** {payload['camara']} · **Estado:** {payload['estado']}",
        f"- **Portal oficial SPLey:** {payload['portal_url']}",
        f"- **Vista interactiva:** https://leyes-pe.crafter.ing/congreso?pl={payload['pl']}#cambios",
        "",
        "## Versiones oficiales registradas",
        "",
        "| Etapa | Fecha | Archivo SPLey | Método | SHA-256 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for v in payload["versions"]:
        sha_s = f"`{v['sha256'][:12]}`" if v.get("sha256") else "n/d"
        lines.append(f"| {v['stage_label']} | {v['fecha']} | [{v['archivo_id']}]({v['pdf_url']}) | `{v.get('method', '')}` | {sha_s} |")

    if payload.get("version_diff"):
        vd = payload["version_diff"]
        lines += [
            "",
            f"## Evolución entre versiones ({vd['from_label']} -> {vd['to_label']})",
            "",
            f"**Calidad:** `{vd['quality']}` · {vd['summary']}",
            "",
        ]
        if vd.get("signal_changes"):
            lines.append("### Cambios clave detectados")
            for sc in vd["signal_changes"]:
                lines.append(f"- {sc['label']}")
            lines.append("")
        for u in vd.get("units") or []:
            lines.append(f"### {u['label']} (`{u['op']}`)")
            rendered = []
            for op in u.get("ops") or []:
                k = op[0]
                if k == "eq":
                    rendered.append(op[1])
                elif k == "skip":
                    rendered.append(f"[… {op[1]} palabras sin cambios …]")
                elif k == "del":
                    rendered.append(f"~~{op[1]}~~")
                elif k == "ins":
                    rendered.append(f"**{op[1]}**")
            lines.append(" ".join(rendered))
            lines.append("")

    if payload.get("spij_amendments"):
        lines += ["## Modificaciones y derogatorias frente al SPIJ vigente", ""]
        for am in payload["spij_amendments"]:
            lbl = f"{am['norm_id']} art. {am['article']} ({am['op']})"
            lines.append(f"### {lbl}")
            if am.get("note"):
                lines.append(f"*{am['note']}*")
            if am.get("before"):
                lines.append(f"- **Antes (SPIJ):** {am['before'][:400]}")
            if am.get("after"):
                lines.append(f"- **Propuesta (SPLey):** {am['after'][:400]}")
            lines.append("")

    if payload.get("qa"):
        lines += ["## Preguntas del debate (verificadas contra el PDF oficial)", ""]
        for q in payload["qa"]:
            lines.append(f"### {q['question']}")
            lines.append(f"{q['answer']} ({q['article']})")
            lines.append("")
            lines.append(f"> {q['quote']}")
            lines.append("")
            lines.append(f"Fuente: [PDF {q['archivo_id']}]({q['pdf_url']}) · SHA-256 `{q['pdf_sha256'][:12]}`")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def enforce_payload_budget(payload: dict[str, Any]) -> str:
    """Serialize payload deterministically, dropping smallest diff units first if > MAX_DIFF_BYTES."""
    raw = dump_json(payload)
    if len(raw.encode("utf-8")) <= MAX_DIFF_BYTES:
        return raw
    vd = payload.get("version_diff")
    if vd and vd.get("units"):
        units = list(vd["units"])
        while len(units) > 1 and len(raw.encode("utf-8")) > MAX_DIFF_BYTES:
            # Drop the unit with the fewest changed tokens (preserving DCM/DCT/DCF & major edits)
            def weight(u: dict[str, Any]) -> tuple[int, int]:
                sec_pri = 1 if u["id"].startswith(("DCM:", "DCT:", "DCF:", "DCD:")) else 0
                chg = sum(len(o[1].split()) for o in u.get("ops") or [] if o[0] in ("del", "ins"))
                return (sec_pri, chg)

            smallest_idx = min(range(len(units)), key=lambda idx: weight(units[idx]))
            units.pop(smallest_idx)
            vd["units"] = units
            vd["truncated"] = True
            raw = dump_json(payload)
    return raw


# ---------------------------------------------------------------------------
# CLI subcommands: detect, build, check
# ---------------------------------------------------------------------------

def select_target_bills(ci_doc: dict[str, Any], iss_doc: dict[str, Any], max_bills: int) -> list[dict[str, Any]]:
    tracked = {p for i in iss_doc.get("issues") or [] for p in i.get("pls") or []}
    bills = list(ci_doc.get("bills") or [])

    def rank(b: dict[str, Any]) -> tuple[int, int, str]:
        pl = b["proyecto_ley"]
        est = (b.get("estado") or "").upper()
        is_tr = 0 if pl in tracked else 1
        stage_p = 3
        if "AUTÓGRAFA" in est or "AUTOGRAFA" in est or "PUBLICADO" in est:
            stage_p = 0
        elif "APROBADO" in est or "DEBATE" in est or "AGENDA" in est:
            stage_p = 1
        elif "DICTAMEN" in est:
            stage_p = 2
        return (is_tr, stage_p, pl)

    bills.sort(key=rank)
    return bills[:max_bills]


def pick_stage_versions(vers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Select canonical representative per legislative stage (earliest original, latest subsequent)."""
    by_stage: dict[str, list[dict[str, Any]]] = {}
    for v in vers:
        by_stage.setdefault(v["stage"], []).append(v)
    picked: list[dict[str, Any]] = []
    for st in ("original", "dictamen", "sustitutorio", "autografa", "publicada"):
        lst = by_stage.get(st) or []
        if lst:
            picked.append(lst[0] if st == "original" else lst[-1])
    return picked


def cmd_detect(args: argparse.Namespace) -> int:
    ci_doc = json.loads(CI_PATH.read_text(encoding="utf-8"))
    iss_doc = json.loads(ISSUES_PATH.read_text(encoding="utf-8"))
    prev = json.loads(VERSIONS_PATH.read_text(encoding="utf-8")) if VERSIONS_PATH.exists() else {"bills": {}}
    prev_bills = prev.get("bills") or {}

    targets = select_target_bills(ci_doc, iss_doc, args.max_bills)
    changes: list[str] = []
    for b in targets:
        pl = b["proyecto_ley"]
        try:
            path = (
                f"/expediente/{congreso_ci.aes_param(str(b['per_par_id']))}/"
                f"{congreso_ci.aes_param(str(b['pley_num']))}?codTipoParl={b['cod_tipo_parl']}"
            )
            detail = congreso_ci.get_json(path).get("data") or {}
        except Exception as exc:
            print(f"[detect warn] {pl}: {exc}", file=sys.stderr)
            continue
        gen = detail.get("general") or {}
        cur_estado = (gen.get("desEstado") or b.get("estado") or "").strip()
        vers = pick_stage_versions(collect_versions_from_detail(detail))
        cur_aids = [v["archivo_id"] for v in vers]
        old = prev_bills.get(pl) or {}
        old_estado = old.get("estado") or ""
        old_aids = [int(v["archivo_id"]) for v in old.get("versions") or []]
        if cur_estado != old_estado or cur_aids != old_aids:
            changes.append(f"{pl}: estado {old_estado!r}->{cur_estado!r}, files {old_aids}->{cur_aids}")

    changed = bool(changes)
    for c in changes:
        print(f"  [change] {c}")
    print(f"CHANGED={'true' if changed else 'false'} (checked {len(targets)} bills, {len(changes)} changed)")
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
            fh.write(f"change_count={len(changes)}\n")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    ci_doc = json.loads(CI_PATH.read_text(encoding="utf-8"))
    iss_doc = json.loads(ISSUES_PATH.read_text(encoding="utf-8"))
    qa_doc = json.loads(QA_PATH.read_text(encoding="utf-8")) if QA_PATH.exists() else {"schema": SCHEMA, "items": []}
    catalog_meta, catalog_arts = load_spij_catalog()
    cache_dir = Path(args.cache_dir)

    targets = select_target_bills(ci_doc, iss_doc, args.max_bills)
    generated_at = ci_doc.get("scanned_at_utc") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    DIFFS_DIR.mkdir(parents=True, exist_ok=True)
    MD_DIFFS_DIR.mkdir(parents=True, exist_ok=True)
    for old_f in DIFFS_DIR.glob("*.json"):
        old_f.unlink()
    for old_m in MD_DIFFS_DIR.glob("*.md"):
        old_m.unlink()

    versions_manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "bills": {},
    }
    texts_by_aid: dict[int, tuple[str, str]] = {}
    built_payloads: list[dict[str, Any]] = []

    for b in targets:
        pl = b["proyecto_ley"]
        try:
            path = (
                f"/expediente/{congreso_ci.aes_param(str(b['per_par_id']))}/"
                f"{congreso_ci.aes_param(str(b['pley_num']))}?codTipoParl={b['cod_tipo_parl']}"
            )
            detail = congreso_ci.get_json(path).get("data") or {}
        except Exception as exc:
            print(f"[build warn] {pl}: {exc}", file=sys.stderr)
            continue

        gen = detail.get("general") or {}
        cur_estado = (gen.get("desEstado") or b.get("estado") or "").strip()
        vers = collect_versions_from_detail(detail)
        if not vers:
            continue

        picked = pick_stage_versions(vers)

        enriched: list[dict[str, Any]] = []
        ver_texts: dict[int, str] = {}
        for v in picked:
            try:
                txt, sha, method = fetch_or_cache_version(pl, v, cache_dir, allow_ocr=not args.disable_ocr)
            except Exception as exc:
                print(f"[pdf warn] {pl} {v['archivo_id']}: {exc}", file=sys.stderr)
                continue
            vv = dict(v)
            vv["sha256"] = sha
            vv["method"] = method
            vv["chars"] = len(txt)
            enriched.append(vv)
            ver_texts[v["archivo_id"]] = txt
            texts_by_aid[v["archivo_id"]] = (txt, sha)
            print(f"  [{pl}] {v['stage']:12s} {v['archivo_id']} ({method}, {len(txt)} chars)", flush=True)

        if not enriched:
            continue

        versions_manifest["bills"][pl] = {
            "estado": cur_estado,
            "versions": [
                {
                    "archivo_id": v["archivo_id"],
                    "fecha": v["fecha"],
                    "stage": v["stage"],
                    "nombre": v["nombre"],
                    "sha256": v["sha256"],
                    "method": v["method"],
                }
                for v in enriched
            ],
        }

        # Pick best pair for Mode 2: earliest native vs latest native (fallback to latest overall)
        native_vers = [v for v in enriched if not is_ocr_method(v["method"]) and v["chars"] >= MIN_USABLE_FORMULA_CHARS]
        pair_a: dict[str, Any] | None = None
        pair_b: dict[str, Any] | None = None
        if len(native_vers) >= 2:
            pair_a, pair_b = native_vers[0], native_vers[-1]
        elif len(enriched) >= 2:
            pair_a, pair_b = enriched[0], enriched[-1]

        version_diff = None
        if pair_a and pair_b and pair_a["archivo_id"] != pair_b["archivo_id"]:
            vd = compute_version_diff(
                ver_texts[pair_a["archivo_id"]],
                ver_texts[pair_b["archivo_id"]],
                method_a=pair_a["method"],
                method_b=pair_b["method"],
                stage_a=pair_a["stage"],
                stage_b=pair_b["stage"],
            )
            vd["from_id"] = pair_a["archivo_id"]
            vd["to_id"] = pair_b["archivo_id"]
            vd["from_label"] = f"{pair_a['stage_label']} ({pair_a['fecha']})"
            vd["to_label"] = f"{pair_b['stage_label']} ({pair_b['fecha']})"
            vd["from_sha"] = pair_a["sha256"]
            vd["to_sha"] = pair_b["sha256"]
            version_diff = vd

        # Mode 1 + Mode 3 on the latest usable text (prefer latest native over OCR)
        latest = native_vers[-1] if native_vers else enriched[-1]
        latest_formula = extract_formula_legal(ver_texts[latest["archivo_id"]], latest["stage"])
        spij_amendments = extract_spij_amendments(
            latest_formula,
            catalog_meta,
            catalog_arts,
            ocr_mode=is_ocr_method(latest["method"]),
        )
        signals = extract_impact_signals(latest_formula)

        # Keep bills that have either a real version diff or SPIJ amendments or >= 2 versions
        if not version_diff and not spij_amendments:
            continue

        slug = pl_slug(pl)
        built_payloads.append({
            "schema": SCHEMA,
            "pl": pl,
            "slug": slug,
            "titulo": b.get("titulo") or "",
            "camara": b.get("camara") or "",
            "estado": cur_estado,
            "bancada": b.get("bancada") or b.get("proponente") or "",
            "portal_url": b.get("portal_url") or "",
            "generated_at": generated_at,
            "versions": enriched,
            "version_diff": version_diff,
            "spij_amendments": spij_amendments,
            "signals": signals,
            "qa": [],
        })

    # Validate curated citizen Q&A strictly against the actual downloaded PDFs
    qa_by_pl, qa_errors = validate_qa(qa_doc, texts_by_aid)
    if qa_errors:
        for e in qa_errors:
            print(f"[QA GATE ERROR] {e}", file=sys.stderr)
        return 1

    index_items: list[dict[str, Any]] = []
    total_bytes = 0
    for payload in built_payloads:
        pl = payload["pl"]
        payload["qa"] = qa_by_pl.get(pl, [])
        slug = payload["slug"]
        raw_json = enforce_payload_budget(payload)
        jb = len(raw_json.encode("utf-8"))
        total_bytes += jb
        (DIFFS_DIR / f"{slug}.json").write_text(raw_json, encoding="utf-8")

        md_text = render_diff_markdown(payload)
        (MD_DIFFS_DIR / f"{slug}.md").write_text(md_text, encoding="utf-8")

        vd = payload.get("version_diff") or {}
        st = vd.get("stats") or {}
        index_items.append({
            "pl": pl,
            "slug": slug,
            "titulo": payload["titulo"][:140],
            "camara": payload["camara"],
            "estado": payload["estado"],
            "versions": len(payload["versions"]),
            "quality": vd.get("quality") or ("native" if payload["spij_amendments"] else "unusable"),
            "modified": st.get("modified", 0),
            "added": st.get("added", 0),
            "removed": st.get("removed", 0),
            "spij_hits": len(payload["spij_amendments"]),
            "qa_count": len(payload["qa"]),
            "bytes": jb,
            "summary": vd.get("summary") or f"{len(payload['spij_amendments'])} modificaciones frente al SPIJ.",
            "md_url": f"/md/congreso/diffs/{slug}.md",
        })

    # Put 00040-2026-2031-S first, then bills with most changes/QA
    index_items.sort(key=lambda x: (
        0 if x["pl"] == "00040-2026-2031-S" else 1,
        -(x["qa_count"] * 10 + x["modified"] + x["added"] + x["removed"] + x["spij_hits"]),
        x["pl"],
    ))

    index_doc = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "count": len(index_items),
        "items": index_items,
    }
    raw_idx = dump_json(index_doc)
    INDEX_OUT.write_text(raw_idx, encoding="utf-8")
    VERSIONS_PATH.write_text(dump_pretty(versions_manifest), encoding="utf-8")
    print(
        f"congreso_diff build OK: {len(index_items)} bills, "
        f"index={len(raw_idx.encode('utf-8'))} B, diffs_total={total_bytes} B, "
        f"qa_verified={sum(len(v) for v in qa_by_pl.values())}"
    )
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    errors: list[str] = []
    if not VERSIONS_PATH.exists():
        errors.append("missing data/congreso_versions.json")
    if not INDEX_OUT.exists():
        errors.append("missing web/congreso-diffs.json")
    if errors:
        for e in errors:
            print(f"[CHECK ERROR] {e}", file=sys.stderr)
        return 1

    raw_idx = INDEX_OUT.read_bytes()
    if len(raw_idx) > MAX_INDEX_BYTES:
        errors.append(f"web/congreso-diffs.json exceeds {MAX_INDEX_BYTES} B ({len(raw_idx)} B)")

    idx = json.loads(raw_idx.decode("utf-8"))
    man = json.loads(VERSIONS_PATH.read_text(encoding="utf-8"))
    total_b = 0
    for it in idx.get("items") or []:
        slug = it["slug"]
        jp = DIFFS_DIR / f"{slug}.json"
        mp = MD_DIFFS_DIR / f"{slug}.md"
        if not jp.exists():
            errors.append(f"missing {jp}")
            continue
        if not mp.exists():
            errors.append(f"missing {mp}")
            continue
        jb = jp.stat().st_size
        total_b += jb
        if jb > MAX_DIFF_BYTES:
            errors.append(f"{jp} exceeds {MAX_DIFF_BYTES} B ({jb} B)")
        doc = json.loads(jp.read_text(encoding="utf-8"))
        # Manifest SHA parity
        mb = (man.get("bills") or {}).get(doc["pl"]) or {}
        m_shas = {int(v["archivo_id"]): v["sha256"] for v in mb.get("versions") or []}
        for v in doc.get("versions") or []:
            aid = int(v["archivo_id"])
            if m_shas.get(aid) != v.get("sha256"):
                errors.append(f"{doc['pl']} archivo {aid}: sha256 mismatch vs manifest")
        md = mp.read_text(encoding="utf-8")
        if "[[" in md:
            errors.append(f"{mp} contains raw wikilink '[['")
        # If QA entries exist, verify pinned sha matches manifest
        for q in doc.get("qa") or []:
            qaid = int(q["archivo_id"])
            if qaid in m_shas and q.get("pdf_sha256") and m_shas[qaid] != q["pdf_sha256"]:
                errors.append(f"{doc['pl']} QA {q['id']}: sha256 mismatch vs manifest")

    if total_b > MAX_TOTAL_BYTES:
        errors.append(f"total diff JSONs exceed {MAX_TOTAL_BYTES} B ({total_b} B)")

    if errors:
        for e in errors:
            print(f"[CHECK ERROR] {e}", file=sys.stderr)
        return 1
    print(f"congreso_diff check OK: {len(idx.get('items') or [])} bills, index={len(raw_idx)} B, total={total_b} B")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_det = sub.add_parser("detect", help="Cheap SPLey check for new bill versions (no PDF downloads)")
    p_det.add_argument("--max-bills", type=int, default=20)

    p_bld = sub.add_parser("build", help="Download missing versions and build deterministic diffs")
    p_bld.add_argument("--max-bills", type=int, default=16)
    p_bld.add_argument("--cache-dir", default="/tmp/spley_diff_cache")
    p_bld.add_argument("--disable-ocr", action="store_true")

    sub.add_parser("check", help="Verify offline diff contracts, budgets, and manifest SHA parity")

    args = ap.parse_args(argv)
    if args.cmd == "detect":
        return cmd_detect(args)
    if args.cmd == "build":
        return cmd_build(args)
    if args.cmd == "check":
        return cmd_check(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
