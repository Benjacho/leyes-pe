"""Modular Obsidian vault emitter for Tribunal Constitucional notes (`TC/<ID>.md` + `TC/Precedentes.md`).

Called cleanly by `py/export_obsidian.py`. Respects the existing `max_files: 300` vault budget,
keeps statutory verbatim text untouched (TC mentions go in a callout below `## Artículo N`), and
tracks `tc_links` separately from the exact 2,817 Lean-proven `Remite a:` ref_links.
"""

from __future__ import annotations

import json
from pathlib import Path

from .gate import publishable
from .web import RULING_THEOREMS

ROOT = Path(__file__).resolve().parent.parent.parent
REPO_URL = "https://github.com/crafter-research/leyes-pe"


def _fm(data: dict) -> str:
    lines = ["---"]
    for k, v in data.items():
        lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines)


def load_tc_for_vault() -> dict:
    cat = json.loads((ROOT / "data" / "tc_catalog.json").read_text(encoding="utf-8"))
    rul = json.loads((ROOT / "data" / "tc_rulings.json").read_text(encoding="utf-8"))
    rev = json.loads((ROOT / "data" / "tc_reviews.json").read_text(encoding="utf-8"))
    prec = json.loads((ROOT / "catalog" / "tc_precedents.json").read_text(encoding="utf-8"))
    res = publishable(cat, rul, rev, prec)
    if res["rejected"] or res["precedent_errors"]:
        raise RuntimeError(f"tc_gate failed while building Obsidian vault: {res['rejected']}")
    locs = json.loads((ROOT / "data" / "theorem_locs.json").read_text(encoding="utf-8"))
    return {"published": res["published"], "precedents": prec, "locs": locs}


