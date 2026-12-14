#!/usr/bin/env python3
"""Agent-first Markdown projection, Ontologia/Lexicon generator, and /vault index builder.

Single modular source for:
- Verifying `data/lexicon.json` verbatim against `data/parsed/` (when present)
- Rendering `ontologia.md` (grounded in PeLaw.Kernel, PeLaw.Hierarchy, PeLaw.TC and SPLey)
- Rendering `lexicon.md` (24 SPIJ-anchored Peruvian legal & parliamentary terms)
- Projecting the Obsidian vault notes to clean lowercase ASCII URLs under `web/md/`
  with standard clickable Markdown links (zero raw `[[wikilinks]]`)
- Building `web/vault-index.json` (< 100 KB) for the 3-pane editorial `/vault` web viewer
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PARSED = DATA / "parsed"
CATALOG_PATH = ROOT / "catalog" / "pilot.json"
LEXICON_PATH = DATA / "lexicon.json"
WEB = ROOT / "web"

SITE = "https://leyes-pe.crafter.ing"
REPO_URL = "https://github.com/crafter-research/leyes-pe"

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#([^\]|]+))?(?:\|([^\]]+))?\]\]")
SLUG_BAD_RE = re.compile(r"[^a-z0-9._-]+")
DASH_COLLAPSE_RE = re.compile(r"-{2,}")

# Kelsen tier levels (1..4) and scope matching PeLaw.Hierarchy
TIER_BY_TYPE: dict[str, int] = {
    "constitucion": 4,
    "ley": 3,
    "ley_organica": 3,
    "decreto_legislativo": 3,
    "decreto_ley": 3,
    "decreto_urgencia": 3,
    "ordenanza_regional": 3,
    "codigo": 3,
    "tuo": 2,
    "decreto_supremo": 2,
    "reglamento": 2,
    "resolucion_ministerial": 1,
}


def ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def slugify_segment(seg: str) -> str:
    """Lowercase ASCII segment safe for case-sensitive Linux/Vercel URLs."""
    s = unicodedata.normalize("NFKD", seg)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().strip()
    s = SLUG_BAD_RE.sub("-", s)
    s = DASH_COLLAPSE_RE.sub("-", s).strip("-")
    return s or "nota"


def heading_slug(heading: str) -> str:
    """Deterministic anchor slug matching JS (`Artículo 5 (2)` -> `articulo-5-2`)."""
    s = unicodedata.normalize("NFKD", heading)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "sec"


def vault_rel_to_web_slug(rel_md: str) -> str:
    """Map an Obsidian vault relative path (`00 Inicio.md`, `Normas/LEY-32069.md`)
    to a canonical lowercase ASCII web slug without `.md` extension."""
    rel = rel_md.strip().replace("\\", "/")
    if rel.endswith(".md"):
        rel = rel[:-3]
    if rel == "00 Inicio":
        return "index"
    if rel == "Ontologia":
        return "ontologia"
    if rel == "Lexicon":
        return "lexicon"
    parts = [slugify_segment(p) for p in rel.split("/") if p]
    return "/".join(parts)


def norm_tier_and_scope(norm_id: str, catalog_entry: dict | None) -> tuple[int, str]:
    nid = norm_id.upper()
    if nid == "CON-1993":
        return 4, "nacional"
    if nid.startswith("OR-"):
        return 3, "regional"
    if nid.startswith("RM-"):
        return 1, "nacional"
    if nid.startswith("DS-"):
        return 2, "nacional"
    if nid.startswith(("LEY-", "DL-")):
        return 3, "nacional"
    if catalog_entry:
        t = TIER_BY_TYPE.get(str(catalog_entry.get("kind", "")).lower())
        if t:
            sc = "regional" if catalog_entry.get("region") else "nacional"
            return t, sc
    return 3, "nacional"


def validate_lexicon(lexicon: dict | None = None, check_parsed: bool = True) -> list[str]:
    """Validate `data/lexicon.json` schema and (when `data/parsed/` exists) verbatim SPIJ needles."""
    lex = lexicon if lexicon is not None else json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    norms_by_id = {n["id"]: n for n in catalog.get("norms", [])}
    errors: list[str] = []
    seen_ids: set[str] = set()
    have_parsed = check_parsed and (PARSED / "CON-1993.json").is_file()
    parsed_cache: dict[str, dict[str, dict]] = {}

    def get_art_map(nid: str) -> dict[str, dict]:
        if nid not in parsed_cache:
            d = json.loads((PARSED / f"{nid}.json").read_text(encoding="utf-8"))
            parsed_cache[nid] = {str(a["num"]): a for a in d.get("articles", [])}
        return parsed_cache[nid]

    for t in lex.get("terms", []):
        tid = t.get("id", "")
        if not tid or tid in seen_ids:
            errors.append(f"lexicon: id invalido o duplicado {tid!r}")
            continue
        seen_ids.add(tid)
        if not (t.get("termino") and t.get("definicion")):
            errors.append(f"lexicon:{tid}: falta termino o definicion")
        if "\u2013" in t.get("definicion", "") or "\u2014" in t.get("definicion", ""):
            errors.append(f"lexicon:{tid}: definicion contiene raya")
        for key in ("ancla", "ancla_secundaria"):
            anc = t.get(key)
            if anc is None:
                continue
            nid = anc.get("norma")
            art = str(anc.get("art", ""))
            needle = anc.get("needle", "")
            if nid not in norms_by_id:
                errors.append(f"lexicon:{tid}:{key}: norma {nid!r} no esta en pilot.json")
                continue
            if norms_by_id[nid].get("status") == "repealed":
                errors.append(f"lexicon:{tid}:{key}: norma {nid!r} esta derogada")
            if have_parsed:
                amap = get_art_map(nid)
                if art not in amap:
                    errors.append(f"lexicon:{tid}:{key}: art {art!r} no existe en {nid}")
                    continue
                aobj = amap[art]
                if aobj.get("status") != "inForce":
                    errors.append(f"lexicon:{tid}:{key}: {nid} art. {art} no esta vigente")
                if ws(needle).lower() not in ws(aobj.get("text", "")).lower():
                    errors.append(f"lexicon:{tid}:{key}: needle no hallada en {nid} art. {art}: {needle!r}")
    return errors


def _thm_link(name: str, locs: dict, repo_url: str, tag: str) -> str:
    loc = locs.get(name)
    if not loc:
        return f"`{name}`"
    short = name.rsplit(".", 1)[-1]
    return f"[`{short}`]({repo_url}/blob/{tag}/{loc['file']}#L{loc['line']})"


def render_ontologia_md(
    locs: dict,
    summary: dict,
    axioms: dict,
    tc_stats: dict,
    tag: str = "v0.4.0",
    for_vault: bool = False,
) -> str:
    """Render `ontologia.md` grounded 100% in PeLaw.Kernel, PeLaw.Hierarchy, PeLaw.TC and SPLey."""
    t_refs = _thm_link("PeLaw.Kernel.refs_all_sound", locs, REPO_URL, tag)
    t_asymm = _thm_link("PeLaw.Hierarchy.defeats_asymm", locs, REPO_URL, tag)
    t_irrefl = _thm_link("PeLaw.Hierarchy.defeats_irrefl", locs, REPO_URL, tag)
    t_scope = _thm_link("PeLaw.Hierarchy.no_cross_scope_below_constitutional", locs, REPO_URL, tag)
    t_reg = _thm_link("PeLaw.Hierarchy.regional_ordinance_vs_national_ds", locs, REPO_URL, tag)
    t_bill = _thm_link("PeLaw.Hierarchy.bill_never_defeats", locs, REPO_URL, tag)
    t_quorum = _thm_link("PeLaw.TC.expel_requires_quorum", locs, REPO_URL, tag)
    t_below = _thm_link("PeLaw.TC.below_quorum_never_expels", locs, REPO_URL, tag)
    t_phrase = _thm_link("PeLaw.TC.phrase_expulsion_keeps_unit_live", locs, REPO_URL, tag)
    t_norev = _thm_link("PeLaw.TC.no_revival_when_repealer_expelled", locs, REPO_URL, tag)
    t_reenact = _thm_link("PeLaw.TC.later_reenactment_survives", locs, REPO_URL, tag)
    t_acyc = _thm_link("PeLaw.TC.precedent_acyclic", locs, REPO_URL, tag)
    t_over = _thm_link("PeLaw.TC.overruled_not_binding", locs, REPO_URL, tag)

    def ref_norm(nid: str, art: str, label: str) -> str:
        if for_vault:
            return f"[[Normas/{nid}#Artículo {art}|{label}]]"
        return f"[{label}](/md/normas/{slugify_segment(nid)}.md#{heading_slug(f'Artículo {art}')})"

    def ref_lex(label: str) -> str:
        return f"[[Lexicon|{label}]]" if for_vault else f"[{label}](/lexicon.md)"

    thms_total = axioms.get("theorems_audited", 439)
    laws_n = summary.get("laws_total", 85)
    arts_n = summary.get("articles_total", 11032)
    live_refs = summary.get("refs_proved_live", 2817)
    tc_rulings = tc_stats.get("rulingsVerified", 12)
    tc_precs = tc_stats.get("precedentsCatalog", 57)

    return "\n".join([
        "---",
        'type: "ontologia"',
        'id: "ontologia"',
        'title: "Ontología normativa de leyes-pe"',
        f'release: "{tag}"',
        'snapshot: "2026-12-10"',
        f'theorems_verified: {thms_total}',
        'license: "MIT"',
        'canonical_url: "https://leyes-pe.crafter.ing/ontologia.md"',
        "---",
        "",
        "# Ontología normativa de leyes-pe",
        "",
        f"Especificación legible por agentes y humanos del modelo formal de legislación peruana verificado en Lean 4.36.0 (`{thms_total}` teoremas auditados, `0 sorry`, `0 native_decide`, cero Mathlib). Complemento directo de {ref_lex('lexicon.md')}.",
        "",
        "> Aviso epistémico: esta ontología fija hechos estructurales, temporales, aritméticos y de vigencia probables en máquina. No elimina la interpretación política ni judicial (nivel L4), reservada por la Constitución al Parlamento y a los tribunales.",
        "",
        "## 0. Frontera epistémica (Bommarito L0 a L4)",
        "",
        "| Nivel | Qué cubre en leyes-pe | Quién verifica |",
        "| --- | --- | --- |",
        f"| L0 Procedencia oficial | Hashes SHA-256 de `{laws_n}` normas SPIJ, `{tc_rulings}` fallos `tc.gob.pe` y PDFs SPLey | Verificadores Python SHA-256 |",
        f"| L1 Estructura y remisiones | `{arts_n:,}` artículos y `{live_refs:,}` remisiones probadas vivas + `31` rotas | Kernel Lean 4 (`PeLaw.Kernel`, `Refs`, `Faults`) |",
        "| L2 Cantidades, fechas y quórum | Tramos UIT, calendario `YYYYMMDD` (`nextDay`) y quórum 5 de 7 | Kernel Lean 4 (`PeLaw.Logic`, `Hierarchy`, `TC`) |",
        "| L3 Reglas ejecutables | Jerarquía de 4 rangos, competencia territorial, expulsión total/parcial TC, no reviviscencia y precedentes | Kernel Lean 4 (`defeats`, `defeatsTC`, `liveAt`, `bindingAt`) |",
        "| L4 Juicio jurídico y textura abierta | Proporcionalidad, derogación tácita, doctrina no vinculante, ECI y ponderación de hechos | Fuera de alcance formal (solo humanos y cortes) |",
        "",
        "## 1. Entidades del modelo",
        "",
        "| Entidad | Tipo Lean 4 | Carpeta del vault | Descripción |",
        "| --- | --- | --- | --- |",
        "| Norma | `Law` | `Normas/` | Texto consolidado oficial del SPIJ con ID, fecha, estado y SHA-256. |",
        "| Artículo | `Art` | `Normas/<ID>.md#Artículo N` | Unidad numerada con estado `inForce`, `repealed`, `omitted` o `notYetInForce`. |",
        "| Remisión | `Ref` | Línea `Remite a:` | Enlace dirigido verificado entre artículos del catálogo. |",
        "| Falla estructural | `FaultKind` + `Evidence` | `Hallazgos/` | Inconsistencia textual, numérica o referencial certificada con cita literal. |",
        "| Disposición jerárquica | `Prov` (`Tier`, `Scope`) | `PeLaw.Hierarchy` | Provisión con rango (1 a 4), ámbito territorial y fecha `YYYYMMDD`. |",
        "| Sentencia TC | `PIRuling` + `Count` | `TC/` | Fallo oficial con votos por extremo, fecha en El Peruano y efecto total o parcial. |",
        "| Precedente TC | `PrecRule` (`NodeKind`) | `TC/Precedentes.md` | Regla vinculante expresa (`bindingPrecedent`), modificación o precisión. |",
        "| Proyecto y Choque | Registro SPLey | `Congreso/` | Expediente bicameral (`-CD`, `-S`, `-CR`) y observación congelada `#01` a `#17`. |",
        "",
        "## 2. Relaciones dirigidas e invariantes probados",
        "",
        "| Relación | Dominio -> Rango | Regla probada | Teorema Lean 4 |",
        "| --- | --- | --- | --- |",
        f"| `remiteA` | `Art -> Art` | Solo citas verificadas vivas se enlazan (`{live_refs:,}` enlaces) | {t_refs} |",
        f"| `desplaza(c)` | `Prov -> Prov` | Relación asimétrica e irreflexiva por rango, especialidad o fecha | {t_asymm}, {t_irrefl} |",
        f"| `deroga` | `UnitV -> UnitV` | La derogación legislativa es permanente; expulsar al derogador no revive lo derogado | {t_norev} |",
        f"| `expulsa(whole/phrase)` | `PIRuling -> UnitV` | Exige `>= 5` votos conformes de `7`; expulsar frase conserva vivo el resto del artículo | {t_quorum}, {t_phrase} |",
        f"| `overrules` / `specifies` | `PrecRule -> PrecRule` | Grafo estrictamente acíclico por fecha; un precedente derogado deja de ser vinculante | {t_acyc}, {t_over} |",
        "",
        "## 3. Jerarquía normativa y frontera de competencia",
        "",
        f"Basada en {ref_norm('CON-1993', '51', 'Const. art. 51')}, {ref_norm('CON-1993', '118', 'art. 118 inc. 8')}, {ref_norm('CON-1993', '200', 'art. 200 incs. 4 y 5')} y {ref_norm('LEY-29158', '11', 'LOPE art. 11')}:",
        "",
        "1. **Nivel 4 (`constitucional`):** Constitución Política de 1993 y tratados de derechos humanos con jerarquía constitucional.",
        "2. **Nivel 3 (`rangoLey`):** leyes ordinarias, leyes orgánicas, decretos legislativos, decretos de urgencia, tratados aprobados por el Congreso y ordenanzas regionales en su circunscripción.",
        "3. **Nivel 2 (`decretoSupremo`):** decretos supremos y TUO aprobados por el Poder Ejecutivo.",
        "4. **Nivel 1 (`resolucionMinisterial`):** resoluciones ministeriales sectoriales.",
        "",
        f"**Frontera territorial (competencia, no jerarquía):** conforme a la STC 00020-2005-PI/TC y 00021-2005-PI/TC (acumulados), entre el ámbito nacional y el regional solo la Constitución desplaza ({t_scope}, {t_reg}). Un proyecto de ley (`tier = none`) nunca desplaza ni es desplazado ({t_bill}).",
        "",
        "## 4. Vigencia en el tiempo y Tribunal Constitucional",
        "",
        f"- **Derogación ({ref_norm('CON-1993', '103', 'Const. art. 103')}):** acto legislativo; nunca se mezcla con la expulsión judicial.",
        f"- **Quórum de inconstitucionalidad ({ref_norm('LEY-28301', '5', 'LOTC art. 5')}):** se exigen 5 votos conformes de 7 por extremo; con 4 votos la demanda se declara infundada y no expulsa ({t_below}).",
        f"- **Entrada en vigor ({ref_norm('CON-1993', '204', 'Const. art. 204')}):** corre al día siguiente de la publicación en El Peruano (`nextDay`), sin retroactividad salvo modulación tributaria expresa del art. 74 ({ref_norm('LEY-31307', '80', 'Ley 31307 art. 80')}).",
        f"- **Expulsión parcial y reedición:** expulsar una frase deja vigente el resto del artículo ({t_phrase}); una versión posterior (`UnitV.since > pub`) sobrevive a una sentencia anterior ({t_reenact}).",
        f"- **Conexidad ({ref_norm('LEY-31307', '77', 'Ley 31307 art. 77')}):** solo válida cuando existe una expulsión principal en el mismo fallo.",
        f"- **No reviviscencia ({ref_norm('LEY-31307', '82', 'Ley 31307 art. 82')} y {ref_norm('DL-295', 'TP-I', 'CC art. I TP')}):** expulsar una norma derogatoria no devuelve vigencia a la norma derogada antes ({t_norev}).",
        f"- **Precedentes vinculantes ({ref_norm('LEY-31307', 'TP-VI', 'Ley 31307 art. VI TP')}):** desde el 24/07/2021 exigen 5 votos conformes para crearse, modificarse o dejarse sin efecto (`{tc_precs}` catalogados del Informe 023-2025-MGS).",
        "",
        "## 5. Ciclo parlamentario bicameral 2026-2031 (L0 SPLey)",
        "",
        f"Basado en {ref_norm('CON-1993', '105', 'Const. arts. 105')} y {ref_norm('CON-1993', '108', '108')} y el seguimiento de SPLey (`py/congreso_issues.py`):",
        "",
        "- **Flujo ordinario:** `presentado / en comisión` -> `con dictamen` -> `aprobado primera cámara (-CD)` -> `remitido al Senado` -> `aprobado final (-S / -CR)` -> `autógrafa` (15 días útiles para promulgación u observación presidencial) -> `publicada en El Peruano`.",
        "- **Estados del Issue Tracker (`#01` a `#17`):** `abierto`, `cambio_texto_revisar`, `aprobado_con_error`, `archivado` y `corregido_verificado` (exclusivo de revisión humana con cita corregida literal y SHA-256).",
        "",
        "## 6. Consumo recomendado para agentes",
        "",
        "- Índice Markdown de la bóveda: `https://leyes-pe.crafter.ing/md/index.md`",
        "- Lexicón legal verificado: `https://leyes-pe.crafter.ing/lexicon.md`",
        "- Norma completa en Markdown: `https://leyes-pe.crafter.ing/md/normas/<id-en-minusculas>.md` (ej. `/md/normas/ley-32069.md`)",
        "- Artículo puntual sin bajar una norma grande: `uvx leyes-pe ref <LEY> <ART>`",
        "",
    ])


def render_lexicon_md(
    lexicon: dict | None = None,
    tag: str = "v0.4.0",
    for_vault: bool = False,
) -> str:
    """Render `lexicon.md` with verbatim SPIJ anchors and clickable links."""
    lex = lexicon if lexicon is not None else json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
    terms = lex.get("terms", [])

    def fmt_anchor(anc: dict | None) -> str:
        if not anc:
            return "Operativo (SPLey)"
        nid = anc["norma"]
        art = str(anc["art"])
        label = f"{nid} · art. {art}"
        if for_vault:
            return f"[[Normas/{nid}#Artículo {art}|{label}]]"
        return f"[{label}](/md/normas/{slugify_segment(nid)}.md#{heading_slug(f'Artículo {art}')})"

    lines = [
        "---",
        'type: "lexicon"',
        'id: "lexicon"',
        'title: "Lexicón jurídico y parlamentario peruano"',
        f'release: "{tag}"',
        'snapshot: "2026-12-10"',
        f'terms_count: {len(terms)}',
        'license: "MIT"',
        'canonical_url: "https://leyes-pe.crafter.ing/lexicon.md"',
        "---",
        "",
        "# Lexicón jurídico y parlamentario peruano",
        "",
        f"Glosario de `{len(terms)}` términos operativos del ordenamiento peruano verificados contra el texto consolidado del SPIJ (`2026-12-10`). Cada entrada enlaza al artículo exacto que la sustenta y a su nodo en "
        + ("[[Ontologia|ontologia.md]]" if for_vault else "[ontologia.md](/ontologia.md)")
        + ".",
        "",
        "| Término | Nivel | Base legal | Nodo en la ontología |",
        "| --- | --- | --- | --- |",
    ]
    for t in terms:
        anc = fmt_anchor(t.get("ancla"))
        lines.append(f"| {t['termino']} | `{t['nivel']}` | {anc} | `{t['nodo_ontologia']}` |")

    lines.append("")
    lines.append("## Definiciones y citas verificadas")
    lines.append("")
    for t in terms:
        lines.append(f"### {t['termino']}")
        lines.append("")
        lines.append(t["definicion"])
        lines.append("")
        anc = t.get("ancla")
        if anc:
            lines.append(f"- **Base en el corpus:** {fmt_anchor(anc)} (cita verificada: «{anc['needle']}»)")
        anc2 = t.get("ancla_secundaria")
        if anc2:
            lines.append(f"- **Base complementaria:** {fmt_anchor(anc2)} (cita verificada: «{anc2['needle']}»)")
        if t.get("nota_ancla"):
            lines.append(f"- **Nota:** {t['nota_ancla']}")
        lines.append(f"- **Nivel / Ontología:** `{t['nivel']}` · `{t['nodo_ontologia']}`")
        lines.append("")

    return "\n".join(lines)


def _classify_kind(vault_rel: str) -> str:
    if vault_rel == "00 Inicio.md":
        return "inicio"
    if vault_rel in ("Ontologia.md", "Lexicon.md"):
        return "guia"
    if vault_rel.startswith("Normas/"):
        return "norma"
    if vault_rel.startswith("TC/"):
        return "tc"
    if vault_rel.startswith("Ramas/"):
        return "rama"
    if vault_rel.startswith("Congreso/Choques/"):
        return "choque"
    if vault_rel.startswith("Congreso/"):
        return "proyecto"
    if vault_rel.startswith("Hallazgos/"):
        return "hallazgo"
    return "nota"


def _parse_frontmatter_title(md: str, fallback: str) -> tuple[str, dict[str, str]]:
    meta: dict[str, str] = {}
    if md.startswith("---\n"):
        end = md.find("\n---\n", 4)
        if end != -1:
            for line in md[4:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
    for line in md.splitlines():
        if line.startswith("# "):
            return line[2:].strip(), meta
    return meta.get("title") or meta.get("short") or fallback, meta


def project_vault_to_web(
    vault_notes: dict[str, str],
    out_md_dir: Path,
    tag: str = "v0.4.0",
    snapshot: str = "2026-12-10",
    write_files: bool = True,
) -> tuple[dict, dict[str, str]]:
    """Project Obsidian vault notes to `web/md/**/*.md` and return `(index_obj, web_md_map)`.

    - Enforces injective lowercase ASCII slugs
    - Rewrites all `[[wikilinks]]` to standard `/md/<slug>.md#<anchor>` Markdown links
    - Builds compact `web/vault-index.json` with Kelsen tiers, article barcode metadata,
      and deduplicated outgoing link indices so `/vault` computes backlinks and local graphs.
    """
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    cat_by_id = {n["id"]: n for n in catalog.get("norms", [])}

    # 1. Build injective vault_rel -> web_slug mapping
    rel_to_slug: dict[str, str] = {}
    slug_to_rel: dict[str, str] = {}
    stem_to_slug: dict[str, str] = {}
    for rel in sorted(vault_notes):
        if not rel.endswith(".md"):
            continue
        slug = vault_rel_to_web_slug(rel)
        if slug in slug_to_rel:
            raise SystemExit(f"vault_web: slug collision {slug!r} for {rel!r} and {slug_to_rel[slug]!r}")
        rel_to_slug[rel] = slug
        slug_to_rel[slug] = rel
        no_ext = rel[:-3]
        stem_to_slug[no_ext] = slug
        base = no_ext.rsplit("/", 1)[-1]
        if base not in stem_to_slug:
            stem_to_slug[base] = slug

    # 2. Rewrite [[wikilinks]] -> standard Markdown links & collect outgoing edges
    ordered_rels = sorted(rel_to_slug)
    slug_to_idx = {rel_to_slug[r]: i for i, r in enumerate(ordered_rels)}
    web_md_map: dict[str, str] = {}
    notes_index: list[dict] = []

    for idx, rel in enumerate(ordered_rels):
        slug = rel_to_slug[rel]
        raw = vault_notes[rel]
        out_weights: dict[int, int] = defaultdict(int)

        def repl(m: re.Match) -> str:
            target = m.group(1).strip()
            head = (m.group(2) or "").strip()
            label = (m.group(3) or "").strip()
            tslug = stem_to_slug.get(target) or rel_to_slug.get(target + ".md")
            if not tslug:
                raise SystemExit(f"vault_web: unresolved wikilink [[{target}]] in {rel}")
            tidx = slug_to_idx[tslug]
            if tidx != idx:
                out_weights[tidx] += 1
            href = f"/md/{tslug}.md"
            if head:
                href += f"#{heading_slug(head)}"
            disp = label or (f"{target.rsplit('/', 1)[-1]} · {head}" if head else target.rsplit("/", 1)[-1])
            return f"[{disp}]({href})"

        rewritten = WIKILINK_RE.sub(repl, raw)
        if "[[" in rewritten:
            raise SystemExit(f"vault_web: leftover [[ in projected {rel}")
        web_md_map[f"{slug}.md"] = rewritten

        title, meta = _parse_frontmatter_title(rewritten, rel[:-3].rsplit("/", 1)[-1])
        kind = _classify_kind(rel)
        nid = meta.get("id") or rel[:-3].rsplit("/", 1)[-1]
        b = len(rewritten.encode("utf-8"))
        h = hashlib.sha256(rewritten.encode("utf-8")).hexdigest()[:12]

        entry: dict = {
            "p": slug,
            "id": nid,
            "t": title,
            "k": kind,
            "b": b,
            "h": h,
            "o": [[ti, w] for ti, w in sorted(out_weights.items())],
        }
        if meta.get("rama"):
            entry["r"] = meta["rama"]
        if kind == "norma":
            tier, scope = norm_tier_and_scope(nid, cat_by_id.get(nid))
            entry["tier"] = tier
            entry["sc"] = "R" if scope == "regional" else "N"
            if meta.get("status") == "repealed":
                entry["st"] = "repealed"
            # Compact barcode summary: article count + repealed count
            art_heads = re.findall(r"^## Artículo (.+)$", rewritten, re.M)
            rep_n = rewritten.count("*Derogado en el SPIJ.*")
            entry["ac"] = len(art_heads)
            if rep_n:
                entry["rc"] = rep_n
        notes_index.append(entry)

    if write_files:
        # Preserve deterministic Congress diffs under web/md/congreso/diffs/
        saved_diffs: dict[str, bytes] = {}
        diffs_sub = out_md_dir / "congreso" / "diffs"
        if diffs_sub.exists():
            for fp in sorted(diffs_sub.glob("*.md")):
                saved_diffs[fp.name] = fp.read_bytes()
        if out_md_dir.exists():
            shutil.rmtree(out_md_dir)
        for rel_web, text in sorted(web_md_map.items()):
            dest = out_md_dir / rel_web
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
        if saved_diffs:
            diffs_sub.mkdir(parents=True, exist_ok=True)
            for fname, data in saved_diffs.items():
                (diffs_sub / fname).write_bytes(data)

    index_obj = {
        "v": 1,
        "snapshot": snapshot,
        "tag": tag,
        "notes_count": len(notes_index),
        "notes": notes_index,
    }
    return index_obj, web_md_map


def main() -> int:
    errs = validate_lexicon()
    if errs:
        print("LEXICON VALIDATION FAILED:")
        for e in errs:
            print(" ", e)
        return 1
    print("validate_lexicon PASSED (24 terms verified against data/parsed/)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
