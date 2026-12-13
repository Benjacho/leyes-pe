#!/usr/bin/env python3
"""Failure-matrix tests for the Congreso issue lifecycle (`py/congreso_issues.py`).

    python3 py/test_congreso_issues.py
"""

from __future__ import annotations

import copy
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))

import congreso_issues as ci

PL = "00040-2026-2031-S"
PL_A = "00019-2026-2031-CD"
PL_B = "00410-2026-2031-CD"
QUOTE = (
    "en virtud de un contrato de explotación o de cesión son los únicos responsables por los incumplimientos "
    "a la normativa ambiental y de seguridad y salud ocupacional que se deriven de sus actividades."
)
QUOTE_A = (
    "Impulsar políticas de apoyo directo a los centros poblados, asignando recursos presupuestarios para el "
    "fortalecimiento de las municipalidades de centros poblados"
)
QUOTE_B = (
    "Promover acciones orientadas a identificar y reducir las barreras sociales y económicas que limitan la "
    "participación de las mujeres en las actividades laborales y productivas"
)
FIXED = "son responsables, sin perjuicio de la responsabilidad solidaria prevista en el artículo 140 de la Ley 28611"
FROZEN_ORDER = [
    "PL_MAPE_4", "PL_MAPE_2", "PL_00040_1", "PL_MAPE_1", "PL_00040_2", "PL_MAPE_3", "PL_MED_1", "PL_00184_1",
    "PL_00721_1", "PL_00721_2", "PL_00721_3", "PL_00721_4", "PL_00077_1", "PL_00077_2", "PL_00006_1",
    "PL_00006_2", "PL_CROSS_LOGR60_I",
]
FILLER_SENTENCES = [
    "El Ministerio de Energía y Minas aprueba el reglamento técnico dentro de los noventa días calendario.",
    "La autoridad regional remite trimestralmente el padrón actualizado al órgano rector del sistema.",
    "Las cooperativas inscritas acreditan capacitación anual en primeros auxilios y manejo de explosivos.",
    "El registro electrónico es público, gratuito y se publica en el portal institucional correspondiente.",
    "Los gobiernos locales coordinan con la policía las inspecciones conjuntas en zonas de frontera.",
    "La presente disposición entra en vigor al día siguiente de su publicación en el diario oficial.",
    "El financiamiento se atiende con cargo al presupuesto institucional sin demandar recursos adicionales.",
    "Se declara de interés nacional la formalización progresiva de los productores de la región sur.",
]
PAGE_HEADER = (
    "\n\x0cFirmado digitalmente por: PEREZ GOMEZ Juan Carlos FAU 20161749126 soft Motivo: Soy el autor del "
    "documento Fecha: 05/12/2026 18:27:31-0500\nSENADO DE LA REPÚBLICA Página 7 de 15\n"
)


def filler(chars: int, seed: int = 0) -> str:
    rng = random.Random(seed)
    out: list[str] = []
    n = 0
    i = 0
    while n < chars:
        s = f"{i + 2}.{rng.randint(1, 9)} {rng.choice(FILLER_SENTENCES)}"
        out.append(s)
        n += len(s) + 1
        i += 1
    return "\n".join(out)


