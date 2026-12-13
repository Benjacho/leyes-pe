#!/usr/bin/env python3
"""Congreso collision issue lifecycle (`py/congreso_issues.py`).

Pure state machine behind the frozen `#01..#17` issues in `data/congreso_issues.json`.
The bot may only emit `abierto`, `cambio_texto_revisar`, `aprobado_con_error` or
`archivado`. Only a human review committed to `data/congreso_issue_reviews.json`
can move an issue to `corregido_verificado`.

    python3 py/congreso_issues.py status [--issues PATH] [--against PATH]
    python3 py/congreso_issues.py check --against HEAD
    python3 py/congreso_issues.py seed --numbers PATH [--out PATH]
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ISSUES_PATH = DATA / "congreso_issues.json"
REVIEWS_PATH = DATA / "congreso_issue_reviews.json"
COLLISIONS_PATH = DATA / "congreso_collisions.json"
CI_PATH = DATA / "congreso_ci.json"
CENSUS_PATH = DATA / "congreso_census_2026.json"

SCHEMA = 1

ABIERTO = "abierto"
CAMBIO_TEXTO_REVISAR = "cambio_texto_revisar"
APROBADO_CON_ERROR = "aprobado_con_error"
ARCHIVADO = "archivado"
CORREGIDO_VERIFICADO = "corregido_verificado"
STATES = (ABIERTO, CAMBIO_TEXTO_REVISAR, APROBADO_CON_ERROR, ARCHIVADO, CORREGIDO_VERIFICADO)
STATE_LABELS = {
    ABIERTO: "Abierto",
    CAMBIO_TEXTO_REVISAR: "Texto cambió · en revisión",
    APROBADO_CON_ERROR: "Aprobado con la observación vigente",
    ARCHIVADO: "Archivado",
    CORREGIDO_VERIFICADO: "Corregido · verificado",
}
BOT_STATES = frozenset({ABIERTO, CAMBIO_TEXTO_REVISAR, APROBADO_CON_ERROR, ARCHIVADO})
REVIEW_VERDICTS = frozenset({CORREGIDO_VERIFICADO, APROBADO_CON_ERROR})

PRESENT_EXACT = "present_exact"
PRESENT_FUZZY = "present_fuzzy"
INDETERMINATE = "indeterminate"
ABSENT = "absent"
PRESENT = frozenset({PRESENT_EXACT, PRESENT_FUZZY})
NEGATIVE = frozenset({ABSENT, INDETERMINATE})
VERDICT_RANK = {ABSENT: 0, INDETERMINATE: 1, PRESENT_FUZZY: 2, PRESENT_EXACT: 3}
VERDICT_LABELS = {
    PRESENT_EXACT: "presente (literal)",
    PRESENT_FUZZY: "presente (aproximada)",
    INDETERMINATE: "indeterminada",
    ABSENT: "ausente",
}

FUZZY_PRESENT = 0.90
FUZZY_ABSENT = 0.60
MIN_FUZZY_TOKENS = 8
MIN_TEXT_CHARS = 2000
CONFIRM_RUNS = 2
NATIVE_METHOD = "pdftotext"
LIMA = timezone(timedelta(hours=-5), "America/Lima")

EC_ARCHIVADO = "archivado"
EC_PUBLICADA = "publicada"
EC_AUTOGRAFA = "autografa"
EC_APROBADO_FINAL = "aprobado_final"
EC_APROBADO_PRIMERA = "aprobado_primera_camara"
EC_REMITIDO = "remitido_senado"
EC_ACTIVO = "activo"
EC_DESAPROBADO = "desaprobado"
EC_DESCONOCIDO = "desconocido"
APPROVED_CLASSES = frozenset({EC_PUBLICADA, EC_AUTOGRAFA, EC_APROBADO_FINAL})
INCONCLUSIVE_CLASSES = frozenset({EC_DESAPROBADO, EC_DESCONOCIDO})
ESTADO_CLASS_LABELS = {
    EC_ARCHIVADO: "archivado o retirado",
    EC_PUBLICADA: "publicada",
    EC_AUTOGRAFA: "autógrafa",
    EC_APROBADO_FINAL: "aprobado",
    EC_APROBADO_PRIMERA: "aprobado en la Cámara de Diputados (primera cámara)",
    EC_REMITIDO: "remitido al Senado",
    EC_ACTIVO: "en trámite",
    EC_DESAPROBADO: "desaprobado (se espera el archivo)",
    EC_DESCONOCIDO: "estado no reconocido",
}

ISSUE_KEY_ORDER = (
    "no", "id", "pls", "state", "since", "pending_change", "pre_archive_state",
    "quotes", "baseline", "latest_observed", "last_check", "history",
)
BASELINE_IMMUTABLE_KEYS = ("archivo_id", "stage", "stage_rank", "estado")

FORMULA_MARKER_RE = re.compile(
    r"TEXTO\s+SUSTITUTORIO|F[ÓO]RMULA\s+LEGAL|Ha\s+dado\s+la\s+(?:Ley|Resoluci[óo]n\s+Legislativa)\s+siguiente"
    r"|(?:^|\n)\s*Art[íi]culo\s+(?:1\b|[ÚU]nico\b|Primero\b)",
    re.I,
)
_ACTIVE_RE = re.compile(
    r"\b(?:EN COMISION|PRESENTAD[OA]|DICTAMEN|AGENDA|DEBATE|RECONSIDERACION|ORDEN DEL DIA|OBSERVAD[OA]"
    r"|DECRETAD[OA]|CUARTO INTERMEDIO|EN ESTUDIO)\b"
)
_QUOTE_TABLE = str.maketrans({
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u00ab": '"', "\u00bb": '"', "\u2033": '"',
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'", "\u00b4": "'", "`": "'",
    "\u2039": "'", "\u203a": "'",
})
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_DASH_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d]")
_SOFT_HYPHEN_RE = re.compile(r"\u00ad[ \t]*(?:\r\n|[\r\n\f\v])*[ \t]*")
_WRAP_LETTERS_RE = re.compile(r"([^\W\d_])-[ \t]*(?:\r\n|[\r\n\f\v])+[ \t]*([^\W\d_])")
_WRAP_ANY_RE = re.compile(r"-[ \t]*(?:\r\n|[\r\n\f\v])+[ \t]*")
_WS_RE = re.compile(r"\s+")
_TOKEN_RE = re.compile(r"\w+")


def _fold_upper(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return _WS_RE.sub(" ", s).strip().upper()


def normalize_text(text: str | None, join_hyphens: bool = True) -> str:
    """NFKC, soft/line-wrap hyphens, unified quotes and dashes, collapsed whitespace, casefold."""
    s = unicodedata.normalize("NFKC", text or "").translate(_ZERO_WIDTH)
    s = _SOFT_HYPHEN_RE.sub("", s)
    s = _DASH_RE.sub("-", s).translate(_QUOTE_TABLE)
    if join_hyphens:
        s = _WRAP_LETTERS_RE.sub(r"\1\2", s)
    s = _WRAP_ANY_RE.sub("-", s)
    return _WS_RE.sub(" ", s).strip().casefold()


def normalize_quote(quote: str | None) -> str:
    return normalize_text(quote).strip(" .,;:")


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def tokenize(normalized: str) -> list[str]:
    return _TOKEN_RE.findall(_strip_accents(normalized))


def _lcs(a: list[str], b: list[str]) -> int:
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else (prev[j + 1] if prev[j + 1] > cur[j] else cur[j]))
        prev = cur
    return prev[-1]


def token_window_ratio(quote_tokens: list[str], doc_tokens: list[str]) -> float:
    """Best fraction of the quote's tokens found in order inside one window of the document.

    The window is wider than the quote so injected page headers, footers and
    signature stamps do not break the match. Windows whose bag-of-tokens overlap
    cannot beat the best ordered match are skipped, so the result is exact above
    half the quote length and an upper bound below it.
    """
    n = len(quote_tokens)
    if n == 0 or not doc_tokens:
        return 0.0
    width = min(len(doc_tokens), n + max(30, n))
    need = Counter(quote_tokens)
    have: Counter[str] = Counter()
    inter = 0
    floor = max(1, n // 2)
    best = 0
    best_inter = 0

    def add(tok: str) -> None:
        nonlocal inter
        if tok in need:
            if have[tok] < need[tok]:
                inter += 1
            have[tok] += 1

    def drop(tok: str) -> None:
        nonlocal inter
        if tok in need:
            have[tok] -= 1
            if have[tok] < need[tok]:
                inter -= 1

    for tok in doc_tokens[:width]:
        add(tok)
    last_start = len(doc_tokens) - width
    for start in range(last_start + 1):
        if start:
            drop(doc_tokens[start - 1])
            add(doc_tokens[start + width - 1])
        if inter > best_inter:
            best_inter = inter
        if inter > best and inter >= floor and (doc_tokens[start] in need or start == last_start):
            best = max(best, _lcs(quote_tokens, doc_tokens[start : start + width]))
            if best == n:
                break
    if best == 0:
        return round(best_inter / n, 4)
    return round(best / n, 4)


class PreparedText:
    __slots__ = ("joined", "kept", "_tok_joined", "_tok_kept")

    def __init__(self, text: str | None) -> None:
        self.joined = normalize_text(text, True)
        self.kept = normalize_text(text, False)
        self._tok_joined: list[str] | None = None
        self._tok_kept: list[str] | None = None

    @property
    def tokens_joined(self) -> list[str]:
        if self._tok_joined is None:
            self._tok_joined = tokenize(self.joined)
        return self._tok_joined

    @property
    def tokens_kept(self) -> list[str]:
        if self._tok_kept is None:
            self._tok_kept = self.tokens_joined if self.kept == self.joined else tokenize(self.kept)
        return self._tok_kept


@lru_cache(maxsize=32)
def _prepared(text: str) -> PreparedText:
    return PreparedText(text)


@lru_cache(maxsize=1024)
def _match_cached(quote: str, text: str) -> tuple[str, float]:
    q = normalize_quote(quote)
    if not q:
        return INDETERMINATE, 0.0
    doc = _prepared(text)
    if q in doc.joined or q in doc.kept:
        return PRESENT_EXACT, 1.0
    qt = tokenize(q)
    if len(qt) < MIN_FUZZY_TOKENS:
        return INDETERMINATE, 0.0
    ratio = token_window_ratio(qt, doc.tokens_joined)
    if ratio < FUZZY_PRESENT and doc.tokens_kept is not doc.tokens_joined:
        ratio = max(ratio, token_window_ratio(qt, doc.tokens_kept))
    if ratio >= FUZZY_PRESENT:
        return PRESENT_FUZZY, ratio
    if ratio < FUZZY_ABSENT:
        return ABSENT, ratio
    return INDETERMINATE, ratio


def match_quote(quote: str | None, text: str | None) -> tuple[str, float]:
    """Quote ladder against the FULL extracted text: exact, ordered-token fuzzy, absent or indeterminate."""
    return _match_cached(quote or "", text or "")


def has_formula_marker(text: str | None) -> bool:
    return bool(FORMULA_MARKER_RE.search(text or ""))


def stage_rank(stage: str | None) -> int:
    u = _fold_upper(stage)
    if "SUSTITUTORIO" in u or "TEXTO APROBADO" in u or "AUTOGRAFA" in u:
        return 3
    if "DICTAMEN" in u:
        return 2
    if "PROYECTO" in u or "PROPOSICION" in u:
        return 1
    return 0


def chamber_of(pl: str | None) -> str:
    s = (pl or "").strip().upper()
    if s.endswith("-S"):
        return "S"
    if s.endswith("-CR"):
        return "C"
    if s.endswith("-CD"):
        return "D"
    return ""


def classify_estado(estado: str | None, chamber: str | None = "") -> str:
    u = _fold_upper(estado)
    if not u:
        return EC_DESCONOCIDO
    if re.search(r"\bDESAPROBAD[OA]S?\b", u):
        return EC_DESAPROBADO
    if re.search(r"\bARCHIVAD[OA]S?\b|\bAL ARCHIVO\b|\bRETIRAD[OA]S?\b", u):
        return EC_ARCHIVADO
    if re.search(r"\bPUBLICAD[OA]S?\b", u):
        return EC_PUBLICADA
    if re.search(r"\bOBSERVAD[OA]S?\b", u):
        return EC_ACTIVO
    if re.search(r"\bAUTOGRAFA\b", u):
        return EC_AUTOGRAFA
    if re.search(r"\bAPROBAD[OA]S?\b", u):
        return EC_APROBADO_FINAL if (chamber or "").upper() in ("S", "C") else EC_APROBADO_PRIMERA
    if "REMITID" in u and "SENADO" in u:
        return EC_REMITIDO
    if _ACTIVE_RE.search(u):
        return EC_ACTIVO
    return EC_DESCONOCIDO


def is_approved_estado(estado: str | None, chamber: str | None = "") -> bool:
    return classify_estado(estado, chamber) in APPROVED_CLASSES


def archivo_id_from_url(url: str | None) -> str | None:
    m = re.search(r"/archivo/([^/?#]+)/pdf", url or "")
    if not m:
        return None
    seg = m.group(1).replace("-", "+").replace("_", "/")
    seg += "=" * (-len(seg) % 4)
    try:
        raw = base64.b64decode(seg, validate=True).decode("ascii").strip()
    except (ValueError, UnicodeDecodeError):
        return None
    return raw if raw.isdigit() else None


def lima_date(iso_utc: str | None = None) -> str:
    if iso_utc:
        dt = datetime.fromisoformat(iso_utc.replace("Z", "+00:00"))
    else:
        dt = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LIMA).date().isoformat()


def utc_stamp(iso_utc: str | None = None) -> str:
    dt = datetime.fromisoformat(iso_utc.replace("Z", "+00:00")) if iso_utc else datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def quotes_from_finding(f: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}

    def put(pl: str | None, q: str | None) -> None:
        if pl and q and q.strip():
            out.setdefault(pl, [])
            if q not in out[pl]:
                out[pl].append(q)

    put(f.get("proyecto_ley"), f.get("bill_quote"))
    put(f.get("proyecto_ley"), f.get("secondary_bill_quote"))
    put(f.get("other_proyecto_ley"), f.get("other_bill_quote"))
    for b in f.get("bills") or []:
        if isinstance(b, dict):
            put(b.get("proyecto_ley"), b.get("bill_quote") or b.get("quote"))
    return out


def pls_from_finding(f: dict) -> list[str]:
    pls: list[str] = []
    for pl in [f.get("proyecto_ley"), f.get("other_proyecto_ley")] + [
        b.get("proyecto_ley") if isinstance(b, dict) else b for b in (f.get("bills") or [])
    ]:
        if pl and pl not in pls:
            pls.append(pl)
    return pls


def tracked_pls_from_collisions(col: dict) -> list[str]:
    """Every PL the published site depends on: finding PLs, deep-reviewed PLs and clean PLs."""
    pls: set[str] = set()
    for f in col.get("findings") or []:
        pls.update(pls_from_finding(f))
    pls.update(col.get("bills_deep_reviewed_ids") or [])
    for c in col.get("bills_clean_zero_upheld") or []:
        if isinstance(c, dict) and c.get("proyecto_ley"):
            pls.add(c["proyecto_ley"])
        elif isinstance(c, str):
            pls.add(c)
    return sorted(pls)


def issue_pls_from_collisions(col: dict) -> list[str]:
    pls: set[str] = set()
    for f in col.get("findings") or []:
        pls.update(pls_from_finding(f))
    return sorted(pls)


def _observed_from(a: dict, today: str, reviewed: bool = False) -> dict:
    """Newest checked document of a PL. `baseline` stays pinned to the audited PDF that holds the quote."""
    return {
        "archivo_id": a["archivo_id"],
        "pdf_sha256": a["pdf_sha256"],
        "stage": a["stage"],
        "stage_rank": a["stage_rank"],
        "estado": a["estado"],
        "quote": a["verdict"],
        "date": today,
        "reviewed": reviewed,
    }


def _reference(issue: dict, pl: str) -> dict:
    """Document the bot last confirmed for a PL: the latest observed one, else the immutable baseline."""
    return ((issue.get("latest_observed") or {}).get(pl)) or ((issue.get("baseline") or {}).get(pl)) or {}


def _same_doc(ref: dict, archivo: str | None, sha: str | None) -> bool:
    ref_id = str(ref["archivo_id"]) if ref.get("archivo_id") not in (None, "") else None
    ref_sha = ref.get("pdf_sha256")
    return ref_id is not None and archivo == ref_id and not (sha and ref_sha and sha != ref_sha)


def _issue_quotes(issue: dict, pl: str) -> list[str]:
    return [q for q in ((issue.get("quotes") or {}).get(pl) or []) if q and q.strip()]


def analyze_pl(issue: dict, pl: str, obs: dict | None) -> dict:
    base = (issue.get("baseline") or {}).get(pl) or {}
    ref = _reference(issue, pl)
    a: dict = {
        "pl": pl, "listed": False, "estado": "", "estado_class": EC_DESCONOCIDO, "doc": "unknown",
        "doc_reason": "", "archivo_id": None, "pdf_sha256": None, "stage": "", "stage_rank": 0,
        "method": "", "verdict": None, "ratio": None, "positive_ok": False, "negative_ok": False,
        "negative_reason": "", "lower_stage": False, "text": "", "evidence": False,
    }
    if obs is None:
        a["doc_reason"] = a["negative_reason"] = "sin observación en esta corrida"
        return a
    a["listed"] = bool(obs.get("listed", True))
    a["estado"] = re.sub(r"\s+", " ", obs.get("estado") or "").strip()
    if a["listed"]:
        a["estado_class"] = classify_estado(a["estado"], obs.get("ctp") or chamber_of(pl))
    text = obs.get("text") or ""
    archivo = obs.get("archivo_id")
    archivo = str(archivo).strip() if archivo not in (None, "") else None
    a.update(
        archivo_id=archivo,
        pdf_sha256=obs.get("pdf_sha256") or None,
        stage=obs.get("document_stage") or obs.get("stage") or "",
        method=obs.get("method") or obs.get("extraction_method") or "",
        text=text,
    )
    a["stage_rank"] = int(obs["stage_rank"]) if obs.get("stage_rank") is not None else stage_rank(a["stage"])
    if not obs.get("fetch_ok"):
        a["doc_reason"] = "descarga fallida" + (f" ({obs['error']})" if obs.get("error") else "")
    elif archivo is None:
        a["doc_reason"] = "sin archivo PDF en el expediente"
    elif not obs.get("pdf_ok"):
        a["doc_reason"] = "la respuesta no es un PDF válido"
    elif obs.get("is_cover"):
        a["doc_reason"] = "el documento elegido es un oficio o carátula"
    else:
        a["doc"] = "unchanged" if _same_doc(ref, archivo, a["pdf_sha256"]) else "changed"
    a["positive_ok"] = a["doc"] != "unknown" and bool(text.strip())
    marker = obs["has_formula_marker"] if "has_formula_marker" in obs else has_formula_marker(text)
    if a["doc"] == "unknown":
        a["negative_reason"] = a["doc_reason"]
    elif a["method"] != NATIVE_METHOD:
        a["negative_reason"] = f"texto no nativo ({a['method'] or 'sin método'}); una ausencia solo cuenta con pdftotext"
    elif len(text) < MIN_TEXT_CHARS:
        a["negative_reason"] = f"texto incompleto ({len(text)} caracteres, mínimo {MIN_TEXT_CHARS})"
    elif not marker:
        a["negative_reason"] = "sin marcador de fórmula legal"
    else:
        a["negative_ok"] = True
    quotes = _issue_quotes(issue, pl)
    if a["positive_ok"] and quotes:
        results = [match_quote(q, text) for q in quotes]
        a["verdict"] = min((v for v, _ in results), key=VERDICT_RANK.__getitem__)
        a["ratio"] = min(r for _, r in results)
    floor = max(int(base.get("stage_rank") or 0), int(ref.get("stage_rank") or 0))
    if a["doc"] == "changed" and a["stage_rank"] < floor:
        a["lower_stage"] = True
    a["evidence"] = a["positive_ok"] and a["verdict"] in PRESENT
    return a


def _pl_note(a: dict) -> str:
    parts = [f"{a['pl']}: {a['estado'] or 'sin estado'}"]
    if a["estado_class"] in (EC_APROBADO_PRIMERA, EC_REMITIDO, EC_DESAPROBADO, EC_DESCONOCIDO) and a["listed"]:
        parts.append(ESTADO_CLASS_LABELS[a["estado_class"]])
    if not a["listed"]:
        parts.append("estado no vigente (no figura en el listado SPLey de esta corrida)")
    if a["doc"] == "unknown":
        parts.append(f"documento no verificable ({a['doc_reason']})")
        return ", ".join(parts)
    rel = "mismo documento" if a["doc"] == "unchanged" else "documento nuevo"
    parts.append(f"{rel} (archivo {a['archivo_id']}, {a['stage'] or 'etapa desconocida'})")
    if a["lower_stage"]:
        parts.append("etapa inferior a la línea base, se ignora")
    if a["verdict"]:
        parts.append(f"cita {VERDICT_LABELS[a['verdict']]} ({a['ratio']:.2f})")
    if not a["negative_ok"] and a["verdict"] not in PRESENT:
        parts.append(a["negative_reason"])
    return ", ".join(parts)


def _review_pl(review: dict, issue: dict) -> str | None:
    pl = review.get("pl")
    if pl:
        return pl if pl in issue["pls"] else None
    return issue["pls"][0] if len(issue["pls"]) == 1 else None


def select_review(issue: dict, analyses: dict[str, dict], reviews: list[dict]) -> tuple[dict | None, list[str]]:
    """Return the accepted human review for the CURRENT document, plus warnings for rejected ones."""
    warnings: list[str] = []
    accepted: dict | None = None
    seen_archivos = {
        str((h.get("review") or {}).get("archivo_id"))
        for h in issue.get("history") or []
        if (h.get("review") or {}).get("archivo_id")
    }
    all_approved = all(a["estado_class"] in APPROVED_CLASSES for a in analyses.values())
    for r in reviews:
        if r.get("issue_id") != issue["id"]:
            continue
        tag = f"{issue['id']} revisión archivo {r.get('archivo_id')}"
        verdict = r.get("verdict")
        if verdict not in REVIEW_VERDICTS:
            warnings.append(f"{tag}: rechazada, veredicto {verdict!r} no válido")
            continue
        pl = _review_pl(r, issue)
        if pl is None:
            warnings.append(f"{tag}: rechazada, PL {r.get('pl')!r} no pertenece al issue")
            continue
        a = analyses[pl]
        if not a["positive_ok"] or not a["archivo_id"]:
            warnings.append(f"{tag}: rechazada, el documento actual de {pl} no es verificable ({a['doc_reason'] or 'sin texto'})")
            continue
        if a["lower_stage"]:
            warnings.append(f"{tag}: rechazada, el documento {a['archivo_id']} ({a['stage'] or 'etapa desconocida'}) es de una etapa inferior a la línea base")
            continue
        if str(r.get("archivo_id") or "") != a["archivo_id"]:
            if str(r.get("archivo_id")) not in seen_archivos:
                warnings.append(f"{tag}: rechazada, el archivo_id no coincide con el documento actual {a['archivo_id']}")
            continue
        if r.get("pdf_sha256") and r["pdf_sha256"] != a["pdf_sha256"]:
            warnings.append(f"{tag}: rechazada, el pdf_sha256 no coincide con el documento actual")
            continue
        if verdict == CORREGIDO_VERIFICADO:
            fixed = (r.get("fixed_quote") or "").strip()
            if not fixed:
                warnings.append(f"{tag}: rechazada, falta fixed_quote")
                continue
            if match_quote(fixed, a["text"])[0] != PRESENT_EXACT:
                warnings.append(f"{tag}: rechazada, fixed_quote no figura literalmente en el documento actual")
                continue
            if not a["negative_ok"]:
                warnings.append(f"{tag}: rechazada, no se puede verificar la ausencia de la cita original ({a['negative_reason']})")
                continue
            quotes = _issue_quotes(issue, pl)
            if not quotes:
                warnings.append(f"{tag}: rechazada, el issue no tiene cita original para {pl}")
                continue
            absent_q = (r.get("verified_absent_quote") or "").strip()
            def _is_absent(sub: str) -> bool:
                sv, sr = match_quote(sub, a["text"])
                return sv not in PRESENT and sr < FUZZY_ABSENT
            contradiction_resolved = (
                len(quotes) >= 2
                and bool(absent_q)
                and any(normalize_quote(absent_q) in normalize_quote(q) for q in quotes)
                and _is_absent(absent_q)
            )
            lingering = []
            if not contradiction_resolved:
                for i, q in enumerate(quotes, 1):
                    mv, mr = match_quote(q, a["text"])
                    if mv in PRESENT:
                        lingering.append((i, mr))
                    elif mr >= FUZZY_ABSENT:
                        if (
                            absent_q
                            and normalize_quote(absent_q) in normalize_quote(q)
                            and _is_absent(absent_q)
                        ):
                            continue
                        lingering.append((i, mr))
            if lingering:
                which = ", ".join(f"cita {i} de {len(quotes)} (ratio {r:.2f})" for i, r in lingering)
                warnings.append(f"{tag}: rechazada, la cita original sigue en el documento: {which}")
                continue
        elif not all_approved:
            warnings.append(f"{tag}: rechazada, SPLey no registra aprobación final para todos los PL")
            continue
        accepted = {**r, "pl": pl}
    return accepted, warnings


def _trigger_pl(issue: dict) -> str | None:
    for h in reversed(issue.get("history") or []):
        if h.get("to") == issue.get("state"):
            return h.get("pl") or (h.get("review") or {}).get("pl")
    return None


def evaluate_issue(
    issue: dict,
    obs_by_pl: dict[str, dict],
    reviews: list[dict] | dict | None,
    today: str,
    now: str | None = None,
    *,
    advance_confirm: bool = True,
) -> tuple[dict, dict]:
    """Pure transition: return (updated_issue, {"events", "warnings"}) without mutating inputs."""
    new = copy.deepcopy(issue)
    now = now or f"{today}T00:00:00Z"
    reviews_list = (reviews or {}).get("reviews", []) if isinstance(reviews, dict) else list(reviews or [])
    new.setdefault("history", [])
    new.setdefault("pending_change", None)
    new.setdefault("pre_archive_state", None)
    new.setdefault("baseline", {})
    events: list[dict] = []
    warnings: list[str] = []
    analyses = {pl: analyze_pl(new, pl, obs_by_pl.get(pl)) for pl in new["pls"]}
    order = list(new["pls"])

    for pl, a in analyses.items():
        if a["doc"] == "changed" or not a["pdf_sha256"]:
            continue
        for slot in (new["baseline"].get(pl), (new.get("latest_observed") or {}).get(pl)):
            if slot is not None and str(slot.get("archivo_id")) == a["archivo_id"] and not slot.get("pdf_sha256"):
                slot["pdf_sha256"] = a["pdf_sha256"]

    def observe(a: dict, reviewed: bool = False) -> None:
        new.setdefault("latest_observed", {})[a["pl"]] = _observed_from(a, today, reviewed)

    def unverified(pls: list[str]) -> str:
        parts = []
        for pl in pls:
            a = analyses[pl]
            if a["doc"] == "unknown":
                why = a["doc_reason"]
            elif not a["text"].strip():
                why = f"sin texto extraído ({a['method'] or 'sin método'})"
            elif a["lower_stage"]:
                why = "documento de etapa inferior"
            else:
                why = f"cita {VERDICT_LABELS.get(a['verdict'], 'sin verificar')}"
            parts.append(f"{pl}: {why}")
        return "; ".join(parts)

    def transition(to: str, reason: str, **extra) -> None:
        frm = new["state"]
        if frm == to:
            return
        entry = {"date": today, "from": frm, "to": to, "reason": reason}
        entry.update({k: v for k, v in extra.items() if v is not None})
        new["history"].append(entry)
        new["state"] = to
        new["since"] = today
        events.append({"id": new["id"], "no": new.get("no"), **entry})

    def finish(result: str, extra_notes: list[str] | None = None) -> tuple[dict, dict]:
        notes = list(extra_notes or []) + [_pl_note(analyses[pl]) for pl in order]
        new["last_check"] = {
            "at": now,
            "result": "transicion" if events else result,
            "detail": ". ".join(n.rstrip(".") for n in notes if n) + ".",
            "observed": {
                pl: {
                    "estado": analyses[pl]["estado"],
                    "estado_class": analyses[pl]["estado_class"],
                    "archivo_id": analyses[pl]["archivo_id"],
                    "pdf_sha256": analyses[pl]["pdf_sha256"],
                    "stage": analyses[pl]["stage"],
                    "method": analyses[pl]["method"],
                    "quote": analyses[pl]["verdict"],
                    "ratio": analyses[pl]["ratio"],
                    "evidence": analyses[pl]["evidence"],
                }
                for pl in order
            },
        }
        return _ordered_issue(new), {"events": events, "warnings": warnings}

    archived = [analyses[pl] for pl in order if analyses[pl]["listed"] and analyses[pl]["estado_class"] == EC_ARCHIVADO]
    if archived:
        reason = "; ".join(f"SPLey registra «{a['estado']}» en {a['pl']}" for a in archived)
        if new["state"] != ARCHIVADO:
            new["pre_archive_state"] = new["state"]
            new["pending_change"] = None
            transition(ARCHIVADO, reason, pl=archived[0]["pl"])
            return finish("transicion")
        return finish("sin_cambios", ["Sigue archivado"])

    unknown = [analyses[pl] for pl in order if not analyses[pl]["listed"] or analyses[pl]["estado_class"] in INCONCLUSIVE_CLASSES]
    if new["state"] == ARCHIVADO:
        if unknown:
            return finish("inconcluso", ["Archivado; el estado actual no permite confirmar una reactivación"])
        restore = new.get("pre_archive_state") if new.get("pre_archive_state") in STATES else ABIERTO
        if restore == ARCHIVADO:
            restore = ABIERTO
        new["pre_archive_state"] = None
        transition(restore, "Reactivado en SPLey: " + "; ".join(f"{pl} «{analyses[pl]['estado']}»" for pl in order))
    if unknown:
        return finish("inconcluso", ["Estado SPLey no concluyente; no se cambia el estado del issue"])

    accepted, review_warnings = select_review(new, analyses, reviews_list)
    warnings.extend(review_warnings)
    if accepted:
        a = analyses[accepted["pl"]]
        review_ref = {
            "pl": accepted["pl"],
            "archivo_id": a["archivo_id"],
            "pdf_sha256": a["pdf_sha256"],
            "reviewer": accepted.get("reviewer"),
            "date": accepted.get("date"),
        }
        review_ref = {k: v for k, v in review_ref.items() if v is not None}
        if accepted["verdict"] == CORREGIDO_VERIFICADO and new["state"] != CORREGIDO_VERIFICADO:
            observe(a, reviewed=True)
            new["pending_change"] = None
            transition(
                CORREGIDO_VERIFICADO,
                f"Revisión humana verificada: archivo {a['archivo_id']} contiene la cita corregida y ya no la cita observada",
                pl=accepted["pl"],
                review=review_ref,
            )
            return finish("transicion")
        if accepted["verdict"] == APROBADO_CON_ERROR and new["state"] != APROBADO_CON_ERROR:
            observe(a, reviewed=True)
            new["pending_change"] = None
            transition(
                APROBADO_CON_ERROR,
                f"Revisión humana confirma la observación en el texto aprobado (archivo {a['archivo_id']})",
                pl=accepted["pl"],
                review=review_ref,
            )
            return finish("transicion")

    all_approved = all(analyses[pl]["estado_class"] in APPROVED_CLASSES for pl in order)

    if new["state"] == CORREGIDO_VERIFICADO:
        entry = _latest_entry_to(new, CORREGIDO_VERIFICADO) or {}
        ref = entry.get("review") or {}
        rpl = ref.get("pl") or _trigger_pl(new)
        a = analyses.get(rpl) if rpl else None
        if (
            a is not None
            and a["doc"] != "unknown"
            and not a["lower_stage"]
            and not a["evidence"]
            and not _same_doc({"archivo_id": ref.get("archivo_id"), "pdf_sha256": ref.get("pdf_sha256")}, a["archivo_id"], a["pdf_sha256"])
        ):
            observe(a)
            new["pending_change"] = None
            transition(
                CAMBIO_TEXTO_REVISAR,
                f"El archivo {a['archivo_id']} ({a['stage'] or 'etapa desconocida'}) de {rpl} reemplaza al archivo revisado "
                f"{ref.get('archivo_id')} y no tiene revisión humana; la corrección debe verificarse de nuevo",
                pl=rpl,
                archivo_id=a["archivo_id"],
                previous_archivo_id=ref.get("archivo_id"),
            )
            return finish("transicion")

    if new["state"] in (CAMBIO_TEXTO_REVISAR, CORREGIDO_VERIFICADO):
        trigger = _trigger_pl(new)
        hits = [
            analyses[pl]
            for pl in order
            if (trigger is None or pl == trigger)
            and analyses[pl]["evidence"]
            and not analyses[pl]["lower_stage"]
        ]
        if hits:
            for a in hits:
                if a["doc"] == "changed":
                    observe(a)
            new["pending_change"] = None
            standing_all = all(
                analyses[pl]["doc"] == "unchanged" or analyses[pl] in hits for pl in order
            )
            evidence_all = all(analyses[pl]["evidence"] for pl in order)
            if all_approved and standing_all and evidence_all:
                target = APROBADO_CON_ERROR
            elif all_approved:
                target = CAMBIO_TEXTO_REVISAR
            else:
                target = ABIERTO
            where = ", ".join(f"{a['pl']} (archivo {a['archivo_id']}, {VERDICT_LABELS[a['verdict']]})" for a in hits)
            if target == new["state"]:
                return finish("sin_cambios", [
                    f"La cita observada figura en {where}, pero no se puede confirmar en todos los PL aprobados ({unverified([pl for pl in order if not analyses[pl]['evidence']])})"
                ])
            transition(target, "La cita observada vuelve a figurar en " + where, pl=hits[0]["pl"], archivo_id=hits[0]["archivo_id"])
            return finish("transicion")
        inconclusive = any(analyses[pl]["doc"] == "unknown" for pl in order)
        return finish("inconcluso" if inconclusive else "sin_cambios")

    standing: dict[str, bool | None] = {}
    present_new: list[dict] = []
    candidates: list[dict] = []
    inconclusive: list[dict] = []
    for pl in order:
        a = analyses[pl]
        if a["doc"] == "unknown":
            standing[pl] = None
            inconclusive.append(a)
            continue
        if a["doc"] == "unchanged":
            standing[pl] = True
            if a["verdict"] in NEGATIVE and a["negative_ok"]:
                warnings.append(
                    f"{new['id']} {pl}: la cita no aparece en el documento ya verificado (archivo {a['archivo_id']}); revisar el extractor"
                )
            continue
        if a["lower_stage"]:
            standing[pl] = True
            continue
        if a["evidence"]:
            standing[pl] = True
            present_new.append(a)
            continue
        if a["verdict"] in NEGATIVE and a["negative_ok"] and (new["baseline"].get(pl) or {}).get("archivo_id"):
            standing[pl] = False
            candidates.append(a)
            continue
        standing[pl] = None
        inconclusive.append(a)

    notes: list[str] = []
    result = "inconcluso" if inconclusive else "sin_cambios"

    if new["state"] == APROBADO_CON_ERROR and not all_approved:
        transition(ABIERTO, "SPLey ya no registra aprobación final: " + "; ".join(f"{pl} «{analyses[pl]['estado']}»" for pl in order))

    for a in present_new:
        observe(a)
        notes.append(f"Documento más reciente de {a['pl']}: archivo {a['archivo_id']} ({a['stage']}), la cita sigue vigente; la línea base auditada no cambia")
        if result == "sin_cambios":
            result = "linea_base_actualizada"

    if new["state"] == ABIERTO and all_approved and not candidates:
        approval = "; ".join(f"{pl} «{analyses[pl]['estado']}»" for pl in order)
        if all(standing[pl] for pl in order) and all(analyses[pl]["evidence"] for pl in order):
            new["pending_change"] = None
            transition(
                APROBADO_CON_ERROR,
                f"SPLey registra aprobación ({approval}) y la cita observada figura en el texto vigente",
                pl=order[0],
            )
            return finish("transicion", notes)
        if not inconclusive:
            missing = [pl for pl in order if not analyses[pl]["evidence"]]
            new["pending_change"] = None
            transition(
                CAMBIO_TEXTO_REVISAR,
                f"SPLey registra aprobación ({approval}) pero el texto vigente no permite confirmar la cita observada "
                f"({unverified(missing)}); requiere revisión humana",
                pl=missing[0],
            )
            return finish("transicion", [f"Aprobado sin evidencia textual de la cita: {unverified(missing)}"] + notes)

    pend = new.get("pending_change")
    if candidates:
        cand = candidates[0]
        same = (
            isinstance(pend, dict)
            and pend.get("pl") == cand["pl"]
            and str(pend.get("archivo_id")) == str(cand["archivo_id"])
            and pend.get("pdf_sha256") == cand["pdf_sha256"]
        )
        if same:
            prev_runs = int(pend.get("runs") or 0)
            runs = (prev_runs + 1) if advance_confirm else max(prev_runs, 1)
        else:
            runs = 1
        if runs >= CONFIRM_RUNS:
            previous = _reference(new, cand["pl"]).get("archivo_id")
            observe(cand)
            new["pending_change"] = None
            transition(
                CAMBIO_TEXTO_REVISAR,
                f"El archivo {cand['archivo_id']} ({cand['stage']}) de {cand['pl']} no contiene la cita observada "
                f"({VERDICT_LABELS[cand['verdict']]}, {cand['ratio']:.2f}) en {runs} corridas consecutivas",
                pl=cand["pl"],
                archivo_id=cand["archivo_id"],
                previous_archivo_id=previous,
            )
            return finish("transicion", notes)
        new["pending_change"] = {
            "pl": cand["pl"],
            "archivo_id": cand["archivo_id"],
            "pdf_sha256": cand["pdf_sha256"],
            "runs": runs,
            "first_seen": pend.get("first_seen") if same and pend.get("first_seen") else today,
            "verdict": cand["verdict"],
            "ratio": cand["ratio"],
        }
        notes.insert(0, f"Cambio pendiente de confirmación ({runs}/{CONFIRM_RUNS}) en {cand['pl']}")
        return finish("cambio_pendiente", notes)

    if isinstance(pend, dict):
        a = analyses.get(pend.get("pl"))
        if a is None or a in inconclusive:
            notes.insert(0, f"Cambio pendiente ({pend.get('runs')}/{CONFIRM_RUNS}) en espera de una lectura concluyente")
        else:
            new["pending_change"] = None
            notes.insert(0, "Cambio pendiente descartado: el documento vigente ya no lo confirma")
    return finish(result, notes)


def _ordered_issue(issue: dict) -> dict:
    out = {k: issue[k] for k in ISSUE_KEY_ORDER if k in issue}
    out.update({k: v for k, v in issue.items() if k not in out})
    return out


def observation_from_ci_record(rec: dict, text: str = "", listed: bool = True) -> dict:
    return {
        "pl": rec.get("proyecto_ley"),
        "listed": listed,
        "estado": rec.get("estado") or "",
        "ctp": rec.get("cod_tipo_parl") or chamber_of(rec.get("proyecto_ley")),
        "fetch_ok": bool(rec.get("fetch_ok", False)),
        "pdf_ok": bool(rec.get("pdf_ok", False)),
        "archivo_id": rec.get("archivo_id") or archivo_id_from_url(rec.get("pdf_url")),
        "pdf_sha256": rec.get("pdf_sha256"),
        "document_stage": rec.get("document_stage") or "",
        "stage_rank": rec.get("stage_rank"),
        "is_cover": bool(rec.get("is_cover", False)),
        "method": rec.get("extraction_method") or "",
        "text": text,
        "has_formula_marker": has_formula_marker(text),
        "error": rec.get("fetch_error"),
    }


def new_issue(no: int, fid: str, pls: list[str], quotes: dict[str, list[str]], baseline: dict, today: str, at: str, reason: str) -> dict:
    return _ordered_issue({
        "no": no,
        "id": fid,
        "pls": list(pls),
        "state": ABIERTO,
        "since": today,
        "pending_change": None,
        "pre_archive_state": None,
        "quotes": quotes,
        "baseline": baseline,
        "last_check": {"at": at, "result": "sin_cambios", "detail": "Línea base inicial verificada"},
        "history": [{"date": today, "from": None, "to": ABIERTO, "reason": reason}],
    })


def update_ledger(
    ledger: dict,
    obs_by_pl: dict[str, dict],
    reviews: list[dict] | dict | None,
    today: str,
    now: str | None = None,
    findings: list[dict] | None = None,
    *,
    advance_confirm: bool = True,
) -> tuple[dict, dict]:
    """Evaluate every issue; append (never renumber) issues for new findings."""
    new = copy.deepcopy(ledger)
    now = now or f"{today}T00:00:00Z"
    report: dict = {"events": [], "warnings": [], "appended": []}
    issues = new.setdefault("issues", [])
    if findings is not None:
        by_id = {i["id"]: i for i in issues}
        for f in findings:
            fid = f.get("id")
            if not fid:
                continue
            quotes = quotes_from_finding(f)
            pls = pls_from_finding(f)
            if fid in by_id:
                issue = by_id[fid]
                issue["quotes"] = {pl: quotes.get(pl, []) for pl in issue["pls"]}
                if pls != issue["pls"]:
                    report["warnings"].append(f"{fid}: los PL del hallazgo {pls} difieren de los congelados {issue['pls']}; se conservan los congelados")
                continue
            baseline = {}
            for pl in pls:
                o = obs_by_pl.get(pl) or {}
                baseline[pl] = {
                    "archivo_id": str(o["archivo_id"]) if o.get("archivo_id") else None,
                    "pdf_sha256": o.get("pdf_sha256"),
                    "stage": o.get("document_stage") or "",
                    "stage_rank": int(o["stage_rank"]) if o.get("stage_rank") is not None else stage_rank(o.get("document_stage")),
                    "estado": o.get("estado") or "",
                }
            no = max((i["no"] for i in issues), default=0) + 1
            issue = new_issue(no, fid, pls, quotes, baseline, today, now, "Hallazgo nuevo incorporado al seguimiento")
            issues.append(issue)
            by_id[fid] = issue
            report["appended"].append({"no": no, "id": fid})
    out = []
    for issue in issues:
        updated, rep = evaluate_issue(issue, obs_by_pl, reviews, today, now, advance_confirm=advance_confirm)
        out.append(updated)
        report["events"].extend(rep["events"])
        report["warnings"].extend(rep["warnings"])
    new["issues"] = sorted(out, key=lambda i: i["no"])
    new["schema"] = new.get("schema", SCHEMA)
    new["updated_at"] = now
    new["state_labels"] = dict(STATE_LABELS)
    report["states"] = dict(Counter(i["state"] for i in new["issues"]))
    return _ordered_ledger(new), report


def _ordered_ledger(ledger: dict) -> dict:
    out = {k: ledger[k] for k in ("schema", "updated_at", "state_labels", "issues") if k in ledger}
    out.update({k: v for k, v in ledger.items() if k not in out})
    return out


def dump_json(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def seed_ledger(numbers: list[dict], collisions: dict, ci: dict, today: str = "2026-12-11", at: str | None = None) -> dict:
    findings = {f["id"]: f for f in collisions["findings"]}
    bills = {b["proyecto_ley"]: b for b in ci["bills"]}
    at = at or utc_stamp(ci.get("scanned_at_utc"))
    issues = []
    for want_no, row in enumerate(sorted(numbers, key=lambda r: r["no"]), start=1):
        if row["no"] != want_no:
            raise SystemExit(f"issue numbers must be contiguous from 1: got {row['no']} at position {want_no}")
        f = findings.get(row["id"])
        if f is None:
            raise SystemExit(f"{row['id']}: not in data/congreso_collisions.json")
        pls = pls_from_finding(f)
        if pls != list(row["pls"]):
            raise SystemExit(f"{row['id']}: frozen pls {row['pls']} differ from the finding {pls}")
        baseline = {}
        for pl in pls:
            b = bills.get(pl)
            if b is None:
                raise SystemExit(f"{row['id']}: {pl} not in data/congreso_ci.json")
            aid = archivo_id_from_url(b.get("pdf_url"))
            if not aid:
                raise SystemExit(f"{row['id']}: cannot decode archivo_id from {b.get('pdf_url')}")
            baseline[pl] = {
                "archivo_id": aid,
                "pdf_sha256": b.get("pdf_sha256"),
                "stage": b.get("document_stage") or "",
                "stage_rank": stage_rank(b.get("document_stage")),
                "estado": b.get("estado") or "",
            }
        issues.append(new_issue(row["no"], row["id"], pls, quotes_from_finding(f), baseline, today, at, "Revisión inicial de 3 familias"))
    missing = sorted(set(findings) - {i["id"] for i in issues})
    if missing:
        raise SystemExit(f"findings without a frozen number: {missing}")
    return _ordered_ledger({"schema": SCHEMA, "updated_at": at, "state_labels": dict(STATE_LABELS), "issues": issues})


def _latest_entry_to(issue: dict, state: str) -> dict | None:
    for h in reversed(issue.get("history") or []):
        if h.get("to") == state:
            return h
    return None


def check_invariants(
    prev: dict | None,
    new: dict,
    head_reviews: dict | list | None,
    tracked_pls: list[str],
    ci: dict | None,
    census: dict | None,
    reviews_now: dict | list | None = None,
    collisions: dict | None = None,
) -> list[str]:
    """Return a list of human-readable invariant failures (empty when everything holds)."""
    fails: list[str] = []
    issues = new.get("issues") if isinstance(new, dict) else None
    if not isinstance(issues, list) or not issues:
        return ["data/congreso_issues.json: no issues"]
    nos = [i.get("no") for i in issues]
    ids = [i.get("id") for i in issues]
    if len(set(ids)) != len(ids):
        fails.append("duplicate issue ids")
    if sorted(nos) != list(range(1, len(issues) + 1)):
        fails.append(f"issue numbers must be exactly 1..{len(issues)} with no gaps or reuse, got {sorted(n for n in nos if isinstance(n, int))}")
    for i in issues:
        if i.get("state") not in STATES:
            fails.append(f"{i.get('id')}: unknown state {i.get('state')!r}")
    if prev and isinstance(prev.get("issues"), list):
        new_by = {i.get("id"): i for i in issues}
        prev_max = max((p.get("no", 0) for p in prev["issues"]), default=0)
        prev_ids = set()
        for p in prev["issues"]:
            prev_ids.add(p.get("id"))
            cur = new_by.get(p.get("id"))
            if cur is None:
                fails.append(f"#{p.get('no'):02d} {p.get('id')}: issue disappeared")
                continue
            if cur.get("no") != p.get("no"):
                fails.append(f"{p.get('id')}: renumbered #{p.get('no')} -> #{cur.get('no')}")
            if cur.get("pls") != p.get("pls"):
                fails.append(f"{p.get('id')}: tracked PLs changed {p.get('pls')} -> {cur.get('pls')}")
            ph = p.get("history") or []
            if (cur.get("history") or [])[: len(ph)] != ph:
                fails.append(f"{p.get('id')}: history was rewritten (must be append-only)")
            pb, cb = p.get("baseline") or {}, cur.get("baseline") or {}
            for pl in p.get("pls") or []:
                old, now = pb.get(pl) or {}, cb.get(pl) or {}
                for k in BASELINE_IMMUTABLE_KEYS:
                    if old.get(k) != now.get(k):
                        fails.append(f"{p.get('id')}: baseline {pl}.{k} changed {old.get(k)!r} -> {now.get(k)!r} "
                                     "(the audited baseline is immutable; newer documents go to latest_observed)")
                if old.get("pdf_sha256") and old["pdf_sha256"] != now.get("pdf_sha256"):
                    fails.append(f"{p.get('id')}: baseline {pl}.pdf_sha256 changed (only null -> value is allowed)")
        for i in issues:
            if i.get("id") not in prev_ids and isinstance(i.get("no"), int) and i["no"] <= prev_max:
                fails.append(f"{i.get('id')}: new issue reuses number #{i['no']}")
    head_list = (head_reviews or {}).get("reviews", []) if isinstance(head_reviews, dict) else list(head_reviews or [])
    for i in issues:
        if i.get("state") != CORREGIDO_VERIFICADO:
            continue
        entry = _latest_entry_to(i, CORREGIDO_VERIFICADO) or {}
        ref = entry.get("review") or {}
        if not ref.get("archivo_id"):
            fails.append(f"{i.get('id')}: corregido_verificado without a review reference in its history")
            continue
        ok = any(
            r.get("issue_id") == i.get("id")
            and r.get("verdict") == CORREGIDO_VERIFICADO
            and str(r.get("archivo_id")) == str(ref["archivo_id"])
            and (not r.get("pdf_sha256") or not ref.get("pdf_sha256") or r["pdf_sha256"] == ref["pdf_sha256"])
            and (r.get("fixed_quote") or "").strip()
            for r in head_list
        )
        if not ok:
            fails.append(f"{i.get('id')}: corregido_verificado (archivo {ref['archivo_id']}) has no matching review committed in HEAD")
    if reviews_now is not None and head_reviews is not None and reviews_now != head_reviews:
        fails.append("data/congreso_issue_reviews.json changed during the run (human-only file)")
    ci_pls = {b.get("proyecto_ley") for b in (ci or {}).get("bills") or []}
    census_pls = {b.get("id") for b in (census or {}).get("bills") or []}
    for pl in tracked_pls:
        if pl not in ci_pls:
            fails.append(f"tracked {pl} missing from data/congreso_ci.json")
        if pl not in census_pls:
            fails.append(f"tracked {pl} missing from data/congreso_census_2026.json")
    if collisions is not None:
        have = set(ids)
        for f in collisions.get("findings") or []:
            if f.get("id") not in have:
                fails.append(f"{f.get('id')}: finding has no issue in data/congreso_issues.json")
    return fails


def _git_show_json(ref: str, rel: str) -> dict | None:
    out = subprocess.run(["git", "show", f"{ref}:{rel}"], capture_output=True, text=True, cwd=ROOT)
    if out.returncode != 0:
        return None
    return json.loads(out.stdout)


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _rel(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def cmd_check(args: argparse.Namespace) -> int:
    new = _load(Path(args.issues))
    if new is None:
        print(f"::error::{args.issues} not found")
        return 1
    collisions = _load(Path(args.collisions)) or {}
    prev = _git_show_json(args.against, _rel(Path(args.issues)))
    head_reviews = _git_show_json(args.against, _rel(Path(args.reviews)))
    reviews_now = _load(Path(args.reviews))
    if prev is None:
        print(f"no {_rel(Path(args.issues))} at {args.against}; skipping renumbering and history checks")
    fails = check_invariants(
        prev,
        new,
        head_reviews if head_reviews is not None else {"schema": SCHEMA, "reviews": []},
        tracked_pls_from_collisions(collisions),
        _load(Path(args.ci)),
        _load(Path(args.census)),
        reviews_now=reviews_now if head_reviews is not None else None,
        collisions=collisions,
    )
    states = Counter(i["state"] for i in new.get("issues") or [])
    print("issues: " + ", ".join(f"{s}={states.get(s, 0)}" for s in STATES))
    for f in fails:
        print(f"::error::{f}")
    return 1 if fails else 0


def cmd_status(args: argparse.Namespace) -> int:
    led = _load(Path(args.issues))
    if led is None:
        print(f"{args.issues} not found", file=sys.stderr)
        return 1
    prev = {i["id"]: i for i in (_load(Path(args.against)) or {}).get("issues", [])} if args.against else {}
    for i in led["issues"]:
        p = prev.get(i["id"])
        moved = f"{p['state']} -> " if p and p["state"] != i["state"] else ""
        pend = i.get("pending_change")
        pend_s = f" pending={pend['pl']}@{pend['archivo_id']} {pend['runs']}/{CONFIRM_RUNS}" if pend else ""
        lc = i.get("last_check") or {}
        print(f"#{i['no']:02d} {i['id']:<18} {moved}{i['state']:<21} [{lc.get('result')}]{pend_s}")
        if args.verbose:
            print(f"     {lc.get('detail')}")
    states = Counter(i["state"] for i in led["issues"])
    print("total: " + ", ".join(f"{s}={states.get(s, 0)}" for s in STATES))
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    numbers = json.loads(Path(args.numbers).read_text(encoding="utf-8"))
    ledger = seed_ledger(numbers, _load(COLLISIONS_PATH), _load(CI_PATH), today=args.date)
    Path(args.out).write_text(dump_json(ledger), encoding="utf-8")
    print(f"seeded {len(ledger['issues'])} issues -> {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="fail on lost/renumbered issues, unreviewed closures or missing tracked PLs")
    c.add_argument("--against", default="HEAD")
    c.add_argument("--issues", default=str(ISSUES_PATH))
    c.add_argument("--reviews", default=str(REVIEWS_PATH))
    c.add_argument("--collisions", default=str(COLLISIONS_PATH))
    c.add_argument("--ci", default=str(CI_PATH))
    c.add_argument("--census", default=str(CENSUS_PATH))
    c.set_defaults(func=cmd_check)
    s = sub.add_parser("status", help="print the issue ledger")
    s.add_argument("--issues", default=str(ISSUES_PATH))
    s.add_argument("--against", default=None, help="another ledger to diff states against")
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(func=cmd_status)
    d = sub.add_parser("seed", help="build the frozen ledger from issue numbers + current baselines")
    d.add_argument("--numbers", required=True)
    d.add_argument("--out", default=str(ISSUES_PATH))
    d.add_argument("--date", default="2026-12-11")
    d.set_defaults(func=cmd_seed)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
