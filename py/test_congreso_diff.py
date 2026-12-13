#!/usr/bin/env python3
"""Contract and regression tests for py/congreso_diff.py (v0.5.0 zero-LLM diffs)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))
import congreso_diff as cd  # noqa: E402
import congreso_issues as ci  # noqa: E402


class SegmentAndNormalizeTests(unittest.TestCase):
    def test_composite_keys_avoid_duplicate_primera_across_sections(self) -> None:
        """Opus trap #4: PRIMERA in DCF, DCT, DCM, and DCD must never collide."""
        sample = """
FÓRMULA LEGAL
Artículo 1.- Objeto
Establece reglas de ejemplo.

DISPOSICIONES COMPLEMENTARIAS FINALES
PRIMERA. Seguimiento
El MINEM informa cada semestre.

DISPOSICIONES COMPLEMENTARIAS TRANSITORIAS
PRIMERA. Adecuación
El plazo inicia el 1 de enero de 2027.

DISPOSICIONES COMPLEMENTARIAS MODIFICATORIAS
PRIMERA. Modificación
Se modifica el artículo 19 de la Ley 27651.

DISPOSICIONES COMPLEMENTARIAS DEROGATORIAS
ÚNICA. Derogatoria
Se deroga el Decreto Legislativo 1351.
"""
        f = cd.extract_formula_legal(sample, "sustitutorio")
        units = cd.segment_formula_units(f)
        ids = [u["id"] for u in units]
        self.assertIn("ART:1", ids)
        self.assertIn("DCF:PRIMERA", ids)
        self.assertIn("DCT:PRIMERA", ids)
        self.assertIn("DCM:PRIMERA", ids)
        self.assertIn("DCD:UNICA", ids)
        self.assertEqual(len(ids), len(set(ids)))

    def test_short_spanish_words_on_own_lines_are_preserved(self) -> None:
        """pdftotext often splits 'el', 'de', 'una' onto solo lines; never drop them."""
        raw = "13.9\n\nCuando\n\nel\n\ntitular\n\nde\n\nuna\n\nconcesión minera.\n3\nPágina 4\n"
        cleaned = cd.clean_pdf_lines(raw)
        self.assertIn("Cuando", cleaned)
        self.assertIn("el", cleaned)
        self.assertIn("de", cleaned)
        self.assertIn("una", cleaned)
        self.assertNotIn("Página 4", cleaned)
        self.assertNotIn("\n3\n", f"\n{cleaned}\n")

    def test_cosmetic_normalization_ignores_zero_padded_dates_and_trailing_dots(self) -> None:
        """Opus trap #6: '01 de enero' vs '1 de enero' and '13.9.' vs '13.9'."""
        a = "13.9. Rige desde el 01 de enero de 2027 conforme a la Ley N° 27651."
        b = "13.9 Rige desde el 1 de enero de 2027 conforme a la Ley N.° 27651."
        _compact, _full, meaningful = cd.compute_word_ops(a, b)
        self.assertFalse(meaningful)


