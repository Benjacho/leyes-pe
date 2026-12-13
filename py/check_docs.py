#!/usr/bin/env python3
"""Verify that every count reported in README.md matches JSON artifacts and Lean audits."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_obsidian  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://leyes-pe.crafter.ing"
REPO = "https://github.com/crafter-research/leyes-pe"
RELEASE = "v0.5.0"
VAULT = "leyes-pe-obsidian-vault.zip"
STATE_LABELS = {
    "abierto": "Abierto",
    "cambio_texto_revisar": "Texto cambió · en revisión",
    "aprobado_con_error": "Aprobado con la observación vigente",
    "archivado": "Archivado",
    "corregido_verificado": "Corregido · verificado",
}


def load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def main() -> int:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    summary = load("data/summary.json")
    refs = load("data/refs.json")
    axioms = load("data/axioms.json")
    mutation = load("data/mutation.json")
    deep = load("data/deep_read.json")
    congreso = load("data/congreso_ci.json")
    collisions = load("data/congreso_collisions.json")
    census = congreso["census_2026_2031"]["total"]
    web_stats = load("web/data.json")["stats"] if (ROOT / "web" / "data.json").exists() else None
    counts = load("data/lean_index.json")["theorem_counts"]
    issues = load("data/congreso_issues.json")["issues"]
    nos = sorted(i["no"] for i in issues)
    states = "; ".join(f"{STATE_LABELS[k]}: {n}" for k, n in Counter(i["state"] for i in issues).most_common())
    E = export_obsidian.EXPECTED
    notes = E["norms"] + E["findings"] + E["collisions"] + E["bills"] + E["ramas"] + E.get("tc_notes", 0) + E.get("guide_notes", 0) + 2

    refs_checked = refs["resolved_live_count"] + refs["failed_refs_count"]
    refs_skipped = refs["skipped_out_of_catalog"] + refs["skipped_declared_repealed"]
    refs_extracted = refs_checked + refs_skipped

    expected_snippets = [
        f"| Normas modeladas en Lean 4 | {summary['laws_total']} ({summary['laws_in_force']} vigentes, {summary['laws_repealed']} derogadas) |",
        f"| Artículos modelados | {summary['articles_total']:,} ({summary['articles_in_force']:,} vigentes, {summary['articles_repealed']:,} derogados) |",
        f"| Referencias cruzadas examinadas en catálogo (`data/refs.json`) | {refs_checked:,} ({refs['resolved_live_count']:,} probadas vivas + {refs['failed_refs_count']} rotas: 20 confirmadas, 11 retenidas por `DL-635`; tasa confirmada 7.0 por 1,000; más {refs_skipped} fuera de catálogo, {refs_extracted:,} extraídas) |",
        f"| Referencias cruzadas probadas vivas (`decide +kernel`) | {summary['refs_proved_live']:,} |",
        f"| Inconsistencias certificadas con `Evidence` en Lean 4 | {summary['findings_total']} |",
        f"| Hallazgos lógicos/jurídicos verificados (3 familias de modelos) | {deep['count']} (100% citas literales en SPIJ) |",
        f"| Teoremas Lean auditados (`py/audit_axioms.py`) | {axioms['theorems_verified']} / {axioms['theorems_audited']} (0 `native_decide`, 0 `sorry`) |",
        f"| Oráculo de mutación (`py/mutate_test.py`) | {mutation['positive_suite_cases']} positivos probados + {mutation['negative_suite_cases']} negativos rechazados |",
        f"| Jerarquía normativa (`PeLaw.Hierarchy` + `PeLaw.HierarchyCases`) | "
        f"{counts['hierarchy_theorems'] + counts['hierarchy_cases_theorems']} teoremas ({counts['hierarchy_theorems']} del modelo "
        f"de 4 rangos + {counts['hierarchy_cases_theorems']} casos atados al texto del SPIJ) |",
        f"| Control constitucional (`PeLaw.TC` + `PeLaw.TCCases`) | "
        f"{counts['tc_theorems'] + counts['tc_cases_theorems']} teoremas ({counts['tc_theorems']} del modelo TC + "
        f"{counts['tc_cases_theorems']} casos verificados contra `tc.gob.pe` y SPIJ) |",
        f"| Seguimiento tipo issue de los choques (`data/congreso_issues.json`) | {len(issues)} "
        f"(#{nos[0]:02d} a #{nos[-1]:02d}; {states}) |",
        f"`{VAULT}` ({notes} notas de Obsidian: {summary['laws_total']} normas enlazadas por las "
        f"{summary['refs_proved_live']:,} remisiones probadas en Lean como `[[wikilinks]]`)",
        f"/tmp/leyes-pe-release-{RELEASE}",
        f"| Proyectos de Ley 2026-2031 escaneados en vivo (SPLey v3.5.0) | {congreso['bills_scanned']} activos de alto impacto (de {census:,} bicamerales; {collisions['count']} choques verificados) |",
        f"badge/lean_4.36-{axioms['theorems_audited']}_theorems-",
        f"badge/SPIJ-{summary['laws_total']}_normas_%C2%B7_{summary['articles_total']}_arts-",
        f"[plano de {summary['articles_total']:,} artículos]({SITE}/mapa)",
        f"`leyes-pe-articulos.jsonl` ({summary['articles_total']:,} artículos del SPIJ listos para RAG y embeddings)",
        f"`leyes-pe-congreso-2026.jsonl` ({census:,} expedientes)",
        f"audita los {axioms['theorems_audited']} teoremas y las "
        f"{(axioms.get('environment_scan') or {}).get('declarations', {}).get('defn', 0)} definiciones de `PeLaw` "
        "(0 `sorry`, 0 `native_decide`)",
        f"[![verify]({REPO}/actions/workflows/verify.yml/badge.svg)]({REPO}/actions/workflows/verify.yml)",
        f"{REPO}/releases/tag/{RELEASE}",
    ]
    expected_snippets += [f"({SITE}{route})" for route in ("/mapa", "/vault", "/tc", "/congreso", "/congreso/mapa", "/lint", "/changelog", "/congreso/feed.xml")]
    if web_stats:
        expected_snippets.append(
            f"| Hallazgos publicados en la web | {web_stats['published_total']} ({web_stats['deep_total']} de lectura profunda + "
            f"{web_stats['auto_published']} automáticos; {web_stats['holds_total']} señales retenidas, todas por el documento "
            "parcial del Código Penal `H682692` en el SPIJ) |"
        )

    failures = [snip for snip in expected_snippets if snip not in readme]
    if "\u2013" in readme or "\u2014" in readme:
        failures.append("README.md contains an en or em dash")
    for doc_name in ("WHAT_LEAN_PROVES.md", "CORRECTIONS.md", "NOTICE"):
        doc_path = ROOT / doc_name
        if not doc_path.is_file():
            failures.append(f"Missing required doc: {doc_name}")
        else:
            doc_txt = doc_path.read_text(encoding="utf-8")
            if "\u2013" in doc_txt or "\u2014" in doc_txt:
                failures.append(f"{doc_name} contains an en or em dash")
    root_tc = ROOT / "lean-toolchain"
    sub_tc = ROOT / "lean" / "lean-toolchain"
    if not root_tc.is_file() or root_tc.read_text(encoding="utf-8").strip() != sub_tc.read_text(encoding="utf-8").strip():
        failures.append("Root lean-toolchain is missing or out of sync with lean/lean-toolchain")
    if axioms["native_decide_used"] or axioms["sorry_used"] or axioms["forbidden_axioms_count"] != 0:
        failures.append("Axiom audit failed")
    scan = axioms.get("environment_scan") or {}
    if scan.get("declaration_forbidden_hits") or scan.get("custom_axioms") or not (scan.get("declarations") or {}).get("defn"):
        failures.append("Declaration axiom scan failed or missing (py/audit_axioms.py)")
    if axioms["theorems_verified"] != axioms["theorems_audited"] or axioms.get("missing_from_output"):
        failures.append("Not every audited theorem verified")
    if not mutation["passed"]:
        failures.append("Mutation suite failed")
    if sum(v for k, v in counts.items() if k != "all_theorems_total") != counts["all_theorems_total"] or \
            counts["all_theorems_total"] != axioms["theorems_audited"]:
        failures.append("data/lean_index.json theorem_counts do not add up to the audited theorems")
    if nos != list(range(1, len(issues) + 1)) or len(issues) < collisions["count"]:
        failures.append("data/congreso_issues.json numbering is not #01..#NN for every verified collision")

    if failures:
        print("check_docs FAILED:")
        for f in failures:
            print("  MISSING/FAILED:", f)
        return 1

    print(f"check_docs PASSED ({len(expected_snippets)} metrics verified against JSON artifacts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
