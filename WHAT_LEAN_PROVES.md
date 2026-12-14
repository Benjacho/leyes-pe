# What Lean Proves (and What It Does Not)

`leyes-pe` separates machine-checked kernel proofs from parser extraction,
LLM-assisted legal reading, and human judicial interpretation. No theorem in
this repository is legal advice.

## Epistemic Boundary (Bommarito L0 to L4)

| Level | Scope in `leyes-pe` | Checked by | Artifact |
| --- | --- | --- | --- |
| L0 Official provenance | Snapshot SHA-256 pinning of 85 SPIJ norms (2026-12-10), 12 official `tc.gob.pe` PDFs/HTMLs, and SPLey bill PDFs | Python SHA-256 verifiers (`fetch_spij.py`, `py/tc/fetch.py --check`, `congreso_ci.py`) | `data/manifest.json`, `data/tc_catalog.json`, `data/congreso_issues.json` |
| L1 Structure and cross-references | 11,032 articles (10,391 in force, 641 repealed), 2,848 in-catalog cross-references (2,817 proved live + 31 broken), 122 automatic structural/textual faults with `Evidence` | Core Lean 4 kernel (`decide +kernel`, zero Mathlib, `0 sorry`, `0 native_decide`) | `lean/PeLaw/Kernel.lean`, `Data/`, `Refs/`, `Faults/` |
| L2 Typed quantities, dates and quorums | UIT penalty bands (`LEY-32069` Arts. 89.2 and 89.3, `DS-016-2024-JUS` Art. 130.2 vs `LEY-29733` Art. 40, `PL 00721`), `YYYYMMDD` calendar math (`nextDay`, `validDate`), 5-of-7 Constitutional Court quorum (LOTC Art. 5; Ley 31307 Art. VI TP) | Core Lean 4 kernel (`omega` + `decide +kernel`) + verbatim SPIJ/TC substring witnesses (`VerbatimQuote.check_sound`, `TCEvidence.check`) | `lean/PeLaw/Logic.lean`, `Hierarchy.lean`, `TC.lean`, `TCCases.lean` |
| L3 Executable conflict and validity rules | 4-tier Peruvian norm hierarchy + national/regional competence boundary (`defeats`), TC whole vs. partial phrase expulsion (`expelsUnitWhole`, `hasExpelledPhraseAt`, `liveAt`, `defeatsTC`), no revival of repealed norms (`no_revival`), and acyclic precedent graph (`PrecGraph.bindingAt`) | Core Lean 4 kernel (`439/439` theorems audited by `py/audit_axioms.py`; `9` positive + `14` negative mutations in `py/mutate_test.py`) + live Python vs. browser JS differential parity (`py/test_lint_cli.py`) | `lean/PeLaw/Hierarchy.lean`, `HierarchyCases.lean`, `TC.lean`, `TCCases.lean`, `py/lint.py`, `web/lint.js` |
| L4 Legal judgment and open texture | Judicial discretion, constitutional proportionality, implied repeal, TC non-binding doctrine (`doctrina jurisprudencial`), unconstitutional state of affairs (`ECI`), and factual adjudication | Explicitly excluded from Lean 4 proofs | Out of scope (human courts and legal review only) |

## What the Lean 4 Kernel Guarantees

1. **No trusted computation shortcuts:** `py/audit_axioms.py` scans all `439`
   theorems and `1,020` definitions across the compiled `PeLaw` environment and
   rejects `sorry`, `native_decide` (`Lean.ofReduceBool`), custom axioms, or
   unlocated theorems. Only standard Lean axioms (`Classical.choice`,
   `Quot.sound`, `propext`) appear.
2. **Non-vacuous specifications:** `py/mutate_test.py` proves `9` positive
   scenarios and mutates `14` negative controls (including 4-vote TC expulsions,
   same-day TC effect, reversed precedent overrules, mismatched SPIJ vs. TC
   phrases, and an amparo promoted to PI). Every mutant must be rejected by the
   Lean kernel inside the exact target theorem line range.
3. **Verbatim source anchoring:** `VerbatimQuote` and `TCEvidence` prove inside
   Lean that cited statutory and TC phrases occur verbatim inside chunked
   excerpts; `py/gen_lean.py` derives those chunks deterministically from the
   SHA-256-pinned SPIJ and `tc.gob.pe` artifacts.

## What Remains Outside the Lean Kernel (Trusted Code Base and Review)

1. **DOM/PDF extraction and parsing (`py/parse_spij.py`, `py/extract_refs.py`,
   `py/tc/fetch.py`):** Lean checks the parsed representation, not the raw HTML
   or PDF bytes directly. Parsing defects can create false positives; for that
   reason, `43` automatic Lean signals caused by an incomplete official SPIJ
   document for the Criminal Code (`DL-635`, `H682692`) are explicitly held back
   (`retenido`) rather than published as statutory defects.
2. **No automatic OCR in Lean:** Scanned historical TC PDFs without a reliable
   native text layer are blocked from automatic Lean witnesses by `py/tc/gate.py`
   unless explicitly marked as manual transcription with page proof.
3. **Human review gate (`data/tc_reviews.json`, `data/congreso_issue_reviews.json`):**
   Automated scripts never publish a TC ruling or close a Congress collision
   issue on their own. With empty `reviews`, `py/tc/gate.py` publishes `0` TC
   rulings.
4. **LLM-assisted deep reads (`14` SPIJ findings, `17` Congress collisions):**
   Labeled separately from automatic Lean proofs (`lectura profunda`, 3 model
   families), verified word-for-word against official SPIJ/SPLey quotes, and
   formalized in `PeLaw.Logic` / `PeLaw.HierarchyCases` only where the conflict
   reduces to arithmetic or hierarchy rules.
5. **Partial catalog disclosure:** `85` norms, `12` verified TC rulings, and
   `57` cataloged binding precedents are a curated subset of Peruvian law. Any
   absence from the CLI or web outputs means "not in the curated catalog", never
   "no statute or ruling exists".
