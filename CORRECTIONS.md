# Corrections and Audit Log

Public ledger of modeling, citation, and data corrections applied across
releases of `leyes-pe`. Every entry records what was wrong, how it was caught,
and what regression test or kernel invariant prevents recurrence.

## 2026-12-14 (post-`v0.5.0` lettered-article segmentation)

1. **Two articles read under the number of their neighbour (`DL-295`, `H682684`;
   `RM-010-93-JUS`, `H682685`):** SPIJ types the designator letter of two
   incorporated articles after a space instead of a dash (`Artículo 659 F.-` in
   the Código Civil, `Artículo 647 A.-` in the TUO del Código Procesal Civil).
   `ART_HDR_RE` in `py/parse_spij.py` accepted a suffix only after a dash, so
   both were read as a second article `659` and a second article `647`. The
   dataset had no `659-F` or `647-A`, and `py/checks.py` reported each pair as
   a `duplicateArt` finding (`F_81ca1846bc`, `F_34261e22ba`) that the laws do
   not have. Caught by a downstream index keyed by norm and article, where the
   second row replaced the first. The heading pattern now takes a single
   capital letter after a space as part of the designation when `.-` follows:
   the two articles become `659-F` and `647-A`, both findings disappear
   (122 to 120 automatic findings; 439 to 435 theorems) and the article totals
   do not change. A numbered note that names the article it is about
   (`(2) Artículo 303-A) modificado por ...`, in the second SPIJ document of
   the Código Penal) is now read as an editorial note, not as the heading of
   article 303. No other norm changes. Regression test:
   `py/test_parse_spij.py`.

## 2026-12-13 (post-`v0.5.0` Código Procesal Penal segmentation)

1. **Three Título Preliminar articles merged into `TP-V` (`DL-957`, `H682695`):**
   SPIJ prints the headings of Arts. VI, VII and VIII of the Título Preliminar
   with a lowercase `l` in place of `I` (`Artículo Vl.`, `Vll.`, `Vlll.`).
   `py/parse_spij.py` uppercased the numeral to `VL...`, rejected it as an
   invalid Roman number and left the three articles inside the text of `TP-V`,
   so the lint index and the open dataset had no entry for `TP-VI`, `TP-VII`
   or `TP-VIII`. Caught by checking the coverage of the code in a downstream
   index against the raw SPIJ HTML. `normalize_art_num` now reads a lowercase
   `l` as `I`: `DL-957` goes from 595 to 598 articles (corpus 11,029 to 11,032;
   in force 10,388 to 10,391) and no other norm changes. The 445 reference
   endpoints that point into `DL-957` shift three positions in `PeLaw.Refs.*`
   (still 2,817 live + 31 broken). Regression test: `py/test_parse_spij.py`.

## 2026-12-13 (`v0.4.0` post-release Ley MAPE verification)

1. **`#06` (`PL_MAPE_3`, Art. 13.6 y 13.8 vs. Art. 17.8):** A second 2-family
   review (`Opus 5.5` and `Fable 5.2`) of the full Texto Sustitutorio (`417929`)
   and Autógrafa (`417936`) confirmed that the Senate also resolved the
   competence clash between Arts. 13.6/13.8 and Art. 17.8 (moving contract
   facilitation from `gobierno regional` to `MINEM`). Added `secondary_bill_quote`
   for Art. 13.6 to `data/congreso_collisions.json` and transitioned `#06` from
   `aprobado_con_error` to `corregido_verificado` (append-only history).

## 2026-12-13 (`v0.4.0` pre-release audit)

Independent 2-family read-only review (`GPT-6.2 Sol` and `Claude Opus 5.5`) of
the `v0.4.0` Tribunal Constitucional layer before release caught and fixed six
substantive issues:

1. **False TC target on Constitution Art. 206 (`00019-2021-PI/TC`):** Draft
   `data/tc_rulings.json` mapped `00019-2021-PI/TC` to `CON-1993` Art. 206 (the
   constitutional control parameter) instead of the expelled norms
   (`RL 021-2020-2021-CR` and Laws `31280`, `31304`, `31305`). Fixed to two
   out-of-catalog dispositions (`norma_id: null`), with regression tests in
   `py/test_tc.py` and `py/test_lint_cli.py` asserting zero TC alerts on
   `CON-1993:206`.
2. **Whole-article invalidation on phrase expulsion (`PeLaw.TC`):** Draft
   `expelsUnit` treated `.expelled (.phrase _)` identically to `.expelled .whole`,
   making `liveAt` return `false` for all of `LEY-27785` Arts. 11 and 46 under
   `STC 00026-2021-PI/TC`. Split into `expelsUnitWhole` (used by `liveAt` and
   `defeatsTC`) and `hasExpelledPhraseAt`, with theorem
   `phrase_expulsion_keeps_unit_live` and `r.wf` guards inside evaluators.
3. **Unchecked SPIJ vs. TC phrase link (`TCEvidence`):** Added `checkSplit`
   witness fields proving inside Lean that the expelled phrase printed by SPIJ
   is a literal substring of the TC ruling quote, plus negative mutant
   `neg_spij_mismatched_phrase`.
4. **Precedent granularity and quorum metadata (`03741-2004-PA`, `06681-2013-PA`,
   post-2021 precedents):** Split `03741-2004-PA/TC` into f.j. 50 (overruled by
   `04293-2012-PA/TC`) and f.j. 41 (still binding); reclassified
   `06681-2013-PA/TC` as `NodeKind.clarifyingDecision`; corrected
   `00020-2015-PI/TC` votes from `5/6` to `6/7`; marked 6 post-2021 catalog
   precedents lacking verified vote counts with `quorum_verificado: false`;
   eliminated hardcoded dates/votes in `py/tc/lean_gen.py`.
5. **Gate binding and ASCII digit parity:** Bound human reviews in
   `data/tc_reviews.json` to `fallo_sha256`, required exact next-day effect when
   `diferido == "ninguno"`, required `tax74_cita` for Art. 74 retroactivity,
   required a primary expulsion alongside `conexidad`, and aligned Python/JS
   expediente regexes to ASCII `[0-9]`.
6. **Accumulated citation fix from `v0.3.0` (`STC 00020-2005-PI/TC`):** Verified
   against the official `tc.gob.pe` PDF that the regional-ordinance competence
   ruling is accumulated **`STC 00020-2005-PI/TC y 00021-2005-PI/TC`**. Updated
   citations in `README.md`, `py/build_web.py`, and backed it formally in
   `PeLaw.TCCases`.

## 2026-12-10 (`v0.1.0` to `v0.3.0`)

1. **Incomplete official SPIJ Criminal Code (`DL-635`, `H682692`):** The
   official SPIJ endpoint returned a partial document for `DL-635`, producing
   `43` automatic Lean signals (`32` numbering + `11` missing-article
   references). Rather than silently dropping them from Lean or publishing them
   as legislative errors, all `43` are retained in `data/findings.json` and
   marked `retenido` in `web/data.json` (`0` false positives published). Full
   recovery of `DL-635` is scheduled for `v0.5.0`.
2. **SPDX License and root `lean-toolchain` detection:** Moved the Peruvian
   statutory public-domain note out of `LICENSE` into `NOTICE` so automated
   scanners recognize standard `MIT` instead of `NOASSERTION`, and mirrored
   `lean/lean-toolchain` at the repository root (`lean-toolchain`).
