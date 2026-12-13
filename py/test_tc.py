#!/usr/bin/env python3
"""Unit and contract tests for `py/tc/` (IDs, calendar, 9-trap gate, precedent graph, catalog)."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))

from tc.fetch import verify_catalog  # noqa: E402
from tc.gate import evaluate_ruling, publishable, validate_precedent_graph  # noqa: E402
from tc.ids import (  # noqa: E402
    canonical_exp_id,
    format_exp_cita,
    is_allowed_host,
    next_day,
    parse_iso_yyyymmdd,
    valid_date,
)

SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_AUTO = "c" * 64


def _base_fixture() -> tuple[dict, dict, dict, str]:
    cat_entry = {
        "id": "00020-2015-PI",
        "acumulados": [],
        "docs": [
            {
                "kind": "sentencia",
                "url": "https://tc.gob.pe/jurisprudencia/2019/00020-2015-AI.pdf",
                "sha256": SHA_A,
                "text_method": "pdftotext",
            }
        ],
    }
    ruling = {
        "id": "00020-2015-PI",
        "sentencia_sha256": SHA_A,
        "votos": {"conformes": 5, "magistrados": 6, "fuente": "firmas"},
        "publicacion": {
            "el_peruano": "2019-04-26",
            "efecto_desde": "2019-04-27",
            "tax74": False,
            "diferido": "ninguno",
        },
        "disposiciones": [
            {
                "n": 1,
                "sentido": "fundada_en_parte",
                "efecto": "expulsa_articulo",
                "votos_conformes": 5,
                "objetivo": {"norma_id": "LEY-27785", "articulo": "46"},
                "version_objetivo": {"since": "2010-12-07"},
                "concordancia_spij": "nota_y_texto_limpio",
                "cita_fallo": "declarar FUNDADA EN PARTE la demanda; INCONSTITUCIONAL el artículo 46",
            }
        ],
    }
    review = {
        "ruling_id": "00020-2015-PI",
        "sentencia_sha256": SHA_A,
        "reviewer": "railly",
        "reviewer_role": "editor",
        "reviewed": "2026-12-12",
        "verdict": "confirmado",
        "checks": {
            "votos": True,
            "publicacion": True,
            "diferido": True,
            "alcance": True,
            "version_objetivo": True,
            "posteriores": True,
        },
        "posteriores_revisados": [],
        "transcripcion_manual": False,
        "nota": "Verificado contra El Peruano.",
    }
    fallo_txt = "III. FALLO\nHA RESUELTO\n1. declarar FUNDADA EN PARTE la demanda; INCONSTITUCIONAL el artículo 46.\n"
    return cat_entry, ruling, review, fallo_txt


class TestIdsAndCalendar(unittest.TestCase):
    def test_canonical_exp_id_26_cases(self) -> None:
        valid_cases = [
            ("20-2005-PI", ("00020-2005-PI", "PI")),
            ("0020-2005-PI/TC", ("00020-2005-PI", "PI")),
            ("00020-2005-AI", ("00020-2005-PI", "AI")),
            ("STC 00020-2015-PI/TC", ("00020-2015-PI", "PI")),
            ("Exp. N.° 26-2021-PI/TC", ("00026-2021-PI", "PI")),
            ("Expediente 0025-2013-PI-TC", ("00025-2013-PI", "PI")),
            ("3741-2004-AA/TC", ("03741-2004-PA", "AA")),
            ("04293-2012-PA/TC", ("04293-2012-PA", "PA")),
            ("01124-2001-AA", ("01124-2001-PA", "AA")),
            ("03525-2021-PA", ("03525-2021-PA", "PA")),
            ("5057-2013-AA/TC", ("05057-2013-PA", "AA")),
            ("6681-2013-PA/TC", ("06681-2013-PA", "PA")),
            ("1-2010-CC/TC", ("00001-2010-PCC", "CC")),
            ("00002-2023-PCC/TC", ("00002-2023-PCC", "PCC")),
            ("3324-2021-HC/TC", ("03324-2021-PHC", "HC")),
            ("03324-2021-PHC/TC", ("03324-2021-PHC", "PHC")),
            ("168-2005-PC/TC", ("00168-2005-PC", "PC")),
            ("00168-2005-AC/TC", ("00168-2005-PC", "AC")),
            ("2579-2003-HD/TC", ("02579-2003-PHD", "HD")),
            ("02579-2003-PHD/TC", ("02579-2003-PHD", "PHD")),
            ("5-1996-I/TC", ("00005-1996-PI", "I")),
            ("00013-2010-ai/tc", ("00013-2010-PI", "AI")),
            ("00030-2021-pi", ("00030-2021-PI", "PI")),
            ("  00019-2021-PI / TC  ", ("00019-2021-PI", "PI")),
            ("00001-2024-Q/TC", ("00001-2024-Q", "Q")),
            ("00023-2014-PI/TC", ("00023-2014-PI", "PI")),
        ]
        for raw, expected in valid_cases:
            with self.subTest(raw=raw):
                self.assertEqual(canonical_exp_id(raw), expected)

    def test_invalid_exp_ids(self) -> None:
        for bad in ("", "00000-2020-PI", "123-1990-PI", "123456-2020-PI", "LEY-32069", "20-2020-XX"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    canonical_exp_id(bad)

    def test_format_exp_cita(self) -> None:
        self.assertEqual(format_exp_cita("00020-2015-PI"), "STC 00020-2015-PI/TC")
        self.assertEqual(
            format_exp_cita("00020-2005-PI", ["00021-2005-PI"]),
            "STC 00020-2005-PI/TC y 00021-2005-PI/TC (acumulados)",
        )
        self.assertEqual(
            format_exp_cita("00019-2021-PI", ["00021-2021-PI", "00022-2021-PI"]),
            "STC 00019-2021-PI/TC, 00021-2021-PI/TC y 00022-2021-PI/TC (acumulados)",
        )

    def test_calendar_math(self) -> None:
        self.assertTrue(valid_date(20200229))
        self.assertFalse(valid_date(20190229))
        self.assertFalse(valid_date(20241301))
        self.assertFalse(valid_date(20240431))
        self.assertEqual(next_day(20191231), 20200101)
        self.assertEqual(next_day(20200228), 20200229)
        self.assertEqual(next_day(20190228), 20190301)
        self.assertEqual(next_day(20240801), 20240802)
        self.assertEqual(parse_iso_yyyymmdd("2024-08-01"), 20240801)

    def test_host_allowlist(self) -> None:
        self.assertTrue(is_allowed_host("https://tc.gob.pe/jurisprudencia/2024/00026-2021-AI.pdf"))
        self.assertTrue(is_allowed_host("https://www.tc.gob.pe/jurisprudencia/2014/04293-2012-AA.html"))
        self.assertTrue(is_allowed_host("https://diariooficial.elperuano.pe/Normas"))
        self.assertFalse(is_allowed_host("http://tc.gob.pe/jurisprudencia/2024/00026-2021-AI.pdf"))
        self.assertFalse(is_allowed_host("https://evil.example.com/tc.pdf"))
        self.assertFalse(is_allowed_host("https://tc.gob.pe.evil.com/a.pdf"))


class TestNineTrapGate(unittest.TestCase):
    def test_clean_fixture_passes(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertTrue(ok, reasons)

    def test_empty_reviews_publishes_zero(self) -> None:
        cat, rul, _, txt = _base_fixture()
        res = publishable({"entries": [cat]}, {"rulings": [rul]}, {"reviews": []}, texts={rul["id"]: txt})
        self.assertEqual(len(res["published"]), 0)
        self.assertEqual(len(res["rejected"]), 1)

    def test_trap1_four_votes_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["votos"]["conformes"] = 4
        rul["disposiciones"][0]["votos_conformes"] = 4
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("5" in r for r in reasons))

    def test_trap1_non_pi_expulsion_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        cat["id"] = rul["id"] = rev["ruling_id"] = "01124-2001-PA"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("non-PI" in r for r in reasons))

    def test_trap1_votes_exceed_bench_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["votos"] = {"conformes": 7, "magistrados": 6}
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_trap2_same_day_effect_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["publicacion"]["efecto_desde"] = "2019-04-26"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("next day" in r for r in reasons))

    def test_trap2_tax74_allows_retroactive_effect(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["publicacion"]["tax74"] = True
        rul["publicacion"]["tax74_cita"] = "Resolutivo 2 fija efectos retroactivos bajo Const. art. 74."
        rul["publicacion"]["efecto_desde"] = "2019-04-26"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertTrue(ok, reasons)

    def test_trap2_tax74_without_cita_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["publicacion"]["tax74"] = True
        rul["publicacion"]["efecto_desde"] = "2019-04-26"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("tax74_cita" in r for r in reasons))

    def test_trap2_later_date_with_diferido_ninguno_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["publicacion"]["efecto_desde"] = "2019-05-01"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("diferido='ninguno'" in r for r in reasons))

    def test_trap3_stale_fallo_sha_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        cat["fallo_sha256"] = SHA_A
        rev["fallo_sha256"] = SHA_B
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("fallo_sha256" in r for r in reasons))

    def test_trap4_expulsa_frase_missing_from_cita_fallo_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["efecto"] = "expulsa_frase"
        rul["disposiciones"][0]["objetivo"]["frase"] = "frase que no aparece en cita"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("objetivo.frase" in r for r in reasons))

    def test_trap5_missing_version_since_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["version_objetivo"] = {}
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("version_objetivo.since" in r for r in reasons))

    def test_trap6_post2021_votes_none_without_flag_rejected(self) -> None:
        doc = {
            "precedents": [
                {"id": "01301-2023-PA", "pub_date": "2024-06-25", "status": "vigente", "votes": None},
            ],
            "edges": [],
        }
        errs = validate_precedent_graph(doc)
        self.assertTrue(any("quorum_verificado=false" in e for e in errs))

    def test_conexidad_without_primary_expulsion_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["conexidad"] = True
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("conexidad" in r for r in reasons))

    def test_con1993_art206_not_marked_expelled_in_web_tc_index(self) -> None:
        tc_web = json.loads((ROOT / "web" / "tc.json").read_text(encoding="utf-8")) if (ROOT / "web" / "tc.json").is_file() else {}
        if tc_web:
            self.assertNotIn("CON-1993:206", tc_web.get("byNormArt", {}))

    def test_trap2_missing_el_peruano_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["publicacion"]["el_peruano"] = None
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_trap3_null_diferido_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["publicacion"]["diferido"] = None
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_trap3_exhortar_cue_without_nota_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        txt += "2. EXHORTAR al Congreso a legislar.\n"
        rev["nota"] = ""
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("nota" in r for r in reasons))

    def test_trap4_invalid_efecto_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["efecto"] = "deroga_todo"
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_trap4_fundada_inside_infundada_substring_trap(self) -> None:
        cat, rul, rev, _ = _base_fixture()
        rul["disposiciones"][0]["cita_fallo"] = "declarar INFUNDADA la demanda"
        txt = "HA RESUELTO\n1. declarar INFUNDADA la demanda.\n"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("substring trap" in r for r in reasons))

    def test_trap5_later_version_cannot_be_expelled_by_older_ruling(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["version_objetivo"]["since"] = "2021-07-20"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("after ruling publication" in r for r in reasons))

    def test_trap6_precedent_graph_rejects_reversed_edge(self) -> None:
        doc = {
            "precedents": [
                {"id": "03741-2004-PA", "pub_date": "2006-11-06", "status": "dejado_sin_efecto"},
                {"id": "04293-2012-PA", "pub_date": "2014-07-03", "status": "vigente"},
            ],
            "edges": [{"kind": "overrules", "newer": "03741-2004-PA", "older": "04293-2012-PA"}],
        }
        errs = validate_precedent_graph(doc)
        self.assertTrue(any("strictly newer" in e for e in errs))

    def test_trap6_precedent_graph_rejects_overruled_still_vigente(self) -> None:
        doc = {
            "precedents": [
                {"id": "03361-2004-PA", "pub_date": "2005-12-16", "status": "vigente", "partial_overrule": False},
                {"id": "01412-2007-PA", "pub_date": "2009-04-07", "status": "vigente"},
            ],
            "edges": [{"kind": "overrules", "newer": "01412-2007-PA", "older": "03361-2004-PA"}],
        }
        errs = validate_precedent_graph(doc)
        self.assertTrue(any("still marked vigente" in e for e in errs))

    def test_trap6_post2021_precedent_below_5_votes_rejected(self) -> None:
        doc = {
            "precedents": [
                {"id": "03525-2021-PA", "pub_date": "2023-02-07", "status": "vigente", "votes": 4},
            ],
            "edges": [],
        }
        errs = validate_precedent_graph(doc)
        self.assertTrue(any("Ley 31307" in e for e in errs))

    def test_trap7_unreviewed_subsequent_auto_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        cat["docs"].append({"kind": "aclaracion", "url": "https://tc.gob.pe/a.pdf", "sha256": SHA_AUTO})
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("subsequent TC autos" in r for r in reasons))
        rev["posteriores_revisados"].append(SHA_AUTO)
        ok2, reasons2 = evaluate_ruling(rul, cat, rev, txt)
        self.assertTrue(ok2, reasons2)

    def test_trap8_ocr_without_manual_flag_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        cat["docs"][0]["text_method"] = "ocr"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("OCR" in r for r in reasons))

    def test_trap9_sin_nota_requires_abogado(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["concordancia_spij"] = "sin_nota"
        ok, reasons = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)
        self.assertTrue(any("abogado" in r for r in reasons))
        rev["reviewer_role"] = "abogado"
        ok2, reasons2 = evaluate_ruling(rul, cat, rev, txt)
        self.assertTrue(ok2, reasons2)

    def test_sha_mismatch_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rev["sentencia_sha256"] = SHA_B
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_missing_fallo_marker_rejected(self) -> None:
        cat, rul, rev, _ = _base_fixture()
        ok, _ = evaluate_ruling(rul, cat, rev, "Solo fundamentos sin parte resolutiva.")
        self.assertFalse(ok)

    def test_incomplete_review_checks_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rev["checks"]["votos"] = False
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_quote_not_in_fallo_rejected(self) -> None:
        cat, rul, rev, txt = _base_fixture()
        rul["disposiciones"][0]["cita_fallo"] = "frase inventada que no existe"
        ok, _ = evaluate_ruling(rul, cat, rev, txt)
        self.assertFalse(ok)

    def test_live_repo_tc_artifacts_pass(self) -> None:
        self.assertEqual(verify_catalog(), [])
        cat = json.loads((ROOT / "data" / "tc_catalog.json").read_text(encoding="utf-8"))
        rul = json.loads((ROOT / "data" / "tc_rulings.json").read_text(encoding="utf-8"))
        rev = json.loads((ROOT / "data" / "tc_reviews.json").read_text(encoding="utf-8"))
        prec = json.loads((ROOT / "catalog" / "tc_precedents.json").read_text(encoding="utf-8"))
        res = publishable(cat, rul, rev, prec)
        self.assertEqual(res["rejected"], [])
        self.assertEqual(res["precedent_errors"], [])
        self.assertGreaterEqual(len(res["published"]), 12)


if __name__ == "__main__":
    unittest.main(verbosity=2)
