#!/usr/bin/env python3
"""Build the leyes-pe Obsidian vault release (Python stdlib only).

One note per norm (85), one per published finding (93), one per verified
Congress collision (17) and one per deep-reviewed bill (16), plus the MOCs,
the shared vault manifest and a minimal .obsidian configuration.

Every emission rule is enforced by `validate()` before the zip is written:

  - exact counts: 85 norms, 11 032 article headings, 93 findings (the 43 held
    signals never reach the vault), 17 collisions, 16 bills, <= 300 files
  - unique, sanitized `## Artículo <num>` headings
  - statutory text verbatim; only Lean-proven remisiones become wikilinks
    (exactly 2 817 of them), so no wikilink can dangle
  - deterministic bytes: sorted entries, fixed timestamps and permissions

Usage:
  python3 py/export_obsidian.py --out dist/leyes-pe-obsidian-vault.zip
  python3 py/export_obsidian.py --out dist/leyes-pe-obsidian-vault.zip --check
  python3 py/export_obsidian.py --out dist/leyes-pe-obsidian-vault.zip --tag v0.3.0

Collision numbers are checked against the committed issue ledger `data/congreso_issues.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PARSED = DATA / "parsed"
WEB = ROOT / "web"
MANIFEST_PATH = DATA / "manifest.json"
SUMMARY_PATH = DATA / "summary.json"
REFS_PATH = DATA / "refs.json"
THEOREM_LOCS_PATH = DATA / "theorem_locs.json"
FINDING_THEOREMS_PATH = DATA / "finding_theorems.json"
CATALOG_PATH = ROOT / "catalog" / "pilot.json"
WEB_DATA_PATH = WEB / "data.json"
CONGRESO_PATH = WEB / "congreso.json"
BUILD_WEB_PATH = ROOT / "py" / "build_web.py"
ISSUES_PATH = DATA / "congreso_issues.json"

VAULT_DIR = "leyes-pe-vault"
MANIFEST_NAME = "vault-manifest.json"
SNAPSHOT = "2026-12-10"
REPO_URL = "https://github.com/crafter-research/leyes-pe"
SITE = "https://leyes-pe.crafter.ing"
SPIJ_URL = "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/{spij}"
ZIP_DATE_TIME = (2026, 12, 10, 0, 0, 0)
FILE_MODE = 0o644
DEFAULT_TAG = "v0.5.0"

EXPECTED = {
    "norms": 85,
    "articles": 11032,
    "ref_links": 2817,
    "findings": 93,
    "held": 43,
    "collisions": 17,
    "bills": 16,
    "ramas": 15,
    "tc_notes": 13,
    "guide_notes": 2,
    "files": 247,
    "max_files": 300,
    "max_note_bytes": 4 * 1024 * 1024,
    "max_zip_bytes": 20 * 1024 * 1024,
}

RAMA_SHORT_FALLBACK = {
    "constitucional": "Constitucional",
    "civil": "Civil",
    "penal": "Penal",
    "administrativo": "Administrativo",
    "contratacion": "Contratación",
    "tributario": "Tributario",
    "laboral": "Laboral",
    "empresarial": "Societario",
    "consumidor": "Consumo",
    "electoral": "Electoral",
    "descentralizacion": "Regional y local",
    "ambiental": "Ambiental",
    "finanzas": "Finanzas",
    "digital": "Datos e IA",
    "social": "Social",
}
RAMA_LABEL_FALLBACK = {
    "constitucional": "Constitucional",
    "civil": "Civil, familia y procesal civil",
    "penal": "Penal y ejecución penal",
    "administrativo": "Administrativo y control",
    "contratacion": "Contratación pública",
    "tributario": "Tributario",
    "laboral": "Laboral y servicio civil",
    "empresarial": "Societario, financiero y concursal",
    "consumidor": "Consumidor y competencia",
    "electoral": "Electoral y organismos autónomos",
    "descentralizacion": "Gobiernos regionales y locales",
    "ambiental": "Ambiental y recursos naturales",
    "finanzas": "Presupuesto y finanzas públicas",
    "digital": "Datos, gobierno digital e IA",
    "social": "Salud, educación y seguridad",
}

# 6 rama clusters for the graph color groups (largest norm counts first).
RAMA_CLUSTER_COLORS = {
    "civil": "#4c6ef5",
    "empresarial": "#7048e8",
    "electoral": "#0b7285",
    "administrativo": "#2b8a3e",
    "contratacion": "#e8590c",
    "penal": "#c2255c",
}
TAG_COLORS = {"hallazgo": "#9e2a2b", "choque": "#9a6324"}

STATUS_ES = {"inForce": "vigente", "repealed": "derogada"}
HELD_STATUS = "retenido"
BROKEN_KINDS = ("missingArt", "repealedArt", "repealedLaw")
FORBIDDEN_HEADING_CHARS = "[]#|^"


class VaultError(SystemExit):
    """Raised when a hard invariant is violated."""


# ---------------------------------------------------------------------------
# io helpers
# ---------------------------------------------------------------------------


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _meta(value):
    """Normalize descriptive metadata to ASCII hyphens (no em/en dashes)."""
    if not isinstance(value, str):
        return value
    return value.replace("\u2014", "-").replace("\u2013", "-")


def _fm(pairs: dict) -> str:
    """YAML frontmatter where every scalar is a JSON value."""
    lines = ["---"]
    for key, value in pairs.items():
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def _one_line(text) -> str:
    return " ".join(_meta(str(text or "")).split())


def _blockquote(text: str) -> str:
    lines = [ln.rstrip() for ln in str(text or "").split("\n")]
    body = [f"> {ln}" if ln else ">" for ln in lines]
    return "\n".join(body)


def _safe_label(text: str) -> str:
    label = _one_line(text).replace("[[", "[").replace("]]", "]")
    for char in ("|", "#", "^", "[" , "]"):
        label = label.replace(char, " ")
    return " ".join(label.split()) or "ver nota"


def sanitize_num(num: str) -> str:
    """Article number -> heading token without markdown/link syntax."""
    token = " ".join(str(num or "").split())
    for char in FORBIDDEN_HEADING_CHARS:
        token = token.replace(char, "")
    return token or "S/N"


def article_headings(articles: list[dict]) -> list[str]:
    """`Artículo <num>` with an ` (k)` suffix for the k-th duplicate, k >= 2."""
    seen: Counter[str] = Counter()
    out: list[str] = []
    for art in articles:
        token = sanitize_num(art.get("num", ""))
        seen[token] += 1
        out.append(f"Artículo {token}" if seen[token] == 1 else f"Artículo {token} ({seen[token]})")
    return out


def cite_short(law_id: str) -> str:
    """Compact citation for link labels (mechanical, derived from the id)."""
    if law_id == "CON-1993":
        return "Constitución 1993"
    m = re.fullmatch(r"LEY-(\d+)", law_id)
    if m:
        return f"Ley {m.group(1)}"
    m = re.fullmatch(r"DL-(\d+)", law_id)
    if m:
        return f"D.L. {m.group(1)}"
    if law_id.startswith("DS-"):
        return f"D.S. {law_id[3:]}"
    if law_id.startswith("RM-"):
        return f"R.M. {law_id[3:]}"
    if law_id.startswith("OR-"):
        return f"Ordenanza regional {law_id[3:]}"
    return law_id


# ---------------------------------------------------------------------------
# source loading
# ---------------------------------------------------------------------------


def _ramas(manifest: dict) -> dict[str, str]:
    """Law id -> rama key, read from py/build_web.py (RAMA_OF) like export_dataset."""
    rama_of: dict[str, str] = {}
    if BUILD_WEB_PATH.exists():
        src = BUILD_WEB_PATH.read_text(encoding="utf-8")
        block = re.search(r"^RAMA_OF = \{(.*?)^\}", src, re.S | re.M)
        if block:
            rama_of = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block.group(1)))
    for norm in manifest.get("norms") or []:
        if norm.get("tier") == "regional" and norm["id"] not in rama_of:
            rama_of[norm["id"]] = "descentralizacion"
    missing = [n["id"] for n in manifest["norms"] if n["id"] not in rama_of]
    if missing:
        raise VaultError(f"{len(missing)} norms without rama: {', '.join(sorted(missing))}")
    return rama_of


def _rama_tables() -> tuple[dict[str, str], dict[str, str]]:
    short = dict(RAMA_SHORT_FALLBACK)
    label = dict(RAMA_LABEL_FALLBACK)
    if BUILD_WEB_PATH.exists():
        src = BUILD_WEB_PATH.read_text(encoding="utf-8")
        block = re.search(r"^RAMA_SHORT = \{(.*?)^\}", src, re.S | re.M)
        if block:
            short = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block.group(1)))
        block = re.search(r"^RAMAS = \{(.*?)^\}", src, re.S | re.M)
        if block:
            label = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block.group(1)))
    return short, label


def load_sources() -> dict:
    manifest = _load_json(MANIFEST_PATH)
    catalog = _load_json(CATALOG_PATH)
    summary = _load_json(SUMMARY_PATH) if SUMMARY_PATH.exists() else {}
    refs = _load_json(REFS_PATH)
    web = _load_json(WEB_DATA_PATH)
    congreso = _load_json(CONGRESO_PATH)
    locs = _load_json(THEOREM_LOCS_PATH) if THEOREM_LOCS_PATH.exists() else {}
    finding_theorems = _load_json(FINDING_THEOREMS_PATH) if FINDING_THEOREMS_PATH.exists() else {}

    parsed: dict[str, dict] = {}
    for norm in manifest["norms"]:
        path = PARSED / f"{norm['id']}.json"
        if not path.exists():
            raise VaultError(f"missing parsed norm data: {path}")
        parsed[norm["id"]] = _load_json(path)

    entries = web.get("entries") or []
    published = [e for e in entries if e.get("status") != HELD_STATUS]
    held = [e for e in entries if e.get("status") == HELD_STATUS]

    short, label = _rama_tables()
    return {
        "manifest": manifest,
        "catalog": catalog,
        "summary": summary,
        "refs": refs,
        "web": web,
        "congreso": congreso,
        "locs": locs,
        "finding_theorems": finding_theorems,
        "parsed": parsed,
        "entries": published,
        "held": held,
        "rama_of": _ramas(manifest),
        "rama_short": short,
        "rama_label": label,
        "norms": {n["id"]: n for n in manifest["norms"]},
        "headings": {lid: article_headings(p["articles"]) for lid, p in parsed.items()},
        "refs_by_src": _refs_by_src(refs),
    }


def _refs_by_src(refs: dict) -> dict[tuple[str, int], list[dict]]:
    grouped: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for rec in refs.get("resolved_live") or []:
        grouped[(rec["src_law"], rec["src_art_idx"])].append(rec)
    for key in grouped:
        grouped[key].sort(key=lambda r: (r["dst_law"], r["dst_art_idx"], r["kind"]))
    return dict(grouped)


def _frozen_numbers() -> dict[str, str]:
    """Frozen collision numbering (#01..#17): `id -> no` from the committed issue ledger."""
    if not ISSUES_PATH.exists():
        raise VaultError(f"missing issue ledger {ISSUES_PATH.relative_to(ROOT)}")
    ledger = json.loads(ISSUES_PATH.read_text(encoding="utf-8"))
    return {row["id"]: f"{int(row['no']):02d}" for row in ledger.get("issues") or []}


PARTIAL_DOCS = {
    "DL-635": (
        "El documento SPIJ H682692 contiene solo una parte del Código Penal: su numeración se "
        "interrumpe y mezcla artículos de normas modificatorias. Los artículos que no figuran "
        "aquí no prueban que la norma no exista; por eso las señales de cobertura sobre este "
        "documento quedan retenidas y no se publican como hallazgo."
    )
}


# ---------------------------------------------------------------------------
# note renderers
# ---------------------------------------------------------------------------


def _lean_url(name: str, locs: dict, tag: str) -> str | None:
    loc = locs.get(name)
    if not loc:
        return None
    return f"{REPO_URL}/blob/{tag}/{loc['file']}#L{loc['line']}"


def _lean_bullets(ctx: dict, tag: str, names: list[str]) -> list[str]:
    out = []
    for name in names:
        url = _lean_url(name, ctx["locs"], tag)
        if url:
            out.append(f"- [{name}]({url})")
    return out


def _ref_link(ctx: dict, rec: dict) -> str:
    dst = rec["dst_law"]
    heading = ctx["headings"][dst][rec["dst_art_idx"]]
    label = _safe_label(f"{cite_short(dst)} art. {sanitize_num(rec['dst_art_num'])}")
    return f"[[{dst}#{heading}|{label}]]"


def _rama_link(ctx: dict, rama: str) -> str:
    short = ctx["rama_short"][rama]
    label = ctx["rama_label"].get(rama, short)
    return f"[[Ramas/{short}|{label}]]"


def norm_note(ctx: dict, law_id: str, tag: str) -> str:
    parsed = ctx["parsed"][law_id]
    meta = ctx["norms"][law_id]
    rama = ctx["rama_of"][law_id]
    arts = parsed["articles"]
    heads = ctx["headings"][law_id]
    in_force = sum(1 for a in arts if a.get("status") != "repealed")
    repealed = len(arts) - in_force
    refs_here = sum(len(v) for (lid, _), v in ctx["refs_by_src"].items() if lid == law_id)
    spij_id = meta.get("spij_id") or parsed.get("spij_id") or ""
    title = _meta(parsed.get("short_name") or meta["id"])

    fm = {
        "type": "norma",
        "id": law_id,
        "titulo": title,
        "dispositivo": _meta(meta.get("dispositivoLegal") or ""),
        "codigo": _meta(meta.get("codigoNorma") or ""),
        "estado": meta.get("status") or "",
        "publicacion": meta.get("fechaPublicacion") or "",
        "sector": _meta(meta.get("sector") or ""),
        "ambito": meta.get("tier") or "national",
        "region": meta.get("region"),
        "derogada_por": meta.get("repealed_by"),
        "spij_id": spij_id,
        "rama": rama,
        "articulos": len(arts),
        "articulos_vigentes": in_force,
        "articulos_derogados": repealed,
        "remisiones_probadas": refs_here,
        "aliases": [_meta(a) for a in (parsed.get("aliases") or meta.get("aliases") or [])],
        "snapshot": SNAPSHOT,
        "fuente": SPIJ_URL.format(spij=spij_id) if spij_id else "",
        "tags": ["norma", f"rama/{rama}"],
    }
    if law_id in PARTIAL_DOCS:
        fm["texto_parcial"] = True

    out = [_fm(fm), f"# {title}", ""]
    if law_id in PARTIAL_DOCS:
        out += [f"> [!warning] Documento SPIJ parcial ({spij_id})", f"> {PARTIAL_DOCS[law_id]}", ""]
    if meta.get("status") == "repealed":
        out += [f"> [!note] Norma derogada en el SPIJ (derogada por {_meta(meta.get('repealed_by') or 'norma no registrada')}).", ""]

    out += [
        f"- **Dispositivo:** {_meta(meta.get('dispositivoLegal') or 'no registrado')}",
        f"- **Código:** {_meta(meta.get('codigoNorma') or 'no registrado')}",
        f"- **Publicación:** {meta.get('fechaPublicacion') or 'no registrada'}",
        f"- **Sector:** {_meta(meta.get('sector') or 'no registrado')}",
        "- **Ámbito:** "
        + ("nacional" if (meta.get("tier") or "national") == "national" else
           f"regional ({_meta(meta.get('region') or 'sin región declarada')})"),
        f"- **Rama:** {_rama_link(ctx, rama)}",
        f"- **Estado:** {STATUS_ES.get(meta.get('status'), meta.get('status') or 'no registrado')}",
        f"- **Artículos:** {len(arts):,} ({in_force:,} vigentes, {repealed:,} derogados)",
        f"- **Remisiones probadas en Lean 4:** {refs_here:,}",
        f"- **SPIJ:** {spij_id} ({SPIJ_URL.format(spij=spij_id)})" if spij_id else "- **SPIJ:** no registrado",
        "",
        "## Evidencia Lean",
        f"- Remisiones de esta norma probadas en Lean 4: {refs_here:,}",
    ]
    out += _lean_bullets(ctx, tag, ["PeLaw.refs_all_sound"])
    out += ["", "## Artículos", ""]

    for idx, art in enumerate(arts):
        text = art.get("text") or ""
        if "[[" in text or "]]" in text:
            raise VaultError(f"statutory text of {law_id} art. {art.get('num')} contains a wikilink")
        out.append(f"## {heads[idx]}")
        if art.get("status") == "repealed":
            out.append("*Derogado en el SPIJ.*")
        out.append(text)
        refs = ctx["refs_by_src"].get((law_id, idx))
        if refs:
            out.append("Remite a: " + " ".join(_ref_link(ctx, rec) for rec in refs))
        out.append("")

    return "\n".join(out).rstrip("\n") + "\n"


def _num_heading(ctx: dict, law_id: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for art, heading in zip(ctx["parsed"][law_id]["articles"], ctx["headings"][law_id]):
        out.setdefault(sanitize_num(art.get("num", "")), heading)
    return out


def _type_label(ctx: dict, key: str) -> str:
    for row in ctx["web"].get("types") or []:
        if row.get("key") == key:
            return _meta(row.get("label") or key)
    return _meta(key)


def hallazgo_note(ctx: dict, entry: dict, tag: str) -> str:
    eid = entry["id"]
    law_id = entry["law"]
    art_num = sanitize_num(entry.get("art", ""))
    rama = entry["rama"]
    heading = _num_heading(ctx, law_id).get(art_num) if law_id in ctx["parsed"] else None

    fm = {
        "type": "hallazgo",
        "id": eid,
        "estado": entry.get("status") or "",
        "familia": entry.get("type") or "",
        "familia_etiqueta": _type_label(ctx, entry.get("type") or ""),
        "kind": entry.get("kind") or "",
        "origen": entry.get("origin") or "",
        "norma": law_id,
        "articulo": entry.get("art") or "",
        "rama": rama,
        "teoremas": entry.get("theorems") or [],
        "snapshot": SNAPSHOT,
        "url": f"{SITE}/#h-{eid}",
        "tags": ["hallazgo", f"rama/{rama}", f"familia/{entry.get('type') or 'otro'}"],
    }

    out = [_fm(fm), f"# {_one_line(entry.get('title') or eid)}", ""]
    status = ctx["web"].get("statusLabels", {}).get(entry.get("status") or "", entry.get("status") or "")
    out += [f"> [!info] {status} · {_type_label(ctx, entry.get('type') or '')}", ""]
    out.append(f"- **Norma:** [[{law_id}|{cite_short(law_id)}]]")
    if heading:
        label = _safe_label(entry.get("artLabel") or f"art. {art_num}")
        out.append(f"- **Artículo:** [[{law_id}#{heading}|{label}]]")
    else:
        out.append(f"- **Artículo:** {_meta(entry.get('artLabel') or art_num)}")
    out.append(f"- **Rama:** {_rama_link(ctx, rama)}")
    if entry.get("artHeading"):
        out.append(f"- **Rúbrica:** {_one_line(entry.get('artHeading'))}")
    out.append("")

    if entry.get("summary"):
        out += ["## Observación", _meta(entry["summary"]), ""]
    if entry.get("quote"):
        out += ["## Cita en el SPIJ", _blockquote(entry["quote"]), ""]
    if entry.get("impact"):
        out += ["## Impacto práctico", _meta(entry["impact"]), ""]
    if entry.get("note"):
        out += ["## Nota de extracción", _meta(entry["note"]), ""]

    dst, dst_art = entry.get("dst"), entry.get("dstArt")
    if entry.get("kind") in BROKEN_KINDS:
        out.append("## Remisión citada")
        if dst:
            target = f"art. {dst_art} de {dst}" if dst_art else str(dst)
            out.append(f"- Destino declarado: {_meta(target)}")
        out += [
            "- La remisión queda como texto y no se enlaza: no se pudo probar en Lean 4 contra el "
            "corpus (artículo inexistente o derogado en el SPIJ).",
            "",
        ]

    theorems = [t for t in (entry.get("theorems") or []) if t]
    missing = ctx["finding_theorems"].get(eid) or []
    names = theorems + [t for t in missing if t not in theorems]
    bullets = _lean_bullets(ctx, tag, names)
    if bullets:
        out += ["## Evidencia Lean"] + bullets + [""]

    sources = [f"- SPIJ: {link['url']}" for link in (entry.get("links") or []) if link.get("url")]
    sources.append(f"- Ficha: {SITE}/#h-{eid}")
    out += ["## Fuentes oficiales"] + sources + [""]
    if entry.get("provenance"):
        out += ["## Procedencia", _meta(entry["provenance"]), ""]

    return "\n".join(out).rstrip("\n") + "\n"


def choque_name(finding: dict) -> str:
    return f"Choque {finding['n']} - {finding['id']}"


def choque_note(ctx: dict, finding: dict, tag: str) -> str:
    law_id = finding["law"]["id"]
    art_num = sanitize_num(finding["law"].get("art", ""))
    heading = _num_heading(ctx, law_id).get(art_num) if law_id in ctx["parsed"] else None
    fm = {
        "type": "choque",
        "numero": finding["n"],
        "id": finding["id"],
        "categoria": _meta(finding.get("catLabel") or finding.get("cat") or ""),
        "severidad": _meta(finding.get("sevLabel") or finding.get("sev") or ""),
        "norma": law_id,
        "articulo": finding["law"].get("art") or "",
        "acuerdo": _meta(finding.get("agreement") or ""),
        "modelos": [_meta(m) for m in (finding.get("models") or [])],
        "snapshot": SNAPSHOT,
        "tags": ["choque"],
    }
    out = [_fm(fm), f"# Choque {finding['n']}: {_one_line(finding.get('title'))}", ""]
    out += [
        f"> [!warning] {_meta(finding.get('catLabel') or '')} · severidad {_meta((finding.get('sevLabel') or '').lower())}",
        "",
        "## Proyectos",
    ]
    for pl in finding.get("pls") or []:
        out.append(f"- [[Congreso/Proyectos/{pl}|Expediente {pl}]]")
    out.append("")
    out.append("## Norma vigente")
    if heading and law_id in ctx["norms"]:
        label = _safe_label(finding["law"].get("artLabel") or f"art. {art_num}")
        out.append(f"- [[{law_id}#{heading}|{label}]] ({_meta(finding['law'].get('short') or law_id)})")
    else:
        out.append(f"- {_meta(finding['law'].get('name') or law_id)}, {_meta(finding['law'].get('artLabel') or '')}")
    out += ["", "## Texto del proyecto"]
    for side in finding.get("sides") or []:
        bill = side.get("bill") or {}
        if side.get("ref"):
            out.append(f"- **{_one_line(side['ref'])}** (expediente {bill.get('id', '')})")
        out += [_blockquote(side.get("quote") or ""), ""]
        if side.get("extra"):
            out.append(f"- Cita complementaria del mismo documento (expediente {bill.get('id', '')})")
            out += [_blockquote(side["extra"]), ""]
    if finding.get("lawQuote"):
        out += ["## Cita de la norma", _blockquote(finding["lawQuote"]), ""]
    for key, head in (("explanation", "## Análisis"), ("impact", "## Consecuencia práctica"), ("check", "## Autocontraste")):
        if finding.get(key):
            out += [head, _meta(finding[key]), ""]
    bullets = _lean_bullets(ctx, tag, [t.get("name") for t in (finding.get("theorems") or []) if isinstance(t, dict)])
    if bullets:
        out += ["## Evidencia Lean"] + bullets + [""]
    out.append("## Fuentes oficiales")
    for side in finding.get("sides") or []:
        bill = side.get("bill") or {}
        if bill.get("portal"):
            out.append(f"- SPLey {bill.get('id', '')}: {bill['portal']}")
        if bill.get("pdf"):
            out.append(f"- PDF oficial {bill.get('id', '')}: {bill['pdf']}")
    law = finding.get("law") or {}
    if law.get("url"):
        out.append(f"- SPIJ {law.get('spij', '')}: {law['url']}")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def bill_note(ctx: dict, bill: dict, collisions: list[dict], tag: str) -> str:
    review = bill.get("review") or "clean"
    fm = {
        "type": "proyecto",
        "id": bill["id"],
        "camara": bill.get("camaraFull") or bill.get("camara") or "",
        "estado": bill.get("estadoLabel") or bill.get("estado") or "",
        "etapa": _meta(bill.get("stage") or ""),
        "grupo": _meta(bill.get("grupo") or ""),
        "autor": _meta(bill.get("autor") or ""),
        "fecha": bill.get("fecha") or "",
        "revision": review,
        "choques": len(collisions),
        "snapshot": SNAPSHOT,
        "tags": ["proyecto"],
    }
    out = [_fm(fm), f"# Expediente {bill['id']}", ""]
    out += [
        f"- **Título:** {_one_line(bill.get('titulo'))}",
        f"- **Cámara:** {bill.get('camaraFull') or ''}",
        f"- **Estado:** {bill.get('estadoLabel') or bill.get('estado') or ''}",
        f"- **Etapa:** {_meta(bill.get('stage') or '')}",
        f"- **Grupo:** {_meta(bill.get('grupo') or 'no registrado')}",
        f"- **Presentado:** {bill.get('fecha') or 'no registrado'}",
        f"- **Revisión:** {'lectura profunda con choques verificados' if review == 'flagged' else 'lectura profunda sin choques confirmados'}",
        "",
    ]
    if bill.get("portal"):
        out.append(f"- **SPLey:** {bill['portal']}")
    if bill.get("pdf"):
        out.append(f"- **PDF oficial:** {bill['pdf']}")
    out.append("")
    if collisions:
        out.append("## Choques verificados")
        for col in collisions:
            out.append(f"- [[Congreso/Choques/{choque_name(col)}|Choque {col['n']}]]: {_one_line(col.get('title'))}")
        out.append("")
    if bill.get("note"):
        out += ["## Resultado de la lectura profunda", _meta(bill["note"]), ""]
    return "\n".join(out).rstrip("\n") + "\n"


def rama_note(ctx: dict, rama: str, norms: list[str], findings: list[dict], tag: str) -> str:
    short = ctx["rama_short"][rama]
    label = ctx["rama_label"].get(rama, short)
    fm = {
        "type": "rama",
        "clave": rama,
        "normas": len(norms),
        "hallazgos": len(findings),
        "tags": ["rama-moc", f"rama/{rama}"],
    }
    out = [_fm(fm), f"# {label}", ""]
    out += [
        f"- **Normas:** {len(norms)}",
        f"- **Hallazgos publicados:** {len(findings)}",
        f"- **Inicio:** [[00 Inicio]]",
        "",
        "## Normas",
    ]
    for lid in norms:
        arts = len(ctx["parsed"][lid]["articles"])
        out.append(f"- [[{lid}|{_meta(ctx['parsed'][lid].get('short_name') or lid)}]] ({arts:,} artículos)")
    out += ["", "## Hallazgos"]
    if findings:
        for entry in findings:
            out.append(f"- [[Hallazgos/{entry['id']}|{_one_line(entry.get('title'))}]]")
    else:
        out.append("- Sin hallazgos publicados en esta rama.")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def inicio_note(ctx: dict, choques: list[dict], bills: list[dict], tag: str) -> str:
    fm = {"type": "inicio", "snapshot": SNAPSHOT, "tags": ["inicio"]}
    out = [_fm(fm), "# Inicio: bóveda legal del Perú", ""]
    out += [
        f"Corpus SPIJ congelado el {SNAPSHOT}: {EXPECTED['norms']} normas, "
        f"{EXPECTED['articles']:,} artículos y {EXPECTED['ref_links']:,} remisiones probadas en Lean 4.",
        "",
        "## Lectura primero",
        "- [[README|Cómo usar esta bóveda]]",
        "- [[Ontologia|Ontología normativa (PeLaw.Kernel, Hierarchy, TC y SPLey)]]",
        "- [[Lexicon|Lexicón jurídico y parlamentario peruano (24 términos verificados)]]",
        "- [[TC/Precedentes|Catálogo de 57 precedentes vinculantes del TC]]",
        "",
        f"## Ramas ({EXPECTED['ramas']})",
    ]
    for rama in ctx["rama_short"]:
        out.append(f"- {_rama_link(ctx, rama)}")
    out += ["", f"## Congreso: choques verificados ({len(choques)})"]
    for col in choques:
        out.append(f"- [[Congreso/Choques/{choque_name(col)}|Choque {col['n']}]]: {_one_line(col.get('title'))}")
    out += ["", f"## Congreso: proyectos con lectura profunda ({len(bills)})"]
    for bill in bills:
        out.append(f"- [[Congreso/Proyectos/{bill['id']}|Expediente {bill['id']}]]: {_one_line(bill.get('titulo'))}")
    lecturas = sorted(
        (e for e in ctx["entries"] if e.get("origin") == "lectura"),
        key=lambda e: e["id"],
    )
    out += ["", f"## Hallazgos ({EXPECTED['findings']})"]
    out.append(
        f"Los {EXPECTED['findings']} hallazgos publicados cuelgan de su rama en cada MOC de rama. "
        f"Las {EXPECTED['held']} señales retenidas no forman parte de esta bóveda; ver [[README]]."
    )
    if lecturas:
        out += ["", f"### Lectura jurídica verificada ({len(lecturas)})"]
        for entry in lecturas:
            out.append(f"- [[Hallazgos/{entry['id']}|{_one_line(entry.get('title'))}]]")
    out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def readme_note(ctx: dict, stats: dict, tag: str) -> str:
    summary = ctx["summary"]
    fm = {"type": "readme", "snapshot": SNAPSHOT, "version": tag, "tags": ["inicio"]}
    out = [_fm(fm), f"# leyes-pe: bóveda Obsidian {tag}", ""]
    out += [
        "Texto consolidado del Estado peruano, tomado del SPIJ (MINJUSDH) y congelado en el "
        f"snapshot {SNAPSHOT}. Cada norma es una nota; cada artículo es un encabezado.",
        "",
        "## Cifras exactas",
        f"- Normas: {stats['norms']} ({summary.get('laws_in_force', 0)} vigentes, "
        f"{summary.get('laws_repealed', 0)} derogadas)",
        f"- Artículos: {stats['articles']:,} ({summary.get('articles_in_force', 0):,} vigentes, "
        f"{summary.get('articles_repealed', 0):,} derogados)",
        f"- Remisiones probadas en Lean 4: {stats['ref_links']:,}",
        f"- Hallazgos publicados: {stats['findings']}",
        f"- Señales retenidas y excluidas: {stats['held']}",
        f"- Choques verificados del Congreso: {stats['collisions']}",
        f"- Proyectos con lectura profunda: {stats['bills']}",
        f"- Ramas: {stats['ramas']}",
        f"- Archivos del vault (incluido este README y el manifiesto): {stats['files']}",
        "",
        "## Cómo navegar",
        "- [[00 Inicio]] es el mapa de mapas: ramas, choques del Congreso y proyectos.",
        "- `Ramas/` agrupa las normas y los hallazgos de cada rama del derecho.",
        "- `Normas/` tiene una nota por norma; cada artículo es un encabezado `Artículo N`.",
        "- `Hallazgos/` contiene solo los hallazgos publicados.",
        "- `Congreso/Choques/` y `Congreso/Proyectos/` cubren el monitor legislativo 2026-2031.",
        "",
        "## Reglas de emisión",
        "- El texto legal se copia tal cual del SPIJ; la bóveda no lo edita ni lo resume.",
        "- Un enlace `Remite a:` solo existe si la remisión se probó en Lean 4. "
        "Las remisiones no probadas nunca se escriben como enlace.",
        "- Los artículos repetidos en el SPIJ llevan sufijo `(2)`, `(3)`, y así hasta quedar con "
        "encabezados únicos dentro de cada nota.",
        "- Los artículos derogados se marcan con la línea *Derogado en el SPIJ.* y conservan su texto.",
        "",
        "## Licencia y condiciones",
        "- Los textos oficiales son de dominio público: Decreto Legislativo N.° 822, artículo 9. "
        "Se distribuyen sin fines de lucro, citando la fuente oficial SPIJ (MINJUSDH).",
        "- El código de esta bóveda y del proyecto se publica con licencia MIT.",
        "",
        "## Aviso",
        "Información técnica y de investigación. No constituye dictamen, asesoría legal ni "
        "interpretación oficial. Ante cualquier uso jurídico, verifique el texto en el SPIJ.",
        "",
        "## Señales retenidas",
        f"El corpus produce {stats['held']} señales que no se publican como hallazgo: el documento "
        "SPIJ del Código Penal (D.L. N.° 635, H682692) es parcial y su numeración se interrumpe, de "
        "modo que la ausencia de un artículo en ese documento no prueba que el artículo no exista. "
        f"Esas {stats['held']} señales quedan fuera de esta bóveda, igual que en el sitio.",
        "",
        "## Reproducibilidad",
        f"`{MANIFEST_NAME}` guarda el SHA-256 de cada archivo interno del vault. Dos corridas sobre "
        "los mismos datos producen el mismo manifiesto y el mismo zip, con entradas ordenadas y "
        f"marcas de tiempo fijas ({SNAPSHOT} 00:00:00).",
        "",
        "## Enlaces",
        f"- Sitio: {SITE}",
        f"- Repositorio: {REPO_URL}",
        f"- Release: {REPO_URL}/releases/tag/{tag}",
        "",
    ]
    return "\n".join(out).rstrip("\n") + "\n"


def obsidian_configs() -> dict[str, bytes]:
    app = {
        "alwaysUpdateLinks": True,
        "newLinkFormat": "shortest",
        "useMarkdownLinks": False,
        "showUnsupportedFiles": False,
        "promptDelete": False,
    }
    core = {
        "file-explorer": True,
        "global-search": True,
        "switcher": True,
        "graph": True,
        "backlink": True,
        "outgoing-link": True,
        "outline": True,
        "tag-pane": False,
        "page-preview": False,
        "daily-notes": False,
        "templates": False,
        "note-composer": False,
        "command-palette": False,
        "editor-status": False,
        "bookmarks": False,
        "word-count": False,
        "file-recovery": False,
        "properties": False,
    }
    groups = [
        {"query": f"tag:#{name}", "color": {"a": 1, "rgb": int(color.lstrip('#'), 16)}}
        for name, color in list(TAG_COLORS.items()) + list(RAMA_CLUSTER_COLORS.items())
    ]
    graph = {
        "collapse-filter": False,
        "search": '-file:"00 Inicio"',
        "showTags": True,
        "showAttachments": False,
        "hideUnresolved": True,
        "showOrphans": False,
        "collapse-color-groups": False,
        "colorGroups": groups,
        "collapse-display": False,
        "showArrow": True,
        "textFadeMultiplier": 0,
        "nodeSizeMultiplier": 1,
        "lineSizeMultiplier": 1,
        "collapse-forces": True,
        "centerStrength": 0.3,
        "repelStrength": 10,
        "linkStrength": 1,
        "linkDistance": 250,
        "scale": 1,
        "close": True,
    }
    return {
        ".obsidian/app.json": (json.dumps(app, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        ".obsidian/core-plugins.json": (
            json.dumps(core, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8"),
        ".obsidian/graph.json": (
            json.dumps(graph, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8"),
    }


def render(ctx: dict, tag: str = DEFAULT_TAG) -> tuple[dict[str, bytes], dict]:
    files: dict[str, bytes] = {}

    def put(rel: str, text: str) -> None:
        files[rel] = text.encode("utf-8")

    norms = sorted(ctx["parsed"])
    by_rama: dict[str, list[str]] = defaultdict(list)
    for lid in norms:
        by_rama[ctx["rama_of"][lid]].append(lid)

    findings_by_rama: dict[str, list[dict]] = defaultdict(list)
    for entry in sorted(ctx["entries"], key=lambda e: e["id"]):
        findings_by_rama[entry["rama"]].append(entry)

    for rama in ctx["rama_short"]:
        put(
            f"Ramas/{ctx['rama_short'][rama]}.md",
            rama_note(ctx, rama, sorted(by_rama.get(rama, [])), findings_by_rama.get(rama, []), tag),
        )

    for lid in norms:
        put(f"Normas/{lid}.md", norm_note(ctx, lid, tag))

    for entry in sorted(ctx["entries"], key=lambda e: e["id"]):
        put(f"Hallazgos/{entry['id']}.md", hallazgo_note(ctx, entry, tag))

    congreso = ctx["congreso"]
    choques = sorted(congreso.get("findings") or [], key=lambda f: f["n"])
    for col in choques:
        put(f"Congreso/Choques/{choque_name(col)}.md", choque_note(ctx, col, tag))

    catalogue = {b["id"]: b for b in congreso.get("bills") or []}
    flagged_ids = [b if isinstance(b, str) else b["id"] for b in congreso.get("flagged") or []]
    clean_bills = [b for b in congreso.get("clean") or [] if isinstance(b, dict)]
    bills: dict[str, dict] = {}
    for bill_id in flagged_ids:
        bills[bill_id] = {**catalogue.get(bill_id, {"id": bill_id}), "review": "flagged"}
    for bill in clean_bills:
        bills[bill["id"]] = {**catalogue.get(bill["id"], bill), **bill, "review": "clean"}
    collisions_by_bill: dict[str, list[dict]] = defaultdict(list)
    for col in choques:
        for pl in col.get("pls") or []:
            collisions_by_bill[pl].append(col)
    bill_ids = sorted(bills)
    for pl in bill_ids:
        put(
            f"Congreso/Proyectos/{pl}.md",
            bill_note(ctx, bills[pl], sorted(collisions_by_bill.get(pl, []), key=lambda c: c["n"]), tag),
        )

    put("00 Inicio.md", inicio_note(ctx, choques, [bills[pl] for pl in bill_ids], tag))

    # Modular TC vault notes (`TC/<ID>.md` + `TC/Precedentes.md`), kept inside `max_files: 300`.
    import sys as _sys
    if str(ROOT / "py") not in _sys.path:
        _sys.path.insert(0, str(ROOT / "py"))
    from tc.obsidian import load_tc_for_vault, render_tc_notes

    known_norm_headings: dict[str, set[str]] = {}
    for lid in norms:
        md_norm = files[f"Normas/{lid}.md"].decode("utf-8")
        known_norm_headings[lid] = {
            m.group(1)
            for m in re.finditer(r"^## (Artículo [^\n]+)$", md_norm, re.M)
        }
    tc_ctx = load_tc_for_vault()
    tc_files, _tc_callouts, tc_links = render_tc_notes(tc_ctx, known_norm_headings, tag)
    for rel, payload in tc_files.items():
        files[rel] = payload

    import vault_web as _vw

    axioms_doc = json.loads((DATA / "axioms.json").read_text(encoding="utf-8"))
    tc_web_stats = json.loads((WEB / "tc.json").read_text(encoding="utf-8")).get("stats", {}) if (WEB / "tc.json").is_file() else {}
    put("Ontologia.md", _vw.render_ontologia_md(ctx["locs"], ctx["summary"], axioms_doc, tc_web_stats, tag=tag, for_vault=True))
    put("Lexicon.md", _vw.render_lexicon_md(tag=tag, for_vault=True))

    stats = {
        "norms": len(norms),
        "articles": sum(len(ctx["parsed"][lid]["articles"]) for lid in norms),
        "ref_links": sum(len(v) for v in ctx["refs_by_src"].values()),
        "findings": len(ctx["entries"]),
        "held": len(ctx["held"]),
        "collisions": len(choques),
        "bills": len(bill_ids),
        "ramas": len(ctx["rama_short"]),
        "tc_notes": len(tc_files),
        "tc_links": tc_links,
        "files": len(files) + 5,
        "tag": tag,
    }
    put("README.md", readme_note(ctx, stats, tag))

    for rel, payload in obsidian_configs().items():
        files[rel] = payload
    return files, stats


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

WIKILINK_RE = re.compile(r"\[\[([^\]\|#]*)(?:#([^\]\|]*))?(?:\|([^\]]*))?\]\]")
ARTICLE_HEADING_RE = re.compile(r"^## Artículo (\S+?)(?: \((\d+)\))?$")
HEADING_LINE_RE = re.compile(r"^(#{1,6}) +(.*)$")


def _md_text(files: dict[str, bytes]) -> dict[str, str]:
    return {rel: data.decode("utf-8") for rel, data in files.items() if rel.endswith(".md")}


def _verbatim_lines(ctx: dict) -> set[str]:
    allowed: set[str] = set()
    for parsed in ctx["parsed"].values():
        for art in parsed["articles"]:
            allowed.update((art.get("text") or "").split("\n"))
    for entry in ctx["web"].get("entries") or []:
        if entry.get("quote"):
            allowed.update(entry["quote"].split("\n"))
    for col in ctx["congreso"].get("findings") or []:
        if col.get("lawQuote"):
            allowed.update(col["lawQuote"].split("\n"))
        for side in col.get("sides") or []:
            for key in ("quote", "extra"):
                if side.get(key):
                    allowed.update(side[key].split("\n"))
    return allowed


def validate(files: dict[str, bytes], stats: dict, ctx: dict, tag: str = DEFAULT_TAG) -> dict:
    problems: list[str] = []
    md = _md_text(files)
    norms = {rel: text for rel, text in md.items() if rel.startswith("Normas/")}
    findings = {rel: text for rel, text in md.items() if rel.startswith("Hallazgos/")}
    choques = {rel: text for rel, text in md.items() if rel.startswith("Congreso/Choques/")}
    bills = {rel: text for rel, text in md.items() if rel.startswith("Congreso/Proyectos/")}
    ramas = {rel: text for rel, text in md.items() if rel.startswith("Ramas/")}
    tc_notes = {rel: text for rel, text in md.items() if rel.startswith("TC/")}

    for required in ("README.md", "00 Inicio.md", "Ontologia.md", "Lexicon.md", "TC/Precedentes.md", MANIFEST_NAME, ".obsidian/app.json"):
        if required not in files:
            problems.append(f"missing required file {required}")
    if ".obsidian/workspace.json" in files:
        problems.append("workspace.json must not ship")

    for name, observed, expected in (
        ("norm notes", len(norms), EXPECTED["norms"]),
        ("finding notes", len(findings), EXPECTED["findings"]),
        ("collision notes", len(choques), EXPECTED["collisions"]),
        ("bill notes", len(bills), EXPECTED["bills"]),
        ("rama MOCs", len(ramas), EXPECTED["ramas"]),
        ("tc notes", len(tc_notes), EXPECTED["tc_notes"]),
        ("files", len(files), EXPECTED["files"]),
    ):
        if observed != expected:
            problems.append(f"{name}: {observed} != {expected}")

    if len(files) > EXPECTED["max_files"]:
        problems.append(f"{len(files)} files exceeds {EXPECTED['max_files']}")

    for rel, payload in files.items():
        if rel.endswith(".md") and len(payload) > EXPECTED["max_note_bytes"]:
            problems.append(f"{rel} is {len(payload)} bytes (> {EXPECTED['max_note_bytes']})")

    held_ids = {e["id"] for e in ctx["held"]}
    leaked = sorted(held_ids & {Path(rel).stem for rel in findings})
    if leaked:
        problems.append(f"held signals leaked into Hallazgos/: {', '.join(leaked[:5])}")
    if ': "retenido"' in "\n".join(findings.values()):
        problems.append("held status found in a finding note")

    total_articles = 0
    allowed_dash_lines = _verbatim_lines(ctx)
    dash_hits: list[str] = []
    for rel, text in md.items():
        matches = [HEADING_LINE_RE.match(ln) for ln in text.split("\n")]
        heads = [m.group(2).strip() for m in matches if m]
        if len(heads) != len(set(heads)):
            dupes = sorted({h for h in heads if heads.count(h) > 1})
            problems.append(f"{rel}: duplicated headings {dupes[:3]}")
        for head in heads:
            if any(char in head for char in FORBIDDEN_HEADING_CHARS):
                problems.append(f"{rel}: heading with forbidden characters: {head!r}")
        if rel.startswith("Normas/"):
            total_articles += sum(
                1 for head in heads if ARTICLE_HEADING_RE.match(f"## {head}")
            )
        for line in text.split("\n"):
            if ("\u2014" in line or "\u2013" in line) and line.strip() not in allowed_dash_lines:
                dash_hits.append(f"{rel}: {line.strip()[:60]}")
    if total_articles != EXPECTED["articles"]:
        problems.append(f"article headings: {total_articles} != {EXPECTED['articles']}")
    if dash_hits:
        problems.append(f"{len(dash_hits)} prose line(s) with em/en dashes, e.g. {dash_hits[0]}")

    targets: dict[str, str] = {}
    for rel in md:
        targets[rel[:-3]] = rel
        targets.setdefault(Path(rel).stem, rel)
    headings_by_file = {
        rel: {m.group(2).strip() for m in (HEADING_LINE_RE.match(ln) for ln in text.split("\n")) if m}
        for rel, text in md.items()
    }
    unresolved: list[str] = []
    ref_links = 0
    for rel, text in md.items():
        for match in WIKILINK_RE.finditer(text):
            file_part, heading = match.group(1).strip(), match.group(2)
            if heading and heading.strip().startswith("Artículo") and rel.startswith("Normas/"):
                ref_links += 1
            target = rel if not file_part else targets.get(file_part)
            if target is None:
                unresolved.append(f"{rel}: [[{file_part}]]")
                continue
            if heading and heading.strip() not in headings_by_file[target]:
                unresolved.append(f"{rel}: [[{file_part}#{heading}]]")
    if unresolved:
        problems.append(f"{len(unresolved)} unresolved wikilink(s), e.g. {unresolved[0]}")
    if ref_links != EXPECTED["ref_links"]:
        problems.append(f"ref wikilinks: {ref_links} != {EXPECTED['ref_links']}")

    joined = "\n".join(md.values())
    if "/blob/main/" in joined:
        problems.append("Lean links pinned to main instead of the release tag")
    for rel, text in md.items():
        for url in re.findall(r"https://github\.com/crafter-research/leyes-pe/blob/[^)\s]+", text):
            if f"/blob/{tag}/" not in url:
                problems.append(f"{rel}: Lean link not pinned to {tag}: {url[:80]}")

    frozen = _frozen_numbers()
    cols = ctx["congreso"].get("findings") or []
    if len(cols) != EXPECTED["collisions"] or not {c["id"] for c in cols} <= set(frozen):
        problems.append(f"collisions without a ledger number: {sorted({c['id'] for c in cols} - set(frozen))}")
    for col in cols:
        if frozen.get(col["id"]) != col["n"]:
            problems.append(f"{col['id']}: ledger number {frozen.get(col['id'])} != {col['n']}")
        issue_no = (col.get("issue") or {}).get("no")
        if issue_no is not None and f"{int(issue_no):02d}" != col["n"]:
            problems.append(f"{col['id']}: issue.no {issue_no} != {col['n']}")

    manifest = json.loads(files[MANIFEST_NAME].decode("utf-8")) if MANIFEST_NAME in files else {}
    recomputed = {rel: _sha256(data) for rel, data in sorted(files.items()) if rel != MANIFEST_NAME}
    if manifest != recomputed:
        problems.append("vault-manifest.json does not match the emitted files")

    try:
        graph = json.loads(files[".obsidian/graph.json"].decode("utf-8"))
        if graph.get("hideUnresolved") is not True or graph.get("showArrow") is not True:
            problems.append("graph.json must hide unresolved nodes and show arrows")
        if len(graph.get("colorGroups") or []) != len(TAG_COLORS) + len(RAMA_CLUSTER_COLORS):
            problems.append("graph.json color groups mismatch")
    except (KeyError, json.JSONDecodeError) as exc:
        problems.append(f"graph.json unreadable: {exc}")

    if problems:
        raise VaultError("vault validation failed:\n  - " + "\n  - ".join(problems[:20]))

    return {**stats, "articles": total_articles, "ref_links": ref_links, "files": len(files)}


# ---------------------------------------------------------------------------
# packaging
# ---------------------------------------------------------------------------


def _manifest(files: dict[str, bytes]) -> dict[str, str]:
    return {rel: _sha256(data) for rel, data in sorted(files.items()) if rel != MANIFEST_NAME}


def _manifest_bytes(manifest: dict[str, str]) -> bytes:
    return (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in sorted(files):
            info = zipfile.ZipInfo(f"{VAULT_DIR}/{rel}", date_time=ZIP_DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = FILE_MODE << 16
            zf.writestr(info, files[rel], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buf.getvalue()


def build(out_zip: Path, tag: str = DEFAULT_TAG) -> dict:
    ctx = load_sources()
    files, stats = render(ctx, tag)
    files[MANIFEST_NAME] = _manifest_bytes(_manifest(files))
    stats = validate(files, stats, ctx, tag)

    payload = _zip_bytes(files)
    if len(payload) > EXPECTED["max_zip_bytes"]:
        raise VaultError(f"zip is {len(payload)} bytes (> {EXPECTED['max_zip_bytes']})")
    out = Path(out_zip).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(payload)

    largest = max(
        ((rel, len(data)) for rel, data in files.items() if rel.endswith(".md")),
        key=lambda row: row[1],
    )
    return {
        **stats,
        "vault": str(out),
        "zip_bytes": len(payload),
        "manifest_files": len(_manifest(files)),
        "manifest_sha256": _sha256(files[MANIFEST_NAME]),
        "largest_note": largest[0],
        "largest_note_bytes": largest[1],
        "tag": tag,
    }


def check(out_zip: Path, tag: str = DEFAULT_TAG) -> int:
    ctx = load_sources()
    files, stats = render(ctx, tag)
    files[MANIFEST_NAME] = _manifest_bytes(_manifest(files))
    validate(files, stats, ctx, tag)

    manifest = _manifest(files)
    if _manifest_bytes(manifest) != files[MANIFEST_NAME]:
        print("CHECK FAILED: two in-memory builds differ")
        return 1

    out = Path(out_zip).expanduser().resolve()
    if not out.exists():
        print(f"CHECK FAILED: {out} does not exist; run without --check first")
        return 1

    drift: list[str] = []
    with zipfile.ZipFile(out) as zf:
        names = {n for n in zf.namelist() if not n.endswith("/")}
        expected_names = {f"{VAULT_DIR}/{rel}" for rel in files}
        for missing in sorted(expected_names - names):
            drift.append(f"missing {missing}")
        for extra in sorted(names - expected_names):
            drift.append(f"unexpected {extra}")
        manifest_path = f"{VAULT_DIR}/{MANIFEST_NAME}"
        if manifest_path in names:
            inner = json.loads(zf.read(manifest_path).decode("utf-8"))
            if inner != manifest:
                drift.append(f"{MANIFEST_NAME} differs from a fresh build")
            for rel, digest in sorted(manifest.items()):
                path = f"{VAULT_DIR}/{rel}"
                if path in names and _sha256(zf.read(path)) != digest:
                    drift.append(f"{rel} hash differs")
    if drift:
        for item in drift[:10]:
            print(f"  DRIFT {item}")
        print(f"CHECK FAILED: {len(drift)} issue(s)")
        return 1
    print(f"CHECK PASSED: {len(files)} files, manifest {_sha256(_manifest_bytes(manifest))[:16]}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the leyes-pe Obsidian vault and optional web/md projection.")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "leyes-pe-obsidian-vault.zip"), help="output zip path")
    ap.add_argument("--tag", default=DEFAULT_TAG, help="release tag used in Lean deep links")
    ap.add_argument("--check", action="store_true", help="verify the zip at --out against a fresh build")
    ap.add_argument("--web-dir", default="", help="also project all vault .md files to this directory (e.g. web/md) + web/vault-index.json")
    args = ap.parse_args()

    if args.web_dir:
        import sys as _sys
        if str(ROOT / "py") not in _sys.path:
            _sys.path.insert(0, str(ROOT / "py"))
        import vault_web as _vw

        errs = _vw.validate_lexicon()
        if errs:
            raise VaultError("lexicon validation failed:\n  - " + "\n  - ".join(errs))
        ctx = load_sources()
        files, stats = render(ctx, args.tag)
        files[MANIFEST_NAME] = _manifest_bytes(_manifest(files))
        validate(files, stats, ctx, args.tag)
        md_notes = {rel: data.decode("utf-8") for rel, data in files.items() if rel.endswith(".md")}
        out_dir = Path(args.web_dir).expanduser().resolve()
        index_obj, web_md = _vw.project_vault_to_web(md_notes, out_dir, tag=args.tag, snapshot=SNAPSHOT, write_files=True)
        idx_path = WEB / "vault-index.json"
        idx_str = json.dumps(index_obj, ensure_ascii=False, separators=(",", ":"))
        idx_path.write_text(idx_str, encoding="utf-8")
        axioms_doc = json.loads((DATA / "axioms.json").read_text(encoding="utf-8"))
        tc_web_stats = json.loads((WEB / "tc.json").read_text(encoding="utf-8")).get("stats", {}) if (WEB / "tc.json").is_file() else {}
        (WEB / "ontologia.md").write_text(
            _vw.render_ontologia_md(ctx["locs"], ctx["summary"], axioms_doc, tc_web_stats, tag=args.tag, for_vault=False),
            encoding="utf-8",
        )
        (WEB / "lexicon.md").write_text(_vw.render_lexicon_md(tag=args.tag, for_vault=False), encoding="utf-8")
        print(
            f"Projected {len(web_md)} notes -> {out_dir}; {idx_path.relative_to(ROOT)} ({len(idx_str)/1024:.1f} KB); "
            "web/ontologia.md + web/lexicon.md"
        )
        return 0

    if args.check:
        return check(Path(args.out), args.tag)

    stats = build(Path(args.out), args.tag)
    print(f"leyes-pe Obsidian vault {stats['tag']} -> {stats['vault']}")
    print(f"  files              {stats['files']:>6}")
    print(f"  norms              {stats['norms']:>6}")
    print(f"  article headings   {stats['articles']:>6,}")
    print(f"  ref wikilinks      {stats['ref_links']:>6,}")
    print(f"  findings           {stats['findings']:>6} (held excluded: {stats['held']})")
    print(f"  collisions         {stats['collisions']:>6}")
    print(f"  bills              {stats['bills']:>6}")
    print(f"  rama MOCs          {stats['ramas']:>6}")
    print(f"  largest note       {stats['largest_note']} {stats['largest_note_bytes']:,} bytes")
    print(f"  zip                {stats['zip_bytes']:,} bytes")
    print(f"  manifest sha256    {stats['manifest_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