def render_tc_notes(tc_ctx: dict, known_norm_headings: dict[str, set[str]], tag: str) -> tuple[dict[str, bytes], dict[str, list[dict]], int]:
    """Return `(tc_files, callouts_by_norm_art, tc_links_count)`."""
    files: dict[str, bytes] = {}
    callouts: dict[str, list[dict]] = {}
    tc_links = 0

    published = tc_ctx["published"]
    prec = tc_ctx["precedents"]
    locs = tc_ctx["locs"]

    for item in published:
        rid = item["id"]
        c_entry = item["catalog"]
        r_entry = item["review"]
        doc = [d for d in c_entry["docs"] if d["kind"] == "sentencia"][0]
        aliases = [item["cita"], rid] + list(c_entry.get("acumulados") or [])

        fm = _fm({
            "tipo": "sentencia_tc",
            "id": rid,
            "cita": item["cita"],
            "caso": item["caso"],
            "el_peruano": item["publicacion"].get("el_peruano"),
            "efecto_desde": item["publicacion"].get("efecto_desde"),
            "votos_conformes": item["votos"].get("conformes"),
            "votos_magistrados": item["votos"].get("magistrados"),
            "sha256": doc["sha256"],
            "aliases": aliases,
        })

        body = [
            fm,
            "",
            f"# {item['cita']}",
            "",
            f"**Caso:** {item['caso']}",
            f"**El Peruano:** {item['publicacion'].get('el_peruano') or 'sin fecha'} · "
            f"**Efecto desde:** {item['publicacion'].get('efecto_desde') or 'sin fecha'} · "
            f"**Votos:** {item['votos'].get('conformes')}/{item['votos'].get('magistrados')}",
            f"**Documento oficial:** [{doc['url']}]({doc['url']}) (`SHA-256: {doc['sha256'][:16]}`)",
            "",
            "## Disposiciones verificadas",
            "",
        ]
        for d in item["disposiciones"]:
            obj = d["objetivo"]
            nid = obj.get("norma_id")
            art = obj.get("articulo")
            if nid and nid in known_norm_headings and art and f"Artículo {art}" in known_norm_headings[nid]:
                target_md = f"[[Normas/{nid}#Artículo {art}|{nid} art. {art}]]"
                tc_links += 1
                callouts.setdefault(f"{nid}:{art}", []).append({
                    "id": rid,
                    "cita": item["cita"],
                    "efecto": d["efecto"],
                    "frase": obj.get("frase"),
                    "el_peruano": item["publicacion"].get("el_peruano"),
                })
            elif nid and nid in known_norm_headings:
                target_md = f"[[Normas/{nid}|{nid}]] (art. {art or 'general'})"
                tc_links += 1
            else:
                target_md = f"{obj.get('norma_cita') or 'Norma fuera de corpus'} (art. {art or 'general'})"
            body.append(f"- **Punto {d['n']} ({d['efecto']}):** {target_md}")
            if obj.get("frase"):
                body.append(f"  - Frase expulsada: «{obj['frase']}»")
            body.append(f"  - Cita del fallo: «{d['cita_fallo']}»")

        if r_entry.get("nota"):
            body += ["", "## Nota de revisión", "", r_entry["nota"]]

        thm_names = RULING_THEOREMS.get(rid, ["PeLaw.TCCases.tc_legal_basis"])
        thm_md = " · ".join(
            f"[Lean 4 `{t.rsplit('.', 1)[-1]}`]({REPO_URL}/blob/{tag}/{locs[t]['file']}#L{locs[t]['line']})"
            for t in thm_names
            if t in locs
        )
        body += ["", f"Ver también: [[TC/Precedentes|Índice de precedentes del TC]] · {thm_md}"]
        tc_links += 1
        files[f"TC/{rid}.md"] = ("\n".join(body) + "\n").encode("utf-8")

    # Single table note TC/Precedentes.md for the 57 precedents + 5 edges
    p_fm = _fm({
        "tipo": "indice_tc",
        "precedentes": prec["precedents_count"],
        "aristas": prec["edges_count"],
    })
    p_lines = [
        p_fm,
        "",
        "# Precedentes vinculantes del Tribunal Constitucional",
        "",
        f"Catálogo de {prec['precedents_count']} precedentes y resoluciones modificatorias ({prec['edges_count']} aristas verificadas). "
        "Fuente base: Informe N.° 023-2025-MGS (CEC-TC).",
        "",
        "## Aristas de modificación y derogación de precedentes",
        "",
        "| Relación | Sentencia posterior | Sentencia afectada | Alcance |",
        "| --- | --- | --- | --- |",
    ]
    pub_ids = {item["id"] for item in published}
    for e in prec.get("edges", []):
        n_md = f"[[TC/{e['newer']}|{e['newer']}]]" if e["newer"] in pub_ids else e["newer"]
        o_md = f"[[TC/{e['older']}|{e['older']}]]" if e["older"] in pub_ids else e["older"]
        if e["newer"] in pub_ids:
            tc_links += 1
        if e["older"] in pub_ids:
            tc_links += 1
        p_lines.append(f"| {e['kind']} | {n_md} | {o_md} | {e.get('scope', '')} |")

    p_lines += [
        "",
        "## Catálogo completo",
        "",
        "| Expediente | Publicación | Estado | Normas del corpus |",
        "| --- | --- | --- | --- |",
    ]
    for row in prec.get("precedents", []):
        eid = row["id"]
        e_md = f"[[TC/{eid}|{row['cita']}]]" if eid in pub_ids else row["cita"]
        if eid in pub_ids:
            tc_links += 1
        norms_md = ", ".join(
            f"[[Normas/{n}|{n}]]" if n in known_norm_headings else n
            for n in (row.get("corpus_norms") or [])
        ) or "-"
        tc_links += sum(1 for n in (row.get("corpus_norms") or []) if n in known_norm_headings)
        p_lines.append(f"| {e_md} | {row['pub_date']} | {row['status']} | {norms_md} |")

    files["TC/Precedentes.md"] = ("\n".join(p_lines) + "\n").encode("utf-8")
    return files, callouts, tc_links
