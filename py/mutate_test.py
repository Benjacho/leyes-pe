#!/usr/bin/env python3
"""Mutation oracle test: inject synthetic defects into clean Peruvian law fixtures,
verify Lean 4 kernel accepts every true defect witness AND rejects corrupted witnesses.

The hierarchy mutations rewrite the real generated `lean/PeLaw/HierarchyCases.lean`: the unmutated file
must compile, and each mutant must fail with an error inside the theorem it targets."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAN_DIR = ROOT / "lean"
OUT_PATH = ROOT / "data" / "mutation.json"
HIERARCHY_CASES = LEAN_DIR / "PeLaw" / "HierarchyCases.lean"
TC_CASES = LEAN_DIR / "PeLaw" / "TCCases.lean"

# 1. Positive tests: every Evidence constructor must verify via `decide +kernel` on synthetic Peruvian fixtures
POSITIVE_LEAN = r'''
import PeLaw.Kernel
open PeLaw

def cleanLaw : Law := {
  id := "LEY-TEST-1"
  spijId := "H999991"
  status := Status.inForce
  arts := [
    ⟨"1", Status.inForce, []⟩,
    ⟨"2", Status.repealed, []⟩,
    ⟨"3", Status.inForce, []⟩,
    ⟨"5", Status.inForce, []⟩,
    ⟨"5", Status.inForce, []⟩
  ]
}

def deadLaw : Law := {
  id := "DS-OLD-1"
  spijId := "H999992"
  status := Status.repealed
  arts := [⟨"1", Status.repealed, []⟩]
}

-- M1: valid reference resolves to live article
theorem m1_live_ref :
    (Ref.mk "LEY-TEST-1" "3" cleanLaw 0 "1" none "").checkLive = true := by decide +kernel

-- M2: missing article reference
theorem m2_missing_art :
    (Evidence.missingArt cleanLaw "99" "Conforme al " "artículo 99" " de esta Ley." "Conforme al artículo 99 de esta Ley.").check = true := by
  decide +kernel

-- M3: reference to repealed article
theorem m3_repealed_art :
    (Evidence.repealedArt cleanLaw 1 "2" "Aplica el " "artículo 2" " vigente." "Aplica el artículo 2 vigente.").check = true := by
  decide +kernel

-- M4: reference to repealed law
theorem m4_repealed_law :
    (Evidence.repealedLaw deadLaw "Según el " "DS-OLD-1" " aprobado." "Según el DS-OLD-1 aprobado.").check = true := by
  decide +kernel

-- M5: duplicate article designation
theorem m5_duplicate_art :
    (Evidence.duplicateArt cleanLaw "5").check = true := by decide +kernel

-- M6: skipped article number (3 -> 5, missing 4)
theorem m6_skipped_art :
    (Evidence.skippedArt cleanLaw 2 3 "3" "5" "4").check = true := by decide +kernel

-- M7: unbalanced parenthesis detected, also next to list markers (`I)`, `d )`) that are ignored
theorem m7_unbalanced_paren :
    (Evidence.unbalancedDelims "Artículo 1.- (sin cierre de paréntesis").check = true ∧
    (Evidence.unbalancedDelims "I) Diligencias (sin cierre de paréntesis").check = true ∧
    (Evidence.unbalancedDelims "d ) Plazo de diez días hábiles) vencido").check = true ∧
    (Evidence.unbalancedDelims "a) Remite a la SUNAT) y al MEF").check = true := by decide +kernel

-- M7b: Peruvian statutory list markers `a)`, `b.1)`, `I)`, `C)`, `l)`, `ii)`, `IV)`, `1)`, `d )` are not delimiters
theorem m7b_valid_enum_markers :
    delimsUnbalanced "Artículo 1.- Requisitos:\na) Primero (claro).\nb.1) Segundo.\nI) Tercero; C) Cuarto.\nl) Quinto; ii) Sexto; IV) Séptimo; 1) Octavo.\nd ) Noveno." = false := by decide +kernel

-- M8: stale Peruvian agency
theorem m8_stale_agency :
    (Evidence.staleAgency "el rol de " "CONSUCODE" " en licitaciones" "el rol de CONSUCODE en licitaciones" "Se regula " "." "Se regula el rol de CONSUCODE en licitaciones.").check = true := by
  decide +kernel
'''

# 2. Negative tests: Lean kernel MUST REJECT invalid / falsified claims (proving non-vacuity!)
NEGATIVE_CASES = [
    (
        "neg_ref_to_repealed_claimed_live",
        '''import PeLaw.Kernel
open PeLaw
def l : Law := ⟨"L", "H1", Status.inForce, [⟨"1", Status.repealed, []⟩]⟩
theorem bad : (Ref.mk "L" "2" l 0 "1" none "").checkLive = true := by decide +kernel
''',
    ),
    (
        "neg_missing_art_actually_exists",
        '''import PeLaw.Kernel
open PeLaw
def l : Law := ⟨"L", "H1", Status.inForce, [⟨"1", Status.inForce, []⟩]⟩
theorem bad : (Evidence.missingArt l "1" "ver " "artículo 1" "" "ver artículo 1").check = true := by decide +kernel
''',
    ),
    (
        "neg_forged_quote_split",
        '''import PeLaw.Kernel
open PeLaw
def l : Law := ⟨"L", "H1", Status.inForce, [⟨"1", Status.inForce, []⟩]⟩
theorem bad : (Evidence.missingArt l "99" "" "artículo 99" "" "texto real sin cita").check = true := by decide +kernel
''',
    ),
    (
        "neg_balanced_parens_claimed_unbalanced",
        '''import PeLaw.Kernel
open PeLaw
theorem bad : (Evidence.unbalancedDelims "Artículo 1.- a) Válido (ok). I) Otro; d ) Más.").check = true := by decide +kernel
''',
    ),
]

# 3. Hierarchy and TC mutants of real generated Lean files: (case, target theorem, regex anchor, replacement)
HIERARCHY_MUTATIONS = [
    (
        "neg_ds016_promoted_to_rango_ley",
        "ds016_130_2_defeated_by_ley29733_40",
        r"(def ds016_art130_2 : Prov := \{[^\n]*tier := some )\.decretoSupremo\b",
        r"\1.rangoLey",
    ),
    (
        "neg_ley29733_quote_diez_to_veinte",
        "ley29733_art40_quote",
        r'(word := )"diez"',
        r'\1"veinte"',
    ),
]

TC_MUTATIONS = [
    (
        "neg_pi_votes_quorum_minus_one",
        "stc00020_2015_wf_expels_art46",
        r"(⟨ley27785_art46_v2010, )6(, \.expelled \.whole, false⟩)",
        r"\g<1>4\g<2>",
    ),
    (
        "neg_tc_fallo_quote_tamper",
        "stc00020_2015_fallo_quote",
        r'(def q_stc00020_2015_art46 : VerbatimQuote :=\n  ⟨[^\n]*"INCONSTITUCIONAL el artículo )46',
        r"\g<1>47",
    ),
    (
        "neg_effective_same_day",
        "stc00020_2015_wf_expels_art46",
        r"(def stc00020_2015 : PIRuling := \{\n(?:[^\n]*\n){3}  effectiveFrom := )20190427",
        r"\g<1>20190426",
    ),
    (
        "neg_overrule_reversed",
        "precedent_graph_wf",
        r"⟨\.overrules, 2, 0⟩",
        r"⟨.overrules, 0, 2⟩",
    ),
    (
        "neg_post2021_prec_four_votes",
        "precedent_graph_wf",
        r'(⟨⟨3525, 2021, \.pa⟩, "f\.j\. 69", 20230207, \.bindingPrecedent, some )5',
        r"\g<1>4",
    ),
    (
        "neg_amparo_promoted_to_pi",
        "stc01124_2001_amparo_never_expels",
        r"(def stc01124_2001_attempted_pi : PIRuling := \{\n  exp := ⟨1124, 2001, )\.pa⟩",
        r"\g<1>.pi⟩",
    ),
    (
        "neg_spij_mismatched_phrase",
        "stc00026_2021_spij_prints_expelled",
        r"(TCEvidence\.spijPrintsExpelled q_stc00026_fallo_art46 )q_spij_ley27785_art46_expelled",
        r"\1q_spij_ley27785_art11_expelled",
    ),
    (
        "neg_overrule_downgraded_to_specifies",
        "stc03741_2004_overruled_by_04293_2012",
        r"⟨\.overrules, 2, 0⟩",
        r"⟨.specifies, 2, 0⟩",
    ),
]


def theorem_span(src: str, name: str, path: Path = HIERARCHY_CASES) -> tuple[int, int]:
    """1-based inclusive line range of `theorem name` up to the next blank line."""
    lines = src.split("\n")
    starts = [i for i, line in enumerate(lines, start=1) if re.match(rf"theorem {re.escape(name)}(?=[\s:]|$)", line)]
    if len(starts) != 1:
        raise SystemExit(f"{path.relative_to(ROOT)}: theorem {name} found {len(starts)} times")
    end = starts[0]
    while end < len(lines) and lines[end].strip():
        end += 1
    return starts[0], end


def error_lines(out: str) -> list[int]:
    return [int(n) for n in re.findall(r"^[^\n]*?:(\d+):\d+: error", out, re.M)]


def run_file_mutations(path: Path, ns: str, control_name: str, mutations: list[tuple[str, str, str, str]]) -> tuple[dict, list[dict]]:
    src = path.read_text(encoding="utf-8")
    ctrl_rc, ctrl_out = run_lean(src)
    control = {"case": control_name, "compiled": ctrl_rc == 0, "exit_code": ctrl_rc}
    if ctrl_rc != 0:
        control["error"] = ctrl_out[:400]
    results = []
    for name, target, anchor, repl in mutations:
        mutant, hits = re.subn(anchor, repl, src)
        span = theorem_span(src, target, path)
        if hits != 1:
            results.append({"case": name, "rejected_by_kernel": False, "exit_code": None, "target_theorem": f"{ns}.{target}",
                            "error": f"mutation anchor matched {hits} times (need 1)"})
            continue
        rc, out = run_lean(mutant)
        errs = error_lines(out)
        at_target = [n for n in errs if span[0] <= n <= span[1]]
        results.append({
            "case": name,
            "rejected_by_kernel": ctrl_rc == 0 and rc != 0 and bool(at_target),
            "exit_code": rc,
            "target_theorem": f"{ns}.{target}",
            "target_lines": list(span),
            "error_lines": errs,
        })
    return control, results


def run_lean(code: str) -> tuple[int, str]:
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.elan' / 'bin'}:/opt/homebrew/bin:{env.get('PATH', '')}"
    proc = subprocess.run(
        ["lake", "env", "lean", "--stdin"],
        cwd=LEAN_DIR,
        input=code,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main() -> int:
    pos_rc, pos_out = run_lean(POSITIVE_LEAN)
    pos_pass = pos_rc == 0

    neg_results = []
    for name, code in NEGATIVE_CASES:
        rc, out = run_lean(code)
        rejected = rc != 0
        neg_results.append({"case": name, "rejected_by_kernel": rejected, "exit_code": rc})

    control, hierarchy_results = run_file_mutations(
        HIERARCHY_CASES, "PeLaw.HierarchyCases", "control_hierarchy_cases_unmutated", HIERARCHY_MUTATIONS
    )
    tc_control, tc_results = run_file_mutations(
        TC_CASES, "PeLaw.TCCases", "control_tc_cases_unmutated", TC_MUTATIONS
    )
    neg_results += hierarchy_results + tc_results

    all_neg_rejected = all(r["rejected_by_kernel"] for r in neg_results)
    report = {
        "positive_suite_cases": 9,
        "positive_suite_passed": pos_pass,
        "positive_error": "" if pos_pass else pos_out[:400],
        "hierarchy_control": control,
        "tc_control": tc_control,
        "negative_suite_cases": len(neg_results),
        "negative_suite_all_rejected": all_neg_rejected,
        "negative_cases": neg_results,
        "passed": pos_pass and control["compiled"] and tc_control["compiled"] and all_neg_rejected,
    }
    OUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
