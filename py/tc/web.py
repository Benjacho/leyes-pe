"""Modular web renderer and JSON payload builder for Tribunal Constitucional (v0.4.0).

Keeps `py/build_web.py` clean by isolating `web/tc.json`, the dedicated `/tc` page
blocks, the compact landing teaser `<!-- build:tc -->`, the methodology block
`<!-- build:method-tc -->`, and the compact TC index consumed by `/lint` and CLI.
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from pathlib import Path

from .gate import publishable
from .ids import is_allowed_host

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / "data"
CATALOG_TC = DATA / "tc_catalog.json"
RULINGS_TC = DATA / "tc_rulings.json"
REVIEWS_TC = DATA / "tc_reviews.json"
PRECEDENTS_TC = ROOT / "catalog" / "tc_precedents.json"
SPIJ_NOTES_TC = DATA / "spij_tc_notes.json"
PILOT_CATALOG = ROOT / "catalog" / "pilot.json"

OUT_ARROW = '<span aria-hidden="true">↗</span>'

TC_TITLE = "Tribunal Constitucional en Lean 4 · leyes-pe"
TC_H1 = "Sentencias del Tribunal Constitucional frente al SPIJ"

RULING_THEOREMS: dict[str, list[str]] = {
    "00026-2021-PI": [
        "PeLaw.TCCases.stc00026_2021_spij_prints_expelled",
        "PeLaw.TCCases.stc00026_2021_wf_expels",
    ],
    "00020-2015-PI": [
        "PeLaw.TCCases.stc00020_2015_wf_expels_art46",
        "PeLaw.TCCases.stc00020_2015_later_reenactment_survives",
    ],
    "00019-2021-PI": ["PeLaw.TCCases.stc00019_2021_wf_conexidad"],
    "00030-2021-PI": ["PeLaw.TCCases.stc00030_2021_interpretive_inert"],
    "00025-2013-PI": ["PeLaw.TCCases.stc00025_2013_wf_and_no_revival"],
    "00023-2014-PI": ["PeLaw.TCCases.stc00023_2014_upheld_inert"],
    "00013-2010-PI": ["PeLaw.TCCases.stc00013_2010_interpretive_inert"],
    "00020-2005-PI": ["PeLaw.TCCases.stc00020_2005_competence_basis"],
    "03525-2021-PA": ["PeLaw.TCCases.stc03525_2021_post2021_quorum_binding"],
    "04293-2012-PA": ["PeLaw.TCCases.stc03741_2004_overruled_by_04293_2012"],
    "05057-2013-PA": ["PeLaw.TCCases.stc05057_2013_remains_binding_after_specifies"],
    "01124-2001-PA": ["PeLaw.TCCases.stc01124_2001_amparo_never_expels"],
}

EFECTO_META = {
    "expulsa_norma": ("Expulsa norma", "expulsa", "alert"),
    "expulsa_articulo": ("Expulsa artículo", "expulsa", "alert"),
    "expulsa_unidad": ("Expulsa unidad", "expulsa", "alert"),
    "expulsa_frase": ("Expulsa frase", "expulsa", "alert"),
    "interpreta": ("Interpretativa", "interpreta", "live"),
    "ninguno": ("Infundada", "interpreta", "live"),
    "precedente": ("Precedente vinculante", "precedente", "amber"),
    "deja_sin_efecto_precedente": ("Deja sin efecto precedente", "precedente", "amber"),
    "precisa_precedente": ("Precisa precedente", "precedente", "amber"),
    "control_difuso_inter_partes": ("Control difuso · solo entre partes", "difuso", "mute"),
}

TC_PLAIN_LATIN_RE = re.compile(
    r"\b(?:vacatio\s+sententiae|erga\s+omnes|inter\s+partes|obiter\s+dicta|ratio\s+decidendi)\b",
    re.IGNORECASE,
)


def _esc(s: object) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _fecha_corta(iso: str | None) -> str:
    if not iso or len(iso) != 10:
        return "sin fecha oficial"
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def _lean_ref(name: str, locs: dict, repo_url: str) -> dict:
    loc = locs.get(name)
    if not loc:
        raise SystemExit(f"py/tc/web.py: theorem {name} not found in data/theorem_locs.json")
    return {
        "name": name,
        "file": loc["file"],
        "line": loc["line"],
        "url": f"{repo_url}/blob/main/{loc['file']}#L{loc['line']}",
    }


def _lean_anchor(ref: dict) -> str:
    return (
        f'<a class="lean-link" href="{_esc(ref["url"])}" target="_blank" rel="noopener noreferrer" '
        f'title="{_esc(ref["name"])}" aria-label="Teorema {_esc(ref["name"])} en GitHub, línea {ref["line"]}">'
        f'Lean 4 #L{ref["line"]} {OUT_ARROW}</a>'
    )


def _plain_note(s: str) -> str:
    """Replace Latin legal phrases with plain Spanish for public-facing copy."""
    out = re.sub(r"\bvacatio sententiae\b", "efectos diferidos", s, flags=re.I)
    out = re.sub(r"\binter partes\b", "solo entre las partes", out, flags=re.I)
    out = re.sub(r"\berga omnes\b", "con alcance general", out, flags=re.I)
    return out


def _norm_names() -> dict[str, str]:
    if not PILOT_CATALOG.is_file():
        return {}
    raw = json.loads(PILOT_CATALOG.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for n in raw.get("norms", []):
        out[n["id"]] = n.get("short") or n.get("name") or n["id"]
    return out


def _build_spij_audit(spij_notes: dict, norm_names: dict[str, str]) -> dict:
    notes = spij_notes.get("notes", [])
    inc_live = [
        n for n in notes
        if str(n.get("cue", "")).startswith("inconstitucional")
        and n.get("article_status_spij") == "inForce"
    ]
    by_norm: dict[str, list[dict]] = {}
    for n in inc_live:
        by_norm.setdefault(n["norm_id"], []).append(n)
    rows = []
    for nid, entries in sorted(by_norm.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        arts = sorted({str(e["article"]) for e in entries})
        exps = sorted({str(e["exp_id"]) for e in entries})
        parcial = sum(1 for e in entries if e.get("cue") == "inconstitucional_parcial")
        rows.append({
            "normId": nid,
            "short": norm_names.get(nid, nid),
            "notesLive": len(entries),
            "partialNotes": parcial,
            "articles": arts,
            "expedientes": exps,
        })
    return {
        "notesTotal": spij_notes.get("notes_total", 0),
        "uniqueExpedientes": spij_notes.get("unique_expedientes", 0),
        "uniquePiExpedientes": spij_notes.get("unique_pi_expedientes", 0),
        "normsWithInconstNotes": spij_notes.get("norms_with_inconstitucional_notes", len(rows)),
        "inconstNotesOnLiveArticles": len(inc_live),
        "byNorm": rows,
    }


def build_tc_payload(locs: dict, repo_url: str, axioms: dict) -> dict:
    """Run the pure TC gate and build the deterministic JSON payload for `web/tc.json`."""
    cat = json.loads(CATALOG_TC.read_text(encoding="utf-8"))
    rul = json.loads(RULINGS_TC.read_text(encoding="utf-8"))
    rev = json.loads(REVIEWS_TC.read_text(encoding="utf-8"))
    prec = json.loads(PRECEDENTS_TC.read_text(encoding="utf-8"))
    spij_notes = json.loads(SPIJ_NOTES_TC.read_text(encoding="utf-8")) if SPIJ_NOTES_TC.is_file() else {}
    norm_names = _norm_names()

    res = publishable(cat, rul, rev, prec)
    if res["rejected"] or res["precedent_errors"]:
        raise SystemExit(
            f"py/tc/web.py: tc_gate rejected rulings={res['rejected']} prec_errors={res['precedent_errors']}"
        )

    items: list[dict] = []
    by_norm: dict[str, list[dict]] = {}
    by_norm_art: dict[str, list[dict]] = {}
    cat_counts = {"expulsa": 0, "precedente": 0, "interpreta": 0, "difuso": 0}

    for pub_item in res["published"]:
        rid = pub_item["id"]
        c_entry = pub_item["catalog"]
        r_entry = pub_item["review"]
        doc = [d for d in c_entry["docs"] if d["kind"] == "sentencia"][0]
        if not is_allowed_host(doc["url"]):
            raise SystemExit(f"py/tc/web.py: disallowed TC URL host for {rid}: {doc['url']}")
        disps = pub_item["disposiciones"]
        primary_ef = disps[0]["efecto"]
        label, group, tone = EFECTO_META.get(primary_ef, (primary_ef, "interpreta", "mute"))
        cat_counts[group] = cat_counts.get(group, 0) + 1

        thm_links = [_lean_ref(t, locs, repo_url) for t in RULING_THEOREMS.get(rid, [])]
        summary_disps = []
        for d in disps:
            obj = d["objetivo"]
            ef_lbl, ef_grp, ef_tone = EFECTO_META.get(d["efecto"], (d["efecto"], group, tone))
            disp_out = {
                "n": d["n"],
                "sentido": d["sentido"],
                "efecto": d["efecto"],
                "efectoLabel": ef_lbl,
                "normaId": obj.get("norma_id"),
                "normaCita": obj.get("norma_cita"),
                "articulo": obj.get("articulo"),
                "unidad": obj.get("unidad"),
                "frase": obj.get("frase"),
                "estadoObjetivo": d.get("estado_objetivo"),
                "concordanciaSpij": d.get("concordancia_spij"),
                "citaFallo": d.get("cita_fallo"),
                "pagina": d.get("pagina"),
                "conexidad": bool(d.get("conexidad")),
            }
            summary_disps.append(disp_out)
            nid = obj.get("norma_id")
            art = obj.get("articulo")
            if nid:
                slim = {
                    "id": rid,
                    "cita": pub_item["cita"],
                    "caso": pub_item["caso"],
                    "efecto": d["efecto"],
                    "efectoLabel": ef_lbl,
                    "tone": ef_tone,
                    "articulo": art,
                    "frase": obj.get("frase"),
                    "estadoObjetivo": d.get("estado_objetivo"),
                    "concordanciaSpij": d.get("concordancia_spij"),
                    "elPeruano": pub_item["publicacion"].get("el_peruano"),
                    "efectoDesde": pub_item["publicacion"].get("efecto_desde"),
                    "url": doc["url"],
                    "theorem": thm_links[0] if thm_links else None,
                }
                by_norm.setdefault(nid, []).append(slim)
                if art:
                    by_norm_art.setdefault(f"{nid}:{art}", []).append(slim)

        for nid in c_entry.get("corpus_norms", []):
            if nid not in by_norm:
                by_norm[nid] = [{
                    "id": rid,
                    "cita": pub_item["cita"],
                    "caso": pub_item["caso"],
                    "efecto": primary_ef,
                    "efectoLabel": label,
                    "tone": tone,
                    "articulo": disps[0]["objetivo"].get("articulo"),
                    "frase": disps[0]["objetivo"].get("frase"),
                    "estadoObjetivo": disps[0].get("estado_objetivo"),
                    "concordanciaSpij": disps[0].get("concordancia_spij"),
                    "elPeruano": pub_item["publicacion"].get("el_peruano"),
                    "efectoDesde": pub_item["publicacion"].get("efecto_desde"),
                    "url": doc["url"],
                    "theorem": thm_links[0] if thm_links else None,
                }]

        items.append({
            "id": rid,
            "acumulados": c_entry.get("acumulados", []),
            "cita": pub_item["cita"],
            "caso": _plain_note(pub_item["caso"]),
            "group": group,
            "tone": tone,
            "badge": label,
            "votos": pub_item["votos"],
            "fechaSentencia": c_entry.get("fecha_sentencia"),
            "elPeruano": pub_item["publicacion"].get("el_peruano"),
            "efectoDesde": pub_item["publicacion"].get("efecto_desde"),
            "diferido": pub_item["publicacion"].get("diferido"),
            "corpusNorms": c_entry.get("corpus_norms", []),
            "corpusNormLabels": {nid: norm_names.get(nid, nid) for nid in c_entry.get("corpus_norms", [])},
            "url": doc["url"],
            "sha256": doc["sha256"],
            "falloSha256": pub_item["fallo_sha256"],
            "textMethod": doc["text_method"],
            "nota": _plain_note(r_entry.get("nota", "")),
            "disposiciones": summary_disps,
            "theorems": thm_links,
        })

    by_mod = axioms.get("theorems_by_module") or {}
    tc_mod_n = by_mod.get("PeLaw.TC", 0)
    tc_cases_n = by_mod.get("PeLaw.TCCases", 0)

    overruled_precs = []
    edges = prec.get("edges", [])
    prec_by_id = {p["id"]: p for p in prec.get("precedents", [])}
    for e in edges:
        if e["kind"] == "overrules":
            old = prec_by_id.get(e["older"], {})
            new = prec_by_id.get(e["newer"], {})
            overruled_precs.append({
                "olderId": e["older"],
                "olderCita": old.get("cita", f"STC {e['older']}/TC"),
                "olderPub": old.get("pub_date"),
                "newerId": e["newer"],
                "newerCita": new.get("cita", f"STC {e['newer']}/TC"),
                "newerPub": new.get("pub_date"),
                "scope": e.get("scope", ""),
                "partial": bool(old.get("partial_overrule")),
            })

    spij_audit = _build_spij_audit(spij_notes, norm_names)
    basis_thm = _lean_ref("PeLaw.TCCases.tc_legal_basis", locs, repo_url)
    spij_expelled_thm = _lean_ref("PeLaw.TCCases.stc00026_2021_spij_prints_expelled", locs, repo_url)
    prec_graph_thm = _lean_ref("PeLaw.TCCases.precedent_graph_wf", locs, repo_url)

    return {
        "schema": 1,
        "snapshot": cat.get("snapshot", "2026-12-12"),
        "partialCatalogNotice": (
            f"Catálogo parcial: {len(items)} sentencias del TC verificadas con SHA-256 y {prec['precedents_count']} precedentes catalogados del Informe 023-2025-MGS. "
            "Que un expediente no figure aquí solo significa que no está entre los revisados."
        ),
        "stats": {
            "rulingsVerified": len(items),
            "precedentsCatalog": prec["precedents_count"],
            "precedentEdges": prec["edges_count"],
            "overruledPrecedents": len(overruled_precs),
            "normsTouched": len(by_norm),
            "spijNotesMined": spij_audit["notesTotal"],
            "spijPiExpedientes": spij_audit["uniquePiExpedientes"],
            "spijLiveInconstNotes": spij_audit["inconstNotesOnLiveArticles"],
            "spijLiveInconstNorms": len(spij_audit["byNorm"]),
            "theoremsModel": tc_mod_n,
            "theoremsCases": tc_cases_n,
            "theoremsTotal": tc_mod_n + tc_cases_n,
            "byGroup": cat_counts,
        },
        "basisTheorem": basis_thm,
        "spijExpelledTheorem": spij_expelled_thm,
        "precGraphTheorem": prec_graph_thm,
        "rulings": items,
        "overruledPrecedents": overruled_precs,
        "precedents": prec.get("precedents", []),
        "edges": edges,
        "spijAudit": spij_audit,
        "byNorm": dict(sorted(by_norm.items())),
        "byNormArt": dict(sorted(by_norm_art.items())),
    }


def render_tc_section(tc: dict, locs: dict, repo_url: str) -> str:
    """Compact high-craft landing chapter `<!-- build:tc -->` pointing to `/tc`."""
    st = tc["stats"]
    lead = next(r for r in tc["rulings"] if r["id"] == "00026-2021-PI")
    lead_thm = _lean_anchor(tc["spijExpelledTheorem"])
    prec_thm = _lean_anchor(tc["precGraphTheorem"])

    highlights = [
        (
            "00026-2021-PI",
            "Expulsa frase",
            "alert",
            "El SPIJ vigente de la Ley 27785 (arts. 11 y 46) aún imprime dos frases expulsadas en agosto de 2024",
            "STC 00026-2021-PI/TC · 5/7 votos · El Peruano 01/08/2024",
            "LEY-27785",
        ),
        (
            "00020-2015-PI",
            "Expulsa artículo",
            "alert",
            "Expulsión del art. 46 original de Contraloría; la versión vigente repuesta en 2021 sobrevive por fecha",
            "STC 00020-2015-PI/TC · 6/7 votos · El Peruano 26/04/2019",
            "LEY-27785",
        ),
        (
            "04293-2012-PA",
            "Precedente",
            "amber",
            "Deja sin efecto el f.j. 50 de 03741-2004-PA/TC (control difuso administrativo); el f.j. 41 subsiste",
            "STC 04293-2012-PA/TC · El Peruano 03/07/2014",
            "Grafo de precedentes",
        ),
    ]
    rows_html = "".join(
        f'<li><a class="iss-row tc-hrow" href="/tc#tc-{_esc(rid)}">'
        f'<span class="tc-pill tc-pill--{tone}">{_esc(badge)}</span>'
        f'<span class="iss-main"><span class="iss-t">{_esc(title)}</span>'
        f'<span class="iss-pl">{_esc(sub)}</span></span>'
        f'<span class="iss-meta">{_esc(meta)}</span>'
        f'<span class="iss-go" aria-hidden="true">→</span></a></li>'
        for rid, badge, tone, title, sub, meta in highlights
    )

    html_out = (
        '<section class="ch ch--tc" id="tc" aria-labelledby="tc-t">'
        '<div class="wrap">'
        '<header class="ch-head">'
        f'<p class="ch-k"><span class="ch-n">02</span><span class="ch-l">Tribunal Constitucional en Lean 4</span>'
        f'<span class="ch-src">PeLaw.TC · {st["theoremsTotal"]} teoremas · {st["rulingsVerified"]} fallos · {st["precedentsCatalog"]} precedentes</span></p>'
        '<h2 id="tc-t">Qué expulsó el Tribunal Constitucional y qué precedentes siguen vigentes</h2>'
        '<p class="ch-sub">Leer el texto consolidado del SPIJ sin las sentencias del TC induce a error: '
        f'minamos {st["spijLiveInconstNotes"]} notas de inconstitucionalidad en artículos marcados vigentes de '
        f'{st["spijLiveInconstNorms"]} normas y probamos en Lean 4 los fallos con PDF oficial, quórum de cinco votos y fecha de El Peruano.</p>'
        '</header>'
        '<div class="tc-lead">'
        '<div class="tc-lead-main">'
        '<p class="tc-lead-k"><span class="vc-dot" aria-hidden="true"></span>Hallazgo vivo probado en Lean 4 · STC 00026-2021-PI/TC</p>'
        '<h3 class="tc-lead-t">El SPIJ vigente de la Ley N.° 27785 todavía imprime dos frases expulsadas por el TC en agosto de 2024</h3>'
        '<p class="tc-lead-p">Con 5 votos conformes de 7 (publicada el 01/08/2024), el TC expulsó «grave afectación al servicio público» '
        'en el art. 46 y «salvo en los casos justificados señalados en las normas reglamentarias» en el art. 11. '
        'Ambas frases siguen impresas en el texto consolidado del SPIJ del 10/12/2026.</p>'
        f'<div class="tc-lead-foot">{lead_thm}'
        f'<a class="btn-text" href="{_esc(lead["url"])}" target="_blank" rel="noopener noreferrer">PDF oficial TC {OUT_ARROW}</a>'
        '<a class="btn-text" href="/lint?p=ley-27785-tc">Probar en el linter →</a></div>'
        '</div>'
        '<aside class="tc-rules" aria-label="Cifras del módulo constitucional">'
        '<p class="tc-rules-k">Cobertura verificada en <code>/tc</code></p>'
        '<dl class="tc-mini-kpis">'
        f'<div><dt>Fallos verificados con SHA-256</dt><dd>{st["rulingsVerified"]}</dd></div>'
        f'<div><dt>Teoremas PeLaw.TC + TCCases</dt><dd>{st["theoremsTotal"]}</dd></div>'
        f'<div><dt>Precedentes catalogados (aristas)</dt><dd>{st["precedentsCatalog"]} ({st["precedentEdges"]})</dd></div>'
        f'<div><dt>Notas en artículos vigentes del SPIJ</dt><dd>{st["spijLiveInconstNotes"]} en {st["spijLiveInconstNorms"]} leyes</dd></div>'
        '</dl>'
        f'<p class="tc-rules-basis">Grafo acíclico probado en Lean {prec_thm}</p>'
        '</aside>'
        '</div>'
        '<div class="iss-wrap tc-hlist-wrap">'
        '<ol class="iss tc-hlist" aria-label="Casos constitucionales destacados">'
        f'{rows_html}'
        '</ol>'
        '</div>'
        '<div class="tc-cta-bar">'
        f'<a class="btn btn--ink" href="/tc">Abrir panel y mapa del TC ({st["rulingsVerified"]} fallos · {st["precedentsCatalog"]} precedentes) →</a>'
        '<a class="btn btn--line" href="/lint?p=ley-27785-tc">Probar verificación TC en el Linter</a>'
        '<a class="btn-text" href="/tc.json">Descargar tc.json</a>'
        '</div>'
        '</div>'
        '</section>'
    )
    if TC_PLAIN_LATIN_RE.search(re.sub(r"<[^>]+>", " ", html_out)):
        raise SystemExit("py/tc/web.py: Latin term leaked into landing #tc teaser")
    return html_out


def render_tc_page_blocks(tc: dict, K: dict, site: str, repo_url: str, snap_iso: str) -> dict[str, str]:
    """Build all injection blocks for the dedicated `/tc` page (`web/tc.html`)."""
    st = tc["stats"]
    lead = next(r for r in tc["rulings"] if r["id"] == "00026-2021-PI")
    lead_thm = _lean_anchor(tc["spijExpelledTheorem"])
    basis_thm = _lean_anchor(tc["basisTheorem"])
    prec_thm = _lean_anchor(tc["precGraphTheorem"])

    desc = (
        f"Auditoría en Lean 4 de {st['rulingsVerified']} sentencias del Tribunal Constitucional, "
        f"{st['precedentsCatalog']} precedentes vinculantes y {st['spijLiveInconstNotes']} notas de inconstitucionalidad en el SPIJ."
    )
    og_alt = (
        f"Mapa constitucional de leyes-pe: {st['rulingsVerified']} fallos verificados en Lean 4 frente al SPIJ "
        f"y {st['precedentsCatalog']} precedentes vinculantes del Tribunal Constitucional."
    )
    meta_html = "\n".join([
        f"<title>{_esc(TC_TITLE)}</title>",
        f'<meta name="description" content="{_esc(desc)}">',
        f'<link rel="canonical" href="{site}/tc">',
        '<meta property="og:type" content="website">',
        '<meta property="og:locale" content="es_PE">',
        '<meta property="og:site_name" content="leyes-pe · Crafter Research">',
        f'<meta property="og:title" content="{_esc(TC_H1)}">',
        f'<meta property="og:description" content="{_esc(desc)}">',
        f'<meta property="og:url" content="{site}/tc">',
        f'<meta property="og:image" content="{site}/og-tc.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{_esc(og_alt)}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ])

    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Dataset",
                "@id": f"{site}/tc#dataset",
                "name": "Sentencias del Tribunal Constitucional y precedentes vinculantes en Lean 4",
                "description": desc,
                "url": f"{site}/tc",
                "version": K.get("release_version", "0.4.0"),
                "inLanguage": "es-PE",
                "dateModified": snap_iso,
                "license": "https://opensource.org/licenses/MIT",
                "isAccessibleForFree": True,
                "isBasedOn": "https://tc.gob.pe",
                "distribution": [{
                    "@type": "DataDownload",
                    "encodingFormat": "application/json",
                    "contentUrl": f"{site}/tc.json",
                }],
            },
            {
                "@type": "WebPage",
                "@id": f"{site}/tc#webpage",
                "name": TC_H1,
                "description": desc,
                "url": f"{site}/tc",
                "inLanguage": "es-PE",
                "dateModified": snap_iso,
                "primaryImageOfPage": f"{site}/og-tc.png",
                "isPartOf": {"@id": f"{site}/#website"},
                "about": {"@id": f"{site}/tc#dataset"},
            },
        ],
    }, ensure_ascii=False, separators=(",", ":"))
    jsonld_html = f'<script type="application/ld+json">{jsonld}</script>'

    # Chapter 01: 12 verified rulings cards
    cards = []
    for r in tc["rulings"]:
        d0 = r["disposiciones"][0]
        nid = d0.get("normaId") or (r["corpusNorms"][0] if r["corpusNorms"] else "")
        art = d0.get("articulo") or ""
        norm_chip = f"{nid} · art. {art}" if nid and art else (nid or d0.get("normaCita") or "")
        pub_s = _fecha_corta(r.get("elPeruano"))
        votos = r.get("votos") or {}
        v_txt = f'{votos["conformes"]}/{votos["magistrados"]} votos' if votos.get("conformes") else "Infundada"
        thm_html = " ".join(_lean_anchor(t) for t in r["theorems"])
        map_link = f'<a class="btn-text" href="/mapa?ley={_esc(nid)}">Ver en plano {OUT_ARROW}</a>' if nid else ""
        lint_link = (
            '<a class="btn-text" href="/lint?p=ley-27785-tc">Probar en Linter →</a>'
            if r["id"] in ("00026-2021-PI", "00020-2015-PI", "04293-2012-PA")
            else ""
        )
        pdf_link = (
            f'<a class="btn-text" href="{_esc(r["url"])}" target="_blank" rel="noopener noreferrer" '
            f'title="SHA-256: {_esc(r["sha256"][:16])}...">Documento TC {OUT_ARROW}</a>'
        )
        frase_html = ""
        if d0.get("frase"):
            frase_html = f'<p class="tc-quote">Frase expulsada: «{_esc(d0["frase"])}»</p>'
        search_blob = " ".join([
            r["id"], r["cita"], r["caso"], norm_chip, r["badge"], r["nota"], d0.get("frase") or ""
        ]).lower()
        cards.append(
            f'<article class="tc-card tc-card--{_esc(r["tone"])}" data-tc-group="{_esc(r["group"])}" '
            f'data-tc-search="{_esc(search_blob)}" data-tc-norms="{_esc(",".join(r["corpusNorms"]))}" '
            f'id="tc-{_esc(r["id"])}">'
            f'<div class="tc-card-top">'
            f'<span class="tc-pill tc-pill--{_esc(r["tone"])}">{_esc(r["badge"])}</span>'
            f'<span class="tc-meta">{_esc(pub_s)} · {_esc(v_txt)}</span>'
            f'</div>'
            f'<h4 class="tc-card-t">{_esc(r["cita"])}</h4>'
            f'<p class="tc-card-sub">{_esc(r["caso"])}</p>'
            f'<p class="tc-card-norm"><code>{_esc(norm_chip)}</code></p>'
            f'{frase_html}'
            f'<p class="tc-card-p">{_esc(r["nota"])}</p>'
            f'<div class="tc-card-foot">{thm_html}{pdf_link}{map_link}{lint_link}</div>'
            f'</article>'
        )

    filters = (
        ("all", f'Todos ({st["rulingsVerified"]})'),
        ("expulsa", f'Expulsan texto ({st["byGroup"].get("expulsa", 0)})'),
        ("precedente", f'Precedentes ({st["byGroup"].get("precedente", 0)})'),
        ("interpreta", f'Interpretativas e infundadas ({st["byGroup"].get("interpreta", 0)})'),
        ("difuso", f'Control difuso ({st["byGroup"].get("difuso", 0)})'),
    )
    filter_btns = "".join(
        f'<button type="button" class="tc-f{" is-on" if k == "all" else ""}" '
        f'data-tc-filter="{k}" aria-pressed="{"true" if k == "all" else "false"}">{_esc(lbl)}</button>'
        for k, lbl in filters
    )
    cli_cmd = "uvx leyes-pe tc 00026-2021-PI"
    rulings_html = (
        '<div class="tc-lead">'
        '<div class="tc-lead-main">'
        '<p class="tc-lead-k"><span class="vc-dot" aria-hidden="true"></span>Hallazgo vivo probado en Lean 4 · STC 00026-2021-PI/TC</p>'
        '<h3 class="tc-lead-t">El SPIJ vigente de la Ley N.° 27785 todavía imprime dos frases expulsadas por el TC en agosto de 2024</h3>'
        '<p class="tc-lead-p">Con 5 votos conformes de 7 (publicada el 01/08/2024), el TC expulsó «grave afectación al servicio público» '
        'en el art. 46 y «salvo en los casos justificados señalados en las normas reglamentarias» en el art. 11. '
        'Lean prueba que el resto del artículo sigue vivo y que ambas frases siguen impresas en el SPIJ del 10/12/2026.</p>'
        f'<div class="tc-lead-foot">{lead_thm}'
        f'<a class="btn-text" href="{_esc(lead["url"])}" target="_blank" rel="noopener noreferrer">PDF oficial TC {OUT_ARROW}</a>'
        '<a class="btn-text" href="/lint?p=ley-27785-tc">Probar en el linter →</a></div>'
        '</div>'
        '<aside class="tc-rules" aria-label="Invariantes constitucionales verificadas en Lean 4">'
        '<p class="tc-rules-k">Reglas probadas en <code>PeLaw.TC</code></p>'
        '<ul class="tc-rules-list">'
        '<li><b>5 votos conformes de 7.</b> Cuatro votos nunca expulsan una ley (LOTC art. 5) ni crean precedente desde julio 2021 (Ley 31307 art. VI TP).</li>'
        '<li><b>Expulsión parcial conserva el artículo vivo.</b> Expulsar una frase no borra el resto del artículo (Const. art. 204).</li>'
        '<li><b>Día siguiente en El Peruano.</b> El efecto corre desde el día posterior a la publicación oficial (Const. art. 204).</li>'
        f'<li><b>Sin reviviscencia y grafo acíclico.</b> Ley 31307 art. 82 y {st["precedentsCatalog"]} precedentes catalogados {prec_thm}.</li>'
        '</ul>'
        f'<p class="tc-rules-basis">Base legal comprobada contra SPIJ {basis_thm}</p>'
        '</aside>'
        '</div>'
        '<div class="tc-bar">'
        f'<div class="tc-filters" role="group" aria-label="Filtrar sentencias del TC">{filter_btns}</div>'
        '<div class="tc-bar-r">'
        '<label class="sr-only" for="tc-search">Buscar fallo o norma</label>'
        '<input type="search" class="tc-search" id="tc-search" placeholder="Buscar expediente, norma o tema...">'
        f'<div class="cli tc-cli"><code class="cli-cmd"><span class="cli-p" aria-hidden="true">$</span> {_esc(cli_cmd)}</code>'
        f'<button type="button" class="cli-copy" data-copy="{_esc(cli_cmd)}" aria-label="Copiar comando TC">Copiar</button></div>'
        '</div>'
        '</div>'
        f'<div class="tc-grid" id="tc-grid">{"".join(cards)}</div>'
    )

    # Chapter 02: 57 precedents searchable table (paired with interactive SVG timeline)
    edges_in: dict[str, list[dict]] = {}
    for e in tc["edges"]:
        edges_in.setdefault(e["older"], []).append(e)

    prec_counts = Counter()
    prec_rows = []
    for p in sorted(tc["precedents"], key=lambda x: (x.get("pub_date") or "", x["id"]), reverse=True):
        pid = p["id"]
        status = p.get("status", "vigente")
        pub = p.get("pub_date") or ""
        post2021 = pub >= "2021-07-24"
        qv = p.get("quorum_verificado", True)
        prec_counts["all"] += 1
        if status == "dejado_sin_efecto":
            prec_counts["overruled"] += 1
            st_badge = '<span class="tc-pill tc-pill--alert">Dejado sin efecto</span>'
        elif p.get("partial_overrule"):
            prec_counts["overruled"] += 1
            st_badge = '<span class="tc-pill tc-pill--amber">Parcialmente sin efecto</span>'
        elif status == "precisado":
            prec_counts["vigente"] += 1
            st_badge = '<span class="tc-pill tc-pill--amber">Vigente · precisado</span>'
        else:
            prec_counts["vigente"] += 1
            st_badge = '<span class="tc-pill tc-pill--live">Vigente</span>'
        if post2021:
            prec_counts["post2021"] += 1

        votes = p.get("votes")
        if votes is not None:
            v_cell = f"{votes} votos"
        elif post2021 and not qv:
            v_cell = "Sin conteo verificado"
        else:
            v_cell = "Anterior a 2021"

        rel_txt = ""
        if pid in edges_in:
            parts = []
            for e in edges_in[pid]:
                verb = "Dejado sin efecto por" if e["kind"] == "overrules" else "Precisado por"
                parts.append(f'{verb} {e["newer"]}')
            rel_txt = f'<span class="tcp-rel">{" · ".join(parts)}</span>'

        cat_tags = ["all"]
        if status == "dejado_sin_efecto" or p.get("partial_overrule"):
            cat_tags.append("overruled")
        else:
            cat_tags.append("vigente")
        if post2021:
            cat_tags.append("post2021")

        sblob = " ".join([
            pid, p.get("cita", ""), p.get("caso", ""), p.get("materia", ""), p.get("tema", ""), pub
        ]).lower()
        prec_rows.append(
            f'<tr id="prec-{_esc(pid)}" data-prec-id="{_esc(pid)}" data-prec-cats="{" ".join(cat_tags)}" '
            f'data-prec-search="{_esc(sblob)}">'
            f'<td class="tcp-id"><code>{_esc(p.get("cita", pid))}</code>{rel_txt}</td>'
            f'<td>{_esc(_fecha_corta(pub))}</td>'
            f'<td><strong>{_esc(p.get("caso") or "Sin denominación")}</strong>'
            f'<span class="tcp-tema">{_esc(p.get("tema") or "")}</span></td>'
            f'<td>{_esc(p.get("materia") or "")}</td>'
            f'<td>{st_badge}</td>'
            f'<td class="tcp-v">{_esc(v_cell)}</td>'
            f'</tr>'
        )

    p_filters = (
        ("all", f'Todos ({prec_counts["all"]})'),
        ("vigente", f'Vigentes ({prec_counts["vigente"]})'),
        ("overruled", f'Con modificación o derogación ({prec_counts["overruled"]})'),
        ("post2021", f'Desde jul 2021 · 5 votos ({prec_counts["post2021"]})'),
    )
    p_btns = "".join(
        f'<button type="button" class="tc-f{" is-on" if k == "all" else ""}" '
        f'data-prec-filter="{k}" aria-pressed="{"true" if k == "all" else "false"}">{_esc(lbl)}</button>'
        for k, lbl in p_filters
    )
    precedents_html = (
        '<div class="tc-bar tcp-bar">'
        f'<div class="tc-filters" role="group" aria-label="Filtrar precedentes vinculantes">{p_btns}</div>'
        '<div class="tc-bar-r">'
        '<label class="sr-only" for="prec-search">Buscar precedente por expediente, caso o materia</label>'
        '<input type="search" class="tc-search" id="prec-search" placeholder="Buscar precedente, caso o materia...">'
        '</div>'
        '</div>'
        '<div class="table-wrap tcp-table-wrap">'
        '<table class="manifest tcp-table" id="tcp-table">'
        '<thead><tr>'
        '<th scope="col">Expediente</th><th scope="col">Publicación</th><th scope="col">Caso y regla</th>'
        '<th scope="col">Materia</th><th scope="col">Estado</th><th scope="col">Quórum</th>'
        '</tr></thead>'
        f'<tbody>{"".join(prec_rows)}</tbody>'
        '</table>'
        '</div>'
    )

    # Chapter 03: 63 inconstitucional notes on live SPIJ articles across 14 norms
    audit = tc["spijAudit"]
    max_n = max((r["notesLive"] for r in audit["byNorm"]), default=1)
    audit_rows = []
    for row in audit["byNorm"]:
        nid = row["normId"]
        n = row["notesLive"]
        arts_s = ", ".join(row["articles"][:6]) + (f" (+{len(row['articles']) - 6})" if len(row["articles"]) > 6 else "")
        exps_s = ", ".join(row["expedientes"][:4]) + (f" (+{len(row['expedientes']) - 4})" if len(row["expedientes"]) > 4 else "")
        verified = nid in tc["byNorm"]
        v_chip = '<span class="tc-pill tc-pill--live">En Lean 4</span>' if verified else '<span class="tc-pill tc-pill--mute">Pendiente de revisión</span>'
        pct_class = max(1, min(10, round((n / max_n) * 10)))
        audit_rows.append(
            f'<tr>'
            f'<td><a class="btn-text" href="/mapa?ley={_esc(nid)}"><code>{_esc(nid)}</code></a> '
            f'<span class="tca-short">{_esc(row["short"])}</span></td>'
            f'<td class="tca-num"><span class="tca-bar tca-bar--{pct_class}" aria-hidden="true"></span><strong>{n}</strong></td>'
            f'<td><code>{_esc(arts_s)}</code></td>'
            f'<td><code>{_esc(exps_s)}</code></td>'
            f'<td>{v_chip}</td>'
            f'</tr>'
        )
    audit_html = (
        '<div class="table-wrap">'
        '<table class="manifest tca-table">'
        '<thead><tr>'
        '<th scope="col">Norma SPIJ</th><th scope="col">Notas en arts. vigentes</th>'
        '<th scope="col">Artículos señalados</th><th scope="col">Expedientes TC citados en SPIJ</th><th scope="col">Estado</th>'
        '</tr></thead>'
        f'<tbody>{"".join(audit_rows)}</tbody>'
        '</table>'
        '</div>'
    )

    faqs = [
        (
            "¿Por qué el SPIJ sigue mostrando texto que el Tribunal Constitucional declaró inconstitucional?",
            "El SPIJ suele conservar el texto original del artículo y agregar notas al pie con asteriscos indicando el fallo del TC. "
            f"Al minar las 85 normas del corpus encontramos {audit['notesTotal']} notas editoriales del TC y {audit['inconstNotesOnLiveArticles']} notas "
            f"de inconstitucionalidad pegadas a artículos marcados vigentes en {len(audit['byNorm'])} leyes centrales. En la STC 00026-2021-PI/TC, "
            "Lean prueba que dos frases expulsadas en agosto de 2024 siguen impresas dentro del texto consolidado de la Ley N.° 27785.",
        ),
        (
            "¿Qué prueba exactamente Lean 4 y qué queda fuera de prueba formal?",
            f"Los módulos PeLaw.TC y PeLaw.TCCases ({st['theoremsTotal']} teoremas, 0 sorry, 0 native_decide) prueban reglas estructurales y aritméticas "
            "sobre textos oficiales con SHA-256: quórum de 5 votos de 7 (LOTC art. 5 y Ley 31307 art. VI TP), entrada en vigor al día siguiente de El Peruano "
            "(Const. art. 204), distinción entre expulsión total y parcial de frase, no reviviscencia (Ley 31307 art. 82) y aciclicidad del grafo de precedentes. "
            "La doctrina jurisprudencial no vinculante, el estado de cosas inconstitucional y la ponderación judicial quedan fuera de Lean.",
        ),
        (
            "¿Si un expediente del TC no aparece aquí significa que no existe sentencia?",
            f"No. Este catálogo es parcial y curado a mano: incluye {st['rulingsVerified']} sentencias verificadas con compuerta humana atada al SHA-256 "
            f"y {st['precedentsCatalog']} precedentes vinculantes del Informe 023-2025-MGS. Ningún fallo entra sin verificación humana de votos, fecha en "
            "El Peruano, alcance exacto y autos posteriores.",
        ),
        (
            "¿Cómo se puede probar un texto propio contra estos fallos del TC?",
            "En el Linter (/lint) la séptima verificación cruza automáticamente las citas a normas del SPIJ y expedientes del TC contra este catálogo "
            "sin enviar tu texto a ningún servidor. También corre offline desde la terminal con «uvx leyes-pe tc 00026-2021-PI» y «uvx leyes-pe lint».",
        ),
    ]
    faq_html = '<div class="method cg-faq">' + "".join(
        f'<details class="m-item"{" open" if i == 0 else ""}><summary><span class="m-n">{i + 1:02d}</span>'
        f'<span class="m-t">{_esc(q)}</span></summary><div class="m-body"><p>{_esc(a)}</p></div></details>'
        for i, (q, a) in enumerate(faqs)
    ) + "</div>"

    blocks = {
        "tc-meta": meta_html,
        "jsonld-tc": jsonld_html,
        "tc-rulings": rulings_html,
        "tc-precedents": precedents_html,
        "tc-audit": audit_html,
        "tc-method": render_method_tc(tc),
        "tc-faq": faq_html,
    }
    for k, v in blocks.items():
        if k != "jsonld-tc" and TC_PLAIN_LATIN_RE.search(re.sub(r"<[^>]+>", " ", v)):
            raise SystemExit(f"py/tc/web.py: Latin term leaked into /tc block {k}")
    return blocks


def render_method_tc(tc: dict) -> str:
    """Compact methodology paragraph for `#metodologia` and `/tc`."""
    st = tc["stats"]
    basis = _lean_anchor(tc["basisTheorem"])
    return (
        '<p class="m-hier"><strong>Control constitucional (TC).</strong> Los módulos <code>PeLaw.TC</code> y '
        f'<code>PeLaw.TCCases</code> ({st["theoremsTotal"]} teoremas: {st["theoremsModel"]} del modelo y '
        f'{st["theoremsCases"]} casos atados a PDFs/HTML oficiales de <code>tc.gob.pe</code>) corren como capa '
        'superpuesta sin modificar <code>Kernel</code> ni <code>Hierarchy</code>. Modelan votos por extremo (5 de 7 '
        'en procesos de inconstitucionalidad según LOTC art. 5 y en precedentes desde el 24/07/2021 según Ley N.° 31307 '
        'art. VI TP), entrada en vigor al día siguiente de publicación en El Peruano (Const. art. 204), no reviviscencia '
        f'(Ley N.° 31307 art. 82), versión textual por fecha de vigencia y grafo acíclico de precedentes {basis}. '
        'Ninguna sentencia se publica sin revisión humana atada al SHA-256 en <code>data/tc_reviews.json</code> y sin '
        'pasar la compuerta de 9 trampas (<code>py/tc/gate.py</code>) y las 8 mutaciones negativas de TC en '
        '<code>py/mutate_test.py</code>.</p>'
    )


def build_lint_tc_index(tc: dict) -> dict:
    """Compact TC sub-index embedded inside `web/lint-index.json` for client/CLI 7th check."""
    by_article: dict[str, list[dict]] = {}
    for key, entries in tc["byNormArt"].items():
        active = [
            {
                "id": e["id"],
                "cita": e["cita"],
                "efecto": e["efecto"],
                "efectoLabel": e["efectoLabel"],
                "frase": e.get("frase"),
                "estadoObjetivo": e.get("estadoObjetivo"),
                "elPeruano": e.get("elPeruano"),
                "url": e.get("url"),
            }
            for e in entries
            if e["efecto"] in ("expulsa_articulo", "expulsa_frase", "expulsa_norma", "expulsa_unidad")
            and e.get("estadoObjetivo") == "vigente_en_spij"
        ]
        if active:
            by_article[key] = active

    overruled = [
        {
            "id": o["olderId"],
            "cita": o["olderCita"],
            "byId": o["newerId"],
            "byCita": o["newerCita"],
            "byPub": o["newerPub"],
            "scope": o["scope"],
            "partial": o["partial"],
        }
        for o in tc["overruledPrecedents"]
    ]
    return {
        "rulingsCount": tc["stats"]["rulingsVerified"],
        "precedentsCount": tc["stats"]["precedentsCatalog"],
        "byArticle": by_article,
        "overruledPrecedents": overruled,
    }
