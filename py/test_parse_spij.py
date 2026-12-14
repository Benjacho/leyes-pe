#!/usr/bin/env python3
"""Regression tests for article-heading recognition in py/parse_spij.py (no SPIJ corpus needed)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))
import parse_spij as ps  # noqa: E402


class RomanHeadingTests(unittest.TestCase):
    def test_lowercase_l_is_read_as_roman_i(self) -> None:
        """SPIJ H682695 (Código Procesal Penal) prints Título Preliminar VI-VIII as `Vl`, `Vll`, `Vlll`."""
        cases = {
            "Artículo Vl. Legalidad de las medidas limitativas de derechos.- Las medidas": "TP-VI",
            "Artículo Vll. Vigencia e interpretación de la Ley procesal penal:": "TP-VII",
            "Artículo Vlll. Legitimidad de la prueba:": "TP-VIII",
        }
        for heading, expected in cases.items():
            with self.subTest(heading=heading):
                self.assertEqual(ps.heading_num(heading), expected)

    def test_well_formed_roman_headings_are_unchanged(self) -> None:
        cases = {
            "Artículo I. Justicia Penal.-": "TP-I",
            "Artículo V. Competencia judicial.-": "TP-V",
            "Artículo IX. Derecho de Defensa:": "TP-IX",
            "Artículo X. Prevalencia de las normas de este Título.-": "TP-X",
        }
        for heading, expected in cases.items():
            with self.subTest(heading=heading):
                self.assertEqual(ps.heading_num(heading), expected)

    def test_out_of_range_numerals_stay_rejected(self) -> None:
        for heading in ("Artículo XL. Texto", "Artículo L. Texto", "Artículo XXl. Texto", "Artículo Civil. Texto"):
            with self.subTest(heading=heading):
                self.assertIsNone(ps.heading_num(heading))

    def test_arabic_headings_are_unchanged(self) -> None:
        self.assertEqual(ps.heading_num("Artículo 268-A.- Prisión preventiva"), "268-A")
        self.assertEqual(ps.heading_num("Artículo 566 Ejecución de las penas.-"), "566")


class LetterDesignationTests(unittest.TestCase):
    def test_letter_after_a_space_is_part_of_the_designation(self) -> None:
        """SPIJ H1373649 (Código Penal, arts. 201-452) prints article 401-A as `Artículo 401 A.-`."""
        self.assertEqual(ps.heading_num("Artículo 401 A.- En todo caso, los donativos, dádivas o presentes"), "401-A")

    def test_an_epigraph_is_not_a_designation(self) -> None:
        cases = {
            "Artículo 401. Enriquecimiento ilícito": "401",
            "Artículo 12 Objeto de la Ley": "12",
            "Artículo 5 A la entrada en vigencia": "5",
            "Artículo 401-B.- Los bienes decomisados": "401-B",
        }
        for heading, expected in cases.items():
            with self.subTest(heading=heading):
                self.assertEqual(ps.heading_num(heading), expected)

    def test_a_note_about_a_lettered_article_is_editorial(self) -> None:
        """`(2) Artículo 303-A) modificado por ...` was read as the heading of article 303."""
        note = "(2) Artículo 303-A) modificado por el Artículo 2 de la Ley N° 28950, publicada el 16 enero 2007, cuyo texto es el siguiente:"
        self.assertTrue(ps.EDITORIAL_RE.match(note))
        self.assertTrue(ps.MOD_FOLLOWS_RE.match(note))
        self.assertFalse(ps.EDITORIAL_RE.match("Artículo 303.- Pena de expulsión"))


if __name__ == "__main__":
    unittest.main()
