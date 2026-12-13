#!/usr/bin/env python3
"""Audit Lean axioms of EVERY theorem in PeLaw to prove zero `native_decide` / `sorryAx`.

The theorem list is `data/theorem_locs.json` (written by `py/gen_lean.py`), which locates every
`theorem` declared in `lean/PeLaw/Kernel.lean`, `lean/PeLaw/Logic.lean`, `lean/PeLaw/Hierarchy.lean`
and the generated `PeLaw.Refs.*` / `PeLaw.Faults.*` shards and `PeLaw.HierarchyCases`, so new
hand-written theorems are audited automatically.

The same Lean run also scans the environment: every theorem constant of a `PeLaw.*` module (including
compiler-generated lemmas and `decide` auxiliary proofs) must use only the allowed axioms, every
user-facing one must be located in `data/theorem_locs.json`, and every located theorem must live in the
module of its file. Every definition, opaque constant and axiom declared in a `PeLaw.*` module is scanned
too: none may depend on `sorryAx`, `Lean.ofReduceBool`, `Lean.trustCompiler` or any axiom outside
`ALLOWED_AXIOMS`, and `PeLaw.*` may not declare axioms of its own.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAN_DIR = ROOT / "lean"
INDEX_PATH = ROOT / "data" / "lean_index.json"
LOCS_PATH = ROOT / "data" / "theorem_locs.json"
OUT_PATH = ROOT / "data" / "axioms.json"

ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}

MODULE_FILES = {
    "lean/PeLaw/Kernel.lean": "PeLaw.Kernel",
    "lean/PeLaw/Logic.lean": "PeLaw.Logic",
    "lean/PeLaw/Hierarchy.lean": "PeLaw.Hierarchy",
    "lean/PeLaw/HierarchyCases.lean": "PeLaw.HierarchyCases",
    "lean/PeLaw/TC.lean": "PeLaw.TC",
    "lean/PeLaw/TCCases.lean": "PeLaw.TCCases",
}
SHARD_DIRS = {
    "lean/PeLaw/Refs/": "PeLaw.Refs",
    "lean/PeLaw/Faults/": "PeLaw.Faults",
}
INDEX_GROUPS = {
    "kernel_theorems": "PeLaw.Kernel",
    "logic_theorems": "PeLaw.Logic",
    "hierarchy_theorems": "PeLaw.Hierarchy",
    "hierarchy_cases_theorems": "PeLaw.HierarchyCases",
    "tc_theorems": "PeLaw.TC",
    "tc_cases_theorems": "PeLaw.TCCases",
    "ref_theorems": "PeLaw.Refs",
    "fault_theorems": "PeLaw.Faults",
}

ENV_SCAN = r'''
open Lean in
#eval show CoreM Unit from do
  let env ← getEnv
  let auto := #["inj", "injEq", "sizeOf_spec", "ofNat_ctorIdx", "brecOn"]
  for (n, ci) in env.constants.toList do
    if let .thmInfo _ := ci then
      if let some idx := env.getModuleIdxFor? n then
        let m := env.header.moduleNames[idx.toNat]!
        if (`PeLaw).isPrefixOf m then
          let last := match n with
            | .str _ s => s
            | _ => ""
          let user := !n.isInternalDetail && !isReservedName env n && !auto.contains last
          let axs ← collectAxioms n
          IO.println s!"ENV\t{m}\t{n}\t{user}\t{",".intercalate (axs.toList.map toString)}"
    let kind? : Option String := match ci with
      | .defnInfo _ => some "defn"
      | .opaqueInfo _ => some "opaque"
      | .axiomInfo _ => some "axiom"
      | _ => none
    if let some kind := kind? then
      if let some idx := env.getModuleIdxFor? n then
        let m := env.header.moduleNames[idx.toNat]!
        if (`PeLaw).isPrefixOf m then
          let axs ← collectAxioms n
          IO.println s!"DECL\t{kind}\t{m}\t{n}\t{",".intercalate (axs.toList.map toString)}"
'''


def module_group(loc: dict) -> str:
    rel = loc["file"]
    if rel in MODULE_FILES:
        return MODULE_FILES[rel]
    for prefix, group in SHARD_DIRS.items():
        if rel.startswith(prefix) and rel.endswith(".lean"):
            return group
    raise SystemExit(f"data/theorem_locs.json: {rel} is not a known PeLaw module")


def file_module(rel: str) -> str:
    return rel.removeprefix("lean/").removesuffix(".lean").replace("/", ".")


def main() -> int:
    idx = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    locs: dict[str, dict] = json.loads(LOCS_PATH.read_text(encoding="utf-8"))
    all_thms = list(locs)
    groups = {t: module_group(locs[t]) for t in all_thms}

    for key, group in INDEX_GROUPS.items():
        listed = idx.get(key, [])
        not_located = [t for t in listed if t not in locs]
        if not_located:
            print(f"lean_index.json {key} missing from theorem_locs.json: {not_located[:5]}")
            return 1
        located = [t for t in all_thms if groups[t] == group]
        if sorted(listed) != sorted(located):
            print(f"lean_index.json {key} ({len(listed)}) != theorem_locs.json {group} ({len(located)})")
            return 1

    script_lines = ["import PeLaw", "import Lean"] + [f"#print axioms {t}" for t in all_thms]
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.elan' / 'bin'}:/opt/homebrew/bin:{env.get('PATH', '')}"

    proc = subprocess.run(
        ["lake", "env", "lean", "--stdin"],
        cwd=LEAN_DIR,
        input="\n".join(script_lines) + "\n" + ENV_SCAN,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        print("STDERR:", proc.stderr)
        print("STDOUT:", proc.stdout)
        return proc.returncode

    axioms_map: dict[str, list[str]] = {}
    forbidden_hits: list[dict] = []
    env_thms: dict[str, tuple[str, bool, list[str]]] = {}
    decls: dict[str, tuple[str, str, list[str]]] = {}
    for line in proc.stdout.splitlines():
        if line.startswith("DECL\t"):
            _, kind, mod, name, axs = line.split("\t")
            decls[name] = (kind, mod, [a for a in axs.split(",") if a])
            continue
        if line.startswith("ENV\t"):
            _, mod, name, user, axs = line.split("\t")
            env_thms[name] = (mod, user == "true", [a for a in axs.split(",") if a])
            continue
        m_none = re.match(r"^'([^']+)' does not depend on any axioms$", line.strip())
        if m_none:
            axioms_map[m_none.group(1)] = []
            continue
        m_ax = re.match(r"^'([^']+)' depends on axioms: \[([^\]]*)\]$", line.strip())
        if m_ax:
            name = m_ax.group(1)
            axs = [a.strip() for a in m_ax.group(2).split(",") if a.strip()]
            axioms_map[name] = axs
            bad = [a for a in axs if a not in ALLOWED_AXIOMS]
            if bad:
                forbidden_hits.append({"theorem": name, "forbidden": bad})

    missing = [t for t in all_thms if t not in axioms_map]
    env_user = sorted(t for t, (_, user, _) in env_thms.items() if user)
    env_unlocated = [t for t in env_user if t not in locs]
    module_mismatch = [
        {"theorem": t, "file": locs[t]["file"], "module": env_thms[t][0] if t in env_thms else None}
        for t in all_thms
        if t not in env_thms or env_thms[t][0] != file_module(locs[t]["file"])
    ]
    env_forbidden = [
        {"theorem": t, "forbidden": bad}
        for t, (_, _, axs) in sorted(env_thms.items())
        if (bad := [a for a in axs if a not in ALLOWED_AXIOMS])
    ]
    env_axioms = {a for _, _, axs in env_thms.values() for a in axs}
    decl_forbidden = [
        {"declaration": n, "kind": kind, "module": mod, "forbidden": bad}
        for n, (kind, mod, axs) in sorted(decls.items())
        if (bad := [a for a in axs if a not in ALLOWED_AXIOMS])
    ]
    custom_axioms = sorted(n for n, (kind, _, _) in decls.items() if kind == "axiom")
    decl_axioms = {a for _, _, axs in decls.values() for a in axs}

    by_module = dict(sorted(Counter(groups.values()).items()))
    counts = idx.get("theorem_counts", {})
    counts_mismatch = {
        key: {"lean_index": counts.get(key), "audited": by_module.get(group, 0)}
        for key, group in INDEX_GROUPS.items()
        if counts.get(key) != by_module.get(group, 0)
    }
    if counts.get("all_theorems_total") != len(all_thms):
        counts_mismatch["all_theorems_total"] = {"lean_index": counts.get("all_theorems_total"), "audited": len(all_thms)}

    report = {
        "theorems_audited": len(all_thms),
        "theorems_verified": len(axioms_map),
        "theorems_by_module": by_module,
        "logic_theorems": [t for t in all_thms if groups[t] == "PeLaw.Logic"],
        "hierarchy_theorems": [t for t in all_thms if groups[t] == "PeLaw.Hierarchy"],
        "hierarchy_cases_theorems": [t for t in all_thms if groups[t] == "PeLaw.HierarchyCases"],
        "missing_from_output": missing,
        "forbidden_axioms_count": len(forbidden_hits),
        "forbidden_hits": forbidden_hits,
        "distinct_axioms_used": sorted({a for axs in axioms_map.values() for a in axs}),
        "native_decide_used": any(
            "Lean.ofReduceBool" in axs or "Lean.trustCompiler" in axs for axs in axioms_map.values()
        ),
        "sorry_used": any("sorryAx" in axs for axs in axioms_map.values()),
        "environment_scan": {
            "theorem_constants": len(env_thms),
            "user_theorems": len(env_user),
            "unlocated_user_theorems": env_unlocated,
            "module_mismatches": module_mismatch,
            "forbidden_hits": env_forbidden,
            "distinct_axioms_used": sorted(env_axioms),
            "native_decide_used": bool(env_axioms & {"Lean.ofReduceBool", "Lean.trustCompiler"}),
            "sorry_used": "sorryAx" in env_axioms,
            "declarations": dict(sorted(Counter(kind for kind, _, _ in decls.values()).items())),
            "declaration_forbidden_hits": decl_forbidden,
            "declaration_axioms_used": sorted(decl_axioms),
            "custom_axioms": custom_axioms,
            "declaration_native_decide_used": bool(decl_axioms & {"Lean.ofReduceBool", "Lean.trustCompiler"}),
            "declaration_sorry_used": "sorryAx" in decl_axioms,
        },
        "lean_index_counts_mismatch": counts_mismatch,
    }
    OUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if (missing or forbidden_hits or env_unlocated or module_mismatch or env_forbidden or counts_mismatch
            or decl_forbidden or custom_axioms):
        return 1
    if not env_thms or not decls:
        print("environment scan returned no PeLaw theorems or declarations")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
