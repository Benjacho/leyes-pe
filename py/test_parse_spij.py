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


if __name__ == "__main__":
    unittest.main()