class WordDiffInvariantTests(unittest.TestCase):
    def test_apply_full_ops_reproduces_b_tokens(self) -> None:
        """Fable invariant: applying full_ops reproduces tokenized norm(B)."""
        a = "13.6 El productor puede solicitar al gobierno regional competente que facilite el contrato."
        b = "13.6 El productor puede solicitar al Ministerio de Energía y Minas (MINEM) que facilite el contrato."
        compact, full, meaningful = cd.compute_word_ops(a, b)
        self.assertTrue(meaningful)
        self.assertEqual(cd.apply_full_ops(full), cd.tokenize_words(cd.normalize_for_diff(b)))
        self.assertTrue(any(o[0] == "del" and "gobierno regional" in o[1] for o in compact))
        self.assertTrue(any(o[0] == "ins" and "MINEM" in o[1] for o in compact))

    def test_diff_a_a_is_empty(self) -> None:
        """Fable invariant: diff(A, A) reports zero modified/added/removed units."""
        doc = """
FÓRMULA LEGAL
Artículo 1.- Objeto
Texto suficientemente largo para superar el mínimo usable de caracteres de la fórmula legal operativa.
Artículo 2.- Alcance
El Ministerio de Energía y Minas supervisa la aplicación del presente régimen único durante todo el ejercicio fiscal y publica reportes semestrales con trazabilidad verificable en su portal institucional.
"""
        vd = cd.compute_version_diff(doc, doc)
        self.assertEqual(vd["quality"], "native")
        self.assertEqual(vd["units"], [])
        self.assertEqual(vd["stats"]["modified"], 0)
        self.assertEqual(vd["stats"]["added"], 0)
        self.assertEqual(vd["stats"]["removed"], 0)

    def test_ocr_never_claims_removed(self) -> None:
        """Opus trap #9: OCR truncation must tag 'ocr_unconfirmed', never 'removed'."""
        b = """
FÓRMULA LEGAL
Artículo 1.- Primera regla
El Ministerio de Energía y Minas ejerce la rectoría nacional y administra el registro único interoperable con trazabilidad completa en todo el territorio nacional, coordinando con las entidades competentes la supervisión, fiscalización, control ambiental y transparencia pública de todas las operaciones formales registradas.
"""
        a = b + """
Artículo 2.- Segunda regla
Las autorizaciones de explosivos se tramitan ante SUCAMEC en un plazo máximo de veintiocho días hábiles conforme al reglamento sectorial.
"""
        vd = cd.compute_version_diff(a, b, method_a="pdftotext", method_b="tesseract_8p")
        self.assertEqual(vd["quality"], "ocr")
        self.assertEqual(vd["stats"]["removed"], 0)
        self.assertEqual(vd["stats"]["ocr_unconfirmed"], 1)
        self.assertEqual(vd["units"][0]["op"], "ocr_unconfirmed")


class Mode1AndTrapsTests(unittest.TestCase):
    def test_internal_cross_reference_is_not_mistaken_for_amendment(self) -> None:
        """Opus trap #2: 'modificado por la Primera DCM de la presente ley' must NOT emit an amendment."""
        formula = (
            "Artículo 17.- Contratos. El titular responde conforme a lo establecido en el "
            "artículo 19 de la Ley 27651, modificado por la Primera Disposición Complementaria "
            "Modificatoria de la presente ley."
        )
        ams = cd.extract_spij_amendments(formula, {}, {})
        self.assertEqual(ams, [])

    def test_se_modifica_and_modificase_both_captured(self) -> None:
        """Opus trap #1: capture both 'Se modifica' and 'Modifícase' and honest missing-catalog note."""
        formula = (
            'PRIMERA. Se modifica el artículo 19 de la Ley N.° 27651 en los siguientes términos: '
            '"Artículo 19.- El titular no es responsable cuando suscriba contrato." '
            'SEGUNDA. Modifícase el artículo 50 de la Ley 27867 en los siguientes términos: '
            '"Artículo 50.- Funciones en materia de población actualizadas por ley."'
        )
        meta = {"LEY-27867": {"id": "LEY-27867", "short_name": "Ley Orgánica de Gobiernos Regionales"}}
        arts = {"LEY-27867": {"50": {"num": "50", "text": "Artículo 50.- Funciones en materia de población."}}}
        ams = cd.extract_spij_amendments(formula, meta, arts)
        by_id = {(a["norm_id"], a["article"]): a for a in ams}
        self.assertIn(("LEY-27651", "19"), by_id)
        self.assertFalse(by_id[("LEY-27651", "19")]["in_catalog"])
        self.assertIn("fuera del catálogo piloto", by_id[("LEY-27651", "19")]["note"].lower())
        self.assertIn(("LEY-27867", "50"), by_id)
        self.assertTrue(by_id[("LEY-27867", "50")]["in_catalog"])
        self.assertTrue(by_id[("LEY-27867", "50")]["ops"])

        # New article addition must never claim 'missing from catalog'
        add_formula = 'Incorpórase el artículo 48-A a la Ley 27972 en los siguientes términos: "Artículo 48-A.- Texto nuevo."'
        adds = cd.extract_spij_amendments(add_formula, {}, {})
        self.assertEqual(len(adds), 1)
        self.assertIn("artículo nuevo", adds[0]["note"].lower())


