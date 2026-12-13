"""Offline CLI handler for `leyes-pe tc`, `ref` TC enrichment, and 7th lint check (`tc`).

Reads ONLY from the packaged/static `tc.json` / `lint-index.json` (never from `data/` or
`catalog/`), preserving fresh-clone isolation and read-only wheel guarantees.
"""

from __future__ import annotations

import re

# Normalize TC docket strings locally without importing repo-only modules when packaged in wheel.
_PROC_MAP = {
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

_EXP_RE = re.compile(
    r"^\s*(?:(?:STC|EXP\.?|EXPEDIENTE)\s*(?:N\.?[°ºo]?\s*)?)?"
    r"([0-9]{1,5})\s*[-]\s*([0-9]{4})\s*[-]\s*"
    r"(PI|AI|PA|AA|PHC|HC|PHD|HD|PC|AC|PCC|CC|Q|I)"
    r"(?:\s*[/\-]\s*TC)?\s*$",
    re.IGNORECASE | re.ASCII,
)

_EXP_TEXT_RE = re.compile(
    r"\b(?:STC\s+|Exp(?:ediente)?\.?\s*(?:N\.?[°ºo]?\s*)?)?"
    r"([0-9]{1,5})-([0-9]{4})-(PA|AA|PI|AI|PHC|HC|PC|AC|PHD|HD)(?:/TC|-TC)?\b",
    re.IGNORECASE | re.ASCII,
)


def normalize_exp_query(raw: str) -> str | None:
    m = _EXP_RE.match(raw or "")
    if not m:
        return None
    num = int(m.group(1))
    year = int(m.group(2))
    if num <= 0 or not (1996 <= year <= 2100):
        return None
    return f"{num:05d}-{year:04d}-{_PROC_MAP[m.group(3).upper()]}"


def tc_query_data(tc_doc: dict, exp: str | None = None, law_id: str | None = None, art: str | None = None) -> dict:
    """Query `web/tc.json` by expediente or by law (+ optional article)."""
    rulings = tc_doc.get("rulings") or []
    precedents = tc_doc.get("precedents") or []
    notice = tc_doc.get("partialCatalogNotice") or ""

    if exp:
        cid = normalize_exp_query(exp)
        if not cid:
            return {"error": ("INVALID_EXP", f"formato de expediente TC no reconocido: {exp!r}")}
        matches = [r for r in rulings if r["id"] == cid or cid in (r.get("acumulados") or [])]
        prec_matches = [p for p in precedents if p["id"] == cid]
        if not matches and not prec_matches:
            return {
                "error": (
                    "TC_NOT_IN_CATALOG",
                    f"{cid} no figura entre las {len(rulings)} sentencias revisadas ni los {len(precedents)} precedentes catalogados",
                ),
                "canonical_id": cid,
                "notice": notice,
            }
        return {
            "query": {"exp": exp, "canonical_id": cid},
            "notice": notice,
            "rulings": matches,
            "precedents": prec_matches,
        }

    if law_id:
        art_clean = re.sub(r"^(?:art(?:[íi]culo)?\.?\s*)", "", art or "", flags=re.I).strip() if art else None
        key = f"{law_id}:{art_clean}" if art_clean else None
        if key:
            hits = (tc_doc.get("byNormArt") or {}).get(key, [])
        else:
            hits = (tc_doc.get("byNorm") or {}).get(law_id, [])
        prec_hits = [p for p in precedents if law_id in (p.get("corpus_norms") or [])]
        return {
            "query": {"law": law_id, "article": art_clean},
            "notice": notice,
            "rulings": hits,
            "precedents": prec_hits,
        }

    return {
        "query": {},
        "notice": notice,
        "stats": tc_doc.get("stats") or {},
        "rulings": rulings,
        "overruledPrecedents": tc_doc.get("overruledPrecedents") or [],
    }


def tc_refs_for_article(tc_doc: dict | None, law_id: str, art_num: str) -> list[dict]:
    """Return additive `tc` rulings list for `leyes-pe ref <LAW> <ART>`."""
    if not tc_doc:
        return []
    key = f"{law_id}:{art_num}"
    hits = (tc_doc.get("byNormArt") or {}).get(key, [])
    return [
        {
            "id": h["id"],
            "cita": h["cita"],
            "efecto": h["efecto"],
            "efectoLabel": h["efectoLabel"],
            "frase": h.get("frase"),
            "estadoObjetivo": h.get("estadoObjetivo"),
            "elPeruano": h.get("elPeruano"),
            "url": h.get("url"),
        }
        for h in hits
    ]


def check_tc_findings(text: str, tc_index: dict | None, cited_articles: list[dict]) -> list[dict]:
    """Deterministic 7th lint check (`tc`), matching `web/lint.js` field-for-field.

    Sub-checks:
      7a (alta):  text cites an article with active `expulsa_articulo` / `expulsa_norma`
      7b (media): text cites an article with active partial expulsion (`expulsa_frase` / `expulsa_unidad`)
      7d (media): text cites by number an overruled TC binding precedent
    """
    if not tc_index:
        return []
    out: list[dict] = []
    by_art = tc_index.get("byArticle") or {}
    seen: set[tuple[str, int, int]] = set()

    for cite in cited_articles:
        key = f"{cite['lawId']}:{cite['art']}"
        hits = by_art.get(key)
        if not hits:
            continue
        for h in hits:
            ef = h.get("efecto", "")
            is_full = ef in ("expulsa_articulo", "expulsa_norma")
            sev = "alta" if is_full else "media"
            kind = "tcExpelledArt" if is_full else "tcPartialExpulsion"
            badge = "Alta · Expulsado por el TC" if is_full else "Media · Expulsión parcial del TC"
            dedup = (kind + ":" + h["id"], cite["start"], cite["end"])
            if dedup in seen:
                continue
            seen.add(dedup)
            frase = h.get("frase")
            frase_txt = f" (frase expulsada: «{frase}»)" if frase else ""
            links = [{"label": f"{h['cita']} (documento TC)", "url": h["url"]}] if h.get("url") else []
            out.append({
                "check": 7,
                "kind": kind,
                "sev": sev,
                "badge": badge,
                "title": f"{h['cita']} afecta {cite['lawId']} art. {cite['art']}",
                "explain": (
                    f"El artículo citado registra {h['efectoLabel'].lower()} en {h['cita']}"
                    f"{frase_txt}, publicada en El Peruano el {h.get('elPeruano') or 'sin fecha'}."
                ),
                "fix": "Verifica la parte subsistente de la norma y evita remitir al extremo expulsado por el Tribunal Constitucional.",
                "start": cite["start"],
                "end": cite["end"],
                "law_id": cite["lawId"],
                "article": cite["art"],
                "links": links,
            })

    overruled_map = {o["id"]: o for o in (tc_index.get("overruledPrecedents") or [])}
    if overruled_map:
        for m in _EXP_TEXT_RE.finditer(text):
            raw = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            cid = normalize_exp_query(raw)
            if not cid or cid not in overruled_map:
                continue
            o = overruled_map[cid]
            dedup = ("tcOverruledPrecedent:" + cid, m.start(), m.end())
            if dedup in seen:
                continue
            seen.add(dedup)
            part = "parcialmente " if o.get("partial") else ""
            out.append({
                "check": 7,
                "kind": "tcOverruledPrecedent",
                "sev": "media",
                "badge": "Media · Precedente dejado sin efecto",
                "title": f"{o['cita']} fue dejado sin efecto por {o['byCita']}",
                "explain": (
                    f"El precedente citado fue dejado {part}sin efecto por {o['byCita']} "
                    f"({o.get('byPub') or 'sin fecha'}): {o.get('scope') or ''}."
                ),
                "fix": f"Actualiza el sustento jurisprudencial al criterio vigente de {o['byCita']}.",
                "start": m.start(),
                "end": m.end(),
                "law_id": None,
                "article": None,
                "links": [{"label": f"{o['byCita']} en leyes-pe", "url": f"https://leyes-pe.crafter.ing/#tc-{o['byId']}"}],
            })

    return out