def bill_text(body: str = QUOTE, pad: int = 2600, seed: int = 0) -> str:
    return (
        "EL CONGRESO DE LA REPÚBLICA;\n\nHa dado la Ley siguiente:\n\nLEY DE LA PEQUEÑA MINERÍA\n\nArtículo 1. Objeto\n"
        + filler(pad // 2, seed)
        + "\nArtículo 11. Responsabilidad ambiental\nLos titulares que operen "
        + body
        + "\n"
        + filler(pad // 2, seed + 1)
    )


FIXED_TEXT = bill_text("en virtud de un contrato de explotación " + FIXED + ".")
NEW_ABSENT_TEXT = bill_text("bajo cualquier modalidad contractual quedan sujetos al régimen general de fiscalización ambiental.")


def make_issue(
    state: str = ci.ABIERTO,
    pls: tuple[str, ...] = (PL,),
    archivo: str = "417518",
    sha: str | None = None,
    stage: str = "Texto aprobado en Diputados (dictamen Senado)",
    estado: str = "EN AGENDA DEL PLENO DEL SENADO",
    quotes: dict | None = None,
    fid: str = "PL_MAPE_1",
    no: int = 4,
) -> dict:
    baseline = {}
    for idx, pl in enumerate(pls):
        baseline[pl] = {
            "archivo_id": archivo if idx == 0 else str(int(archivo) + 100 + idx),
            "pdf_sha256": sha,
            "stage": stage,
            "stage_rank": ci.stage_rank(stage),
            "estado": estado,
        }
    issue = ci.new_issue(no, fid, list(pls), quotes or {PL: [QUOTE]}, baseline, "2026-12-11", "2026-12-11T00:45:42Z", "Revisión inicial de 3 familias")
    if state != ci.ABIERTO:
        issue["history"].append({"date": "2026-12-11", "from": ci.ABIERTO, "to": state, "reason": "fixture", "pl": pls[0]})
        issue["state"] = state
    return issue


def obs(
    archivo: str = "417518",
    text: str | None = None,
    estado: str = "EN AGENDA DEL PLENO DEL SENADO",
    method: str = "pdftotext",
    stage: str = "Texto aprobado en Diputados (dictamen Senado)",
    sha: str | None = None,
    fetch_ok: bool = True,
    pdf_ok: bool = True,
    is_cover: bool = False,
    listed: bool = True,
    pl: str = PL,
    error: str | None = None,
) -> dict:
    text = bill_text() if text is None else text
    return {
        "pl": pl,
        "listed": listed,
        "estado": estado,
        "fetch_ok": fetch_ok,
        "pdf_ok": pdf_ok,
        "archivo_id": archivo,
        "pdf_sha256": sha if sha is not None else f"sha-{archivo}",
        "document_stage": stage,
        "is_cover": is_cover,
        "method": method,
        "text": text,
        "error": error,
    }


def run(issue: dict, observations: dict, reviews=None, day: str = "2026-12-12") -> tuple[dict, dict]:
    return ci.evaluate_issue(issue, observations, reviews or [], day)


def run_n(issue: dict, observations: dict, n: int, reviews=None) -> tuple[dict, list[dict]]:
    events: list[dict] = []
    for k in range(n):
        issue, rep = run(issue, observations, reviews, day=f"2026-12-{12 + k:02d}")
        events.extend(rep["events"])
    return issue, events


class QuoteMatching(unittest.TestCase):
    def test_05_line_wrap_hyphenation_is_present(self):
        wrapped = QUOTE.replace("responsables", "respon-\nsables").replace("explotación", "explo-\n  tación")
        verdict, ratio = ci.match_quote(QUOTE, bill_text(wrapped))
        self.assertEqual(verdict, ci.PRESENT_EXACT)
        self.assertEqual(ratio, 1.0)
        soft = QUOTE.replace("normativa", "norma\u00adtiva").replace("ambiental", "ambien\u00ad\ntal")
        self.assertEqual(ci.match_quote(QUOTE, bill_text(soft))[0], ci.PRESENT_EXACT)
        code = "PL 00040-2026-\n2031-S propone la ley"
        self.assertEqual(ci.match_quote("PL 00040-2026-2031-S propone la ley", code)[0], ci.PRESENT_EXACT)

    def test_06_curly_quotes_nbsp_and_double_spaces_are_present(self):
        quote = 'mediante la estrategia de desarrollo municipal "Florece Mujer" a cargo de las municipalidades provinciales'
        text = bill_text("mediante la estrategia de desarrollo\u00a0municipal  \u201cFlorece\u00a0Mujer\u201d a cargo de las\n municipalidades   provinciales")
        self.assertEqual(ci.match_quote(quote, text)[0], ci.PRESENT_EXACT)
        self.assertEqual(ci.match_quote("la Ley N.\u00b0 32513 \u2013 Ley de Presupuesto", "según la Ley N.\u00b0 32513 - Ley de Presupuesto")[0], ci.PRESENT_EXACT)
        self.assertEqual(ci.match_quote("los \u2018únicos\u2019 responsables del daño ambiental ocasionado", "LOS 'ÚNICOS' RESPONSABLES DEL DAÑO AMBIENTAL OCASIONADO")[0], ci.PRESENT_EXACT)

    def test_07_page_header_injected_mid_quote_is_fuzzy_present(self):
        cut = QUOTE.index("a la normativa")
        text = bill_text(QUOTE[:cut] + PAGE_HEADER + QUOTE[cut:])
        verdict, ratio = ci.match_quote(QUOTE, text)
        self.assertEqual(verdict, ci.PRESENT_FUZZY)
        self.assertGreaterEqual(ratio, ci.FUZZY_PRESENT)

    def test_rewritten_clause_is_negative(self):
        verdict, ratio = ci.match_quote(QUOTE, NEW_ABSENT_TEXT)
        self.assertIn(verdict, ci.NEGATIVE)
        self.assertLess(ratio, ci.FUZZY_PRESENT)
        self.assertEqual(ci.match_quote(QUOTE, filler(6000, 7))[0], ci.ABSENT)

    def test_short_quote_never_fuzzy(self):
        self.assertEqual(ci.match_quote("de la presente ley", "de la ley presente")[0], ci.INDETERMINATE)

    def test_21_quote_at_char_40000_of_full_text_is_present(self):
        head = filler(40000, 3)
        self.assertGreaterEqual(len(head), 40000)
        text = bill_text(QUOTE, pad=0).replace("Artículo 11.", head + "\nArtículo 11.")
        self.assertGreater(text.index("en virtud de un contrato"), 40000)
        self.assertEqual(ci.match_quote(QUOTE, text)[0], ci.PRESENT_EXACT)
        self.assertIn(ci.match_quote(QUOTE, text[:28000])[0], ci.NEGATIVE)
        issue = make_issue(stage="Dictamen en mayoría")
        new, rep = run(issue, {PL: obs(archivo="500001", text=text, stage="Texto sustitutorio")})
        self.assertEqual(new["state"], ci.ABIERTO)
        self.assertEqual(new["baseline"][PL]["archivo_id"], "417518")
        self.assertEqual(new["latest_observed"][PL]["archivo_id"], "500001")
        self.assertEqual(new["latest_observed"][PL]["quote"], ci.PRESENT_EXACT)
        self.assertEqual(new["last_check"]["result"], "linea_base_actualizada")
        self.assertEqual(rep["events"], [])


class EvidenceGate(unittest.TestCase):
    def assert_untouched(self, issue: dict, observations: dict, runs: int = 3) -> dict:
        new, events = run_n(issue, observations, runs)
        self.assertEqual(new["state"], issue["state"])
        self.assertIsNone(new["pending_change"])
        self.assertEqual(events, [])
        self.assertEqual(new["baseline"][PL]["archivo_id"], issue["baseline"][PL]["archivo_id"])
        return new

    def test_01_cover_letter_is_ignored(self):
        new = self.assert_untouched(make_issue(), {PL: obs(archivo="600001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio", is_cover=True)})
        self.assertEqual(new["last_check"]["result"], "inconcluso")
        self.assertIn("oficio o carátula", new["last_check"]["detail"])

    def test_02_lower_stage_opinion_is_ignored(self):
        new = self.assert_untouched(make_issue(), {PL: obs(archivo="600002", text=NEW_ABSENT_TEXT, stage="Proyecto de ley")})
        self.assertIn("etapa inferior", new["last_check"]["detail"])

    def test_03_short_pdftotext_is_inconclusive(self):
        short = "PROYECTO DE LEY 00040 " * 9
        self.assertLess(len(short.strip()), 250)
        new = self.assert_untouched(make_issue(), {PL: obs(archivo="600003", text=short, method="pdftotext_empty", stage="Texto sustitutorio")})
        self.assertEqual(new["last_check"]["result"], "inconcluso")
        mid = bill_text(NEW_ABSENT_TEXT[:400], pad=0)
        self.assertLess(len(mid), ci.MIN_TEXT_CHARS)
        new = self.assert_untouched(make_issue(), {PL: obs(archivo="600004", text=mid, stage="Texto sustitutorio")})
        self.assertIn("texto incompleto", new["last_check"]["detail"])

    def test_04_ocr_text_missing_quote_is_inconclusive(self):
        new = self.assert_untouched(make_issue(), {PL: obs(archivo="600005", text=NEW_ABSENT_TEXT, method="vision_ocr_8p", stage="Texto sustitutorio")})
        self.assertIn("texto no nativo", new["last_check"]["detail"])

    def test_no_formula_marker_is_inconclusive(self):
        text = filler(5000, 11)
        self.assertFalse(ci.has_formula_marker(text))
        self.assert_untouched(make_issue(), {PL: obs(archivo="600006", text=text, stage="Texto sustitutorio")})

    def test_08_fetch_timeout_or_500_changes_nothing(self):
        pending = {"pl": PL, "archivo_id": "600007", "pdf_sha256": "sha-600007", "runs": 1, "first_seen": "2026-12-11", "verdict": ci.ABSENT, "ratio": 0.3}
        for err in ("TimeoutError: The read operation timed out", "HTTPError: HTTP Error 500: Internal Server Error"):
            issue = make_issue()
            issue["pending_change"] = dict(pending)
            o = obs(archivo=None, text="", fetch_ok=False, pdf_ok=False, error=err, estado="Publicada en el Diario Oficial El Peruano")
            new, events = run_n(issue, {PL: o}, 3)
            self.assertEqual(new["state"], ci.ABIERTO)
            self.assertEqual(events, [])
            self.assertEqual(new["pending_change"], pending)
            self.assertEqual(new["last_check"]["result"], "inconcluso")
            self.assertIn("descarga fallida", new["last_check"]["detail"])
        new, events = run_n(make_issue(), {}, 2)
        self.assertEqual((new["state"], events), (ci.ABIERTO, []))

    def test_unknown_or_unlisted_estado_changes_nothing(self):
        for o in (
            obs(archivo="600008", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio", estado="EN TRÁMITE ESPECIAL XYZ"),
            obs(archivo="600008", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio", listed=False),
        ):
            new, events = run_n(make_issue(), {PL: o}, 3)
            self.assertEqual((new["state"], new["pending_change"], events), (ci.ABIERTO, None, []))
            self.assertEqual(new["last_check"]["result"], "inconcluso")

    def test_same_document_without_text_stays_open_and_captures_sha(self):
        new, rep = run(make_issue(), {PL: obs(archivo="417518", text="", method="pdftotext_empty", sha="abc123")})
        self.assertEqual(new["state"], ci.ABIERTO)
        self.assertEqual(new["baseline"][PL]["pdf_sha256"], "abc123")
        self.assertEqual(new["last_check"]["result"], "sin_cambios")
        changed, rep = run_n(new, {PL: obs(archivo="417518", text=NEW_ABSENT_TEXT, sha="def456")}, 2)
        self.assertEqual(changed["state"], ci.CAMBIO_TEXTO_REVISAR)


class EstadoRules(unittest.TestCase):
    def test_09_archivado_de_plano_archives_and_reactivation_restores(self):
        new, rep = run(make_issue(), {PL: obs(estado="Archivado de Plano")})
        self.assertEqual(new["state"], ci.ARCHIVADO)
        self.assertEqual(new["pre_archive_state"], ci.ABIERTO)
        self.assertEqual(rep["events"][0]["to"], ci.ARCHIVADO)
        back, rep = run(new, {PL: obs(estado="EN AGENDA DEL PLENO DEL SENADO")})
        self.assertEqual(back["state"], ci.ABIERTO)
        self.assertIsNone(back["pre_archive_state"])
        for estado in ("ARCHIVADO", "Retirado por su Autor", "RETIRADO"):
            self.assertEqual(run(make_issue(), {PL: obs(estado=estado)})[0]["state"], ci.ARCHIVADO, estado)
        approved = make_issue(state=ci.APROBADO_CON_ERROR)
        arch, _ = run(approved, {PL: obs(estado="ARCHIVADO")})
        self.assertEqual(arch["pre_archive_state"], ci.APROBADO_CON_ERROR)
        restored, _ = run(arch, {PL: obs(estado="AUTÓGRAFA")})
        self.assertEqual(restored["state"], ci.APROBADO_CON_ERROR)
        held, _ = run(arch, {PL: obs(estado="ESTADO RARO")})
        self.assertEqual(held["state"], ci.ARCHIVADO)

    def test_10_desaprobado_is_not_approved(self):
        self.assertEqual(ci.classify_estado("DESAPROBADO", "S"), ci.EC_DESAPROBADO)
        self.assertFalse(ci.is_approved_estado("DESAPROBADO", "S"))
        self.assertFalse(ci.is_approved_estado("Desaprobado en el Pleno", "C"))
        self.assertTrue(ci.is_approved_estado("APROBADO", "S"))
        new, events = run_n(make_issue(), {PL: obs(estado="DESAPROBADO")}, 2)
        self.assertEqual((new["state"], events), (ci.ABIERTO, []))
        self.assertEqual(new["last_check"]["result"], "inconcluso")

    def test_11_publicada_with_unchanged_document_is_aprobado_con_error(self):
        o = obs(archivo="417518", estado="Publicada en el Diario Oficial El Peruano")
        new, rep = run(make_issue(), {PL: o})
        self.assertEqual(new["state"], ci.APROBADO_CON_ERROR)
        self.assertEqual(rep["events"][0]["from"], ci.ABIERTO)
        self.assertEqual(ci.STATE_LABELS[new["state"]], "Aprobado con la observación vigente")
        again, rep = run(new, {PL: o})
        self.assertEqual((again["state"], rep["events"]), (ci.APROBADO_CON_ERROR, []))
        reverted, rep = run(new, {PL: obs(estado="EN RECONSIDERACIÓN")})
        self.assertEqual(reverted["state"], ci.ABIERTO)

    def test_diputados_aprobado_is_first_chamber_only(self):
        pl77 = "00077-2026-2031-CD"
        issue = make_issue(pls=(pl77,), archivo="416882", stage="Dictamen en mayoría", estado="APROBADO", quotes={pl77: [QUOTE]}, fid="PL_00077_1", no=13)
        self.assertEqual(ci.classify_estado("APROBADO", "D"), ci.EC_APROBADO_PRIMERA)
        o = obs(pl=pl77, archivo="416882", estado="APROBADO", stage="Dictamen en mayoría")
        new, events = run_n(issue, {pl77: o}, 2)
        self.assertEqual((new["state"], events), (ci.ABIERTO, []))
        self.assertIn("primera cámara", new["last_check"]["detail"])
        remitted = obs(pl=pl77, archivo="416882", estado="Expediente de propuesta legislativa remitida al senado de la república", stage="Dictamen en mayoría")
        self.assertEqual(run(issue, {pl77: remitted})[0]["state"], ci.ABIERTO)
        published = obs(pl=pl77, archivo="416882", estado="Publicada en el Diario Oficial El Peruano", stage="Dictamen en mayoría")
        self.assertEqual(run(issue, {pl77: published})[0]["state"], ci.APROBADO_CON_ERROR)
        self.assertEqual(ci.classify_estado("APROBADO", "C"), ci.EC_APROBADO_FINAL)

    def test_12_approved_new_document_absent_goes_to_review_never_corrected(self):
        for start in (ci.ABIERTO, ci.APROBADO_CON_ERROR):
            o = obs(archivo="700001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio", estado="Publicada en el Diario Oficial El Peruano")
            first, rep = run(make_issue(state=start), {PL: o})
            self.assertEqual(first["state"], start)
            self.assertEqual(first["pending_change"]["runs"], 1)
            second, rep = run(first, {PL: o}, day="2026-12-13")
            self.assertEqual(second["state"], ci.CAMBIO_TEXTO_REVISAR)
            self.assertEqual(second["baseline"][PL]["archivo_id"], "417518")
            self.assertEqual(second["latest_observed"][PL]["archivo_id"], "700001")
            third, events = run_n(second, {PL: o}, 4)
            self.assertEqual(third["state"], ci.CAMBIO_TEXTO_REVISAR)
            self.assertNotIn(ci.CORREGIDO_VERIFICADO, [h["to"] for h in third["history"]])

    def test_13_higher_stage_texto_sustitutorio_with_exact_quote_rebaselines(self):
        issue = make_issue(archivo="416000", stage="Dictamen en mayoría")
        new, rep = run(issue, {PL: obs(archivo="800001", stage="Texto sustitutorio", sha="ts-sha")})
        self.assertEqual(new["state"], ci.ABIERTO)
        self.assertEqual(rep["events"], [])
        self.assertEqual(new["baseline"][PL], issue["baseline"][PL])
        self.assertEqual(new["latest_observed"][PL], {
            "archivo_id": "800001", "pdf_sha256": "ts-sha", "stage": "Texto sustitutorio", "stage_rank": 3,
            "estado": "EN AGENDA DEL PLENO DEL SENADO", "quote": ci.PRESENT_EXACT, "date": "2026-12-12", "reviewed": False,
        })
        self.assertEqual(new["last_check"]["result"], "linea_base_actualizada")
        steady, rep = run(new, {PL: obs(archivo="800001", stage="Texto sustitutorio", sha="ts-sha")}, day="2026-12-13")
        self.assertEqual((steady["last_check"]["result"], rep["events"]), ("sin_cambios", []))

    def test_14_two_consecutive_runs_on_the_same_document(self):
        a = obs(archivo="900001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio", sha="s1")
        b = obs(archivo="900001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio", sha="s2")
        fail = obs(archivo=None, text="", fetch_ok=False, pdf_ok=False, error="timeout")
        r1, rep = run(make_issue(), {PL: a})
        self.assertEqual((r1["state"], r1["pending_change"]["runs"], r1["last_check"]["result"]), (ci.ABIERTO, 1, "cambio_pendiente"))
        r2, rep = run(r1, {PL: b}, day="2026-12-13")
        self.assertEqual((r2["state"], r2["pending_change"]["runs"], r2["pending_change"]["pdf_sha256"]), (ci.ABIERTO, 1, "s2"))
        r3, rep = run(r2, {PL: fail}, day="2026-12-14")
        self.assertEqual(r3["pending_change"], r2["pending_change"])
        r4, rep = run(r3, {PL: b}, day="2026-12-15")
        self.assertEqual(r4["state"], ci.CAMBIO_TEXTO_REVISAR)
        self.assertEqual(rep["events"][0]["previous_archivo_id"], "417518")
        cleared, _ = run(r1, {PL: obs(archivo="417518")}, day="2026-12-13")
        self.assertIsNone(cleared["pending_change"])
        self.assertEqual(cleared["state"], ci.ABIERTO)

    def test_reopen_from_review_state_when_quote_returns(self):
        r1, _ = run_n(make_issue(), {PL: obs(archivo="900001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio")}, 2)
        self.assertEqual(r1["state"], ci.CAMBIO_TEXTO_REVISAR)
        back, rep = run(r1, {PL: obs(archivo="900002", stage="Texto sustitutorio")})
        self.assertEqual(back["state"], ci.ABIERTO)
        self.assertEqual(back["baseline"][PL]["archivo_id"], "417518")
        self.assertEqual(back["latest_observed"][PL]["archivo_id"], "900002")
        lower, _ = run(r1, {PL: obs(archivo="900003", stage="Proyecto de ley")})
        self.assertEqual(lower["state"], ci.CAMBIO_TEXTO_REVISAR)


def corrected_obs(archivo: str = "910001") -> dict:
    return obs(archivo=archivo, text=FIXED_TEXT, stage="Texto sustitutorio", sha=f"sha-{archivo}")


def review(**kw) -> dict:
    base = {
        "issue_id": "PL_MAPE_1", "pl": PL, "archivo_id": "910001", "pdf_sha256": "sha-910001",
        "verdict": ci.CORREGIDO_VERIFICADO, "fixed_quote": FIXED, "reviewer": "hunter", "date": "2026-12-14",
    }
    base.update(kw)
    return base


class HumanReviews(unittest.TestCase):
    def corrected_obs(self, archivo: str = "910001") -> dict:
        return corrected_obs(archivo)

    def review(self, **kw) -> dict:
        return review(**kw)

    def test_15_review_with_wrong_archivo_id_is_rejected(self):
        new, rep = run(make_issue(), {PL: self.corrected_obs()}, [self.review(archivo_id="910099")])
        self.assertNotEqual(new["state"], ci.CORREGIDO_VERIFICADO)
        self.assertTrue(any("archivo_id no coincide" in w for w in rep["warnings"]))
        wrong_sha, rep = run(make_issue(), {PL: self.corrected_obs()}, [self.review(pdf_sha256="other")])
        self.assertNotEqual(wrong_sha["state"], ci.CORREGIDO_VERIFICADO)

    def test_16_review_missing_fixed_quote_is_rejected(self):
        for bad in ({"fixed_quote": ""}, {"fixed_quote": None}, {"fixed_quote": "texto que no figura en el documento oficial vigente"}):
            new, rep = run(make_issue(), {PL: self.corrected_obs()}, [self.review(**bad)])
            self.assertNotEqual(new["state"], ci.CORREGIDO_VERIFICADO)
            self.assertTrue(rep["warnings"])
        still_there, rep = run(make_issue(), {PL: obs(archivo="910001", text=bill_text(QUOTE + " " + FIXED), stage="Texto sustitutorio")}, [self.review()])
        self.assertNotEqual(still_there["state"], ci.CORREGIDO_VERIFICADO)
        self.assertTrue(any("sigue en el documento" in w for w in rep["warnings"]))
        ocr, rep = run(make_issue(), {PL: obs(archivo="910001", text=FIXED_TEXT, method="vision_ocr_8p", stage="Texto sustitutorio", sha="sha-910001")}, [self.review()])
        self.assertNotEqual(ocr["state"], ci.CORREGIDO_VERIFICADO)

    def test_17_valid_human_review_sets_corregido_verificado(self):
        reviews = {"schema": 1, "reviews": [self.review()]}
        new, rep = run(make_issue(), {PL: self.corrected_obs()}, reviews)
        self.assertEqual(new["state"], ci.CORREGIDO_VERIFICADO)
        entry = new["history"][-1]
        self.assertEqual(entry["review"]["archivo_id"], "910001")
        self.assertEqual(new["baseline"][PL]["archivo_id"], "417518")
        self.assertEqual((new["latest_observed"][PL]["archivo_id"], new["latest_observed"][PL]["reviewed"]), ("910001", True))
        steady, rep = run(new, {PL: self.corrected_obs()}, reviews, day="2026-12-15")
        self.assertEqual((steady["state"], rep["events"], rep["warnings"]), (ci.CORREGIDO_VERIFICADO, [], []))
        reopened, rep = run(steady, {PL: obs(archivo="910002", stage="Texto sustitutorio")}, reviews, day="2026-12-16")
        self.assertEqual(reopened["state"], ci.ABIERTO)
        self.assertEqual(rep["warnings"], [])

    def test_bot_cannot_reach_corregido_without_reviews(self):
        rng = random.Random(20261212)
        texts = [bill_text(), NEW_ABSENT_TEXT, FIXED_TEXT, "", "corto"]
        estados = ["EN COMISIÓN", "APROBADO", "Publicada en el Diario Oficial El Peruano", "Archivado de Plano", "DESAPROBADO", "AUTÓGRAFA", "X"]
        stages = ["Proyecto de ley", "Dictamen en mayoría", "Texto sustitutorio"]
        methods = ["pdftotext", "pdftotext_empty", "vision_ocr_8p"]
        for trial in range(60):
            issue = make_issue()
            for step in range(8):
                o = obs(
                    archivo=rng.choice(["417518", "1", "2", None]),
                    text=rng.choice(texts),
                    estado=rng.choice(estados),
                    method=rng.choice(methods),
                    stage=rng.choice(stages),
                    sha=rng.choice(["a", "b"]),
                    fetch_ok=rng.random() > 0.2,
                    is_cover=rng.random() < 0.1,
                )
                issue, rep = run(issue, {PL: o}, [], day=f"2026-12-{12 + step:02d}")
                self.assertNotEqual(issue["state"], ci.CORREGIDO_VERIFICADO)
                for e in rep["events"]:
                    self.assertIn(e["to"], ci.BOT_STATES)


class CrossBill(unittest.TestCase):
    def issue(self) -> dict:
        return make_issue(pls=(PL_A, PL_B), archivo="416745", stage="Dictamen en mayoría", estado="CON DICTAMEN",
                          quotes={PL_A: [QUOTE_A], PL_B: [QUOTE_B]}, fid="PL_CROSS_LOGR60_I", no=17)

    def o(self, pl: str, estado: str, archivo: str | None = None, text: str | None = None) -> dict:
        base = self.issue()["baseline"][pl]["archivo_id"]
        quote = QUOTE_A if pl == PL_A else QUOTE_B
        return obs(pl=pl, archivo=archivo or base, estado=estado, stage="Dictamen en mayoría", text=text or bill_text(quote))

    def test_20_cross_bill_archive_and_enactment_rules(self):
        one_archived, rep = run(self.issue(), {PL_A: self.o(PL_A, "EN DEBATE - PLENO"), PL_B: self.o(PL_B, "Archivado de Plano")})
        self.assertEqual(one_archived["state"], ci.ARCHIVADO)
        one_enacted, events = run_n(self.issue(), {PL_A: self.o(PL_A, "Publicada en el Diario Oficial El Peruano"), PL_B: self.o(PL_B, "CON DICTAMEN")}, 2)
        self.assertEqual((one_enacted["state"], events), (ci.ABIERTO, []))
        both, rep = run(self.issue(), {PL_A: self.o(PL_A, "Publicada en el Diario Oficial El Peruano"), PL_B: self.o(PL_B, "AUTÓGRAFA")})
        self.assertEqual(both["state"], ci.APROBADO_CON_ERROR)
        renumbered = bill_text("j) Implementar un registro distrital de brechas digitales en servicios municipales de atención ciudadana para adultos mayores")
        changed, events = run_n(self.issue(), {
            PL_A: self.o(PL_A, "Publicada en el Diario Oficial El Peruano"),
            PL_B: self.o(PL_B, "Publicada en el Diario Oficial El Peruano", archivo="920001", text=renumbered),
        }, 1)
        self.assertEqual(changed["state"], ci.ABIERTO)
        self.assertEqual(changed["pending_change"]["pl"], PL_B)
        unknown_a, _ = run(self.issue(), {PL_B: self.o(PL_B, "ARCHIVADO")})
        self.assertEqual(unknown_a["state"], ci.ARCHIVADO)


class Guards(unittest.TestCase):
    def ledger(self) -> dict:
        issues = [make_issue(fid=fid, no=n, pls=(PL,)) for n, fid in enumerate(["PL_MAPE_4", "PL_MAPE_2", "PL_00040_1"], start=1)]
        return {"schema": 1, "issues": issues}

    def ci_census(self, pls) -> tuple[dict, dict]:
        return {"bills": [{"proyecto_ley": p} for p in pls]}, {"bills": [{"id": p} for p in pls]}

    def test_18_missing_tracked_pl_fails(self):
        led = self.ledger()
        ci_doc, census = self.ci_census([PL])
        self.assertEqual(ci.check_invariants(led, led, {"reviews": []}, [PL], ci_doc, census), [])
        fails = ci.check_invariants(led, led, {"reviews": []}, [PL, PL_A], ci_doc, census)
        self.assertTrue(any(PL_A in f and "congreso_ci.json" in f for f in fails))
        self.assertTrue(any(PL_A in f and "census" in f for f in fails))

    def test_19_renumbering_or_losing_issues_fails(self):
        prev = self.ledger()
        ci_doc, census = self.ci_census([PL])
        swapped = copy.deepcopy(prev)
        swapped["issues"][0]["no"], swapped["issues"][1]["no"] = 2, 1
        self.assertTrue(any("renumbered" in f for f in ci.check_invariants(prev, swapped, {"reviews": []}, [PL], ci_doc, census)))
        lost = copy.deepcopy(prev)
        lost["issues"].pop()
        self.assertTrue(any("disappeared" in f for f in ci.check_invariants(prev, lost, {"reviews": []}, [PL], ci_doc, census)))
        rewritten = copy.deepcopy(prev)
        rewritten["issues"][0]["history"][0]["reason"] = "otra"
        self.assertTrue(any("append-only" in f for f in ci.check_invariants(prev, rewritten, {"reviews": []}, [PL], ci_doc, census)))
        gap = copy.deepcopy(prev)
        gap["issues"][2]["no"] = 5
        self.assertTrue(ci.check_invariants(prev, gap, {"reviews": []}, [PL], ci_doc, census))

    def test_corregido_requires_review_committed_in_head(self):
        prev = self.ledger()
        reviews = {"schema": 1, "reviews": [review(issue_id="PL_MAPE_4")]}
        closed, _ = run(prev["issues"][0], {PL: corrected_obs()}, reviews)
        self.assertEqual(closed["state"], ci.CORREGIDO_VERIFICADO)
        new = copy.deepcopy(prev)
        new["issues"][0] = closed
        ci_doc, census = self.ci_census([PL])
        self.assertEqual(ci.check_invariants(prev, new, reviews, [PL], ci_doc, census, reviews_now=reviews), [])
        fails = ci.check_invariants(prev, new, {"schema": 1, "reviews": []}, [PL], ci_doc, census)
        self.assertTrue(any("no matching review committed in HEAD" in f for f in fails))
        forged = copy.deepcopy(new)
        forged["issues"][1]["state"] = ci.CORREGIDO_VERIFICADO
        self.assertTrue(any("without a review reference" in f for f in ci.check_invariants(prev, forged, reviews, [PL], ci_doc, census)))
        touched = ci.check_invariants(prev, new, reviews, [PL], ci_doc, census, reviews_now={"schema": 1, "reviews": []})
        self.assertTrue(any("human-only" in f for f in touched))


class CommittedData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = json.loads((ROOT / "data" / "congreso_issues.json").read_text(encoding="utf-8"))
        cls.collisions = json.loads((ROOT / "data" / "congreso_collisions.json").read_text(encoding="utf-8"))
        cls.reviews = json.loads((ROOT / "data" / "congreso_issue_reviews.json").read_text(encoding="utf-8"))

    def test_frozen_issue_numbers(self):
        issues = self.ledger["issues"]
        self.assertEqual([i["id"] for i in issues], FROZEN_ORDER)
        self.assertEqual([i["no"] for i in issues], list(range(1, 18)))
        self.assertEqual(issues[-1]["pls"], [PL_A, PL_B])
        for i in issues:
            self.assertIn(i["state"], ci.STATES)
            for pl, base in i["baseline"].items():
                self.assertTrue(base["archivo_id"].isdigit(), (i["id"], pl))
                self.assertEqual(base["stage_rank"], ci.stage_rank(base["stage"]))

    def test_ledger_quotes_match_collisions(self):
        by = {f["id"]: f for f in self.collisions["findings"]}
        self.assertEqual(set(by), {i["id"] for i in self.ledger["issues"]})
        for i in self.ledger["issues"]:
            self.assertEqual(i["quotes"], ci.quotes_from_finding(by[i["id"]]))
            self.assertEqual(i["pls"], ci.pls_from_finding(by[i["id"]]))

    def test_reviews_file_is_human_only_schema(self):
        self.assertEqual(self.reviews.get("schema"), 1)
        self.assertIsInstance(self.reviews.get("reviews"), list)
        for r in self.reviews["reviews"]:
            self.assertIn(r.get("verdict"), ci.REVIEW_VERDICTS)
            self.assertTrue(str(r.get("archivo_id") or "").isdigit())

    def test_state_labels_are_neutral(self):
        self.assertEqual(ci.STATE_LABELS, {
            "abierto": "Abierto",
            "cambio_texto_revisar": "Texto cambió · en revisión",
            "aprobado_con_error": "Aprobado con la observación vigente",
            "archivado": "Archivado",
            "corregido_verificado": "Corregido · verificado",
        })

    def test_archivo_id_decoding(self):
        self.assertEqual(ci.archivo_id_from_url("https://api.congreso.gob.pe/spley-portal-service/archivo/NDE3NTE4/pdf"), "417518")
        self.assertIsNone(ci.archivo_id_from_url("https://example.com/x.pdf"))

    def test_update_ledger_appends_new_findings_without_renumbering(self):
        findings = copy.deepcopy(self.collisions["findings"]) + [{
            "id": "PL_NEW_1", "proyecto_ley": PL, "bill_quote": QUOTE,
        }]
        new, rep = ci.update_ledger(self.ledger, {}, [], "2026-12-12", findings=findings)
        self.assertEqual([i["id"] for i in new["issues"]][:17], FROZEN_ORDER)
        self.assertEqual((new["issues"][-1]["no"], new["issues"][-1]["id"]), (18, "PL_NEW_1"))
        self.assertEqual(rep["events"], [])
        self.assertEqual(ci.check_invariants(self.ledger, new, self.reviews, [], None, None), [])

    def test_update_ledger_is_idempotent_on_unchanged_evidence(self):
        ref = ci._reference(self.ledger["issues"][0], PL)
        o = {PL: obs(archivo=ref["archivo_id"], stage=ref["stage"], estado=ref["estado"], text="", method="pdftotext_empty", sha=ref.get("pdf_sha256") or "abc")}
        first, _ = ci.update_ledger(self.ledger, o, self.reviews, "2026-12-12", "2026-12-12T13:00:00Z")
        second, rep = ci.update_ledger(first, o, self.reviews, "2026-12-13", "2026-12-12T13:00:00Z")
        self.assertEqual([i["state"] for i in second["issues"]], [i["state"] for i in first["issues"]])
        self.assertEqual(rep["events"], [])
        self.assertEqual([i["baseline"] for i in second["issues"]], [i["baseline"] for i in first["issues"]])


class CiIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import congreso_ci

        cls.cc = congreso_ci

    def row(self, num: int, ctp: str, estado: str) -> dict:
        suffix = {"D": "CD", "S": "S", "C": "CR"}[ctp]
        return {"_ctp": ctp, "pleyNum": num, "perParId": 2026, "proyectoLey": f"{num:05d}-2026-2031-{suffix}", "desEstado": estado, "titulo": "T"}

    def test_tracked_pls_are_force_included_whatever_estado(self):
        rows = [
            self.row(19, "D", "Archivado de Plano"),
            self.row(410, "D", "Publicada en el Diario Oficial El Peruano"),
            self.row(77, "D", "RETIRADO"),
            self.row(999, "D", "Archivado de Plano"),
            self.row(5, "D", "CON DICTAMEN"),
        ]
        selected = {self.cc.bill_code(r) for r in self.cc.select_bills(rows, {PL_A, PL_B, "00077-2026-2031-CD"})}
        self.assertEqual(selected, {PL_A, PL_B, "00077-2026-2031-CD", "00005-2026-2031-CD"})
        tracked = ci.tracked_pls_from_collisions(json.loads((ROOT / "data" / "congreso_collisions.json").read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(tracked), 16)
        for pl in (PL, PL_A, PL_B, "00077-2026-2031-CD", "00006-2026-2031-CR", "00559-2026-2031-CD"):
            self.assertIn(pl, tracked)

    def test_fetch_failure_carries_previous_record_forward(self):
        prev = {"proyecto_ley": PL_A, "estado": "EN DEBATE - PLENO", "pdf_url": "u", "issues_count": 0}
        rec = self.cc.carry_forward(prev, self.row(19, "D", "ARCHIVADO"), "HTTPError 500", "2026-12-11T00:45:42Z")
        self.assertEqual((rec["fetch_ok"], rec["estado"], rec["pdf_url"], rec["listed"]), (False, "ARCHIVADO", "u", True))
        self.assertEqual(prev["estado"], "EN DEBATE - PLENO")
        obs_ = self.cc.tracker_observation(rec, "texto", self.row(19, "D", "ARCHIVADO"), fresh=False)
        self.assertEqual((obs_["fetch_ok"], obs_["archivo_id"], obs_["text"], obs_["estado"]), (False, None, "", "ARCHIVADO"))
        skel = self.cc.carry_forward(None, self.row(19, "D", "EN COMISIÓN"), "timeout", None)
        self.assertEqual((skel["proyecto_ley"], skel["fetch_ok"], skel["issues"]), (PL_A, False, []))
        self.assertIsNone(self.cc.carry_forward(None, None, "x", None))

    def test_cover_names(self):
        self.assertTrue(self.cc.is_cover_name("OFICIO 123-2026.pdf"))
        self.assertFalse(self.cc.is_cover_name("PL-410 (MAY).pdf"))

    def test_pick_best_files_skips_sustento_for_real_texto_sustitutorio(self):
        exp_data = {
            "seguimientos": [
                {
                    "fecha": "2026-12-12",
                    "detalle": "TEXTO SUSTITUTORIO - LEY MAPE",
                    "archivos": [
                        {"proyectoArchivoId": 417928, "nombreArchivo": "SUSTENTO TS PL 040-2026-2031-S.pdf"},
                        {"proyectoArchivoId": 417929, "nombreArchivo": "TS PL 40-2026-2031-S.pdf"},
                    ],
                },
                {
                    "fecha": "2026-12-07",
                    "detalle": "PRESENTADO",
                    "archivos": [{"proyectoArchivoId": 417518, "nombreArchivo": "PL 00040-2026-2031-S.pdf"}],
                },
            ]
        }
        prim, stage, _ = self.cc.pick_best_files(exp_data)
        self.assertEqual(prim["proyectoArchivoId"], 417929)
        self.assertEqual(stage, "Texto sustitutorio")

    def test_verified_absent_quote_allows_human_review_on_sibling_overlap(self):
        orig = (
            "La misma pena sera aplicada al que realice actividad de exploracion extraccion "
            "explotacion beneficio u otra actividad minera que cause perjuicio ambiental"
        )
        sibling = (
            "El que realice actividad de exploracion extraccion explotacion beneficio u otra "
            "actividad minera sin contar con autorizacion que cause perjuicio ambiental. "
            "Con la misma pena se reprime al titular que perciba regalias a sabiendas."
        )
        body = "FÓRMULA LEGAL\nArtículo 1.- Reforma\n" + sibling + (" texto de relleno legal." * 120)
        iss = make_issue(fid="PL_MAPE_4", quotes={PL: [orig]})
        rev = review(
            issue_id="PL_MAPE_4",
            archivo_id="417929",
            pdf_sha256="sha-417929",
            fixed_quote="Con la misma pena se reprime al titular que perciba regalias a sabiendas.",
            verified_absent_quote="La misma pena sera aplicada al que realice actividad",
        )
        upd, rep = run(iss, {PL: obs(archivo="417929", stage="Texto sustitutorio", text=body, sha="sha-417929")}, reviews=[rev])
        self.assertEqual(upd["state"], ci.CORREGIDO_VERIFICADO, rep)
        bad = review(
            issue_id="PL_MAPE_4",
            archivo_id="417929",
            pdf_sha256="sha-417929",
            fixed_quote="Con la misma pena se reprime al titular que perciba regalias a sabiendas.",
            verified_absent_quote="actividad de exploracion extraccion explotacion",
        )
        upd2, rep2 = run(iss, {PL: obs(archivo="417929", stage="Texto sustitutorio", text=body, sha="sha-417929")}, reviews=[bad])
        self.assertNotEqual(upd2["state"], ci.CORREGIDO_VERIFICADO)
        self.assertTrue(rep2["warnings"])


QUOTE_2 = (
    "La autoridad minera regional otorga la constancia de pequeño productor minero sin requerir la opinión previa "
    "del Ministerio del Ambiente ni del gobierno local competente"
)


class SolHardening(unittest.TestCase):
    """Wave 3 review regressions (Sol P1 to P5)."""

    def corrected(self, archivo: str = "910001", body: str | None = None, stage: str = "Texto sustitutorio", method: str = "pdftotext") -> dict:
        text = FIXED_TEXT if body is None else bill_text("en virtud de un contrato de explotación " + FIXED + ". " + body)
        return obs(archivo=archivo, text=text, stage=stage, sha=f"sha-{archivo}", method=method)

    def closed(self) -> tuple[dict, dict]:
        reviews = {"schema": 1, "reviews": [review()]}
        new, _ = run(make_issue(), {PL: self.corrected()}, reviews)
        self.assertEqual(new["state"], ci.CORREGIDO_VERIFICADO)
        return new, reviews

    # P1: corregido_verificado checks every quote, the stage, and never survives an unreviewed newer PDF

    def test_p1_review_rejected_when_any_quote_still_present(self):
        issue = make_issue(quotes={PL: [QUOTE, QUOTE_2]})
        new, rep = run(issue, {PL: self.corrected(body=QUOTE_2)}, [review()])
        self.assertNotEqual(new["state"], ci.CORREGIDO_VERIFICADO)
        self.assertTrue(any("cita 2 de 2" in w for w in rep["warnings"]), rep["warnings"])
        ok, rep = run(make_issue(quotes={PL: [QUOTE, QUOTE_2]}), {PL: self.corrected()}, [review()])
        self.assertEqual(ok["state"], ci.CORREGIDO_VERIFICADO)

    def test_p1_lower_stage_review_rejected(self):
        new, rep = run(make_issue(), {PL: self.corrected(stage="Proyecto de ley")}, [review()])
        self.assertNotEqual(new["state"], ci.CORREGIDO_VERIFICADO)
        self.assertTrue(any("etapa inferior" in w for w in rep["warnings"]), rep["warnings"])

    def test_p1_unreviewed_superseding_pdf_returns_to_review(self):
        closed, reviews = self.closed()
        for o in (
            obs(archivo="910005", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio"),
            obs(archivo="910001", text=FIXED_TEXT, stage="Texto sustitutorio", sha="otro-sha"),
            obs(archivo="910006", text="", method="pdftotext_empty", stage="Texto sustitutorio"),
        ):
            moved, rep = run(closed, {PL: o}, reviews, day="2026-12-15")
            self.assertEqual(moved["state"], ci.CAMBIO_TEXTO_REVISAR, o["archivo_id"])
            self.assertEqual(rep["events"][0]["previous_archivo_id"], "910001")
            self.assertEqual(moved["latest_observed"][PL]["reviewed"], False)
            self.assertEqual(moved["baseline"][PL]["archivo_id"], "417518")
        for o in (
            self.corrected(),
            obs(archivo="910007", text=NEW_ABSENT_TEXT, stage="Proyecto de ley"),
            obs(archivo=None, text="", fetch_ok=False, pdf_ok=False, error="timeout"),
        ):
            kept, rep = run(closed, {PL: o}, reviews, day="2026-12-15")
            self.assertEqual((kept["state"], rep["events"]), (ci.CORREGIDO_VERIFICADO, []), o["archivo_id"])
        reopened, _ = run(closed, {PL: obs(archivo="910008", stage="Texto sustitutorio")}, reviews, day="2026-12-15")
        self.assertEqual(reopened["state"], ci.ABIERTO)

    # P2: aprobado_con_error needs positive text evidence

    def test_p2_approval_without_text_evidence_goes_to_review(self):
        published = "Publicada en el Diario Oficial El Peruano"
        for o in (
            obs(archivo="417518", text="", method="pdftotext_empty", estado=published),
            obs(archivo="417518", text="", method="pdftotext_failed", estado=published),
            obs(archivo="417518", text=NEW_ABSENT_TEXT, estado=published),
        ):
            new, rep = run(make_issue(), {PL: o})
            self.assertEqual(new["state"], ci.CAMBIO_TEXTO_REVISAR, o["method"])
            self.assertIn("Aprobado sin evidencia textual", new["last_check"]["detail"])
            self.assertIn("requiere revisión humana", rep["events"][0]["reason"])
            self.assertNotIn(ci.APROBADO_CON_ERROR, [h["to"] for h in new["history"]])
        waiting, events = run_n(make_issue(), {PL: obs(archivo=None, text="", fetch_ok=False, pdf_ok=False, estado=published, error="timeout")}, 2)
        self.assertEqual((waiting["state"], events, waiting["last_check"]["result"]), (ci.ABIERTO, [], "inconcluso"))
        proven, rep = run(make_issue(), {PL: obs(archivo="417518", estado=published)})
        self.assertEqual(proven["state"], ci.APROBADO_CON_ERROR)
        self.assertTrue(proven["last_check"]["observed"][PL]["evidence"])
        recovered, rep = run(new, {PL: obs(archivo="417518", estado=published)}, day="2026-12-13")
        self.assertEqual(recovered["state"], ci.APROBADO_CON_ERROR)

    def test_p2_bot_never_asserts_aprobado_con_error_without_evidence(self):
        rng = random.Random(3)
        texts = [bill_text(), NEW_ABSENT_TEXT, FIXED_TEXT, "", "corto"]
        estados = ["Publicada en el Diario Oficial El Peruano", "AUTÓGRAFA", "APROBADO", "EN AGENDA DEL PLENO DEL SENADO"]
        for trial in range(80):
            issue = make_issue()
            for step in range(6):
                o = obs(archivo=rng.choice(["417518", "1", "2"]), text=rng.choice(texts), estado=rng.choice(estados),
                        method=rng.choice(["pdftotext", "pdftotext_empty", "vision_ocr_8p"]),
                        stage=rng.choice(["Dictamen en mayoría", "Texto sustitutorio"]), fetch_ok=rng.random() > 0.15)
                issue, rep = run(issue, {PL: o}, [], day=f"2026-12-{12 + step:02d}")
                if any(e["to"] == ci.APROBADO_CON_ERROR for e in rep["events"]):
                    self.assertTrue(issue["last_check"]["observed"][PL]["evidence"], issue["last_check"])

    # P3: DESAPROBADO is never read as APROBADO

    def test_p3_desaprobado_tracked_and_untracked(self):
        import build_web
        import congreso_ci

        self.assertFalse(congreso_ci.is_hot_estado("DESAPROBADO"))
        self.assertFalse(congreso_ci.is_hot_estado("Desaprobado en el Pleno"))
        self.assertTrue(congreso_ci.is_hot_estado("APROBADO"))
        row = {"_ctp": "D", "pleyNum": 47, "perParId": 2026, "proyectoLey": "00047-2026-2031-CD", "desEstado": "DESAPROBADO"}
        self.assertEqual(congreso_ci.select_bills([row]), [])
        self.assertEqual(congreso_ci.select_bills([row], {"00047-2026-2031-CD"}), [row])
        bill = {"proyecto_ley": "00047-2026-2031-CD", "estado": "DESAPROBADO", "camara": "Diputados"}
        self.assertEqual(build_web.cg_tier(bill), "archivado")
        self.assertEqual(build_web.ESTADOS["DESAPROBADO"], "Desaprobado")
        self.assertEqual(build_web.CG_CENSUS_ESTADOS["DESAPROBADO"][0], "archivado")
        self.assertEqual(build_web.cg_tier({**bill, "estado": "APROBADO"}), "aprobado")
        tracked, events = run_n(make_issue(), {PL: obs(estado="DESAPROBADO")}, 2)
        self.assertEqual((tracked["state"], events), (ci.ABIERTO, []))

    # P4: the audited baseline never moves; newer documents go to latest_observed

    def test_p4_baseline_is_immutable(self):
        issue = make_issue(no=1)
        base = copy.deepcopy(issue["baseline"])
        steps = [
            obs(archivo="500001", stage="Texto sustitutorio"),
            obs(archivo="700001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio"),
            obs(archivo="700001", text=NEW_ABSENT_TEXT, stage="Texto sustitutorio"),
            obs(archivo="900002", stage="Texto sustitutorio"),
        ]
        cur = issue
        for k, o in enumerate(steps):
            cur, _ = run(cur, {PL: o}, day=f"2026-12-{12 + k:02d}")
            self.assertEqual(cur["baseline"], base)
        self.assertEqual(cur["latest_observed"][PL]["archivo_id"], "900002")
        prev = {"schema": 1, "issues": [issue]}
        moved = copy.deepcopy(prev)
        moved["issues"][0]["baseline"][PL]["archivo_id"] = "900002"
        ci_doc, census = {"bills": [{"proyecto_ley": PL}]}, {"bills": [{"id": PL}]}
        fails = ci.check_invariants(prev, moved, {"reviews": []}, [PL], ci_doc, census)
        self.assertTrue(any("baseline" in f and "immutable" in f for f in fails), fails)
        filled = copy.deepcopy(prev)
        filled["issues"][0]["baseline"][PL]["pdf_sha256"] = "abc"
        self.assertEqual(ci.check_invariants(prev, filled, {"reviews": []}, [PL], ci_doc, census), [])
        import build_web

        pinned = build_web.cg_pin({"id": PL, "pdf": "https://api.congreso.gob.pe/spley-portal-service/archivo/OTAwMDAy/pdf",
                                   "stage": "Texto sustitutorio"}, cur["baseline"][PL])
        self.assertEqual(pinned["pdf"], "https://api.congreso.gob.pe/spley-portal-service/archivo/NDE3NTE4/pdf")
        self.assertEqual(pinned["archivo"], "417518")

    # P5: a failed pdftotext run is never native text

    def test_p5_pdftotext_exit_code_and_fresh_usable_extractions(self):
        import subprocess

        import congreso_ci

        real = congreso_ci.subprocess.run
        long_text = ("Artículo 1. Texto parcial de la fórmula legal. " * 20).encode("utf-8")
        try:
            congreso_ci.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a[0], 1, stdout=long_text, stderr=b"Syntax Error")
            self.assertEqual(congreso_ci.extract_pdf_text(b"%PDF-1.7", allow_ocr=False), ("", "pdftotext_failed"))
            congreso_ci.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a[0], 0, stdout=long_text, stderr=b"")
            text, method = congreso_ci.extract_pdf_text(b"%PDF-1.7", allow_ocr=False)
            self.assertEqual(method, "pdftotext")
            self.assertTrue(text.startswith("Artículo 1."))

            def missing(*a, **k):
                raise FileNotFoundError("pdftotext")

            congreso_ci.subprocess.run = missing
            self.assertEqual(congreso_ci.extract_pdf_text(b"%PDF-1.7", allow_ocr=False), ("", "pdftotext_missing"))
        finally:
            congreso_ci.subprocess.run = real
        analysis = ci.analyze_pl(make_issue(), PL, obs(archivo="600010", text="", method="pdftotext_failed", stage="Texto sustitutorio"))
        self.assertFalse(analysis["positive_ok"] or analysis["negative_ok"])
        rows = [
            {"proyecto_ley": "A", "fetch_ok": True, "pdf_ok": True},
            {"proyecto_ley": "B", "fetch_ok": True, "pdf_ok": True},
            {"proyecto_ley": "C", "fetch_ok": False, "pdf_ok": False},
            {"proyecto_ley": "D", "fetch_ok": True, "pdf_ok": True},
            {"proyecto_ley": "E", "fetch_ok": True, "pdf_ok": False},
        ]
        texts = {"A": "x" * 400, "B": "corto", "C": "x" * 400, "D": "x" * 400, "E": "x" * 400}
        self.assertEqual(congreso_ci.fresh_usable_extractions(rows, texts, carried={"D"}), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
