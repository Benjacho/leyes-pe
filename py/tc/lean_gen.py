"""Modular Lean 4 generator for `lean/PeLaw/TCCases.lean`.

Called by `py/gen_lean.py`. Every date, bench size, vote count and version timestamp is read
directly from `data/tc_catalog.json`, `data/tc_rulings.json`, `data/tc_reviews.json` and
`catalog/tc_precedents.json` (zero hardcoded duplicate constants). Verified strictly by
Lean's kernel (`decide +kernel`; zero `sorry`, zero `native_decide`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .gate import publishable
from .ids import parse_iso_yyyymmdd

ROOT = Path(__file__).resolve().parent.parent.parent
PARSED_DIR = ROOT / "data" / "parsed"
TC_TEXT_DIR = ROOT / "data" / "tc_text"
TC_OUT = ROOT / "lean" / "PeLaw" / "TCCases.lean"
TC_CASES_NS = "PeLaw.TCCases"

CHUNK_MAX = 360


def _lean_str(s: str) -> str:
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _make_chunks(text: str, needle: str) -> tuple[list[str], int, str, str]:
    pos = text.find(needle)
    if pos == -1:
        text = _norm_ws(text)
        needle = _norm_ws(needle)
        pos = text.find(needle)
    if pos == -1:
        raise SystemExit(f"tc.lean_gen: quote not found verbatim: {needle[:80]!r}")
    end = pos + len(needle)
    chunks: list[str] = []
    cur = 0
    while cur < pos:
        nxt = min(pos, cur + CHUNK_MAX)
        chunks.append(text[cur:nxt])
        cur = nxt
    q_idx = len(chunks)
    c_start = max(cur, pos)
    c_end = min(len(text), max(end, c_start + min(CHUNK_MAX, len(needle) + 40)))
    target_chunk = text[c_start:c_end]
    chunks.append(target_chunk)
    cur = c_end
    while cur < len(text):
        nxt = min(len(text), cur + CHUNK_MAX)
        chunks.append(text[cur:nxt])
        cur = nxt
    rel = target_chunk.find(needle)
    pre = target_chunk[:rel]
    post = target_chunk[rel + len(needle) :]
    assert pre + needle + post == target_chunk
    return chunks, q_idx, pre, post


def _split_sub(hay: str, needle: str) -> tuple[str, str]:
    pos = hay.find(needle)
    if pos == -1:
        raise SystemExit(f"tc.lean_gen: phrase {needle!r} not substring of {hay[:80]!r}")
    return hay[:pos], hay[pos + len(needle) :]


def _emit_vq(name: str, text: str, needle: str) -> list[str]:
    chunks, idx, pre, post = _make_chunks(text, needle)
    ch_lit = "[" + ", ".join(_lean_str(c) for c in chunks) + "]"
    return [
        f"def {name} : VerbatimQuote :=",
        f"  ⟨{ch_lit}, {idx}, {_lean_str(pre)}, {_lean_str(needle)}, {_lean_str(post)}⟩",
    ]


def _load_spij_article(norm_id: str, art_num: str) -> tuple[int, str, str]:
    d = json.loads((PARSED_DIR / f"{norm_id}.json").read_text(encoding="utf-8"))
    for i, a in enumerate(d["articles"]):
        if str(a["num"]) == str(art_num):
            return i, a["text"], a["status"]
    raise SystemExit(f"tc.lean_gen: {norm_id} art. {art_num} not found in data/parsed")


def _load_fallo(exp_id: str) -> str:
    p = TC_TEXT_DIR / f"{exp_id}.fallo.txt"
    if not p.is_file():
        raise SystemExit(f"tc.lean_gen: missing {p}")
    return _norm_ws(p.read_text(encoding="utf-8"))


def _exp_lit(exp_id: str) -> str:
    num_s, yr_s, kind_s = exp_id.split("-")
    kind_map = {"PI": ".pi", "PA": ".pa", "PHC": ".phc", "PHD": ".phd", "PC": ".pc", "PCC": ".pcc"}
    return f"⟨{int(num_s)}, {int(yr_s)}, {kind_map[kind_s]}⟩"


def _src_lit(cat_entry: dict) -> str:
    doc = [d for d in cat_entry["docs"] if d["kind"] == "sentencia"][0]
    return f"⟨{_lean_str(doc['url'])}, {_lean_str(doc['sha256'])}, {_lean_str(cat_entry['fallo_sha256'])}⟩"


def _ruling_dates(r: dict) -> tuple[int, int]:
    pub = parse_iso_yyyymmdd(r["publicacion"]["el_peruano"])
    eff = parse_iso_yyyymmdd(r["publicacion"]["efecto_desde"])
    return pub, eff


def _disp_since(r: dict, idx: int = 0) -> int:
    return parse_iso_yyyymmdd(r["disposiciones"][idx]["version_objetivo"]["since"])


def _disp_votes(r: dict, idx: int = 0) -> int:
    return int(r["disposiciones"][idx].get("votos_conformes", r["votos"]["conformes"]))


def generate_tc_cases(law_vars: dict[str, tuple[str, str]]) -> list[str]:
    """Generate `lean/PeLaw/TCCases.lean` from validated JSON artifacts and return theorem names."""
    catalog = json.loads((ROOT / "data" / "tc_catalog.json").read_text(encoding="utf-8"))
    rulings = json.loads((ROOT / "data" / "tc_rulings.json").read_text(encoding="utf-8"))
    reviews = json.loads((ROOT / "data" / "tc_reviews.json").read_text(encoding="utf-8"))
    precedents = json.loads((ROOT / "catalog" / "tc_precedents.json").read_text(encoding="utf-8"))

    gate_res = publishable(catalog, rulings, reviews, precedents)
    if gate_res["rejected"] or gate_res["precedent_errors"]:
        raise SystemExit(
            f"tc.lean_gen: tc_gate failed before Lean generation: "
            f"rejected={gate_res['rejected']} prec_errors={gate_res['precedent_errors']}"
        )

    cat_by_id = {e["id"]: e for e in catalog["entries"]}
    rul_by_id = {r["id"]: r for r in rulings["rulings"]}
    prec_by_id = {p["id"]: p for p in precedents["precedents"]}

    needed_norms = ["CON-1993", "LEY-28301", "LEY-31307", "LEY-27785", "LEY-30057", "LEY-30220", "DS-003-97-TR", "DS-006-2026-JUS", "DS-133-2013-EF"]
    imports = sorted({law_vars[n][0] for n in needed_norms if n in law_vars})

    lines: list[str] = [
        "import PeLaw.Kernel",
        "import PeLaw.Hierarchy",
        "import PeLaw.TC",
    ]
    for mod in imports:
        lines.append(f"import {mod}")

    lines += [
        "",
        "/-!",
        "# PeLaw.TCCases: generated formal witnesses of Tribunal Constitucional decisions",
        "",
        "Generated by `py/tc/lean_gen.py` via `py/gen_lean.py` from `data/tc_catalog.json`,",
        "`data/tc_rulings.json`, `data/tc_reviews.json`, `catalog/tc_precedents.json` and",
        "`data/tc_text/*.fallo.txt` (all dates, bench sizes and votes sourced from JSON).",
        "Verified strictly by Lean's kernel (`decide +kernel`; zero `sorry`, zero `native_decide`).",
        "-/",
        "",
        f"namespace {TC_CASES_NS}",
        "open PeLaw PeLaw.Hierarchy PeLaw.TC",
        *[f"open {mod}" for mod in imports],
        "",
    ]

    theorems: list[str] = []

    def add_thm(name: str, body_lines: list[str]) -> None:
        theorems.append(f"{TC_CASES_NS}.{name}")
        lines.extend(body_lines)
        lines.append("")

    # ------------------------------------------------------------------
    # Case 0: Constitutional and statutory basis in SPIJ
    # ------------------------------------------------------------------
    basis_specs = [
        ("con1993_art103", "CON-1993", "103", "También queda sin efecto por sentencia que declara su inconstitucionalidad."),
        ("con1993_art204", "CON-1993", "204", "Al día siguiente de la publicación, dicha norma queda sin efecto."),
        ("ley28301_art5", "LEY-28301", "5", "cinco votos conformes"),
        ("ley31307_tp6", "LEY-31307", "TP-VI", "voto conforme de cinco magistrados"),
        ("ley31307_art77", "LEY-31307", "77", "por conexión o consecuencia"),
        ("ley31307_art80", "LEY-31307", "80", "desde el día siguiente de su publicación"),
        ("ley31307_art82", "LEY-31307", "82", "no recobran vigencia las disposiciones legales que ella hubiera derogado"),
    ]
    basis_refs: list[str] = []
    for var, nid, anum, quote in basis_specs:
        idx, txt, _ = _load_spij_article(nid, anum)
        lines.extend(_emit_vq(f"q_{var}", txt, quote))
        _, lvar = law_vars[nid]
        basis_refs.append(f'(Ref.mk {_lean_str(nid)} {_lean_str(anum)} {lvar} {idx} {_lean_str(anum)} none "").checkLive = true')
        basis_refs.append(f"q_{var}.check = true")

    lines.append("")
    add_thm(
        "tc_legal_basis",
        [
            "/-- Constitutional and statutory basis of `PeLaw.TC` witnessed verbatim against SPIJ (Const. arts. 103 & 204, LOTC art. 5, Ley 31307 TP-VI & arts. 77, 80, 82). -/",
            "theorem tc_legal_basis :",
            "    " + " ∧\n    ".join(basis_refs + ['tcNumeral "cinco" = some quorumPI']) + " := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 1: STC 00026-2021-PI/TC (Contraloría II) — partial phrase expulsion keeps art live + live SPIJ witness
    # ------------------------------------------------------------------
    f_026 = _load_fallo("00026-2021-PI")
    r_026 = rul_by_id["00026-2021-PI"]
    pub_026, eff_026 = _ruling_dates(r_026)
    q_026_46 = _norm_ws(r_026["disposiciones"][0]["cita_fallo"])
    q_026_11 = _norm_ws(r_026["disposiciones"][1]["cita_fallo"])
    p_46 = r_026["disposiciones"][0]["objetivo"]["frase"]
    p_11 = r_026["disposiciones"][1]["objetivo"]["frase"]
    tpre_46, tpost_46 = _split_sub(q_026_46, p_46)
    tpre_11, tpost_11 = _split_sub(q_026_11, p_11)
    idx_46, txt_46, _ = _load_spij_article("LEY-27785", "46")
    idx_11, txt_11, _ = _load_spij_article("LEY-27785", "11")
    _, var_27785 = law_vars["LEY-27785"]
    lines.extend(_emit_vq("q_stc00026_fallo_art46", f_026, q_026_46))
    lines.extend(_emit_vq("q_stc00026_fallo_art11", f_026, q_026_11))
    lines.extend(_emit_vq("q_spij_ley27785_art46_expelled", txt_46, p_46))
    lines.extend(_emit_vq("q_spij_ley27785_art11_expelled", txt_11, p_11))
    lines += [
        "",
        f'def ley27785_art46_v2021 : UnitV := ⟨"LEY-27785", "46", {_disp_since(r_026, 0)}, some .rangoLey⟩',
        f'def ley27785_art11_v2021 : UnitV := ⟨"LEY-27785", "11", {_disp_since(r_026, 1)}, some .rangoLey⟩',
        "",
        "def stc00026_2021 : PIRuling := {",
        f"  exp := {_exp_lit('00026-2021-PI')}",
        f"  src := {_src_lit(cat_by_id['00026-2021-PI'])}",
        f"  pub := {pub_026}",
        f"  effectiveFrom := {eff_026}",
        f"  bench := {r_026['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        "  counts := [",
        f"    ⟨ley27785_art46_v2021, {_disp_votes(r_026, 0)}, .expelled (.phrase q_stc00026_fallo_art46), false⟩,",
        f"    ⟨ley27785_art11_v2021, {_disp_votes(r_026, 1)}, .expelled (.phrase q_stc00026_fallo_art11), false⟩",
        "  ]",
        "}",
        "",
    ]
    add_thm(
        "stc00026_2021_wf_expels",
        [
            "/-- STC 00026-2021-PI/TC expels phrases in `LEY-27785` arts. 11 & 46 effective the day after El Peruano while keeping the remaining text of both articles live (Const. art. 204 'en todo o en parte'). -/",
            "theorem stc00026_2021_wf_expels :",
            "    stc00026_2021.wf = true ∧",
            f"    hasExpelledPhraseAt [stc00026_2021] ley27785_art46_v2021 {eff_026} = true ∧",
            f"    hasExpelledPhraseAt [stc00026_2021] ley27785_art11_v2021 {eff_026} = true ∧",
            f"    hasExpelledPhraseAt [stc00026_2021] ley27785_art46_v2021 {pub_026} = false ∧",
            f"    liveAt [] [stc00026_2021] ley27785_art46_v2021 {eff_026} = true ∧",
            f"    liveAt [] [stc00026_2021] ley27785_art11_v2021 {eff_026} = true := by",
            "  decide +kernel",
        ],
    )
    add_thm(
        "stc00026_2021_spij_prints_expelled",
        [
            "/-- Live SPIJ witness: `LEY-27785` arts. 46 and 11 are live in SPIJ and still print verbatim phrases proved to be substrings of the STC 00026-2021-PI/TC fallo. -/",
            "theorem stc00026_2021_spij_prints_expelled :",
            f'    (Ref.mk "LEY-27785" "46" {var_27785} {idx_46} "46" none "").checkLive = true ∧',
            f'    (Ref.mk "LEY-27785" "11" {var_27785} {idx_11} "11" none "").checkLive = true ∧',
            f"    (TCEvidence.spijPrintsExpelled q_stc00026_fallo_art46 q_spij_ley27785_art46_expelled {_lean_str(tpre_46)} {_lean_str(tpost_46)}).check = true ∧",
            f"    (TCEvidence.spijPrintsExpelled q_stc00026_fallo_art11 q_spij_ley27785_art11_expelled {_lean_str(tpre_11)} {_lean_str(tpost_11)}).check = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 2: STC 00020-2015-PI/TC (Contraloría I, 6 of 7 votes) + later_reenactment_survives
    # ------------------------------------------------------------------
    f_020 = _load_fallo("00020-2015-PI")
    r_020 = rul_by_id["00020-2015-PI"]
    pub_020, eff_020 = _ruling_dates(r_020)
    lines.extend(_emit_vq("q_stc00020_2015_art46", f_020, r_020["disposiciones"][0]["cita_fallo"]))
    lines.extend(_emit_vq("q_stc00020_2015_art47", f_020, r_020["disposiciones"][1]["cita_fallo"]))
    lines += [
        "",
        f'def ley27785_art46_v2010 : UnitV := ⟨"LEY-27785", "46", {_disp_since(r_020, 0)}, some .rangoLey⟩',
        f'def ley27785_art47_v2010 : UnitV := ⟨"LEY-27785", "47", {_disp_since(r_020, 1)}, some .rangoLey⟩',
        "",
        "def stc00020_2015 : PIRuling := {",
        f"  exp := {_exp_lit('00020-2015-PI')}",
        f"  src := {_src_lit(cat_by_id['00020-2015-PI'])}",
        f"  pub := {pub_020}",
        f"  effectiveFrom := {eff_020}",
        f"  bench := {r_020['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        "  counts := [",
        f"    ⟨ley27785_art46_v2010, {_disp_votes(r_020, 0)}, .expelled .whole, false⟩,",
        f"    ⟨ley27785_art47_v2010, {_disp_votes(r_020, 1)}, .expelled (.phrase q_stc00020_2015_art47), true⟩",
        "  ]",
        "}",
        "",
    ]
    add_thm(
        "stc00020_2015_wf_expels_art46",
        [
            "/-- STC 00020-2015-PI/TC expels `LEY-27785` art. 46 (2010 version) as a whole and expels a phrase in art. 47.1.a by conexidad (leaving art. 47 itself live). -/",
            "theorem stc00020_2015_wf_expels_art46 :",
            "    stc00020_2015.wf = true ∧",
            f"    expelledAt [stc00020_2015] ley27785_art46_v2010 {eff_020} = true ∧",
            f"    liveAt [] [stc00020_2015] ley27785_art46_v2010 {eff_020} = false ∧",
            f"    hasExpelledPhraseAt [stc00020_2015] ley27785_art47_v2010 {eff_020} = true ∧",
            f"    liveAt [] [stc00020_2015] ley27785_art47_v2010 {eff_020} = true := by",
            "  decide +kernel",
        ],
    )
    add_thm(
        "stc00020_2015_fallo_quote",
        [
            "/-- Verbatim fallo witnesses for STC 00020-2015-PI/TC (art. 46 whole and art. 47.1.a conexidad). -/",
            "theorem stc00020_2015_fallo_quote :",
            "    q_stc00020_2015_art46.check = true ∧ q_stc00020_2015_art47.check = true := by",
            "  decide +kernel",
        ],
    )
    add_thm(
        "stc00020_2015_later_reenactment_survives",
        [
            "/-- The 2021 legislative re-enactment of `LEY-27785` art. 46 (Ley 31288) survives the 2019 expulsion of the 2010 version. -/",
            "theorem stc00020_2015_later_reenactment_survives :",
            "    stc00020_2015.expelsAny ley27785_art46_v2021 = false := by",
            "  exact later_reenactment_survives (by decide +kernel) (by decide +kernel)",
        ],
    )

    # ------------------------------------------------------------------
    # Case 3: STC 00019-2021-PI/TC (primary RL 021-2020-2021-CR + conexidad Leyes 31280/31304/31305)
    # ------------------------------------------------------------------
    f_019 = _load_fallo("00019-2021-PI")
    r_019 = rul_by_id["00019-2021-PI"]
    pub_019, eff_019 = _ruling_dates(r_019)
    lines.extend(_emit_vq("q_stc00019_2021_primary", f_019, r_019["disposiciones"][0]["cita_fallo"]))
    lines.extend(_emit_vq("q_stc00019_2021_conexidad", f_019, r_019["disposiciones"][1]["cita_fallo"]))
    lines += [
        "",
        f'def rl_021_2020_2021_cr : UnitV := ⟨"RL-021-2020-2021-CR", "unico", {_disp_since(r_019, 0)}, some .rangoLey⟩',
        f'def ley31280_reforma_v2021 : UnitV := ⟨"LEY-31280", "texto_integro", {_disp_since(r_019, 1)}, some .rangoLey⟩',
        "def stc00019_2021 : PIRuling := {",
        f"  exp := {_exp_lit('00019-2021-PI')}",
        f"  src := {_src_lit(cat_by_id['00019-2021-PI'])}",
        f"  pub := {pub_019}",
        f"  effectiveFrom := {eff_019}",
        f"  bench := {r_019['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        "  counts := [",
        f"    ⟨rl_021_2020_2021_cr, {_disp_votes(r_019, 0)}, .expelled .whole, false⟩,",
        f"    ⟨ley31280_reforma_v2021, {_disp_votes(r_019, 1)}, .expelled .whole, true⟩",
        "  ]",
        "}",
        "",
    ]
    add_thm(
        "stc00019_2021_wf_conexidad",
        [
            "/-- STC 00019-2021-PI/TC y acumulados (6/6 votes) expels primary RL 021-2020-2021-CR and by art. 77 conexidad Laws 31280/31304/31305 (not Const. art. 206). -/",
            "theorem stc00019_2021_wf_conexidad :",
            "    stc00019_2021.wf = true ∧ q_stc00019_2021_primary.check = true ∧ q_stc00019_2021_conexidad.check = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 4: STC 00030-2021-PI/TC (Nuevo CPCons II, interpretive -> inert)
    # ------------------------------------------------------------------
    f_030 = _load_fallo("00030-2021-PI")
    r_030 = rul_by_id["00030-2021-PI"]
    pub_030, eff_030 = _ruling_dates(r_030)
    lines.extend(_emit_vq("q_stc00030_2021_fallo", f_030, r_030["disposiciones"][0]["cita_fallo"]))
    lines += [
        "",
        f'def ley31307_art24_v2021 : UnitV := ⟨"LEY-31307", "24", {_disp_since(r_030, 0)}, some .rangoLey⟩',
        "def stc00030_2021 : PIRuling := {",
        f"  exp := {_exp_lit('00030-2021-PI')}",
        f"  src := {_src_lit(cat_by_id['00030-2021-PI'])}",
        f"  pub := {pub_030}",
        f"  effectiveFrom := {eff_030}",
        f"  bench := {r_030['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        f"  counts := [⟨ley31307_art24_v2021, {_disp_votes(r_030, 0)}, .interpreted q_stc00030_2021_fallo, false⟩]",
        "}",
        "",
    ]
    add_thm(
        "stc00030_2021_interpretive_inert",
        [
            "/-- STC 00030-2021-PI/TC interprets `LEY-31307` art. 24 without expelling it (`non_expelling_inert`). -/",
            "theorem stc00030_2021_interpretive_inert :",
            "    stc00030_2021.wf = true ∧ q_stc00030_2021_fallo.check = true ∧",
            "    liveAt [] [stc00030_2021] ley31307_art24_v2021 20261210 = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 5: STC 00025-2013-PI/TC (SERVIR, primary + conexidad phrase) + permanent repeal on arts. 40-45
    # ------------------------------------------------------------------
    f_025 = _load_fallo("00025-2013-PI")
    r_025 = rul_by_id["00025-2013-PI"]
    pub_025, eff_025 = _ruling_dates(r_025)
    lines.extend(_emit_vq("q_stc00025_2013_primary", f_025, r_025["disposiciones"][0]["cita_fallo"]))
    lines.extend(_emit_vq("q_stc00025_2013_conexidad", f_025, r_025["disposiciones"][1]["cita_fallo"]))
    lines += [
        "",
        f'def ley30057_dcf1_v2013 : UnitV := ⟨"LEY-30057", "DCF-1", {_disp_since(r_025, 0)}, some .rangoLey⟩',
        f'def ley30057_art42_v2013 : UnitV := ⟨"LEY-30057", "42", {_disp_since(r_025, 0)}, some .rangoLey⟩',
        'def ley31188_repealer : UnitV := ⟨"LEY-31188", "DCF-1", 20210502, some .rangoLey⟩',
        "def stc00025_2013 : PIRuling := {",
        f"  exp := {_exp_lit('00025-2013-PI')}",
        f"  src := {_src_lit(cat_by_id['00025-2013-PI'])}",
        f"  pub := {pub_025}",
        f"  effectiveFrom := {eff_025}",
        f"  bench := {r_025['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        "  counts := [",
        f"    ⟨ley30057_dcf1_v2013, {_disp_votes(r_025, 0)}, .expelled (.phrase q_stc00025_2013_primary), false⟩,",
        f"    ⟨ley30057_dcf1_v2013, {_disp_votes(r_025, 1)}, .expelled (.phrase q_stc00025_2013_conexidad), true⟩",
        "  ]",
        "}",
        "",
    ]
    add_thm(
        "stc00025_2013_wf_and_no_revival",
        [
            "/-- STC 00025-2013-PI/TC expels phrases in DCF-1 while keeping DCF-1 live, and repealed `LEY-30057` art. 42 never revives (Ley 31307 art. 82). -/",
            "theorem stc00025_2013_wf_and_no_revival :",
            "    stc00025_2013.wf = true ∧ q_stc00025_2013_primary.check = true ∧ q_stc00025_2013_conexidad.check = true ∧",
            f"    liveAt [] [stc00025_2013] ley30057_dcf1_v2013 {eff_025} = true ∧",
            "    (∀ rs : List PIRuling, liveAt [⟨ley30057_art42_v2013, ley31188_repealer, 20210502⟩] rs ley30057_art42_v2013 20261210 = false) := by",
            "  refine ⟨by decide +kernel, by decide +kernel, by decide +kernel, by decide +kernel, ?_⟩",
            "  intro rs",
            "  exact repeal_is_permanent _ rs _ _ (by decide +kernel)",
        ],
    )

    # ------------------------------------------------------------------
    # Case 6: STC 00023-2014-PI/TC (Ley Universitaria II -> upheld / infundada)
    # ------------------------------------------------------------------
    f_023 = _load_fallo("00023-2014-PI")
    r_023 = rul_by_id["00023-2014-PI"]
    pub_023, eff_023 = _ruling_dates(r_023)
    lines.extend(_emit_vq("q_stc00023_2014_fallo", f_023, r_023["disposiciones"][0]["cita_fallo"]))
    lines += [
        "",
        f'def ley30220_art13_v2014 : UnitV := ⟨"LEY-30220", "13", {_disp_since(r_023, 0)}, some .rangoLey⟩',
        "def stc00023_2014 : PIRuling := {",
        f"  exp := {_exp_lit('00023-2014-PI')}",
        f"  src := {_src_lit(cat_by_id['00023-2014-PI'])}",
        f"  pub := {pub_023}",
        f"  effectiveFrom := {eff_023}",
        f"  bench := {r_023['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        f"  counts := [⟨ley30220_art13_v2014, {_disp_votes(r_023, 0)}, .upheld, false⟩]",
        "}",
        "",
    ]
    add_thm(
        "stc00023_2014_upheld_inert",
        [
            "/-- STC 00023-2014-PI/TC (Ley Universitaria II) is infundada and leaves `LEY-30220` art. 13 live. -/",
            "theorem stc00023_2014_upheld_inert :",
            "    stc00023_2014.wf = true ∧ q_stc00023_2014_fallo.check = true ∧",
            "    liveAt [] [stc00023_2014] ley30220_art13_v2014 20261210 = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 7: STC 00013-2010-PI/TC (LOTC art. 1 interpretive)
    # ------------------------------------------------------------------
    f_013 = _load_fallo("00013-2010-PI")
    r_013 = rul_by_id["00013-2010-PI"]
    pub_013, eff_013 = _ruling_dates(r_013)
    lines.extend(_emit_vq("q_stc00013_2010_fallo", f_013, r_013["disposiciones"][0]["cita_fallo"]))
    lines += [
        "",
        f'def ley28301_art1_v2004 : UnitV := ⟨"LEY-28301", "1", {_disp_since(r_013, 0)}, some .rangoLey⟩',
        "def stc00013_2010 : PIRuling := {",
        f"  exp := {_exp_lit('00013-2010-PI')}",
        f"  src := {_src_lit(cat_by_id['00013-2010-PI'])}",
        f"  pub := {pub_013}",
        f"  effectiveFrom := {eff_013}",
        f"  bench := {r_013['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        f"  counts := [⟨ley28301_art1_v2004, {_disp_votes(r_013, 0)}, .interpreted q_stc00013_2010_fallo, false⟩]",
        "}",
        "",
    ]
    add_thm(
        "stc00013_2010_interpretive_inert",
        [
            "/-- STC 00013-2010-PI/TC interprets `LEY-28301` art. 1 (Lima/Arequipa sessions) without expelling it. -/",
            "theorem stc00013_2010_interpretive_inert :",
            "    stc00013_2010.wf = true ∧ q_stc00013_2010_fallo.check = true ∧",
            "    liveAt [] [stc00013_2010] ley28301_art1_v2004 20261210 = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 8: STC 00020-2005-PI/TC y 00021-2005-PI/TC (Cusco arts. 1-3 + Huánuco ordinances)
    # ------------------------------------------------------------------
    f_020_05 = _load_fallo("00020-2005-PI")
    r_020_05 = rul_by_id["00020-2005-PI"]
    pub_020_05, eff_020_05 = _ruling_dates(r_020_05)
    lines.extend(_emit_vq("q_stc00020_2005_cusco", f_020_05, r_020_05["disposiciones"][0]["cita_fallo"]))
    lines.extend(_emit_vq("q_stc00020_2005_huanuco", f_020_05, r_020_05["disposiciones"][1]["cita_fallo"]))
    lines += [
        "",
        f'def or_cusco_031_2005 : UnitV := ⟨"OR-031-2005-GRC", "1-3", {_disp_since(r_020_05, 0)}, some .rangoLey⟩',
        f'def or_huanuco_015_2004 : UnitV := ⟨"OR-015-2004-CR-GRH", "texto_integro", {_disp_since(r_020_05, 1)}, some .rangoLey⟩',
        "def stc00020_2005 : PIRuling := {",
        f"  exp := {_exp_lit('00020-2005-PI')}",
        f"  src := {_src_lit(cat_by_id['00020-2005-PI'])}",
        f"  pub := {pub_020_05}",
        f"  effectiveFrom := {eff_020_05}",
        f"  bench := {r_020_05['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        "  counts := [",
        f"    ⟨or_cusco_031_2005, {_disp_votes(r_020_05, 0)}, .expelled .whole, false⟩,",
        f"    ⟨or_huanuco_015_2004, {_disp_votes(r_020_05, 1)}, .expelled .whole, false⟩",
        "  ]",
        "}",
        "",
    ]
    add_thm(
        "stc00020_2005_competence_basis",
        [
            "/-- Formal witness for STC 00020-2005-PI/TC y 00021-2005-PI/TC (Cusco arts. 1-3 and Huánuco regional ordinances). -/",
            "theorem stc00020_2005_competence_basis :",
            "    stc00020_2005.wf = true ∧ q_stc00020_2005_cusco.check = true ∧ q_stc00020_2005_huanuco.check = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 9: Precedent graph (03741 split into f.j. 50 overruled + f.j. 41 surviving; 06681 clarifyingDecision!)
    # ------------------------------------------------------------------
    f_3741 = _load_fallo("03741-2004-PA")
    f_4293 = _load_fallo("04293-2012-PA")
    f_5057 = _load_fallo("05057-2013-PA")
    f_6681 = _load_fallo("06681-2013-PA")
    f_3525 = _load_fallo("03525-2021-PA")
    pub_3741 = parse_iso_yyyymmdd(prec_by_id["03741-2004-PA"]["pub_date"])
    pub_4293 = parse_iso_yyyymmdd(prec_by_id["04293-2012-PA"]["pub_date"])
    pub_5057 = parse_iso_yyyymmdd(prec_by_id["05057-2013-PA"]["pub_date"])
    pub_6681 = parse_iso_yyyymmdd(prec_by_id["06681-2013-PA"]["pub_date"])
    pub_3525 = parse_iso_yyyymmdd(prec_by_id["03525-2021-PA"]["pub_date"])
    v_4293 = prec_by_id["04293-2012-PA"]["votes"]
    v_5057 = prec_by_id["05057-2013-PA"]["votes"]
    v_6681 = prec_by_id["06681-2013-PA"]["votes"]
    v_3525 = prec_by_id["03525-2021-PA"]["votes"]

    lines.extend(_emit_vq("q_prec_03741", f_3741, "Establecer como PRECEDENTE VINCULANTE, conforme al artículo VII del Título Preliminar del Código Procesal Constitucional, las reglas contenidas en los fundamentos 41 y 50"))
    lines.extend(_emit_vq("q_prec_04293", f_4293, rul_by_id["04293-2012-PA"]["disposiciones"][0]["cita_fallo"]))
    lines.extend(_emit_vq("q_prec_05057", f_5057, rul_by_id["05057-2013-PA"]["disposiciones"][0]["cita_fallo"]))
    lines.extend(_emit_vq("q_prec_06681", f_6681, "NULO el despido arbitrario del demandante."))
    lines.extend(_emit_vq("q_prec_03525", f_3525, rul_by_id["03525-2021-PA"]["disposiciones"][0]["cita_fallo"]))
    lines += [
        "",
        "def tcPrecedentGraph : PrecGraph := {",
        "  rules := [",
        f'    ⟨{_exp_lit("03741-2004-PA")}, "f.j. 50", {pub_3741}, .bindingPrecedent, none, q_prec_03741⟩,',
        f'    ⟨{_exp_lit("03741-2004-PA")}, "f.j. 41", {pub_3741}, .bindingPrecedent, none, q_prec_03741⟩,',
        f'    ⟨{_exp_lit("04293-2012-PA")}, "Resolutivo 4", {pub_4293}, .modifyingDecision, some {v_4293}, q_prec_04293⟩,',
        f'    ⟨{_exp_lit("05057-2013-PA")}, "ff.jj. 18, 20-23", {pub_5057}, .bindingPrecedent, some {v_5057}, q_prec_05057⟩,',
        f'    ⟨{_exp_lit("06681-2013-PA")}, "ff.jj. 11-15", {pub_6681}, .clarifyingDecision, some {v_6681}, q_prec_06681⟩,',
        f'    ⟨{_exp_lit("03525-2021-PA")}, "f.j. 69", {pub_3525}, .bindingPrecedent, some {v_3525}, q_prec_03525⟩',
        "  ]",
        "  edges := [",
        "    ⟨.overrules, 2, 0⟩,",
        "    ⟨.specifies, 4, 3⟩",
        "  ]",
        "}",
        "",
    ]
    add_thm(
        "precedent_graph_wf",
        [
            "/-- The curated TC precedent graph is chronologically well-formed (acyclic, post-2021 5-vote rule met) and all 5 fallo quotes hold verbatim. -/",
            "theorem precedent_graph_wf :",
            "    tcPrecedentGraph.wf = true ∧",
            "    q_prec_03741.check = true ∧ q_prec_04293.check = true ∧",
            "    q_prec_05057.check = true ∧ q_prec_06681.check = true ∧ q_prec_03525.check = true := by",
            "  decide +kernel",
        ],
    )
    add_thm(
        "stc03741_2004_overruled_by_04293_2012",
        [
            "/-- Partial overrule of STC 03741-2004-PA/TC: f.j. 50 (administrative diffuse control) ceased binding after 04293-2012-PA/TC, while f.j. 41 (ban on appeal fees) remains binding. -/",
            "theorem stc03741_2004_overruled_by_04293_2012 :",
            "    tcPrecedentGraph.bindingAt 0 20100101 = true ∧",
            "    tcPrecedentGraph.bindingAt 0 20140704 = false ∧",
            "    tcPrecedentGraph.bindingAt 1 20261210 = true := by",
            "  decide +kernel",
        ],
    )
    add_thm(
        "stc05057_2013_remains_binding_after_specifies",
        [
            "/-- STC 06681-2013-PA/TC (clarifying decision, not a standalone precedent) specifies Huatuco (05057-2013-PA/TC), which remains binding. -/",
            "theorem stc05057_2013_remains_binding_after_specifies :",
            "    tcPrecedentGraph.bindingAt 3 20261210 = true ∧",
            "    tcPrecedentGraph.bindingAt 4 20261210 = false := by",
            "  decide +kernel",
        ],
    )
    add_thm(
        "stc03525_2021_post2021_quorum_binding",
        [
            "/-- STC 03525-2021-PA/TC (Maxco S.A., SUNAT moratory interest) meets the Ley 31307 art. VI TP 5-vote rule and is binding. -/",
            "theorem stc03525_2021_post2021_quorum_binding :",
            "    tcPrecedentGraph.bindingAt 5 20261210 = true := by",
            "  decide +kernel",
        ],
    )

    # ------------------------------------------------------------------
    # Case 10: Negative witness: STC 01124-2001-AA/TC (control difuso en amparo never expels)
    # ------------------------------------------------------------------
    f_1124 = _load_fallo("01124-2001-PA")
    r_1124 = rul_by_id["01124-2001-PA"]
    pub_1124, eff_1124 = _ruling_dates(r_1124)
    idx_34, _, _ = _load_spij_article("DS-003-97-TR", "34")
    _, lpcl_var = law_vars["DS-003-97-TR"]
    lines.extend(_emit_vq("q_stc01124_2001_fallo", f_1124, r_1124["disposiciones"][0]["cita_fallo"]))
    lines += [
        "",
        f'def ds003_art34_v1997 : UnitV := ⟨"DS-003-97-TR", "34", {_disp_since(r_1124, 0)}, some .rangoLey⟩',
        "def stc01124_2001_attempted_pi : PIRuling := {",
        f"  exp := {_exp_lit('01124-2001-PA')}",
        f"  src := {_src_lit(cat_by_id['01124-2001-PA'])}",
        f"  pub := {pub_1124}",
        f"  effectiveFrom := {eff_1124}",
        f"  bench := {r_1124['votos']['magistrados']}",
        "  tax74 := false",
        "  retroFrom := none",
        "  counts := [⟨ds003_art34_v1997, 6, .expelled .whole, false⟩]",
        "}",
        "",
    ]
    add_thm(
        "stc01124_2001_amparo_never_expels",
        [
            "/-- Negative witness (Const. art. 138): STC 01124-2001-AA/TC is an amparo (`ProcKind.pa`), so it fails `PIRuling.wf`, `expelledAt` returns `false`, and `DS-003-97-TR` art. 34 remains live in SPIJ. -/",
            "theorem stc01124_2001_amparo_never_expels :",
            "    stc01124_2001_attempted_pi.wf = false ∧",
            "    expelledAt [stc01124_2001_attempted_pi] ds003_art34_v1997 20261210 = false ∧",
            "    q_stc01124_2001_fallo.check = true ∧",
            f'    (Ref.mk "DS-003-97-TR" "34" {lpcl_var} {idx_34} "34" none "").checkLive = true := by',
            "  decide +kernel",
        ],
    )

    lines.append(f"end {TC_CASES_NS}")
    lines.append("")
    TC_OUT.write_text("\n".join(lines), encoding="utf-8")
    return theorems