class TrackerCompatibilityTests(unittest.TestCase):
    def test_tesseract_ocr_is_treated_like_vision_ocr_for_issue_absences(self) -> None:
        """Fable check: tesseract_Np must remain inconclusive for absences in congreso_issues.py."""
        issue = {
            "no": 99, "id": "TEST_1", "pls": ["00040-2026-2031-S"],
            "state": ci.ABIERTO, "since": "2026-12-10", "pending_change": None,
            "pre_archive_state": None,
            "quotes": {"00040-2026-2031-S": ["La misma pena será aplicada al que realice actividad"]},
            "baseline": {"00040-2026-2031-S": {"archivo_id": "417518", "pdf_sha256": "a" * 64, "stage": "Proyecto de ley", "stage_rank": 1, "estado": "EN AGENDA"}},
            "history": [],
        }
        obs = {
            "00040-2026-2031-S": {
                "pl": "00040-2026-2031-S", "listed": True, "estado": "EN AGENDA", "ctp": 2,
                "fetch_ok": True, "pdf_ok": True, "archivo_id": "417936", "pdf_sha256": "b" * 64,
                "document_stage": "Autógrafa", "stage_rank": 4, "is_cover": False,
                "method": "tesseract_12p", "text": "FÓRMULA LEGAL " + ("texto distinto " * 300),
                "has_formula_marker": True, "error": None,
            }
        }
        updated, _ = ci.evaluate_issue(issue, obs, None, "2026-12-13")
        self.assertEqual(updated["state"], ci.ABIERTO)
        self.assertIsNone(updated["pending_change"])

    def test_no_advance_confirm_holds_pending_at_one(self) -> None:
        """Intraday detect runs with advance_confirm=False must not confirm 2/2 early."""
        issue = {
            "no": 99, "id": "TEST_2", "pls": ["00040-2026-2031-S"],
            "state": ci.ABIERTO, "since": "2026-12-10",
            "pending_change": {
                "pl": "00040-2026-2031-S", "archivo_id": "417929", "pdf_sha256": "c" * 64,
                "runs": 1, "first_seen": "2026-12-13", "verdict": ci.ABSENT, "ratio": 0.1,
            },
            "pre_archive_state": None,
            "quotes": {"00040-2026-2031-S": ["La misma pena será aplicada al que realice actividad"]},
            "baseline": {"00040-2026-2031-S": {"archivo_id": "417518", "pdf_sha256": "a" * 64, "stage": "Proyecto de ley", "stage_rank": 1, "estado": "EN AGENDA"}},
            "history": [],
        }
        obs = {
            "00040-2026-2031-S": {
                "pl": "00040-2026-2031-S", "listed": True, "estado": "EN AGENDA", "ctp": 2,
                "fetch_ok": True, "pdf_ok": True, "archivo_id": "417929", "pdf_sha256": "c" * 64,
                "document_stage": "Texto sustitutorio", "stage_rank": 3, "is_cover": False,
                "method": "pdftotext", "text": "FÓRMULA LEGAL " + ("texto completamente renovado " * 200),
                "has_formula_marker": True, "error": None,
            }
        }
        held, _ = ci.evaluate_issue(issue, obs, None, "2026-12-13", advance_confirm=False)
        self.assertEqual(held["state"], ci.ABIERTO)
        self.assertEqual(held["pending_change"]["runs"], 1)
        confirmed, _ = ci.evaluate_issue(held, obs, None, "2026-12-14", advance_confirm=True)
        self.assertEqual(confirmed["state"], ci.CAMBIO_TEXTO_REVISAR)


class CommittedArtifactsTests(unittest.TestCase):
    def test_committed_diffs_pass_offline_check_and_mape_has_verified_qa(self) -> None:
        self.assertEqual(cd.cmd_check(None), 0)
        idx = json.loads(cd.INDEX_OUT.read_text(encoding="utf-8"))
        self.assertGreaterEqual(idx["count"], 5)
        mape = json.loads((cd.DIFFS_DIR / "00040-2026-2031-s.json").read_text(encoding="utf-8"))
        self.assertEqual(len(mape["qa"]), 4)
        ids = {u["id"] for u in mape["version_diff"]["units"]}
        self.assertIn("ART:5.2", ids)
        self.assertIn("ART:13.6", ids)
        self.assertIn("ART:13.9", ids)
        self.assertIn("DCM:SEGUNDA", ids)


if __name__ == "__main__":
    unittest.main()
