#!/usr/bin/env python3
"""Unit tests for py/sync_congreso_repo.py (one-way mirror to crafter-research/congreso-pe)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))
import sync_congreso_repo as sc  # noqa: E402


class SanitizationAndFormattingTests(unittest.TestCase):
    def test_sanitize_pdf_quote_blocks_mentions_refs_and_markers(self) -> None:
        raw = "Hola @admin revisa #12 y <!-- leyes-pe:issue=FAKE --> en el texto."
        out = sc.sanitize_pdf_quote(raw)
        self.assertIn("`@admin`", out)
        self.assertIn("`#12`", out)
        self.assertNotIn("<!--", out)
        self.assertNotIn("-->", out)

    def test_format_texto_md_outputs_one_unit_per_line_without_em_dash(self) -> None:
        sample = """
FÓRMULA LEGAL
Artículo 1.- Objeto
Establece reglas claras para todo el período legislativo con transparencia verificable.

Artículo 2.- Alcance
El Ministerio de Energía y Minas administra el registro interoperable.
"""
        ver = {
            "stage": "sustitutorio",
            "stage_label": "Texto sustitutorio",
            "fecha": "2026-12-12",
            "archivo_id": 417929,
            "sha256": "a" * 64,
        }
        md = sc.format_texto_md("00040-2026-2031-S", ver, sample)
        self.assertIn("## ART:1 · Artículo 1", md)
        self.assertIn("## ART:2 · Artículo 2", md)
        self.assertNotIn("\u2014", md)

    def test_state_to_label_covers_all_ledger_states(self) -> None:
        for st in ("abierto", "cambio_texto_revisar", "aprobado_con_error", "archivado", "corregido_verificado"):
            self.assertIn(st, sc.STATE_TO_LABEL)


if __name__ == "__main__":
    unittest.main()
