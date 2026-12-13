#!/usr/bin/env python3
"""Live Bicameral Congreso del Perú (2026-2031) SPLey v3.5.0 bill auditor (`py/congreso_ci.py`).

Enumerates the 2026-2031 bicameral legislative census across all three chambers
(Cámara de Diputados `D`, Senado `S`, Congreso `C`), downloads in parallel all
high-stakes active bills (En agenda del Pleno, En debate, En reconsideración,
Con dictamen, Aprobado, plus active Senado commission bills), prefers the latest
Texto Sustitutorio / Dictamen en mayoría PDF over the initial draft, splits
Fórmula Legal from Exposición de Motivos, and runs high-precision deterministic
checks against the 85-norm `leyes-pe` SPIJ catalog.

Every PL referenced by `data/congreso_collisions.json` is always scanned, whatever
its SPLey estado, and the full extracted text feeds the issue lifecycle in
`py/congreso_issues.py` (`data/congreso_issues.json`).

    python3 py/congreso_ci.py
    python3 py/congreso_ci.py --out /tmp/ci.json --issues-out /tmp/issues.json --no-write-census --disable-ocr
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))

import congreso_issues
from checks import STALE_AGENCIES, find_agency_in_text
from extract_refs import ART_SINGLE_RE, LAW_MENTION_PATTERNS, resolve_target_law

BASE = "https://api.congreso.gob.pe/spley-portal-service"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
OCR_BIN = ROOT / "py" / "ocr_vision"
OUT_PATH = ROOT / "data" / "congreso_ci.json"
CENSUS_PATH = ROOT / "data" / "congreso_census_2026.json"
COLLISIONS_PATH = ROOT / "data" / "congreso_collisions.json"
CATALOG_PATH = ROOT / "catalog" / "pilot.json"
PARSED_DIR = ROOT / "data" / "parsed"
TEXT_DUMP_DIR = Path("/tmp/spley_bills_2026")

CHAMBERS = {
    "D": {"prefix": "diputados", "label": "Cámara de Diputados", "short": "Diputados"},
    "S": {"prefix": "senado", "label": "Senado de la República", "short": "Senado"},
    "C": {"prefix": "congreso", "label": "Congreso de la República", "short": "Congreso"},
}

HOT_KEYWORDS = (
    "AGENDA",
    "DEBATE",
    "RECONSIDERACIÓN",
    "DICTAMEN",
    "APROBADO",
    "AUTÓGRAFA",
    "OBSERVADO",
    "ORDEN DEL DÍA",
)
# Whole words only: "DESAPROBADO" must never read as "APROBADO".
HOT_RE = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in HOT_KEYWORDS) + r")\b")
USABLE_TEXT_CHARS = 250


def is_hot_estado(estado: str | None) -> bool:
    return bool(HOT_RE.search((estado or "").upper()))


def is_active_chamber_commission(ctp: str, estado: str | None) -> bool:
    return ctp in ("S", "C") and bool(re.search(r"\bCOMISIÓN\b", (estado or "").upper()))

EXP_START_RE = re.compile(
    r"(?:^|\n)\s*(?:(?:[IVX]+|\d+)\s*[\.\-]\s*)?EXPOSICI[ÓO]N\s+DE\s+MOTIVOS\b",
    re.I,
)
FORMULA_START_RE = re.compile(
    r"(?:^|\n)\s*(?:TEXTO\s+SUSTITUTORIO|F[ÓO]RMULA\s+LEGAL|EL\s+CONGRESO\s+DE\s+LA\s+REP[ÚU]BLICA\s*[;:]\s*\n+\s*Ha\s+dado\s+la\s+(?:Ley|Resoluci[óo]n\s+Legislativa)\s+siguiente\s*:?)",
    re.I,
)
COMUNIQUESE_RE = re.compile(
    r"\n\s*(?:Comun[ií]quese\s+(?:al|a\s+la)\s+se[ñn]or|Dese\s+cuenta|Sala\s+de\s+Comisiones|Lima,\s+\d{1,2}\s+de\s+)",
    re.I,
)


def post_json(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": UA},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def get_json(path: str) -> dict:
    req = urllib.request.Request(BASE + path, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def aes_param(val: str) -> str:
    key_hex = b"ProdALg5ZrAsxBMD".hex()
    p = subprocess.run(
        ["openssl", "enc", "-aes-128-ecb", "-K", key_hex, "-nosalt"],
        input=val.encode("utf-8"),
        capture_output=True,
        check=True,
    )
    return base64.urlsafe_b64encode(p.stdout).decode("ascii").rstrip("=")


def run_pdftotext(pdf_bytes: bytes) -> tuple[str, str | None]:
    """Native text, or ("", failure) when pdftotext is missing or exits non-zero (partial stdout is discarded)."""
    try:
        proc = subprocess.run(["pdftotext", "-", "-"], input=pdf_bytes, capture_output=True, timeout=120)
    except FileNotFoundError:
        return "", "pdftotext_missing"
    except subprocess.TimeoutExpired:
        return "", "pdftotext_failed"
    if proc.returncode != 0:
        return "", "pdftotext_failed"
    return proc.stdout.decode("utf-8", errors="replace"), None


def fresh_usable_extractions(results: list[dict], texts: dict[str, str], carried: set[str]) -> int:
    """Bills read in THIS run with a valid PDF and usable text; carried-forward or failed records never count."""
    return sum(
        1 for r in results
        if r.get("fetch_ok") and r.get("pdf_ok") and r["proyecto_ley"] not in carried
        and len((texts.get(r["proyecto_ley"]) or "").strip()) >= USABLE_TEXT_CHARS
    )


def extract_pdf_text(pdf_bytes: bytes, max_ocr_pages: int = 8, allow_ocr: bool = True) -> tuple[str, str]:
    native, failure = run_pdftotext(pdf_bytes)
    if failure is None and len(native.strip()) >= USABLE_TEXT_CHARS:
        return native, "pdftotext"
    if not allow_ocr or not OCR_BIN.exists():
        return native, failure or "pdftotext_empty"
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        pdf_path = td_path / "bill.pdf"
        pdf_path.write_bytes(pdf_bytes)
        subprocess.run(
            ["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", str(max_ocr_pages), str(pdf_path), str(td_path / "page")],
            capture_output=True,
            check=False,
        )
        imgs = sorted(td_path.glob("page-*.png"))
        if not imgs:
            return native, "ocr_no_pages"
        try:
            ocr = subprocess.run(
                [str(OCR_BIN), *[str(p) for p in imgs]],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return native, "ocr_failed"
        return ocr.stdout, f"vision_ocr_{len(imgs)}p"


COVER_MARKERS = ("OFICIO", "DECRETO", "-DECR", "[R].PDF", "CARATULA", "CARÁTULA", "ENVIO", "ENVÍO", "OTROS DOCUMENTOS")


def is_cover_name(name: str) -> bool:
    upper = (name or "").upper()
    return any(k in upper for k in COVER_MARKERS)


def pick_best_files(exp_data: dict) -> tuple[dict | None, str, dict | None]:
    """Return (primary_file, document_stage, original_bill_file).

    Prefers Texto Sustitutorio > Dictamen en mayoría > Proyecto de Ley,
    filtering cover letters (`OFICIO`, `DECRETO`, `[R].pdf`, `-DECR.`) strictly on filename.
    """
    all_entries: list[tuple[str, str, str, dict]] = []
    for seg in exp_data.get("seguimientos") or []:
        det = (seg.get("detalle") or "").upper()
        fecha = str(seg.get("fecha") or "")[:10]
        for a in seg.get("archivos") or []:
            if not a.get("proyectoArchivoId"):
                continue
            name = (a.get("nombreArchivo") or "").upper()
            all_entries.append((fecha, det, name, a))

    if not all_entries:
        return None, "sin_archivo", None

    is_cover = is_cover_name

    orig_candidates = [
        a for _, det, name, a in all_entries
        if not is_cover(name) and "DICTAMEN" not in name and "SUSTITUTORIO" not in det and "(MAY)" not in name
    ]
    orig_file = orig_candidates[-1] if orig_candidates else all_entries[-1][3]

    # 1. Prefer Texto Sustitutorio (newest first, excluding explanatory SUSTENTO memos)
    for _, det, name, a in all_entries:
        if (
            not is_cover(name)
            and "SUSTENTO" not in name
            and ("TEXTO SUSTITUTORIO" in det or "TS PL" in name or "SUSTITUTORIO" in name)
        ):
            return a, "Texto sustitutorio", orig_file

    # 2. Prefer Dictamen en mayoría / fórmula sustitutoria
    for _, det, name, a in all_entries:
        if not is_cover(name) and (
            "EN MAYORÍA" in det or "FÓRMULA SUSTITUTORIA" in det or "(MAY)" in name or "DICTAMEN" in name
        ) and "MINORÍA" not in det and "MINORIA" not in name:
            return a, "Dictamen en mayoría", orig_file

    # 3. Otherwise clean bill PDF (earliest non-cover if multiple, usually the actual filed PL)
    clean = [a for _, _, name, a in all_entries if not is_cover(name)]
    if clean:
        return clean[-1], "Proyecto de ley", orig_file
    return all_entries[-1][3], "Documento de expediente", orig_file


def split_formula_legal(text: str, stage: str) -> tuple[str, str]:
    """Separate operative Fórmula Legal / Texto Sustitutorio from Exposición de Motivos."""
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    # For a Dictamen en mayoría, the operative Texto Sustitutorio is typically at the END of the PDF!
    matches = list(FORMULA_START_RE.finditer(norm))
    if stage in ("Dictamen en mayoría", "Texto sustitutorio") and matches:
        # Take the LAST occurrence of TEXTO SUSTITUTORIO / FÓRMULA LEGAL / EL CONGRESO DE LA REPÚBLICA
        start = matches[-1].start()
        tail = norm[start:]
        m_end = COMUNIQUESE_RE.search(tail)
        if m_end and m_end.start() > 120:
            formula = tail[: m_end.end()]
            rest = norm[:start] + "\n" + tail[m_end.end() :]
            return formula.strip(), rest.strip()
        return tail[:25000].strip(), norm[:start].strip()

    # Standard Proyecto de Ley: Formula Legal appears BEFORE Exposición de Motivos
    m_exp = EXP_START_RE.search(norm)
    if m_exp and m_exp.start() > 150:
        before = norm[: m_exp.start()]
        after = norm[m_exp.start() :]
        m_f = FORMULA_START_RE.search(before)
        if m_f:
            return before[m_f.start() :].strip(), (before[: m_f.start()] + "\n" + after).strip()
        return before.strip(), after.strip()

    if matches:
        start = matches[-1].start()
        return norm[start : start + 25000].strip(), norm[:start].strip()

    return norm[:12000].strip(), ""


def load_catalog_index() -> tuple[dict[str, dict], dict[str, dict[str, dict]]]:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    ref_laws: dict[str, dict] = {}
    art_index: dict[str, dict[str, dict]] = {}
    for norm in catalog["norms"]:
        p = PARSED_DIR / f"{norm['id']}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            ref_laws[norm["id"]] = d
            art_index[norm["id"]] = {a["num"]: a for a in d["articles"]}
    return ref_laws, art_index


def lint_bill_high_precision(
    code: str,
    formula: str,
    exposicion: str,
    ref_laws: dict[str, dict],
    art_index: dict[str, dict[str, dict]],
) -> list[dict]:
    """Run zero-noise deterministic checks against the 85-norm SPIJ catalog.

    Checks both Fórmula Legal (section='formula_legal') and Exposición de Motivos
    (section='exposicion_motivos'), NEVER emitting bogus self-law missingArt noise.
    """
    dummy_law = {"id": code, "parent_law": None, "status": "inForce"}
    issues: list[dict] = []
    seen: set[tuple] = set()
    rep_patterns = dict(LAW_MENTION_PATTERNS)

    def add_issue(item: dict) -> None:
        key = (item["kind"], item.get("dst_law"), item.get("dst_art"), item["section"])
        if key not in seen:
            seen.add(key)
            issues.append(item)

    for section, chunk in (("formula_legal", formula), ("exposicion_motivos", exposicion)):
        if not chunk:
            continue
        clean = re.sub(r"[ \t]+", " ", chunk)

        # 1. Stale agencies (only high-signal ones; ignore incidental historical footnotes inside exposición if duplicated)
        for agency, note in STALE_AGENCIES:
            pos = find_agency_in_text(clean, agency)
            if pos != -1:
                q = clean[max(0, pos - 45) : min(len(clean), pos + len(agency) + 55)].replace("\n", " ").strip()
                add_issue({
                    "family": "outdated",
                    "kind": "staleAgency",
                    "section": section,
                    "dst_law": None,
                    "dst_art": agency,
                    "message": f"Menciona la entidad reemplazada '{agency}'. {note}",
                    "quote": q,
                })

        # 2. Explicit mentions of repealed laws in our catalog (also handling `D. S.` space variants)
        extra_rep = {
            "DS-004-2019-JUS": re.compile(r"(?:D\.?\s*S\.?|Decreto\s+Supremo)\s*(?:N\.?\s*[°º]\.?\s*)?0*4-2019-JUS\b", re.I),
            "LEY-30225": re.compile(r"Ley\s*(?:N\.?\s*[°º]\.?\s*)?30225\b", re.I),
            "DS-082-2019-EF": re.compile(r"(?:D\.?\s*S\.?|Decreto\s+Supremo)\s*(?:N\.?\s*[°º]\.?\s*)?0*82-2019-EF\b", re.I),
        }
        for rep_id, pat in extra_rep.items():
            for m in pat.finditer(clean):
                ctx = clean[max(0, m.start() - 70) : min(len(clean), m.end() + 90)].replace("\n", " ").strip()
                if re.search(r"\b(?:derogad[oa]|anterior|antecedente|reemplazad[oa]|sustituid[oa]|abrogad[oa])\b", ctx, re.I):
                    continue
                add_issue({
                    "family": "reference",
                    "kind": "repealedLaw",
                    "section": section,
                    "dst_law": rep_id,
                    "dst_art": None,
                    "message": f"Cita la norma derogada {rep_id} ({ref_laws[rep_id]['short_name']})",
                    "quote": ctx,
                })

        # 3. Cross-law article references against our 85-norm SPIJ catalog (strictly external only!)
        for m in ART_SINGLE_RE.finditer(clean):
            raw_num = m.group(1).upper()
            tail = m.group("tail") or ""
            dst_id, _ = resolve_target_law(dummy_law, tail)
            if dst_id is None or dst_id == code or dst_id not in ref_laws:
                continue
            dst_law = ref_laws[dst_id]
            q = clean[max(0, m.start() - 35) : min(len(clean), m.end() + 55)].replace("\n", " ").strip()
            # Skip partial Código Penal H682692 (>195)
            if dst_id == "DL-635" and raw_num.isdigit() and int(raw_num) > 195:
                continue
            if dst_law["status"] == "repealed":
                if not re.search(r"\b(?:derogad[oa]|anterior|reemplazad[oa])\b", q, re.I):
                    add_issue({
                        "family": "reference",
                        "kind": "repealedLaw",
                        "section": section,
                        "dst_law": dst_id,
                        "dst_art": raw_num,
                        "message": f"Cita el art. {raw_num} de la norma derogada {dst_id} ({dst_law['short_name']})",
                        "quote": q,
                    })
            elif raw_num in art_index[dst_id] and art_index[dst_id][raw_num]["status"] == "repealed":
                if not re.search(r"\b(?:derogad[oa]|restitu|reincorpor)\b", q, re.I):
                    add_issue({
                        "family": "reference",
                        "kind": "repealedArt",
                        "section": section,
                        "dst_law": dst_id,
                        "dst_art": raw_num,
                        "message": f"Cita el art. {raw_num} de {dst_id} ({dst_law['short_name']}), que está derogado en el SPIJ",
                        "quote": q,
                    })
            elif raw_num not in art_index[dst_id]:
                # Only report missingArt when the bill is NOT explicitly incorporating a brand-new article ("incorpora el artículo X")
                pre = clean[max(0, m.start() - 80) : m.start()]
                if re.search(r"\b(?:incorpor[ae]|adicion[ae]|agr[eé]g(?:a|ue)|cr[eé](?:a|e)|incluy[ae])\b", pre, re.I):
                    continue
                # Guard against CON-1993 (>206 is Const. 1979!) or DS-006-2026-JUS (>244 is old TUO LPAG!)
                if dst_id in ("CON-1993", "DS-006-2026-JUS") or (raw_num.isdigit() and int(raw_num) <= 500):
                    add_issue({
                        "family": "reference",
                        "kind": "missingArt",
                        "section": section,
                        "dst_law": dst_id,
                        "dst_art": raw_num,
                        "message": f"Cita el art. {raw_num} en {dst_id} ({dst_law['short_name']}), que no existe en el texto consolidado del SPIJ",
                        "quote": q,
                    })

    return issues


def enumerate_bicameral_2026() -> list[dict]:
    all_bills: list[dict] = []
    for ctp in ("D", "S", "C"):
        start = 0
        while True:
            res = post_json(
                "/proyecto-ley/lista-con-filtro",
                {"perParId": 2026, "codTipoParl": ctp, "rowStart": start, "pageSize": 100},
            )
            rows = (res.get("data") or {}).get("proyectos") or []
            if not rows:
                break
            for r in rows:
                r["_ctp"] = ctp
                all_bills.append(r)
            if len(rows) < 100:
                break
            start += 100
    return all_bills


def bill_code(p: dict) -> str:
    return (p.get("proyectoLey") or f"{int(p['pleyNum']):05d}-{p['perParId']}-{p['_ctp']}").strip()


def select_bills(all_bills: list[dict], tracked: set[str] | frozenset[str] = frozenset()) -> list[dict]:
    """High-stakes bills (HOT_KEYWORDS, active Senado/Congreso commissions) plus every tracked PL whatever its estado."""
    selected: list[dict] = []
    seen_keys: set[tuple[str, int]] = set()
    for r in all_bills:
        st = (r.get("desEstado") or "").upper()
        ctp = r["_ctp"]
        num = r["pleyNum"]
        is_hot = is_hot_estado(st)
        is_active_senado_or_congreso = is_active_chamber_commission(ctp, st)
        if is_hot or is_active_senado_or_congreso or bill_code(r) in tracked:
            k = (ctp, num)
            if k not in seen_keys:
                seen_keys.add(k)
                selected.append(r)
    return selected


def skeleton_record(p: dict) -> dict:
    ctp = p["_ctp"]
    ch = CHAMBERS[ctp]
    per = p["perParId"]
    num = p["pleyNum"]
    titulo = re.sub(r"\s+", " ", (p.get("titulo") or "")).strip()
    raw_aut = [a.strip() for a in str(p.get("autores") or "").split(";") if a.strip()]
    return {
        "proyecto_ley": bill_code(p),
        "per_par_id": per,
        "pley_num": num,
        "cod_tipo_parl": ctp,
        "camara": ch["short"],
        "camara_full": ch["label"],
        "fecha_presentacion": str(p.get("fecPresentacion") or "")[:10],
        "estado": (p.get("desEstado") or "").strip(),
        "bancada": "",
        "proponente": re.sub(r"\s+", " ", (p.get("desProponente") or "")).strip(),
        "autor_principal": raw_aut[0] if raw_aut else "",
        "autores_count": len(raw_aut),
        "comisiones": [],
        "opiniones_count": 0,
        "titulo": titulo[:280],
        "sumilla": "",
        "portal_url": f"https://wb2server.congreso.gob.pe/spley-portal/#/{ch['prefix']}/expediente/{per}/{num}",
        "pdf_url": None,
        "pdf_name": None,
        "document_stage": "sin_archivo",
        "extraction_method": "metadata_only",
        "pdf_bytes": 0,
        "text_chars": 0,
        "formula_chars": 0,
        "articles_scanned": 1,
        "issues_count": 0,
        "formula_issues_count": 0,
        "issues": [],
    }


def carry_forward(prev_rec: dict | None, listing: dict | None, error: str, prev_scanned_at: str | None) -> dict | None:
    """Keep a tracked bill in the snapshot after a fetch failure instead of dropping it."""
    if prev_rec is None and listing is None:
        return None
    rec = dict(prev_rec) if prev_rec is not None else skeleton_record(listing)
    if listing is not None:
        rec["estado"] = (listing.get("desEstado") or "").strip()
    rec["fetch_ok"] = False
    rec["fetch_error"] = error
    rec["listed"] = listing is not None
    if prev_rec is not None and prev_scanned_at:
        rec["carried_forward_from"] = prev_scanned_at
    return rec


def fetch_and_audit_one(
    p: dict,
    ref_laws: dict[str, dict],
    art_index: dict[str, dict[str, dict]],
    allow_ocr: bool = True,
) -> dict:
    ctp = p["_ctp"]
    ch = CHAMBERS[ctp]
    per = p["perParId"]
    num = p["pleyNum"]
    code = p.get("proyectoLey") or f"{num:05d}-{per}-{ctp}"
    titulo = re.sub(r"\s+", " ", (p.get("titulo") or "")).strip()
    fec = str(p.get("fecPresentacion") or "")[:10]
    estado = (p.get("desEstado") or "").strip()
    portal_url = f"https://wb2server.congreso.gob.pe/spley-portal/#/{ch['prefix']}/expediente/{per}/{num}"
    aid = None

    try:
        exp = get_json(f"/expediente/{aes_param(str(per))}/{aes_param(str(num))}?codTipoParl={ctp}")
        data = exp.get("data") or {}
        gen = data.get("general") or {}
        sumilla = re.sub(r"\s+", " ", (gen.get("sumilla") or "")).strip()
        bancada = (gen.get("desGpar") or "").strip()
        proponente = (gen.get("desProponente") or p.get("desProponente") or "").strip()
        firmantes = data.get("firmantes") or []
        autor_principal = ""
        autores: list[str] = []
        for f in firmantes:
            nm = (f.get("nombre") or "").strip()
            if nm:
                autores.append(nm)
                if f.get("tipoFirmanteId") == 1 and not autor_principal:
                    autor_principal = nm
        if not autor_principal and autores:
            autor_principal = autores[0]
        if not autor_principal and p.get("autores"):
            raw_a = [x.strip() for x in str(p["autores"]).split(";") if x.strip()]
            autores = raw_a
            autor_principal = raw_a[0] if raw_a else ""

        comisiones = []
        opiniones = []
        for ec in data.get("estudioComisiones") or []:
            cn = (ec.get("comisionNombre") or "").strip()
            if cn and cn not in comisiones:
                comisiones.append(cn)
            for sub in ec.get("subsecciones") or []:
                for adj in sub.get("adjuntos") or []:
                    desc = (adj.get("descripcion") or adj.get("nombreAdjunto") or "").strip()
                    if desc and len(opiniones) < 5:
                        opiniones.append(desc[:120])

        primary_file, doc_stage, orig_file = pick_best_files(data)
        text = f"{titulo}\n{sumilla}\n"
        method = "metadata_only"
        pdf_bytes_len = 0
        pdf_url = None
        pdf_name = None
        pdf_sha256 = None
        pdf_ok = False
        extracted = ""

        if primary_file:
            aid = primary_file["proyectoArchivoId"]
            pdf_name = primary_file.get("nombreArchivo") or f"{code}.pdf"
            aid_b64 = base64.b64encode(str(aid).encode()).decode()
            pdf_url = f"{BASE}/archivo/{aid_b64}/pdf"
            req = urllib.request.Request(pdf_url, headers={"User-Agent": UA})
            pdf_bytes = urllib.request.urlopen(req, timeout=35).read()
            pdf_bytes_len = len(pdf_bytes)
            pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
            pdf_ok = b"%PDF-" in pdf_bytes[:1024]
            extracted, method = extract_pdf_text(pdf_bytes, allow_ocr=allow_ocr)
            if len(extracted.strip()) > 120:
                text = extracted

        formula, exposicion = split_formula_legal(text, doc_stage)
        issues = lint_bill_high_precision(code, formula, exposicion, ref_laws, art_index)

        # Persist full extracted text + formula to /tmp for 3-family deep legal conflict review
        TEXT_DUMP_DIR.mkdir(parents=True, exist_ok=True)
        safe_code = re.sub(r"[^A-Za-z0-9_.-]+", "_", code)
        (TEXT_DUMP_DIR / f"{safe_code}.json").write_text(
            json.dumps(
                {
                    "proyecto_ley": code,
                    "camara": ch["label"],
                    "estado": estado,
                    "fecha": fec,
                    "bancada": bancada,
                    "proponente": proponente,
                    "autor_principal": autor_principal,
                    "comisiones": comisiones,
                    "document_stage": doc_stage,
                    "portal_url": portal_url,
                    "pdf_url": pdf_url,
                    "titulo": titulo,
                    "sumilla": sumilla,
                    "formula_legal": formula[:28000],
                    "exposicion_excerpt": exposicion[:6000],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        # Count distinct articles mentioned in formula_legal
        art_headers = re.findall(r"(?:^|\n)\s*Art[ií]culo\s+(?:\d+|Único|Primero|Segundo|Tercero)\b", formula, re.I)

        return {
            "proyecto_ley": code,
            "per_par_id": per,
            "pley_num": num,
            "cod_tipo_parl": ctp,
            "camara": ch["short"],
            "camara_full": ch["label"],
            "fecha_presentacion": fec,
            "estado": estado,
            "bancada": bancada,
            "proponente": proponente,
            "autor_principal": autor_principal,
            "autores_count": len(autores),
            "comisiones": comisiones,
            "opiniones_count": len(opiniones),
            "titulo": titulo[:280],
            "sumilla": sumilla[:420],
            "portal_url": portal_url,
            "pdf_url": pdf_url,
            "pdf_name": pdf_name,
            "document_stage": doc_stage,
            "extraction_method": method,
            "pdf_bytes": pdf_bytes_len,
            "archivo_id": str(aid) if aid else None,
            "pdf_sha256": pdf_sha256,
            "pdf_ok": pdf_ok,
            "is_cover": is_cover_name(pdf_name or ""),
            "stage_rank": congreso_issues.stage_rank(doc_stage),
            "full_text_chars": len(extracted),
            "has_formula_marker": congreso_issues.has_formula_marker(extracted),
            "fetch_ok": True,
            "text_chars": len(text),
            "formula_chars": len(formula),
            "articles_scanned": max(len(art_headers), 1),
            "issues_count": len(issues),
            "formula_issues_count": sum(1 for i in issues if i["section"] == "formula_legal"),
            "issues": issues,
            "_text": extracted,
        }
    except Exception as e:
        print(f"[ERR] {code}: {e}", file=sys.stderr)
        return {
            "_failed": True,
            "proyecto_ley": code,
            "error": f"{type(e).__name__}: {e}"[:300],
            "archivo_id": str(aid) if aid else None,
            "_listing": p,
        }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(OUT_PATH), help="snapshot output (default: data/congreso_ci.json)")
    ap.add_argument("--prev", default=str(OUT_PATH), help="previous snapshot used to carry forward tracked bills on fetch failure")
    ap.add_argument("--census-out", default=str(CENSUS_PATH), help="census output (default: data/congreso_census_2026.json)")
    ap.add_argument("--no-write-census", action="store_true", help="do not write the census file")
    ap.add_argument("--issues-in", default=str(congreso_issues.ISSUES_PATH), help="issue ledger to update")
    ap.add_argument("--issues-out", default=None, help="updated ledger output (default: --issues-in)")
    ap.add_argument("--reviews", default=str(congreso_issues.REVIEWS_PATH), help="human-only review verdicts")
    ap.add_argument("--collisions", default=str(COLLISIONS_PATH))
    ap.add_argument("--disable-ocr", action="store_true", help="never OCR scanned PDFs (Ubuntu CI behaviour)")
    ap.add_argument("--no-advance-confirm", action="store_true", help="do not advance pending_change 2/2 counter (used by intraday detect runs)")
    return ap.parse_args(argv)


def _load_json(path: str | Path) -> dict | None:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def tracker_observation(rec: dict, text: str, listing: dict | None, fresh: bool) -> dict:
    return {
        "pl": rec["proyecto_ley"],
        "listed": listing is not None,
        "estado": (listing.get("desEstado") or "").strip() if listing is not None else rec.get("estado", ""),
        "ctp": rec.get("cod_tipo_parl"),
        "fetch_ok": fresh and bool(rec.get("fetch_ok")),
        "pdf_ok": fresh and bool(rec.get("pdf_ok")),
        "archivo_id": rec.get("archivo_id") if fresh else None,
        "pdf_sha256": rec.get("pdf_sha256") if fresh else None,
        "document_stage": rec.get("document_stage") or "",
        "stage_rank": rec.get("stage_rank"),
        "is_cover": bool(rec.get("is_cover")),
        "method": rec.get("extraction_method") or "",
        "text": text if fresh else "",
        "has_formula_marker": bool(rec.get("has_formula_marker")) if fresh else False,
        "error": rec.get("fetch_error"),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    allow_ocr = not args.disable_ocr and sys.platform == "darwin" and OCR_BIN.exists()
    collisions = _load_json(args.collisions) or {}
    tracked = set(congreso_issues.tracked_pls_from_collisions(collisions))
    prev = _load_json(args.prev) or {}
    prev_by = {b["proyecto_ley"]: b for b in prev.get("bills") or []}

    ref_laws, art_index = load_catalog_index()
    all_bills = enumerate_bicameral_2026()
    listing_by_code = {bill_code(r): r for r in all_bills}

    chamber_counts = Counter(r["_ctp"] for r in all_bills)
    state_counts = Counter(r.get("desEstado") or "" for r in all_bills)

    selected = select_bills(all_bills, tracked)
    forced = sorted(
        c for c in tracked
        if c in listing_by_code
        and not is_hot_estado(listing_by_code[c].get("desEstado"))
        and not is_active_chamber_commission(listing_by_code[c]["_ctp"], listing_by_code[c].get("desEstado"))
    )

    print(
        f"Census 2026-2031: total={len(all_bills)} "
        f"(D={chamber_counts['D']}, S={chamber_counts['S']}, C={chamber_counts['C']}) | "
        f"selected high-stakes={len(selected)} (tracked={len(tracked)}, forced={len(forced)}) | "
        f"ocr={'on' if allow_ocr else 'off'}"
    )

    results: list[dict] = []
    texts: dict[str, str] = {}
    failures: list[dict] = []
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(fetch_and_audit_one, p, ref_laws, art_index, allow_ocr) for p in selected]
        for fut in as_completed(futs):
            row = fut.result()
            if row.get("_failed"):
                failures.append(row)
                continue
            texts[row["proyecto_ley"]] = row.pop("_text", "")
            results.append(row)

    carried: set[str] = set()
    for f in sorted(failures, key=lambda x: x["proyecto_ley"]):
        if f["proyecto_ley"] not in tracked:
            continue
        rec = carry_forward(prev_by.get(f["proyecto_ley"]), f["_listing"], f["error"], prev.get("scanned_at_utc"))
        if rec is not None:
            results.append(rec)
            carried.add(f["proyecto_ley"])
    have = {r["proyecto_ley"] for r in results}
    for code in sorted(tracked - have):
        rec = carry_forward(prev_by.get(code), listing_by_code.get(code), "no figura en el listado SPLey", prev.get("scanned_at_utc"))
        if rec is not None:
            results.append(rec)
            carried.add(code)
        else:
            print(f"[WARN] tracked {code} is neither listed nor in the previous snapshot", file=sys.stderr)
    if carried:
        print(f"[WARN] carried forward with fetch_ok=false: {', '.join(sorted(carried))}", file=sys.stderr)

    # Deterministic sort: priority tier (Agenda/Debate/Reconsideración > Dictamen > Senado Comisión > Aprobado), then newest date, then code
    def sort_key(r: dict) -> tuple:
        st = r["estado"].upper()
        if any(k in st for k in ("AGENDA", "DEBATE", "RECONSIDERACIÓN")):
            tier = 0
        elif "DICTAMEN" in st:
            tier = 1
        elif r["cod_tipo_parl"] in ("S", "C") and "COMISIÓN" in st:
            tier = 2
        else:
            tier = 3
        return (tier, -r["formula_issues_count"], -r["issues_count"], r["fecha_presentacion"] or "", r["proyecto_ley"])

    results.sort(key=lambda r: (sort_key(r)[0], sort_key(r)[1], sort_key(r)[2], "" if not r["fecha_presentacion"] else "".join(chr(255 - ord(c)) for c in r["fecha_presentacion"]), r["proyecto_ley"]))

    report = {
        "scanned_at_utc": datetime.now(timezone.utc).isoformat(),
        "spley_api": BASE,
        "periodo": "2026-2031",
        "census_2026_2031": {
            "total": len(all_bills),
            "diputados": chamber_counts["D"],
            "senado": chamber_counts["S"],
            "congreso": chamber_counts["C"],
            "en_agenda_o_debate": sum(1 for r in all_bills if any(k in (r.get("desEstado") or "").upper() for k in ("AGENDA", "DEBATE", "RECONSIDERACIÓN"))),
            "con_dictamen": sum(1 for r in all_bills if "DICTAMEN" in (r.get("desEstado") or "").upper()),
            "publicados": sum(1 for r in all_bills if "PUBLICADA" in (r.get("desEstado") or "").upper()),
            "top_estados": dict(state_counts.most_common(12)),
        },
        "bills_scanned": len(results),
        "fresh_usable_extractions": fresh_usable_extractions(results, texts, carried),
        "bills_with_issues": sum(1 for r in results if r["issues_count"] > 0),
        "bills_with_formula_issues": sum(1 for r in results if r["formula_issues_count"] > 0),
        "total_issues": sum(r["issues_count"] for r in results),
        "formula_issues": sum(r["formula_issues_count"] for r in results),
        "bills": results,
    }
    Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    ci_by = {b["proyecto_ley"]: b for b in results}
    if run_issue_tracker(args, report, ci_by, texts, carried, listing_by_code, collisions) != 0:
        return 1
    if args.no_write_census:
        print_summary(report, results)
        return 0
    order_ctp = {"D": 0, "S": 1, "C": 2}
    census_rows = []
    for r in all_bills:
        ctp = r["_ctp"]
        ch = CHAMBERS[ctp]
        code = (r.get("proyectoLey") or "").strip()
        num = int(r["pleyNum"])
        per = int(r["perParId"])
        raw_aut = [a.strip() for a in str(r.get("autores") or "").split(";") if a.strip()]
        extra = ci_by.get(code)
        census_rows.append({
            "id": code,
            "ctp": ctp,
            "camara": ch["short"],
            "num": num,
            "fecha": str(r.get("fecPresentacion") or "")[:10],
            "estado": re.sub(r"\s+", " ", (r.get("desEstado") or "")).strip(),
            "proponente": (extra["bancada"] or extra["proponente"]) if extra else re.sub(r"\s+", " ", (r.get("desProponente") or "")).strip(),
            "autor": (extra["autor_principal"] if extra and extra["autor_principal"] else (raw_aut[0] if raw_aut else "")),
            "titulo": re.sub(r"\s+", " ", (r.get("titulo") or "")).strip().replace("–", "-").replace("—", "-")[:220],
            "url": f"https://wb2server.congreso.gob.pe/spley-portal/#/{ch['prefix']}/expediente/{per}/{num}",
            "scanned": code in ci_by,
        })
    census_rows.sort(key=lambda x: (order_ctp[x["ctp"]], -x["num"]))
    census_out = {
        "captured_at_utc": report["scanned_at_utc"],
        "periodo": "2026-2031",
        "total": len(census_rows),
        "by_chamber": dict(Counter(x["camara"] for x in census_rows)),
        "by_estado": dict(Counter(x["estado"] for x in census_rows).most_common()),
        "bills": census_rows,
    }
    Path(args.census_out).write_text(
        json.dumps(census_out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print(f"wrote {args.census_out}")
    print_summary(report, results)
    return 0


def run_issue_tracker(
    args: argparse.Namespace,
    report: dict,
    ci_by: dict[str, dict],
    texts: dict[str, str],
    carried: set[str],
    listing_by_code: dict[str, dict],
    collisions: dict,
) -> int:
    ledger = _load_json(args.issues_in)
    out_path = args.issues_out or args.issues_in
    if ledger is None:
        print(f"[WARN] {args.issues_in} not found; issue lifecycle skipped", file=sys.stderr)
        return 0
    reviews = _load_json(args.reviews) or {"schema": congreso_issues.SCHEMA, "reviews": []}
    issue_pls = {pl for issue in ledger.get("issues") or [] for pl in issue["pls"]}
    issue_pls.update(congreso_issues.issue_pls_from_collisions(collisions))
    obs_by_pl = {}
    for pl in sorted(issue_pls):
        rec = ci_by.get(pl)
        if rec is None:
            continue
        obs_by_pl[pl] = tracker_observation(rec, texts.get(pl, ""), listing_by_code.get(pl), pl not in carried)
    today = congreso_issues.lima_date(report["scanned_at_utc"])
    now = congreso_issues.utc_stamp(report["scanned_at_utc"])
    new_ledger, rep = congreso_issues.update_ledger(
        ledger,
        obs_by_pl,
        reviews,
        today,
        now,
        findings=collisions.get("findings"),
        advance_confirm=not getattr(args, "no_advance_confirm", False),
    )
    Path(out_path).write_text(congreso_issues.dump_json(new_ledger), encoding="utf-8")
    states = rep["states"]
    print(f"wrote {out_path}: " + ", ".join(f"{s}={states.get(s, 0)}" for s in congreso_issues.STATES))
    for a in rep["appended"]:
        print(f"  [issue +] #{a['no']:02d} {a['id']}")
    for e in rep["events"]:
        print(f"  [issue] #{e['no']:02d} {e['id']}: {e['from']} -> {e['to']} :: {e['reason']}")
    for issue in new_ledger["issues"]:
        if issue.get("pending_change"):
            p = issue["pending_change"]
            print(f"  [issue pending] #{issue['no']:02d} {issue['id']}: {p['pl']} archivo {p['archivo_id']} {p['runs']}/{congreso_issues.CONFIRM_RUNS}")
    for w in rep["warnings"]:
        print(f"  [issue warn] {w}", file=sys.stderr)
    return 0


def print_summary(report: dict, results: list[dict]) -> None:
    print(
        f"DONE: scanned={report['bills_scanned']} | fresh_usable_extractions={report.get('fresh_usable_extractions')} "
        f"| with_issues={report['bills_with_issues']} "
        f"(formula={report['bills_with_formula_issues']}) | total_issues={report['total_issues']} "
        f"(formula={report['formula_issues']})"
    )
    for r in [x for x in results if x["issues_count"] > 0][:25]:
        print(f"  [{r['camara']:9s} | {r['estado'][:20]:20s}] {r['proyecto_ley']:20s} ({r['bancada'] or r['proponente']}) -> {r['issues_count']} ({r['formula_issues_count']} FL)")
        for it in r["issues"][:3]:
            print(f"     - ({it['section']}) [{it['kind']}] {it['message']} :: \"{it['quote'][:90]}\"")


if __name__ == "__main__":
    raise SystemExit(main())
