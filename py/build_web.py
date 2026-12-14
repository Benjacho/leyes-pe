#!/usr/bin/env python3
"""Build the public static site for leyes-pe.crafter.ing from the audited data.

Inputs: catalog/pilot.json, data/{summary,findings,finding_theorems,deep_read,congreso_ci,
congreso_collisions,congreso_census_2026,axioms,mutation,manifest,lean_index,refs,theorem_locs}.json,
data/parsed/*.json, lean/lean-toolchain, lean/PeLaw/*.lean (every cited theorem is resolved to its exact
GitHub line and the line is checked to declare it) and, when present, data/raw/*.json (used to detect
segmentation gaps).

Outputs: web/data.json, web/mapa.json (the plano: every law, article, published finding,
broken reference and case pin), web/mapa-refs.json (every live reference as
[srcLaw, srcArt, dstLaw, dstArt, kind] indices), web/congreso.json (the bicameral 2026-2031
monitor: census, scanned bills, verified collisions with verbatim quotes), web/congreso-census.json
(all 1,155 expedientes of the 2026-2031 census as compact rows plus lookup tables, loaded lazily by
/congreso/mapa), the generated blocks inside web/index.html, web/mapa.html, web/congreso.html and
web/congreso/mapa.html (between <!-- build:NAME --> markers), every data-k number in those pages,
web/lint.html (generated <head> and FAQ) and web/lint-index.json (the static index of the client-side
linter: every law, article designation, repealed article, repealed law, stale agency and verbatim presets),
web/congreso/feed.xml (RSS 2.0 of the verified collisions and the active bills in agenda or with dictamen),
web/sitemap.xml, web/llms.txt, web/llms-full.txt, web/404.html and the cache-busting stamps for the
CSS, JS and JSON files. Every collision quote is checked:
bill and law quotes must be non-empty, every law_id must resolve in the catalog and every law
quote must appear verbatim in the SPIJ article; every proyecto_ley must resolve in congreso_ci.json.

    python3 py/build_web.py           build web/
    python3 py/build_web.py --check   exit 1 if web/ drifted from data/
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import congreso_issues  # noqa: E402
import export_obsidian  # noqa: E402
from tc.web import (  # noqa: E402
    build_lint_tc_index,
    build_tc_payload,
    render_method_tc,
    render_tc_page_blocks,
    render_tc_section,
)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PARSED = DATA / "parsed"
RAW = DATA / "raw"
WEB = ROOT / "web"
INDEX = WEB / "index.html"
NOT_FOUND = WEB / "404.html"
OUT = WEB / "data.json"

SITE = "https://leyes-pe.crafter.ing"
SPIJ = "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/{}"
SPLEY = "https://wb2server.congreso.gob.pe/spley-portal/#/expediente/{}/{}"
LIMA = timezone(timedelta(hours=-5))
MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

TYPES = {
    "contradiccion": "Contradicción lógica",
    "remision": "Remisión errónea",
    "inexistente": "Artículo inexistente",
    "derogada": "Norma o artículo derogado",
    "entidad": "Entidad reemplazada",
    "numeracion": "Numeración y redacción",
}
TYPE_OF_KIND = {
    "missingArt": "inexistente",
    "repealedArt": "derogada",
    "repealedLaw": "derogada",
    "staleAgency": "entidad",
    "duplicateArt": "numeracion",
    "skippedArt": "numeracion",
    "unbalancedDelims": "numeracion",
    "conflict": "contradiccion",
    "circular_definition": "contradiccion",
    "uncovered_case": "contradiccion",
    "mismatch": "remision",
    "stale_ref": "entidad",
    "ambiguous_term": "numeracion",
}
STATUS = {
    "verificado": "Caso verificado",
    "lectura": "Lectura jurídica verificada",
    "certificado": "Certificado automático",
    "retenido": "Señal retenida",
}
STATUS_ORDER = list(STATUS)

RAMAS = {
    "constitucional": "Constitucional",
    "civil": "Civil, familia y procesal civil",
    "penal": "Penal y ejecución penal",
    "administrativo": "Administrativo y control",
    "contratacion": "Contratación pública",
    "tributario": "Tributario",
    "laboral": "Laboral y servicio civil",
    "empresarial": "Societario, financiero y concursal",
    "consumidor": "Consumidor y competencia",
    "electoral": "Electoral y organismos autónomos",
    "descentralizacion": "Gobiernos regionales y locales",
    "ambiental": "Ambiental y recursos naturales",
    "finanzas": "Presupuesto y finanzas públicas",
    "digital": "Datos, gobierno digital e IA",
    "social": "Salud, educación y seguridad",
}
RAMA_OF = {
    "CON-1993": "constitucional", "LEY-31307": "constitucional", "LEY-28301": "constitucional",
    "DL-295": "civil", "RM-010-93-JUS": "civil", "LEY-27337": "civil", "DL-1049": "civil", "DL-1071": "civil",
    "DL-635": "penal", "DL-957": "penal", "DL-654": "penal",
    "DS-006-2026-JUS": "administrativo", "DS-004-2019-JUS": "administrativo", "DS-021-2019-JUS": "administrativo",
    "LEY-29158": "administrativo", "LEY-27658": "administrativo", "LEY-27815": "administrativo",
    "LEY-27785": "administrativo",
    "LEY-32069": "contratacion", "DS-009-2025-EF": "contratacion", "LEY-30225": "contratacion",
    "DS-082-2019-EF": "contratacion",
    "DS-133-2013-EF": "tributario", "DS-156-2004-EF": "tributario", "DS-179-2004-EF": "tributario",
    "DS-055-99-EF": "tributario",
    "DS-003-97-TR": "laboral", "LEY-29783": "laboral", "LEY-30057": "laboral",
    "LEY-26887": "empresarial", "LEY-27287": "empresarial", "LEY-27809": "empresarial", "LEY-26702": "empresarial",
    "LEY-29571": "consumidor", "DL-1034": "consumidor",
    "LEY-26859": "electoral", "LEY-28094": "electoral", "LEY-26486": "electoral", "LEY-26487": "electoral",
    "LEY-26497": "electoral", "LEY-30916": "electoral", "LEY-26520": "electoral",
    "LEY-27972": "descentralizacion", "LEY-27867": "descentralizacion",
    "LEY-28611": "ambiental", "LEY-26821": "ambiental", "LEY-29338": "ambiental", "LEY-27446": "ambiental",
    "LEY-26221": "ambiental",
    "DL-1440": "finanzas", "DL-1436": "finanzas", "DL-1252": "finanzas",
    "LEY-29733": "digital", "DS-016-2024-JUS": "digital", "DL-1412": "digital", "LEY-31814": "digital",
    "DS-115-2025-PCM": "digital",
    "LEY-26842": "social", "LEY-30220": "social", "LEY-27933": "social",
}
KIND_CITE = {
    "LEY": ("Ley", "la", "Ley"),
    "LEY ORGANICA": ("Ley", "la", "Ley"),
    "DECRETO LEGISLATIVO": ("Decreto Legislativo", "el", "D.L."),
    "DECRETO SUPREMO": ("Decreto Supremo", "el", "D.S."),
    "RESOLUCION MINISTERIAL": ("Resolución Ministerial", "la", "R.M."),
}

PARTIAL_DOCS = {"DL-635"}
HOLD_TITLES = {
    "cobertura": "Documento SPIJ parcial",
    "extraccion": "Omisión del segmentador",
}
HOLD_REASONS = {
    "cobertura": (
        "El documento SPIJ {spij} contiene solo una parte del Código Penal: su numeración se interrumpe y "
        "mezcla artículos de normas modificatorias. Que un artículo no figure en ese documento no prueba que no exista."
    ),
    "extraccion": (
        "El texto oficial del SPIJ sí contiene el art. {n}; el segmentador automático no lo separó. "
        "Es una señal de extracción, no un defecto de la norma."
    ),
}
MUTATION_LABELS = {
    "neg_ref_to_repealed_claimed_live": "Presentar como vigente una remisión a un artículo derogado",
    "neg_missing_art_actually_exists": "Presentar como inexistente un artículo que sí existe",
    "neg_forged_quote_split": "Adulterar la cita literal que respalda un hallazgo",
    "neg_balanced_parens_claimed_unbalanced": "Presentar como desbalanceados unos paréntesis equilibrados",
    "neg_ds016_promoted_to_rango_ley": "Subir el reglamento D.S. N.° 016-2024-JUS al rango de ley",
    "neg_ley29733_quote_diez_to_veinte": "Cambiar “diez” por “veinte” en la cita de la Ley N.° 29733, art. 40",
    "neg_pi_votes_quorum_minus_one": "Aceptar una expulsión del TC con 4 votos en lugar de 5 (LOTC art. 5)",
    "neg_tc_fallo_quote_tamper": "Alterar el artículo citado en el fallo de la STC 00020-2015-PI/TC",
    "neg_effective_same_day": "Aplicar una sentencia del TC el mismo día de su publicación (Const. art. 204)",
    "neg_overrule_reversed": "Invertir el orden temporal al dejar sin efecto un precedente del TC",
    "neg_post2021_prec_four_votes": "Aceptar un precedente posterior a julio 2021 con 4 votos en lugar de 5 (Ley 31307 art. VI TP)",
    "neg_amparo_promoted_to_pi": "Presentar el amparo STC 01124-2001-AA/TC como proceso de inconstitucionalidad",
    "neg_spij_mismatched_phrase": "Emparejar en TCEvidence una frase del SPIJ que no coincide con el fallo del TC",
    "neg_overrule_downgraded_to_specifies": "Rebajar la derogación de 03741-2004-PA/TC a una simple precisión sin dejarla sin efecto",
}
ESTADOS = {
    "EN AGENDA DEL PLENO": "En agenda del Pleno",
    "EN AGENDA DEL PLENO DEL SENADO": "En agenda del Pleno del Senado",
    "EN AGENDA DEL PLENO DEL CONGRESO DE LA REPÚBLICA": "En agenda del Pleno del Congreso",
    "EN DEBATE - PLENO": "En debate en el Pleno",
    "EN RECONSIDERACIÓN": "En reconsideración",
    "CON DICTAMEN": "Con dictamen",
    "APROBADO": "Aprobado",
    "EN COMISIÓN": "En comisión",
    "PRESENTADO": "Presentado",
    "Expediente de propuesta legislativa remitida al senado de la república": "Remitido al Senado",
    "AUTÓGRAFA": "Autógrafa",
    "PUBLICADA": "Publicada",
    "Publicada en el Diario Oficial El Peruano": "Publicada en El Peruano",
    "ARCHIVADO": "Archivado",
    "Archivado de Plano": "Archivado de plano",
    "RETIRADO": "Retirado",
    "Retirado por su Autor": "Retirado por su autor",
    "DESAPROBADO": "Desaprobado",
}
CG_CAT = {
    "choque_constitucional": "Choque constitucional",
    "colision_ley_vigente": "Colisión con ley vigente",
    "tecnica_legislativa": "Técnica legislativa",
    "colision_entre_proyectos": "Colisión entre proyectos",
}
CG_CAT_TONE = {"choque_constitucional": "alert", "colision_ley_vigente": "alert", "tecnica_legislativa": "amber",
               "colision_entre_proyectos": "amber"}
CG_TIER = {
    "agenda": {"label": "Agenda y debate", "short": "Agenda y debate"},
    "dictamen": {"label": "Con dictamen", "short": "Con dictamen"},
    "comision": {"label": "Senado y Congreso en comisión", "short": "En comisión"},
    "aprobado": {"label": "Aprobados", "short": "Aprobados"},
    "publicado": {"label": "Publicados en El Peruano", "short": "Publicados"},
    "archivado": {"label": "Archivados, retirados o desaprobados", "short": "Archivados"},
}
CG_TIER_BASE = ("agenda", "dictamen", "aprobado", "comision")
CG_TIER_WORDS = {"publicado": ("publicado en El Peruano", "publicados en El Peruano"),
                 "archivado": ("archivado, retirado o desaprobado", "archivados, retirados o desaprobados")}
CG_LAW_SHORT = {
    "CON-1993": "Constitución 1993",
    "DS-006-2026-JUS": "TUO LPAG 2026",
    "LEY-27446": "Ley SEIA",
    "LEY-27867": "LOGR 27867",
    "LEY-27972": "LOM 27972",
    "DL-1440": "D.L. 1440",
    "DL-295": "Código Civil",
    "LEY-28611": "LGA 28611",
}
SPLEY_PRESS = "Portal de Proyectos de Ley del Congreso (SPLey)"
SPLEY_TECH = "SPLey v3.5.0"
CG_SEV = {"alta": "Alta", "media": "Media"}
CG_CAMARAS = ["Diputados", "Senado", "Congreso"]
CG_PROPONENTE = {"PODER EJECUTIVO": "Poder Ejecutivo"}
CG_MODELS = {
    "anthropic/claude-opus-5.5": "Claude Opus 5.5",
    "openai/gpt-6.2-sol": "GPT-6.2 Sol",
    "google/gemini-4-hydrogen": "Gemini 4 Hydrogen",
}
CG_STAGES = (
    "Texto sustitutorio",
    "Texto aprobado en Diputados (dictamen Senado)",
    "Dictamen en mayoría",
    "Proyecto de ley",
    "Documento de expediente",
    "sin_archivo",
)
CG_STAGE_LABEL = {"sin_archivo": "Sin archivo en el SPLey"}
SPLEY_PDF = "https://api.congreso.gob.pe/spley-portal-service/archivo/{}/pdf"
CG_ISSUES = DATA / "congreso_issues.json"
CG_STATE_TONE = {
    congreso_issues.ABIERTO: "alert",
    congreso_issues.CAMBIO_TEXTO_REVISAR: "amber",
    congreso_issues.APROBADO_CON_ERROR: "alert",
    congreso_issues.ARCHIVADO: "neutral",
    congreso_issues.CORREGIDO_VERIFICADO: "live",
}
CG_LEAD = "00040-2026-2031-S"
CG_LEAD_FEATURED = "PL_MAPE_4"
CG_LEAD_NAME = "Proyecto de Ley de la Pequeña Minería y Minería Artesanal"
CG_LEAD_TITLE_KEY = "PEQUEÑA MINERÍA Y MINERÍA ARTESANAL"
CG_HOME = ("PL_MAPE_4", "PL_MED_1", "PL_CROSS_LOGR60_I")
CG_NOTE_BILL = "00371-2026-2031-CD"
CG_SECTIONS = {"exposicion_motivos": "exposición de motivos", "formula_legal": "fórmula legal"}
CG_LOCATOR = {
    ("CON-1993", "2", "Nadie será procesado"): ("inc. 24, lit. d)", "24. A la libertad y a la seguridad personales", "d. "),
    ("CON-1993", "139", "Tampoco puede dejar"): ("inc. 2", "2. La independencia en el ejercicio de la función jurisdiccional", ""),
    ("DL-1440", "34", "Las disposiciones legales"): ("num. 34.2", "", "34.2 "),
    ("DS-006-2026-JUS", "230", "4. Tipicidad"): ("num. 4", "", ""),
    ("DS-006-2026-JUS", "TP-IV", "1.15. Principio"): ("num. 1.15", "", ""),
    ("DS-006-2026-JUS", "TP-II", "Las leyes que crean"): ("num. 2", "", "2. "),
    ("DS-006-2026-JUS", "61", "La competencia de las entidades"): ("num. 61.1", "", "61.1 "),
    ("LEY-27867", "60", "h) Formular"): ("lit. h)", "", ""),
}

CG_CENSUS_PINNED = {"captured_at_utc": "2026-12-11T00:45:42.592484+00:00", "total": 1155, "scanned": 102}
CG_CENSUS_CAMARAS = {
    "D": {"key": "diputados", "label": "Diputados", "full": "Cámara de Diputados", "code": "CD", "path": "diputados"},
    "S": {"key": "senado", "label": "Senado", "full": "Senado de la República", "code": "S", "path": "senado"},
    "C": {"key": "congreso", "label": "Congreso", "full": "Congreso de la República", "code": "CR", "path": "congreso"},
}
CG_CENSUS_STAGES = {
    "agenda": {"label": "En agenda / debate", "short": "Agenda y debate"},
    "dictamen": {"label": "Con dictamen", "short": "Con dictamen"},
    "aprobado": {"label": "Aprobado / Remitido al Senado", "short": "Aprobado / al Senado"},
    "comision": {"label": "En comisión", "short": "En comisión"},
    "presentado": {"label": "Presentado", "short": "Presentado"},
    "publicado": {"label": "Publicado en El Peruano", "short": "Publicado"},
    "archivado": {"label": "Archivado / Retirado", "short": "Archivado / retirado"},
}
CG_CENSUS_ESTADOS = {
    "EN AGENDA DEL PLENO": ("agenda", ESTADOS["EN AGENDA DEL PLENO"]),
    "EN AGENDA DEL PLENO DEL SENADO": ("agenda", ESTADOS["EN AGENDA DEL PLENO DEL SENADO"]),
    "EN AGENDA DEL PLENO DEL CONGRESO DE LA REPÚBLICA": ("agenda", ESTADOS["EN AGENDA DEL PLENO DEL CONGRESO DE LA REPÚBLICA"]),
    "EN DEBATE - PLENO": ("agenda", ESTADOS["EN DEBATE - PLENO"]),
    "EN RECONSIDERACIÓN": ("agenda", ESTADOS["EN RECONSIDERACIÓN"]),
    "CON DICTAMEN": ("dictamen", ESTADOS["CON DICTAMEN"]),
    "APROBADO": ("aprobado", ESTADOS["APROBADO"]),
    "Expediente de propuesta legislativa remitida al senado de la república": ("aprobado", "Remitido al Senado"),
    "EN COMISIÓN": ("comision", ESTADOS["EN COMISIÓN"]),
    "PRESENTADO": ("presentado", ESTADOS["PRESENTADO"]),
    "Publicada en el Diario Oficial El Peruano": ("publicado", "Publicada en El Peruano"),
    "Archivado de Plano": ("archivado", "Archivado de plano"),
    "ARCHIVADO": ("archivado", "Archivado"),
    "Retirado por su Autor": ("archivado", "Retirado por su autor"),
    "RETIRADO": ("archivado", "Retirado"),
    "AUTÓGRAFA": ("aprobado", ESTADOS["AUTÓGRAFA"]),
    "PUBLICADA": ("publicado", ESTADOS["PUBLICADA"]),
    "DESAPROBADO": ("archivado", ESTADOS["DESAPROBADO"]),
}
CG_CENSUS_PROPONENTE = {**CG_PROPONENTE, "CÁMARA DE DIPUTADOS - ACTUALIZACIÓN": "Cámara de Diputados (actualización)"}
CG_CENSUS_REVIEW = ("otro", "escaneado", "nota", "limpio", "choque")
CG_TITLE_PREFIXES = (
    "",
    "PROPOSICIÓN LEGISLATIVA QUE ",
    "PROPOSICIÓN LEGISLATIVA DE ",
    "PROPOSICIÓN DE RESOLUCIÓN LEGISLATIVA ",
    "PROPUESTA LEGISLATIVA REMITIDA POR LA CÁMARA DE DIPUTADOS - ",
    "PROYECTO DE RESOLUCIÓN LEGISLATIVA ",
    "PROPOSICIÓN LEGISLATIVA ",
)
CG_CENSUS_EPOCH = "2026-01-01"
CGMAP_TITLE = "Mapa del Congreso 2026-2031 · leyes-pe"
CGMAP_H1 = "Mapa del Congreso 2026-2031"

MAPA_OUT = WEB / "mapa.json"
MAPA_REFS = WEB / "mapa-refs.json"
MAPA_HTML = WEB / "mapa.html"
CONGRESO_HTML = WEB / "congreso.html"
CONGRESO_OUT = WEB / "congreso.json"
CONGRESO_MAPA_HTML = WEB / "congreso" / "mapa.html"
CENSUS_SRC = DATA / "congreso_census_2026.json"
CENSUS_OUT = WEB / "congreso-census.json"
OG_IMAGES = {"og.png": (1200, 630), "og-mapa.png": (1200, 630), "og-congreso.png": (1200, 630), "og-lint.png": (1200, 630), "og-tc.png": (1200, 630)}
SITEMAP_OUT = WEB / "sitemap.xml"
LLMS_OUT = WEB / "llms.txt"
LLMS_FULL_OUT = WEB / "llms-full.txt"
REPO_URL = "https://github.com/crafter-research/leyes-pe"
LINT_HTML = WEB / "lint.html"
LINT_INDEX_OUT = WEB / "lint-index.json"
FEED_OUT = WEB / "congreso" / "feed.xml"
THEOREM_LOCS = DATA / "theorem_locs.json"
TC_OUT = WEB / "tc.json"
TC_HTML = WEB / "tc.html"
VAULT_HTML = WEB / "vault.html"
VAULT_INDEX = WEB / "vault-index.json"
EXPORT_SCRIPT = ROOT / "py" / "export_dataset.py"
RELEASE_TAG = "v0.5.0"
RELEASE_URL = f"{REPO_URL}/releases/tag/{RELEASE_TAG}"
RELEASE_ASSETS = ("leyes-pe-articulos.jsonl", "leyes-pe-congreso-2026.jsonl", "leyes-pe-hallazgos.jsonl", "SHA256SUMS.txt")
RELEASE_VAULT = "leyes-pe-obsidian-vault.zip"
CI_URL = f"{REPO_URL}/actions/workflows/verify.yml"
PYPI_URL = "https://pypi.org/project/leyes-pe/"
LINT_PY = ROOT / "py" / "lint.py"
RELEASE_VAULT_BYTES = 2_720_000
CLI_CMD = "uvx leyes-pe lint --preset ley-32069"
CHANGELOG_HTML = WEB / "changelog.html"
CHANGELOG_TITLE = "Changelog · leyes-pe"
NAV = (("/mapa", "Mapa"), ("/vault", "Vault"), ("/tc", "TC"), ("/congreso", "Congreso"), ("/lint", "Linter"))
TOPBARS = {
    "web/index.html": {"current": ""},
    "web/mapa.html": {"current": "/mapa", "png": ("m-png", "Descargar PNG de 1200 por 675 píxeles")},
    "web/vault.html": {"current": "/vault"},
    "web/tc.html": {"current": "/tc"},
    "web/congreso.html": {"current": "/congreso", "rss": True},
    "web/congreso/mapa.html": {"current": "/congreso", "rss": True,
                               "png": ("cgx-png", "Descargar PNG de 1200 por 675 píxeles de la escala activa")},
    "web/lint.html": {"current": "/lint"},
    "web/changelog.html": {"current": ""},
}
CG_HOME_ROWS = {
    "PL_MAPE_4": ("Ley MAPE", "Art. 307-A tipifica minería sin exigir ilicitud"),
    "PL_MED_1": ("Medicamentos", "Altera contratos de salud vigentes en 90 días (Const. art. 62)"),
    "PL_CROSS_LOGR60_I": ("Choque cruzado", "Dos bancadas insertan literales i) distintos en el art. 60 de la LOGR"),
}
HIER_TIER_NOTE = {
    "constitucional": "Constitución Política de 1993",
    "rangoLey": "Leyes, decretos legislativos y de urgencia, ordenanzas",
    "decretoSupremo": "Reglamentos aprobados por decreto supremo",
    "resolucionMinisterial": "Actos de un solo ministro",
}
HIER_STRIP = (
    {
        "case": "DR_016_2024_130_VS_29733_40",
        "tone": "live",
        "title": "Ley 29733 prevalece sobre el D.S. 016-2024-JUS",
        "text": "Tope de 10 UIT en la ley (art. 40) frente a 100 UIT en el reglamento (art. 130.2). "
                "Que el reglamento sea posterior no lo salva.",
        "href": "#h-DR_016_2024_130_VS_29733_40",
        "cta": "Ver la ficha",
    },
    {
        "case": "LEY-32069:89",
        "tone": "alert",
        "title": "Ley 32069, arts. 89.2 y 89.3",
        "text": "Misma ley, mismo rango y misma fecha: ni el rango, ni la regla especial, ni la fecha "
                "permiten elegir entre el tope y el piso.",
        "href": "#caso-01",
        "cta": "Ver el caso 01",
    },
)
HIERARCHY = DATA / "hierarchy.json"
ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
HIER_WEB = {
    "LEY-32069:89": {
        "surface": "case01",
        "target": "DR_32069_89_UNSAT",
        "lead": "Sin criterio de solución:",
        "text": "misma ley, mismo rango, misma fecha. El 89.3 desplaza el tope del 10 % para MYPE, no el piso de una UIT.",
        "theorems": ("PeLaw.HierarchyCases.ley32069_art89_2_unresolved", "PeLaw.HierarchyCases.ley32069_art89_3_mype_unresolved"),
    },
    "DR_016_2024_130_VS_29733_40": {
        "surface": "entry",
        "target": "DR_016_2024_130_VS_29733_40",
        "lead": "Prevalece la ley sobre el reglamento",
        "text": "",
        "theorems": ("PeLaw.HierarchyCases.ds016_130_2_defeated_by_ley29733_40",),
    },
    "PL_00721_2": {
        "surface": "congreso",
        "target": "PL_00721_2",
        "lead": "Sin criterio de solución dentro del proyecto:",
        "text": "debe corregirse antes de votarse.",
        "theorems": ("PeLaw.HierarchyCases.pl00721_tramos_unresolved",),
    },
}
HIER_LATIN = re.compile(r"\blex\s+(?:superior|specialis|posterior)\b|antinomi|derrotable|defeasib", re.I)
CG_THEOREMS = {
    "PL_00721_2": (
        "PeLaw.Logic.pl00721_tima_overlap_40k",
        "PeLaw.Logic.pl00721_tima_overlap_100k",
        "PeLaw.Logic.pl00721_tima_gap_above_1m",
    ),
}
MAPA_PINNED = {"laws": 85, "articles": 11032, "inForce": 10391, "repealed": 641, "refsLive": 2817, "published": 93}
RAMA_SHORT = {
    "constitucional": "Constitucional",
    "civil": "Civil",
    "penal": "Penal",
    "administrativo": "Administrativo",
    "contratacion": "Contratación",
    "tributario": "Tributario",
    "laboral": "Laboral",
    "empresarial": "Societario",
    "consumidor": "Consumo",
    "electoral": "Electoral",
    "descentralizacion": "Regional y local",
    "ambiental": "Ambiental",
    "finanzas": "Finanzas",
    "digital": "Datos e IA",
    "social": "Social",
}
LAW_LBL = {
    "CON-1993": "Constitución",
    "DL-295": "Código Civil",
    "RM-010-93-JUS": "CPC",
    "DL-635": "Código Penal",
    "DL-957": "NCPP",
    "DL-654": "C. Ejecución Penal",
    "DS-133-2013-EF": "Código Tributario",
    "LEY-31307": "C. Proc. Constitucional",
    "LEY-29571": "C. Consumidor",
    "LEY-27337": "C. Niños y Adolescentes",
    "LEY-32069": "Ley 32069",
    "DS-009-2025-EF": "Reglamento 32069",
    "LEY-30225": "Ley 30225",
    "DS-082-2019-EF": "TUO 30225",
    "DS-006-2026-JUS": "TUO LPAG 2026",
    "DS-004-2019-JUS": "TUO LPAG 2019",
    "LEY-26859": "Ley de Elecciones",
    "LEY-26887": "Ley de Sociedades",
    "LEY-26702": "Ley SBS",
    "LEY-27287": "Títulos Valores",
    "LEY-31814": "Ley de IA",
}
LAW_MAJOR = ["CON-1993", "DL-295", "RM-010-93-JUS", "DL-635", "DL-957", "LEY-32069", "DS-006-2026-JUS"]
REF_KINDS = ["internal", "external_in_catalog", "relative_anterior", "relative_precedente", "relative_siguiente"]
BROKEN_KINDS = ("missingArt", "repealedArt", "repealedLaw")
CASE_PINS = {
    "01": ("mark", "DR_32069_89_UNSAT"),
    "02": ("ghost", "F_0af0932979"),
    "03": ("mark", "F_6fe3ed81eb"),
    "04": ("ghost", "F_5a367821fa"),
    "05": ("mark", "DR_32069_100_2_REF"),
    "06": ("mark", "DR_31814_3_CIRCULAR"),
}
GHOST_NOTE = {"04": "Const. 1979"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def ws(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def fix_no(s: str) -> str:
    return re.sub(r"\bN\s*[º°]\s*", "N.° ", s)


def fecha_larga(iso: str) -> str:
    d = datetime.fromisoformat(iso[:10])
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(iso: str) -> str:
    d = datetime.fromisoformat(iso[:10])
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def miles(n: int) -> str:
    return f"{n:,}"


def lead_int(num: str | None) -> int | None:
    m = re.match(r"(\d+)", num or "")
    return int(m.group(1)) if m else None


def art_label(num: str, long: bool = False) -> str:
    word = "artículo" if long else "art."
    if num.startswith("TP-"):
        return f"{word} {num[3:]} del Título Preliminar"
    if num.upper() == "UNICO":
        return "artículo único"
    return f"{word} {num}"


def ends_closed(s: str) -> bool:
    return bool(s) and s[-1] in ".;:)”\""


def display_quote(q: str, cut_start: bool) -> str:
    q = ws(q)
    if not q:
        return ""
    head = "…" if cut_start or q[0].islower() else ""
    tail = "" if ends_closed(q) else "…"
    return f"{head}{q}{tail}"


def joiner(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " y " + items[-1]


def region_name(raw: str) -> str:
    small = {"de", "del", "la", "las", "los", "y"}
    words = raw.lower().split()
    s = " ".join(w if i and w in small else w.capitalize() for i, w in enumerate(words))
    return s.replace("de la Libertad", "de La Libertad")


class Law:
    def __init__(self, cat: dict, man: dict, parsed: dict):
        self.id = cat["id"]
        self.spij = cat["spij_id"]
        self.kind = cat["kind"]
        self.number = cat["number"]
        self.status = cat["status"]
        self.repealed_by = cat.get("repealed_by")
        self.tier = cat["tier"]
        self.aliases = cat.get("aliases", [])
        self.fecha = parsed.get("fecha_publicacion") or man.get("fechaPublicacion") or ""
        self.sha256 = man["sha256"]
        self.articles = parsed["articles"]
        ints = [n for n in (lead_int(a["num"]) for a in self.articles) if n is not None]
        self.last_num = max(ints) if ints else None
        if self.kind == "CONSTITUCION":
            self.cite = "Constitución Política del Perú de 1993"
            self.title = self.cite
            self.short = self.cite
            self.gender = "la"
            self.abbr = "Constitución de 1993"
        elif self.kind == "ORDENANZA":
            region = region_name(cat.get("region") or "")
            self.cite = f"Ordenanza Regional {fix_no(self.number)}"
            self.title = region
            self.short = f"{self.cite} ({region})"
            self.gender = "la"
            self.abbr = self.cite
        else:
            word, gender, abbr = KIND_CITE[self.kind]
            self.cite = f"{word} N.° {self.number}"
            self.gender = gender
            self.abbr = f"{abbr} N.° {self.number}"
            self.short = fix_no(cat["short_name"])
            self.title = re.sub(r"\s*\([^()]*\)\s*$", "", self.short)
        self.rama = "descentralizacion" if self.tier == "regional" else RAMA_OF[self.id]
        self.url = SPIJ.format(self.spij)

    def art(self, num: str) -> list[dict]:
        return [a for a in self.articles if a["num"] == num]

    def header_title(self, num: str) -> str:
        arts = self.art(num)
        if not arts:
            raise SystemExit(f"{self.id}: art. {num} not found")
        return re.sub(r"^Art[íi]culo\s+\S+?\s*[.\-]+\s*", "", arts[0]["header"]).strip()

    def find_header(self, title: str) -> str:
        for a in self.articles:
            if re.match(rf"^Art[íi]culo\s+\S+?\s*[.\-]+\s*{re.escape(title)}\s*$", a["header"]):
                return a["num"]
        raise SystemExit(f"{self.id}: no article titled {title!r}")


def art_heading(law: Law | None, num: str | None) -> tuple[str, str]:
    if not law or not num:
        return "", ""
    arts = law.art(num)
    if not arts:
        return "", ""
    raw = arts[0]["header"]
    body = re.sub(r"^Art[íi]culo\s+\S+?\s*[.\-]+\s*", "", raw).strip()
    if body.startswith("Art") or body == raw:
        return "", ""
    display = re.sub(r"[\s.:\-]+$", "", body)
    if len(raw) >= 160 or len(display) > 90 or not display:
        return "", body
    return display, body


def de(law: Law) -> str:
    t = law.title
    if law.kind == "CONSTITUCION":
        return "de la Constitución Política de 1993"
    if re.match(r"(Código|Nuevo Código|TUO|Reglamento)\b", t):
        return f"del {law.short}"
    if re.match(r"Ley\b", t):
        return f"de la {law.short}"
    if law.kind == "ORDENANZA":
        return f"de la {law.short}"
    return f"{'del' if law.gender == 'el' else 'de la'} {law.cite} ({t})"


def named(law: Law) -> str:
    if law.title == law.cite:
        return f"{law.gender} {law.cite}"
    return f"{law.gender} {law.cite} ({law.title})"


def derogad(law: Law) -> str:
    return "derogada" if law.gender == "la" else "derogado"


def link(law: Law) -> dict:
    return {"law": law.id, "label": law.cite, "spij": law.spij, "url": law.url}


def norm_text(s: str) -> str:
    return ws(s).replace("“", '"').replace("”", '"')


def has_quote(law: Law, num: str, text: str) -> bool:
    needle = norm_text(text)
    return any(needle in norm_text(a["text"]) for a in law.art(num))


def require_quote(law: Law, num: str, text: str) -> None:
    if not has_quote(law, num, text):
        raise SystemExit(f"quote not found verbatim in {law.id} art. {num}: {text[:80]!r}")


def derogation_note(law: Law, num: str) -> str | None:
    for a in law.art(num):
        m = re.search(
            r"(Art[íi]culo derogado por .+?publicad[oa] el \d{1,2} (?:de )?[a-záéíóú]+(?: de)? \d{4})",
            ws(a["text"]),
        )
        if m:
            return m.group(1) + "."
    return None


_RAW_CACHE: dict[str, str | None] = {}


def raw_text(law_id: str) -> str | None:
    if law_id in _RAW_CACHE:
        return _RAW_CACHE[law_id]
    paths = sorted(RAW.glob(f"{law_id}_*.json"))
    if not paths:
        _RAW_CACHE[law_id] = None
        return None
    parts: list[str] = []

    def walk(o):
        if isinstance(o, str):
            parts.append(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(load(paths[0]))
    s = html.unescape(re.sub(r"<[^>]+>", " ", " ".join(parts)))
    _RAW_CACHE[law_id] = re.sub(r"\s+", " ", s)
    return _RAW_CACHE[law_id]


def raw_has_article(law_id: str, num: str, cache: dict, key: str) -> bool:
    text = raw_text(law_id)
    if text is None:
        if key not in cache:
            raise SystemExit(f"data/raw/{law_id}_*.json missing and no previous check cached for {key}")
        return cache[key]
    pat = rf"Art[íi]culo\s+{re.escape(num)}(?:\s*[°º])?\s*(?:\.\s*-|-\s|–|\.\s+[A-ZÁÉÍÓÚÑ])"
    cache[key] = bool(re.search(pat, text))
    return cache[key]


def compute_holds(findings: list[dict], laws: dict[str, Law], cache: dict) -> dict[str, dict]:
    holds: dict[str, dict] = {}
    for f in findings:
        fid, k = f["id"], f["kind"]
        src = laws[f["src_law"]]
        rule, reason = None, None
        if (k in ("duplicateArt", "skippedArt") and src.id in PARTIAL_DOCS) or (
            k == "missingArt" and f["dst_law"] in PARTIAL_DOCS
        ):
            doc = laws[f["dst_law"] if k == "missingArt" else f["src_law"]]
            rule, reason = "cobertura", HOLD_REASONS["cobertura"].format(spij=doc.spij)
        elif k == "skippedArt" and raw_has_article(src.id, f["missing_num"], cache, fid):
            rule, reason = "extraccion", HOLD_REASONS["extraccion"].format(n=f["missing_num"])
        elif k == "missingArt" and raw_has_article(f["dst_law"], f["dst_art"], cache, fid):
            rule, reason = "extraccion", HOLD_REASONS["extraccion"].format(n=f["dst_art"])
        if rule:
            holds[fid] = {"rule": rule, "title": HOLD_TITLES[rule], "reason": reason}
    return holds


def describe(f: dict, laws: dict[str, Law]) -> tuple[str, str, str | None]:
    src = laws[f["src_law"]]
    dst = laws.get(f["dst_law"]) or src
    same = dst.id == src.id
    sa = art_label(f["src_art"])
    da = art_label(f.get("dst_art") or "")
    dref = "de la misma norma" if same else de(dst)
    k = f["kind"]
    note = None
    if k == "missingArt":
        n = lead_int(f["dst_art"])
        tail = ""
        if n and dst.last_num and n > dst.last_num and dst.id not in PARTIAL_DOCS:
            tail = f", cuyo articulado termina en el art. {dst.last_num}"
        title = f"Remite al {da} {dref}, que no existe"
        summary = f"El {sa} {de(src)} remite al {da} {dref}. Ese artículo no figura en el texto consolidado vigente del SPIJ{tail}."
    elif k == "repealedArt":
        title = f"Remite al {da} {dref}, derogado"
        summary = f"El {sa} {de(src)} remite al {da} {dref}, que el SPIJ registra como derogado."
        note = derogation_note(dst, f["dst_art"])
    elif k == "repealedLaw":
        rep = laws.get(dst.repealed_by or "")
        title = f"Cita {named(dst)}, {derogad(dst)}"
        by = f" por {rep.gender} {rep.cite}" if rep else ""
        summary = f"El {sa} {de(src)} sigue citando {named(dst)}, {derogad(dst)}{by}."
    elif k == "staleAgency":
        m = re.search(r"\bof [A-Z][A-Za-z0-9\-]*\.\s*(.+)$", f["reason"])
        tail = (" " + m.group(1).strip().rstrip(".") + ".") if m else ""
        title = f"Mención a una entidad reemplazada: {f['agency']}"
        summary = f"El {sa} {de(src)} conserva la denominación “{f['agency']}”.{tail}"
    elif k == "duplicateArt":
        times = int(re.search(r"appears (\d+) times", f["quote"]).group(1))
        title = f"El {sa} aparece {times} veces"
        summary = (
            f"La designación “Artículo {f['src_art']}” se repite {times} veces en el texto consolidado "
            f"{de(src)}, lo que impide citarlo sin ambigüedad."
        )
    elif k == "skippedArt":
        title = f"Falta el art. {f['missing_num']} en la numeración"
        summary = (
            f"El texto consolidado {de(src)} pasa del art. {f['prev_num']} al art. {f['next_num']} "
            f"sin que figure el art. {f['missing_num']}."
        )
    elif k == "unbalancedDelims":
        title = f"Paréntesis desbalanceados en el {sa}"
        summary = f"El {sa} {de(src)} contiene paréntesis sin pareja en el texto consolidado."
    else:
        raise SystemExit(f"unknown finding kind {k}")
    return title, summary, note


def cite_block(law: Law, art_text: str, quote: str, observation: str, anchor: str, label: str, snap: str,
               extra: str | None = None) -> str:
    head = f"{law.cite}, {art_text}." if law.title == law.cite else f"{law.cite}, {law.title}, {art_text}."
    lines = [head, f"Texto consolidado del SPIJ (MINJUSDH), ID {law.spij}, snapshot del {snap}."]
    if quote:
        lines.append(f"Cita: “{quote}”")
    lines.append(f"Observación: {observation.rstrip('.')}.")
    if extra:
        lines.append(extra)
    lines.append(f"Fuente oficial: {law.url}")
    lines.append(f"{label}: {SITE}/#{anchor}")
    return "\n".join(lines)


def auto_entry(f: dict, laws: dict[str, Law], theorems: dict, holds: dict, case_of: dict, snap: str) -> dict:
    src = laws[f["src_law"]]
    dst = laws.get(f["dst_law"]) or src
    title, summary, note = describe(f, laws)
    synthetic = f["kind"] in ("duplicateArt", "skippedArt")
    quote = "" if synthetic else display_quote(f["quote"], f.get("quote_pos", 0) > 0)
    hold = holds.get(f["id"])
    case = case_of.get(f["id"])
    status = "verificado" if case else ("retenido" if hold else "certificado")
    links = [link(src)] + ([link(dst)] if dst.id != src.id else [])
    extra = f"Estado: señal retenida ({hold['title'].lower()})." if hold else None
    heading, heading_full = art_heading(src, f["src_art"])
    _dh, dst_heading = art_heading(dst, f.get("dst_art")) if dst.id != src.id or f.get("dst_art") != f["src_art"] else ("", "")
    return {
        "id": f["id"],
        "origin": "auto",
        "status": status,
        "case": case,
        "type": TYPE_OF_KIND[f["kind"]],
        "kind": f["kind"],
        "rama": src.rama,
        "law": src.id,
        "art": f["src_art"],
        "artLabel": art_label(f["src_art"]),
        "artHeading": heading,
        "searchExtra": " ".join(x for x in (heading_full, dst_heading) if x),
        "dst": dst.id if dst.id != src.id else None,
        "dstArt": f.get("dst_art") or None,
        "agency": f.get("agency"),
        "title": title,
        "summary": summary,
        "impact": None,
        "quote": quote,
        "note": note,
        "hold": hold,
        "links": links,
        "theorems": list(theorems.get(f["id"], [])),
        "provenance": "Verificación estructural automática con prueba formal en Lean 4 (decide +kernel) sobre el snapshot del SPIJ.",
        "cite": cite_block(src, art_label(f["src_art"], True), quote, title, f"h-{f['id']}",
                           f"leyes-pe, hallazgo {f['id']}", snap, extra),
    }


def agreement_es(raw: str) -> str:
    parts = []
    if raw.startswith("2/2"):
        parts.append("señalado de forma independiente por dos familias de modelos")
    elif raw.startswith("1/2"):
        parts.append("señalado por una de dos familias de modelos")
    if "verificado en texto SPIJ" in raw:
        parts.append("cita verificada literalmente en el texto del SPIJ")
    if "teorema Lean" in raw:
        parts.append("conclusión aritmética probada en Lean 4")
    if not parts:
        return raw
    if "verificado en texto SPIJ" not in raw:
        parts.append("cita verificada literalmente en el texto del SPIJ")
    return joiner(parts)


def deep_entry(d: dict, laws: dict[str, Law], case_of: dict, snap: str) -> dict:
    law = laws[d["src_law"]]
    if not has_quote(law, d["src_art"], d["quote"]):
        print(f"warning: deep-read quote for {d['id']} not found verbatim in {law.id} art. {d['src_art']}", file=sys.stderr)
    thms: list[str] = []
    if d.get("lean_theorem"):
        parts = [p.strip() for p in d["lean_theorem"].split("/")]
        ns = parts[0].rsplit(".", 1)[0] if "." in parts[0] else ""
        thms = [p if "." in p or not ns else f"{ns}.{p}" for p in parts]
    case = case_of.get(d["id"])
    quote = display_quote(d["quote"], False)
    heading, heading_full = art_heading(law, d["src_art"])
    return {
        "id": d["id"],
        "origin": "lectura",
        "status": "verificado" if case else "lectura",
        "case": case,
        "type": TYPE_OF_KIND[d["kind"]],
        "kind": d["kind"],
        "rama": law.rama,
        "law": law.id,
        "art": d["src_art"],
        "artLabel": art_label(d["src_art"]),
        "artHeading": heading,
        "searchExtra": heading_full,
        "dst": None,
        "dstArt": None,
        "agency": None,
        "title": d["title"],
        "summary": d["explanation"],
        "impact": d.get("legal_impact"),
        "quote": quote,
        "note": None,
        "hold": None,
        "links": [link(law)],
        "theorems": thms,
        "provenance": f"Lectura jurídica asistida por modelos de lenguaje: {agreement_es(d['agreement'])}.",
        "cite": cite_block(law, art_label(d["src_art"], True), quote, d["title"], f"h-{d['id']}",
                           f"leyes-pe, hallazgo {d['id']}", snap),
    }


def facts(laws: dict[str, Law], findings: list[dict]) -> dict:
    new, old = laws["DS-006-2026-JUS"], laws["DS-004-2019-JUS"]
    presc_new = new.find_header("Prescripción")
    presc_old = old.find_header("Prescripción")
    note580 = derogation_note(laws["DL-295"], "580")
    if not note580 or "1384" not in note580 or "2018" not in note580:
        raise SystemExit("DL-295 art. 580 derogation note changed; re-review case 03")
    stale = [f for f in findings if f["kind"] == "repealedLaw" and f["dst_law"] == "DS-004-2019-JUS"]
    by_law: dict[str, list[str]] = {}
    for f in stale:
        by_law.setdefault(f["src_law"], []).append(f["src_art"])
    groups = []
    for lid, arts in sorted(by_law.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        arts = sorted(set(arts), key=lambda a: (lead_int(a) or 0, a))
        word = "arts." if len(arts) > 1 else "art."
        groups.append(f"{word} {joiner(arts)} {'de la' if laws[lid].gender == 'la' else 'del'} {laws[lid].abbr}")
    return {
        "lpag_new_date": fecha_larga(new.fecha),
        "lpag_new_last": str(new.last_num),
        "lpag_presc_new": presc_new,
        "lpag_presc_old": presc_old,
        "lpag_presc_old_title": old.header_title(presc_old),
        "lpag_presc_new_title": new.header_title(presc_new),
        "lpag_stale_n": str(len(stale)),
        "lpag_stale_list": joiner(groups),
        "con_last": str(laws["CON-1993"].last_num),
        "cc_580_note": note580,
        "stale_ids": [f["id"] for f in stale],
    }


def case_specs(F: dict, deep: dict, laws: dict[str, Law]) -> list[dict]:
    dr = deep
    return [
        {
            "n": "01",
            "rama": "Contratación pública",
            "type": "contradiccion",
            "norma": "Ley N.° 32069 · Art. 89, numerales 89.2 y 89.3",
            "sumario": "Multas imposibles entre 8 y 10 UIT (12.5 UIT en MYPE)",
            "title": "Multas imposibles para contratos de más de 8 y menos de 10 UIT (12.5 UIT si el proveedor es MYPE)",
            "quotes": [
                ("LEY-32069", "89", "Ley N.° 32069, art. 89.2",
                 "La multa no es menor de 3 % ni mayor del 10 % del monto de la oferta económica o del contrato. En ningún caso puede ser inferior a una UIT."),
                ("LEY-32069", "89", "Ley N.° 32069, art. 89.3",
                 "En el caso de las micro y pequeñas empresas, la multa no puede ser mayor al 8 % de la oferta económica o del contrato."),
            ],
            "checks": [
                ("LEY-32069", "89", "el Tribunal de Contrataciones Públicas puede imponer una multa por debajo de los montos indicados"),
                ("LEY-32069", "34", "cuyos montos sean iguales o inferiores a ocho Unidades Impositivas Tributarias (UIT)"),
            ],
            "problem": (
                "El numeral 89.2 fija dos límites que en ese tramo no pueden cumplirse a la vez: la multa no puede superar "
                "el 10 % del contrato, pero tampoco puede ser inferior a una UIT. En un contrato de 9 UIT el tope es 0.9 UIT "
                "y el piso, 1 UIT. Para las MYPE, el tope del 8 % del numeral 89.3 extiende el tramo imposible hasta 12.5 UIT. "
                "La excepción del numeral 89.4 solo alcanza a los contratos menores, es decir, a los de hasta 8 UIT (art. 34.1)."
            ),
            "impact": dr["DR_32069_89_UNSAT"]["legal_impact"],
            "lede": (
                "El art. 89.2 exige que la multa no supere el 10 % del contrato y que nunca sea menor de una UIT. "
                "Para contratos de más de 8 y menos de 10 UIT (12.5 UIT en MYPE) ningún monto cumple ambas reglas."
            ),
            "observation": (
                "Para contratos de más de 8 y menos de 10 UIT (12.5 UIT en MYPE) ninguna multa cumple a la vez el tope "
                "porcentual del art. 89 y el piso de una UIT"
            ),
            "cite_law": "LEY-32069",
            "cite_art": "artículo 89, numerales 89.2 y 89.3",
            "links": ["LEY-32069"],
            "entries": ["DR_32069_89_UNSAT"],
            "query": "32069",
            "theorems": [
                ("PeLaw.Logic.ley32069_art89_2_unsat_range",
                 "Para todo contrato c con 8 < c < 10 UIT, no existe multa m tal que m ≥ 1 UIT y m ≤ 10 % de c."),
                ("PeLaw.Logic.ley32069_art89_3_mype_unsat_range",
                 "Para todo contrato MYPE c con 8 < c < 12.5 UIT, no existe multa m tal que m ≥ 1 UIT y m ≤ 8 % de c."),
                ("PeLaw.Logic.ley32069_art89_2_unsat_9uit", "Instancia concreta: contrato de 9 UIT, tope de 0.9 UIT."),
                ("PeLaw.Logic.ley32069_art89_3_mype_unsat_10uit", "Instancia concreta: contrato MYPE de 10 UIT, tope de 0.8 UIT."),
            ],
            "evidence": [],
        },
        {
            "n": "02",
            "rama": "Sancionador · Contratación pública",
            "type": "inexistente",
            "norma": "Ley N.° 32069 · Arts. 92, 93 y 100 · D.S. N.° 006-2026-JUS",
            "sumario": f"Prescripción remitida al art. {F['lpag_presc_old']} de un TUO derogado",
            "title": f"La Ley de Contrataciones remite la prescripción al art. {F['lpag_presc_old']} del TUO de la LPAG, que ya no existe",
            "quotes": [
                ("LEY-32069", "93", "Ley N.° 32069, art. 93.1",
                 "Las infracciones establecidas en la presente ley prescriben, para efectos de las sanciones, a los cuatro años de cometida de acuerdo con la clasificación de tipos infractores, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS."),
            ],
            "checks": [
                ("LEY-32069", "100", "en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444"),
            ],
            "problem": (
                f"Los numerales 93.1 y 100.3 remiten la prescripción al “artículo {F['lpag_presc_old']}” del TUO de la Ley N.° 27444 "
                f"aprobado por el D.S. N.° 004-2019-JUS. Ese TUO fue derogado por el D.S. N.° 006-2026-JUS, publicado el "
                f"{F['lpag_new_date']}: en el texto vigente la prescripción está en el art. {F['lpag_presc_new']} y el articulado "
                f"termina en el art. {F['lpag_new_last']}. En total, {F['lpag_stale_n']} artículos vigentes siguen nombrando el "
                f"decreto derogado: {F['lpag_stale_list']}."
            ),
            "impact": (
                f"Quien invoque la prescripción ante el Tribunal de Contrataciones Públicas o el OECE debe reconstruir la "
                f"remisión: la prescripción, que el TUO derogado regulaba en el art. {F['lpag_presc_old']}, figura hoy en el "
                f"art. {F['lpag_presc_new']} del TUO vigente."
            ),
            "observation": (
                f"Los arts. 93.1 y 100.3 remiten al art. {F['lpag_presc_old']} del TUO de la Ley N.° 27444 aprobado por el "
                f"D.S. N.° 004-2019-JUS, derogado; en el TUO vigente (D.S. N.° 006-2026-JUS) la prescripción está en el "
                f"art. {F['lpag_presc_new']} y el articulado termina en el art. {F['lpag_new_last']}"
            ),
            "cite_law": "LEY-32069",
            "cite_art": "artículos 93, numeral 93.1, y 100, numeral 100.3",
            "links": ["LEY-32069", "DS-006-2026-JUS", "DS-004-2019-JUS"],
            "entries": ["F_0af0932979", "F_9d9d0b078b"] + [i for i in F["stale_ids"] if i != "F_8c8f33f534"],
            "query": "004-2019-JUS",
            "evidence": [
                ("D.S. N.° 004-2019-JUS · derogado", f"Art. {F['lpag_presc_old']} · {F['lpag_presc_old_title']}", "muted"),
                ("D.S. N.° 006-2026-JUS · vigente", f"Art. {F['lpag_presc_new']} · {F['lpag_presc_new_title']}", "live"),
                (f"Art. {F['lpag_presc_old']} en el TUO vigente", f"No existe: el texto termina en el art. {F['lpag_new_last']}", "alert"),
            ],
        },
        {
            "n": "03",
            "rama": "Civil · Tutela",
            "type": "derogada",
            "norma": "Código Civil (D.L. N.° 295) · Art. 549, inciso 4",
            "sumario": "Tutela: remisión al art. 580, derogado en 2018",
            "title": "El Código Civil sigue remitiendo al art. 580, derogado en 2018",
            "quotes": [
                ("DL-295", "549", "Código Civil, art. 549, inc. 4",
                 "4.- Por cesar la incapacidad del padre o de la madre en el caso del artículo 580."),
            ],
            "checks": [],
            "problem": (
                "El art. 549 enumera las causas por las que se acaba la tutela. Su inciso 4 depende del supuesto regulado "
                "en el art. 580, que el Decreto Legislativo N.° 1384 derogó en 2018. La causal remite hoy a un artículo "
                "sin contenido vigente."
            ),
            "impact": (
                "Quien invoque o cuestione la extinción de la tutela por esta causal no encuentra en el texto vigente el "
                "supuesto al que la norma remite."
            ),
            "observation": "El inciso 4 del art. 549 remite al art. 580, derogado por el Decreto Legislativo N.° 1384 (2018)",
            "cite_law": "DL-295",
            "cite_art": "artículo 549, inciso 4",
            "links": ["DL-295"],
            "entries": ["F_6fe3ed81eb"],
            "query": "Código Civil",
            "evidence": [
                ("Art. 549, inc. 4 · vigente", "Remite al art. 580", "muted"),
                ("Art. 580", "Derogado", "alert"),
                ("Nota del SPIJ", F["cc_580_note"], "muted"),
            ],
        },
        {
            "n": "04",
            "rama": "Penal y penitenciario",
            "type": "inexistente",
            "norma": "Código de Ejecución Penal (D.L. N.° 654) · Arts. I del TP y 114 · Código Penal (D.L. N.° 635)",
            "sumario": "Remisiones a la numeración de la Constitución de 1979",
            "title": "El Código de Ejecución Penal y el Código Penal citan artículos de la Constitución de 1979",
            "quotes": [
                ("DL-654", "114", "Código de Ejecución Penal, art. 114",
                 "Porta armas reglamentarias para el cumplimiento de sus funciones, observándose lo dispuesto por el artículo 285 de la Constitución Política del Perú."),
            ],
            "checks": [
                ("DL-654", "TP-I", "de acuerdo con el artículo 234 de la Constitución Política del Perú"),
                ("DL-635", "1", "En acatamiento del artículo 233 inciso 7) de la Constitución Política"),
            ],
            "problem": (
                "El art. I del Título Preliminar y el art. 114 del Código de Ejecución Penal remiten a los arts. 234 y 285 de "
                f"la “Constitución Política del Perú”. La Constitución vigente de 1993 termina en el art. {F['con_last']}: esas "
                "remisiones responden a la numeración de la Constitución de 1979, vigente cuando se promulgaron ambos códigos. "
                "El texto del Código Penal publicado en el SPIJ también invoca, en su exposición de motivos, el art. 233, inciso 7."
            ),
            "impact": (
                "Las bases constitucionales que se invocan para la ejecución de las penas y para el uso de armas por el "
                "personal de seguridad penitenciaria no tienen correlato literal en la Constitución vigente."
            ),
            "observation": (
                "El Código de Ejecución Penal (art. I del TP y art. 114) y el Código Penal remiten a los arts. 234, 285 y 233 "
                f"de la Constitución; la Constitución de 1993 termina en el art. {F['con_last']}"
            ),
            "cite_law": "DL-654",
            "cite_art": "artículos I del Título Preliminar y 114",
            "links": ["DL-654", "DL-635", "CON-1993"],
            "entries": ["F_6606f9630e", "F_5a367821fa", "F_d2b78c83d6"],
            "query": "Constitución",
            "evidence": [
                ("D.L. N.° 654 · art. I del TP", "Remite al art. 234 de la Constitución", "alert"),
                ("D.L. N.° 654 · art. 114", "Remite al art. 285 de la Constitución", "alert"),
                ("D.L. N.° 635 · exposición de motivos", "Invoca el art. 233, inciso 7", "alert"),
                ("Constitución de 1993", f"Último artículo: {F['con_last']}", "live"),
            ],
        },
        {
            "n": "05",
            "rama": "Contratación pública · Arbitraje",
            "type": "remision",
            "norma": "Ley N.° 32069 · Arts. 100.2, 74.1 y 75.3",
            "sumario": "Sanciones remitidas a una lista de infracciones",
            "title": "Rangos de sanción remitidos al artículo equivocado y un tribunal con nombre derogado",
            "quotes": [
                ("LEY-32069", "100", "Ley N.° 32069, art. 100.2",
                 dr["DR_32069_100_2_REF"]["quote"]),
                ("LEY-32069", "74", "Ley N.° 32069, art. 74.1 a)",
                 dr["DR_32069_74_STALE_TCE"]["quote"]),
            ],
            "checks": [
                ("LEY-32069", "94", "94.2. Constituyen infracciones pasibles de sanción"),
                ("LEY-32069", "95", "b) Multa."),
                ("LEY-32069", "95", "c) Retiro temporal del registro"),
                ("LEY-32069", "12", "c) Tribunal de Contrataciones Públicas"),
                ("LEY-32069", "75", "el Tribunal de Contrataciones del Estado"),
            ],
            "problem": (
                "El numeral 100.2 encarga al reglamento fijar los rangos de las sanciones “establecidas en los literales b) "
                "y c) del párrafo 94.2”. Pero el párrafo 94.2 no enumera sanciones, sino infracciones de las instituciones "
                "arbitrales. Las sanciones con rango (multa y retiro temporal) están en los literales b) y c) del art. 95. "
                "En la misma ley, los arts. 74.1 a) y 75.3 atribuyen la apelación al “Tribunal de Contrataciones del Estado”, "
                "aunque los arts. 12.1 c) y 16 denominan al órgano “Tribunal de Contrataciones Públicas”."
            ),
            "impact": dr["DR_32069_100_2_REF"]["legal_impact"],
            "observation": (
                "El art. 100.2 remite a los literales b) y c) del párrafo 94.2 (infracciones) en lugar del art. 95 "
                "(sanciones); los arts. 74.1 a) y 75.3 nombran al “Tribunal de Contrataciones del Estado”"
            ),
            "cite_law": "LEY-32069",
            "cite_art": "artículos 100, numeral 100.2, 74, numeral 74.1, y 75, numeral 75.3",
            "links": ["LEY-32069"],
            "entries": ["DR_32069_100_2_REF", "DR_32069_74_STALE_TCE"],
            "query": "Tribunal",
            "evidence": [
                ("Art. 94.2", "Enumera infracciones", "muted"),
                ("Art. 95 b) y c)", "Multa · Retiro temporal del registro", "live"),
                ("Arts. 12.1 c) y 16", "Tribunal de Contrataciones Públicas", "live"),
                ("Arts. 74.1 a) y 75.3", "Tribunal de Contrataciones del Estado", "alert"),
            ],
        },
        {
            "n": "06",
            "rama": "Inteligencia artificial",
            "type": "contradiccion",
            "norma": "Ley N.° 31814 · Art. 3 a) y c) · D.S. N.° 115-2025-PCM · Art. 3",
            "sumario": "IA: definición circular y remisión a un TUO derogado",
            "title": "La Ley de Inteligencia Artificial define la IA como tecnología emergente, y las tecnologías emergentes como IA",
            "quotes": [
                ("LEY-31814", "3", "Ley N.° 31814, art. 3 a)",
                 "a) Inteligencia artificial: Tecnología emergente de propósito general que tiene el potencial de mejorar el bienestar de las personas"),
                ("LEY-31814", "3", "Ley N.° 31814, art. 3 c)",
                 "c) Tecnologías emergentes: Tecnologías digitales capaces de generar soluciones innovadoras tales como la robótica, la analítica, la inteligencia artificial"),
            ],
            "checks": [
                ("DS-115-2025-PCM", "3", "aprobado mediante Decreto Supremo Nº 004-2019-JUS, o norma que lo sustituya"),
            ],
            "problem": (
                "El literal a) define la inteligencia artificial como una “tecnología emergente de propósito general” y solo "
                "describe sus efectos potenciales. El literal c) define las tecnologías emergentes enumerando, entre ellas, a "
                "la inteligencia artificial. Ninguna de las dos definiciones aporta un criterio propio. A su vez, el art. 3 del "
                "Reglamento (D.S. N.° 115-2025-PCM) delimita a las entidades públicas por remisión al TUO de la Ley N.° 27444 "
                "aprobado por el D.S. N.° 004-2019-JUS, hoy derogado; la cláusula “o norma que lo sustituya” permite "
                "reconducir esa remisión."
            ),
            "impact": dr["DR_31814_3_CIRCULAR"]["legal_impact"],
            "observation": (
                "El art. 3 de la Ley N.° 31814 define la IA como tecnología emergente (literal a) y las tecnologías "
                "emergentes como un conjunto que incluye la IA (literal c)"
            ),
            "cite_law": "LEY-31814",
            "cite_art": "artículo 3, literales a) y c)",
            "links": ["LEY-31814", "DS-115-2025-PCM"],
            "entries": ["DR_31814_3_CIRCULAR", "F_8c8f33f534"],
            "query": "31814",
            "evidence": [
                ("Art. 3 a)", "IA: “tecnología emergente”", "alert"),
                ("Art. 3 c)", "Tecnologías emergentes: incluyen la IA", "alert"),
                ("Reglamento, art. 3", "Cita el D.S. N.° 004-2019-JUS, derogado", "amber"),
            ],
        },
    ]


def validate_cases(cases: list[dict], laws: dict[str, Law], entry_ids: set[str], logic_src: str) -> None:
    seen: set[str] = set()
    for c in cases:
        for lid, num, _label, text in c["quotes"]:
            require_quote(laws[lid], num, text)
        for lid, num, text in c["checks"]:
            require_quote(laws[lid], num, text)
        for eid in c["entries"]:
            if eid not in entry_ids:
                raise SystemExit(f"case {c['n']}: entry {eid} not found in data")
            if eid in seen:
                raise SystemExit(f"case {c['n']}: entry {eid} assigned to two cases")
            seen.add(eid)
        for name, _stmt in c.get("theorems", []):
            if f"theorem {name.rsplit('.', 1)[1]}" not in logic_src:
                raise SystemExit(f"case {c['n']}: theorem {name} not in lean/PeLaw/Logic.lean")


def bill_view(b: dict, laws: dict[str, Law], dismissed: dict[str, str]) -> dict:
    alerts: dict[tuple, dict] = {}
    forms: list[dict] = []
    for i in ([] if b["proyecto_ley"] in dismissed else b["issues"]):
        k, art = i["kind"], i.get("art", "")
        q = display_quote(i.get("quote", ""), True) if i.get("quote") else ""
        if k in ("repealedLaw", "staleAgency"):
            if k == "repealedLaw":
                law = laws[re.search(r"derogada ([A-Z0-9\-]+)", i["message"]).group(1)]
                rep = laws.get(law.repealed_by or "")
                by = f" por {rep.gender} {rep.cite}" if rep else ""
                text, typ, chip = f"Cita {named(law)}, {derogad(law)}{by}.", "derogada", "Norma derogada"
            else:
                m = re.match(r"(?:Entidad obsoleta|Menciona la entidad reemplazada) '([^']+)'(?: en Art[íi]culo [^.]+)?\.\s*(.+)$",
                             i["message"])
                if not m:
                    raise SystemExit(f"{b['proyecto_ley']}: unrecognized staleAgency message {i['message']!r}")
                text, typ, chip = f"Menciona a {m.group(1)}. {m.group(2).rstrip('.')}.", "entidad", "Entidad reemplazada"
            key = (k, art, text)
            cur = alerts.setdefault(key, {"kind": k, "type": typ, "chip": chip, "art": art, "text": text, "quote": q, "n": 0})
            cur["n"] += 1
            if len(q) > len(cur["quote"]):
                cur["quote"] = q
        elif k == "missingArt":
            target = re.search(r"Art[íi]culo (\S+) inexistente", i["message"]).group(1)
            forms.append({"kind": k, "art": art, "text": f"Remisión por verificar al art. {target}", "quote": q})
        elif k == "duplicateArt":
            times = re.search(r"aparece (\d+) veces", i["message"]).group(1)
            forms.append({"kind": k, "art": art, "text": f"Numeración repetida: art. {art} ({times} veces)", "quote": ""})
        elif k == "unbalancedDelims":
            forms.append({"kind": k, "art": art, "text": f"Paréntesis desbalanceados en el art. {art}", "quote": ""})
        else:
            forms.append({"kind": k, "art": art, "text": ws(i["message"]), "quote": q})
    title = no_dash(ws(b["titulo"]))
    if len(title) >= 199 and not ends_closed(title):
        title += "…"
    method = b.get("extraction_method", "")
    m = re.match(r"vision_ocr_(\d+)p", method)
    method_label = (f"OCR ({m.group(1)} pág.)" if m.group(1) == "1" else f"OCR ({m.group(1)} págs.)") if m else "Texto del PDF"
    view = {
        "id": b["proyecto_ley"],
        "url": b.get("portal_url") or SPLEY.format(b["per_par_id"], b["pley_num"]),
        "fecha": b["fecha_presentacion"],
        "fechaCorta": fecha_corta(b["fecha_presentacion"]),
        "estado": ESTADOS.get(b["estado"], b["estado"]),
        "titulo": title,
        "articles": b["articles_scanned"],
        "method": method_label,
        "alerts": list(alerts.values()),
        "alertsRaw": sum(a["n"] for a in alerts.values()),
        "forms": forms,
    }
    if b["proyecto_ley"] in dismissed:
        view["dismissed"] = dismissed[b["proyecto_ley"]]
    return view


CHIP = {"contradiccion": "alert", "remision": "alert", "inexistente": "alert", "derogada": "alert",
        "entidad": "amber", "numeracion": "neutral"}
SUM_NORMA = {"01": "Ley N.° 32069 · Art. 89", "02": "Ley N.° 32069 · Arts. 93 y 100", "03": "Código Civil · Art. 549",
             "04": "D.L. N.° 654 y D.L. N.° 635", "05": "Ley N.° 32069 · Art. 100.2", "06": "Ley N.° 31814 · Art. 3"}
HOLD_SUMMARY = {
    "cobertura": "El documento del Código Penal en el SPIJ es parcial; no permite afirmar que los artículos citados no existan.",
    "extraccion": "El artículo sí está en el texto oficial del SPIJ; el segmentador automático no lo separó.",
}


def ext(url: str, text: str, cls: str = "") -> str:
    c = f' class="{cls}"' if cls else ""
    return f'<a{c} href="{esc(url)}" target="_blank" rel="noopener noreferrer">{text}</a>'


def render_quote(label: str, text: str) -> str:
    return (f'<figure class="quote"><blockquote><p>“{esc(text)}”</p></blockquote>'
            f'<figcaption>{esc(label)}</figcaption></figure>')


def render_case_head(c: dict) -> str:
    return (f'<header class="case-head"><span class="case-n">Caso {c["n"]}</span>'
            f'<span class="case-rama">{esc(c["rama"])}</span>'
            f'<span class="chip chip--{CHIP[c["type"]]}">{esc(TYPES[c["type"]])}</span></header>')


def render_case_foot(c: dict, laws: dict[str, Law]) -> str:
    items = "".join(
        f'<li>{ext(laws[l].url, esc(laws[l].abbr) + " <span>SPIJ " + esc(laws[l].spij) + "</span>")}</li>'
        for l in c["links"]
    )
    return (f'<footer class="case-foot"><ul class="src-links" aria-label="Fuentes oficiales">{items}</ul>'
            f'<div class="case-actions"><button type="button" class="btn-cite" data-cite="{esc(c["cite"])}">'
            f'Copiar cita jurídica</button>'
            + (lean_anchor(c["lean"]) if c.get("lean") else "")
            + f'<a class="btn-text" href="?q={esc(c["query"])}#explorador" data-q="{esc(c["query"])}">Ver en el explorador</a>'
            f'<a class="btn-text" href="/mapa?caso={c["n"]}">Ver en plano <span aria-hidden="true">↗</span></a>'
            + '</div></footer>')


def render_body(c: dict) -> str:
    return (f'<div class="case-body"><p><span class="lead-in">El problema.</span> {esc(c["problem"])}</p>'
            f'<p><span class="lead-in">Consecuencia práctica.</span> {esc(c["impact"])}</p></div>')


def render_case01(c: dict, laws: dict[str, Law]) -> str:
    quotes = "".join(render_quote(label, text) for _l, _n, label, text in c["quotes"])
    thms = "".join(
        f'<li><a class="thm-link" href="{esc(c["leanLinks"][n]["url"])}" target="_blank" rel="noopener noreferrer">'
        f'<code>{esc(n)}</code></a><span>{esc(s)} <a class="lean-link" href="{esc(c["leanLinks"][n]["url"])}" '
        f'target="_blank" rel="noopener noreferrer" aria-label="Teorema {esc(n)} en GitHub, línea '
        f'{c["leanLinks"][n]["line"]}">Lean 4 #L{c["leanLinks"][n]["line"]} <span aria-hidden="true">↗</span></a></span></li>'
        for n, s in c["theorems"]
    )
    head = (f'<header class="case-head"><span class="case-n">Caso {c["n"]}</span>'
            f'<span class="case-rama">{esc(SUM_NORMA[c["n"]])}</span>'
            f'<span class="chip chip--{CHIP[c["type"]]}">{esc(TYPES[c["type"]])}</span></header>')
    _l, _n, label, text = c["quotes"][0]
    return (head
            + f'<h3 class="lead-title" id="caso-01-t">{esc(c["sumario"])}</h3>'
            + f'<p class="lead-dek">{esc(c["lede"])}</p>'
            + render_quote(label, text)
            + (render_hier_note(c["hier"], "hier-note lead-hier") if c.get("hier") else "")
            + f'<details class="proof"><summary>Prueba formal y análisis completo</summary>'
            + f'<div class="quotes">{quotes}</div>' + render_body(c)
            + f'<ul class="thm-list">{thms}</ul>'
            + '<p class="proof-note">Montos expresados en milésimas de UIT; la táctica <code>omega</code> descarta '
              'cualquier multa entera que cumpla ambos límites.</p></details>'
            + render_case_foot(c, laws))


def render_hier_note(h: dict, cls: str = "hier-note") -> str:
    links = " ".join(lean_anchor(t) for t in h["theorems"])
    text = f" {esc(h['text'])}" if h["text"] else ""
    return f'<p class="{cls}"><strong class="hier-lead">{esc(h["lead"])}</strong>{text} {links}</p>'


def render_cases(cases: list[dict], laws: dict[str, Law]) -> str:
    rows = []
    for c in cases[1:]:
        quotes = "".join(render_quote(label, text) for _l, _n, label, text in c["quotes"])
        ev = "".join(f'<div class="ev ev--{tone}"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v, tone in c["evidence"])
        evidence = f'<dl class="evidence">{ev}</dl>' if ev else ""
        rows.append(
            f'<li class="ix-row"><details class="ix-d" id="caso-{c["n"]}">'
            f'<summary class="ix-s"><span class="ix-n">{c["n"]}</span>'
            f'<span class="ix-t">{esc(c["sumario"])}</span>'
            f'<span class="ix-law">{esc(SUM_NORMA[c["n"]])}</span>'
            f'<span class="ix-x" aria-hidden="true"></span></summary>'
            f'<div class="ix-body"><div class="ix-a">{render_case_head(c)}'
            f'<p class="case-norma">{esc(c["norma"])}</p>'
            f'<h3 class="case-title" id="caso-{c["n"]}-t">{esc(c["title"])}</h3>{render_body(c)}</div>'
            f'<div class="ix-b">{quotes}{evidence}</div>'
            + render_case_foot(c, laws) + '</div></details>'
            f'<a class="ix-map" href="/mapa?caso={c["n"]}" tabindex="-1">Ver en plano <span aria-hidden="true">↗</span></a></li>'
        )
    return f'<ol class="ix">{"".join(rows)}</ol>'


def no_dash(s: str) -> str:
    return re.sub(r"\s*[\u2013\u2014]\s*", " - ", s)


def cg_title(raw: str) -> str:
    t = no_dash(ws(raw))
    if len(t) >= 199 and not ends_closed(t):
        t += "…"
    return t


def cg_bill(b: dict) -> dict:
    pl = b["proyecto_ley"]
    if b["estado"] not in ESTADOS:
        raise SystemExit(f"{pl}: unmapped SPLey estado {b['estado']!r}; add a label to ESTADOS")
    if b["camara"] not in CG_CAMARAS:
        raise SystemExit(f"{pl}: unknown cámara {b['camara']!r}")
    stage = b.get("document_stage") or "sin_archivo"
    if stage not in CG_STAGES:
        raise SystemExit(f"{pl}: unknown document_stage {stage!r}")
    pdf = b.get("pdf_url") or None
    if not pdf and stage != "sin_archivo":
        raise SystemExit(f"{pl}: pdf_url is missing although document_stage is {stage!r}")
    if not b.get("portal_url"):
        raise SystemExit(f"{pl}: missing portal_url")
    for url in (b["portal_url"], pdf):
        if url and not url.startswith(("https://wb2server.congreso.gob.pe/spley-portal/", "https://api.congreso.gob.pe/spley-portal-service/")):
            raise SystemExit(f"{pl}: unexpected SPLey URL {url!r}")
    prop = ws(b.get("proponente"))
    if b.get("bancada"):
        kind, grupo = "Bancada", ws(b["bancada"])
    else:
        if prop.isupper() and prop not in CG_CENSUS_PROPONENTE:
            raise SystemExit(f"{pl}: proponente {prop!r} needs a display label in CG_PROPONENTE")
        kind, grupo = "Proponente", CG_CENSUS_PROPONENTE.get(prop, prop)
    if not grupo:
        raise SystemExit(f"{pl}: neither bancada nor proponente")
    return {
        "id": pl,
        "camara": b["camara"],
        "camaraFull": b["camara_full"],
        "estado": b["estado"],
        "estadoLabel": ESTADOS[b["estado"]],
        "grupoKind": kind,
        "grupo": grupo,
        "autor": ws(b.get("autor_principal")),
        "stage": CG_STAGE_LABEL.get(stage, stage),
        "fecha": b["fecha_presentacion"],
        "portal": b["portal_url"],
        "pdf": pdf,
        "titulo": cg_title(b["titulo"]),
    }


def cg_pin(bill: dict, baseline: dict | None) -> dict:
    """Pin a finding's bill to the PDF and document stage recorded in the issue ledger baseline."""
    base = baseline or {}
    aid = str(base.get("archivo_id") or "").strip()
    out = dict(bill)
    if aid:
        if not aid.isdigit():
            raise SystemExit(f"{bill['id']}: ledger archivo_id {aid!r} is not numeric")
        out["pdf"] = SPLEY_PDF.format(base64.b64encode(aid.encode("ascii")).decode("ascii"))
        if base.get("stage"):
            out["stage"] = base["stage"]
    out["archivo"] = aid or None
    out["pdfSha256"] = base.get("pdf_sha256") or None
    return out


def pdf_link(b: dict, text: str, cls: str = "") -> str:
    return ext(b["pdf"], text, cls) if b.get("pdf") else ""


def cg_law_ref(law: Law, num: str, quote: str) -> dict:
    require_quote(law, num, quote)
    loc = ""
    for (lid, art, start), (label, context, prefix) in CG_LOCATOR.items():
        if lid != law.id or art != num or not quote.startswith(start):
            continue
        text = next(norm_text(a["text"]) for a in law.art(num) if norm_text(quote) in norm_text(a["text"]))
        i = text.find(norm_text(quote))
        if prefix and text[i - len(prefix):i] != prefix:
            raise SystemExit(f"{law.id} art. {num}: locator prefix {prefix!r} does not precede the quote")
        if context and text.rfind(context, 0, i) < 0:
            raise SystemExit(f"{law.id} art. {num}: locator context {context!r} not found before the quote")
        loc = label
    art = art_label(num)
    art = art[0].upper() + art[1:]
    if law.id not in CG_LAW_SHORT:
        raise SystemExit(f"{law.id}: add a collision-map label to CG_LAW_SHORT")
    return {
        "id": law.id,
        "name": law.short,
        "short": CG_LAW_SHORT[law.id],
        "abbr": law.abbr,
        "spij": law.spij,
        "url": law.url,
        "art": num,
        "artLabel": f"{art}, {loc}" if loc else art,
    }


def cg_tier(b: dict) -> str:
    st = b["estado"].upper()
    if any(k in st for k in ("AGENDA", "DEBATE", "RECONSIDERACIÓN")):
        return "agenda"
    if "DICTAMEN" in st:
        return "dictamen"
    cls = congreso_issues.classify_estado(b["estado"], congreso_issues.chamber_of(b["proyecto_ley"]))
    if cls in (congreso_issues.EC_ARCHIVADO, congreso_issues.EC_DESAPROBADO):
        return "archivado"
    if cls == congreso_issues.EC_PUBLICADA:
        return "publicado"
    if cls in (congreso_issues.EC_AUTOGRAFA, congreso_issues.EC_APROBADO_FINAL, congreso_issues.EC_APROBADO_PRIMERA,
               congreso_issues.EC_REMITIDO):
        return "aprobado"
    if "COMISIÓN" in st:
        return "comision"
    raise SystemExit(f"{b['proyecto_ley']}: estado {b['estado']!r} is outside the scanned tiers")


def pdf_audit(b: dict) -> str:
    if b.get("pdfSha256"):
        return f"SHA-256 {b['pdfSha256']}"
    if b.get("archivo"):
        return f"archivo SPLey {b['archivo']}"
    return ""


def cg_cite(v: dict, corte: str) -> str:
    issue = v["issue"]
    out = [f"leyes-pe · Monitor del Congreso 2026-2031 · Observación técnica #{v['n']} ({v['id']})",
           f"Estado: {issue['label']} · Seguimiento desde {fecha_corta(issue['history'][0]['date'])}",
           f"{v['catLabel']} · Severidad {v['sevLabel'].lower()} · Acuerdo {v['agreement']}", "", v["title"], ""]
    for side in v["sides"]:
        b = side["bill"]
        meta = f"{b['grupoKind']}: {b['grupo']}"
        if b["autor"]:
            meta += f" · Autor principal: {b['autor']}"
        audit = pdf_audit(b)
        out += [f"Expediente {b['id']} ({b['camaraFull']}) · {b['estadoLabel']}",
                f"{meta} · Documento auditado: {b['stage']}" + (f" ({audit})" if audit else ""),
                f"Proyecto de ley, {side['ref']}:", f"“{side['quote']}”"]
        if side.get("extra"):
            out += ["Cita complementaria del mismo documento:", f"“{side['extra']}”"]
        out.append("")
    law = v["law"]
    out += [f"Norma vigente: {law['name']}, {law['artLabel']} (SPIJ {law['spij']}):", f"“{v['lawQuote']}”", "",
            f"Análisis jurídico: {v['explanation']}", f"Consecuencia práctica: {v['impact']}", "", "Fuentes oficiales:"]
    for side in v["sides"]:
        b = side["bill"]
        out.append(f"SPLey {b['id']}: {b['portal']}")
        if b.get("pdf"):
            audit = pdf_audit(b)
            out.append(f"PDF auditado {b['id']}" + (f" ({audit})" if audit else "") + f": {b['pdf']}")
    out += [f"SPIJ {law['spij']}: {law['url']}", f"Ficha: {SITE}/congreso?id={v['id']}",
            f"Corte: {corte}. Información técnica; no constituye dictamen ni asesoría legal."]
    return "\n".join(out)


def cg_issue(issue: dict, fid: str) -> dict:
    labels = congreso_issues.STATE_LABELS
    state, hist = issue.get("state"), issue.get("history") or []
    if state not in labels:
        raise SystemExit(f"{fid}: issue state {state!r} is not one of {', '.join(labels)}")
    if not hist or hist[0].get("from") is not None or hist[-1].get("to") != state:
        raise SystemExit(f"{fid}: issue history must open with from=null and end in the current state {state!r}")
    for h in hist:
        if h.get("to") not in labels or (h.get("from") is not None and h["from"] not in labels):
            raise SystemExit(f"{fid}: issue history has an unknown state {h!r}")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(h.get("date", ""))):
            raise SystemExit(f"{fid}: issue history date {h.get('date')!r} is not YYYY-MM-DD")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(issue.get("since", ""))):
        raise SystemExit(f"{fid}: issue since {issue.get('since')!r} is not YYYY-MM-DD")
    return {
        "no": int(issue["no"]),
        "state": state,
        "label": labels[state],
        "since": issue["since"],
        "history": [{"date": h["date"], "from": h.get("from"), "to": h["to"], "reason": ws(h.get("reason"))} for h in hist],
    }


def cg_build(col: dict, congreso: dict, laws: dict[str, Law], corte: str, ledger: dict) -> dict:
    raw_bills = congreso["bills"]
    by = {b["proyecto_ley"]: b for b in raw_bills}
    if len(by) != len(raw_bills) or congreso["bills_scanned"] != len(raw_bills):
        raise SystemExit("data/congreso_ci.json: duplicate bills or bills_scanned mismatch")
    census = congreso["census_2026_2031"]
    if census["diputados"] + census["senado"] + census["congreso"] != census["total"]:
        raise SystemExit("data/congreso_ci.json: census chambers do not add up to the total")
    findings = col["findings"]
    if col["count"] != len(findings) or len({f["id"] for f in findings}) != len(findings):
        raise SystemExit("data/congreso_collisions.json: count mismatch or duplicate finding ids")
    deep = col["bills_deep_reviewed_ids"]
    if col["bills_deep_reviewed"] != len(deep) or len(set(deep)) != len(deep):
        raise SystemExit("data/congreso_collisions.json: bills_deep_reviewed mismatch")
    for pl in deep:
        if pl not in by:
            raise SystemExit(f"data/congreso_collisions.json: deep-reviewed {pl} not in data/congreso_ci.json")

    raw_by = {f["id"]: f for f in findings}
    views: list[dict] = []
    for idx, f in enumerate(findings):
        fid = f["id"]
        for key in ("title", "bill_art", "bill_quote", "law_quote", "explanation", "practical_impact", "self_refutation_check"):
            if not ws(f.get(key)):
                raise SystemExit(f"{fid}: empty {key}")
        for key in ("secondary_bill_quote", "other_bill_quote", "other_proyecto_ley"):
            if key in f and not ws(f[key]):
                raise SystemExit(f"{fid}: empty {key}")
        if ("other_proyecto_ley" in f) != ("other_bill_quote" in f):
            raise SystemExit(f"{fid}: other_proyecto_ley and other_bill_quote must come together")
        if f.get("quote_verified") is not True:
            raise SystemExit(f"{fid}: quote_verified is not true")
        if f["category"] not in CG_CAT or f["severity"] not in CG_SEV:
            raise SystemExit(f"{fid}: unknown category or severity")
        if f["law_id"] not in laws:
            raise SystemExit(f"{fid}: law_id {f['law_id']} does not resolve in catalog/pilot.json")
        pls = [f["proyecto_ley"]] + ([f["other_proyecto_ley"]] if f.get("other_proyecto_ley") else [])
        for pl in pls:
            if pl not in by:
                raise SystemExit(f"{fid}: {pl} does not resolve in data/congreso_ci.json")
            if pl not in deep:
                raise SystemExit(f"{fid}: {pl} is not listed in bills_deep_reviewed_ids")
        models = f.get("models") or []
        if not models or any(m not in CG_MODELS for m in models) or len(set(models)) != len(models):
            raise SystemExit(f"{fid}: unknown or duplicate models {models}")
        m = re.fullmatch(r"(\d)/(\d) (independiente|verificado)", f["agreement"])
        if not m or int(m.group(1)) != len(models) or int(m.group(1)) > int(m.group(2)):
            raise SystemExit(f"{fid}: agreement {f['agreement']!r} does not match its models")
        if (f["category"] == "colision_entre_proyectos") != (len(pls) == 2):
            raise SystemExit(f"{fid}: colision_entre_proyectos requires exactly two bills")
        law = cg_law_ref(laws[f["law_id"]], f["law_art"], f["law_quote"])
        bill = cg_bill(by[f["proyecto_ley"]])
        if len(pls) == 2:
            refs = [ws(r) for r in f["bill_art"].split(" vs ")]
            if len(refs) != 2 or any(f"PL {pl[:5]}" not in r for pl, r in zip(pls, refs)):
                raise SystemExit(f"{fid}: bill_art must read '<ref> (PL nnnnn) vs <ref> (PL nnnnn)'")
            sides = [{"bill": bill, "ref": refs[0], "quote": display_quote(f["bill_quote"], False)},
                     {"bill": cg_bill(by[pls[1]]), "ref": refs[1], "quote": display_quote(f["other_bill_quote"], False)}]
        else:
            side = {"bill": bill, "ref": ws(f["bill_art"]), "quote": display_quote(f["bill_quote"], False)}
            if f.get("secondary_bill_quote"):
                side["extra"] = display_quote(f["secondary_bill_quote"], False)
            sides = [side]
        views.append({
            "id": fid,
            "idx": idx,
            "pls": pls,
            "cat": f["category"],
            "catLabel": CG_CAT[f["category"]],
            "sev": f["severity"],
            "sevLabel": CG_SEV[f["severity"]],
            "title": ws(f["title"]),
            "agreement": f["agreement"],
            "independent": int(m.group(1)) >= 2,
            "models": [CG_MODELS[x] for x in models],
            "sides": sides,
            "law": law,
            "lawQuote": display_quote(f["law_quote"], False),
            "explanation": ws(f["explanation"]),
            "impact": ws(f["practical_impact"]),
            "check": ws(f["self_refutation_check"]),
        })

    groups: list[str] = [CG_LEAD]
    for v in views:
        if v["pls"][0] not in groups:
            groups.append(v["pls"][0])
    cat_order, sev_order = list(CG_CAT), list(CG_SEV)
    views.sort(key=lambda v: (groups.index(v["pls"][0]), v["id"] != CG_LEAD_FEATURED, sev_order.index(v["sev"]),
                              cat_order.index(v["cat"]), v["idx"]))
    if ledger.get("schema") != congreso_issues.SCHEMA or not isinstance(ledger.get("issues"), list):
        raise SystemExit(f"data/congreso_issues.json: expected schema {congreso_issues.SCHEMA} with an issues list")
    ledger_by = {i["id"]: i for i in ledger["issues"]}
    if len(ledger_by) != len(ledger["issues"]) or len({i["no"] for i in ledger["issues"]}) != len(ledger["issues"]):
        raise SystemExit("data/congreso_issues.json: duplicate issue ids or numbers")
    for v in views:
        raw_issue = ledger_by.get(v["id"])
        if not raw_issue:
            raise SystemExit(f"{v['id']}: no issue in data/congreso_issues.json; run python3 py/congreso_ci.py to append it")
        if list(raw_issue.get("pls") or []) != v["pls"]:
            raise SystemExit(f"{v['id']}: issue pls {raw_issue.get('pls')} disagree with the finding {v['pls']}")
        v["issue"] = cg_issue(raw_issue, v["id"])
        v["n"] = f"{v['issue']['no']:02d}"
        del v["idx"]
        base = raw_issue.get("baseline") or {}
        for side in v["sides"]:
            side["bill"] = cg_pin(side["bill"], base.get(side["bill"]["id"]))
        v["observacion"] = cg_cite(v, corte)
    unlisted = sorted(set(ledger_by) - {v["id"] for v in views})
    if unlisted:
        print(f"note: issues without a published finding: {', '.join(unlisted)}", file=sys.stderr)

    flagged = sorted({pl for v in views for pl in v["pls"]}, key=lambda pl: [b["proyecto_ley"] for b in raw_bills].index(pl))
    clean_raw = col["bills_clean_zero_upheld"]
    clean_ids = [c["proyecto_ley"] for c in clean_raw]
    for c in clean_raw:
        if c["proyecto_ley"] not in by or c["proyecto_ley"] not in deep or not ws(c.get("note")):
            raise SystemExit(f"bills_clean_zero_upheld: {c['proyecto_ley']} unresolved, not deep-reviewed or without note")
        if c["proyecto_ley"] in flagged:
            raise SystemExit(f"bills_clean_zero_upheld: {c['proyecto_ley']} also has upheld findings")
    if set(flagged) | set(clean_ids) != set(deep) or len(set(clean_ids)) != len(clean_ids):
        raise SystemExit("every deep-reviewed bill must be either flagged or listed in bills_clean_zero_upheld")
    clean = [{**cg_bill(by[c["proyecto_ley"]]), "note": ws(c["note"])} for c in clean_raw]
    dismissed = {c["proyecto_ley"]: ws(c["note"]) for c in clean_raw}

    if CG_NOTE_BILL in deep:
        raise SystemExit(f"{CG_NOTE_BILL}: citation note bill must not be deep-reviewed")
    note_raw = by.get(CG_NOTE_BILL)
    if note_raw is not None and not note_raw.get("issues"):
        note_raw = None
    for b in raw_bills:
        if b["issues"] and b["proyecto_ley"] not in dismissed and b["proyecto_ley"] != CG_NOTE_BILL:
            raise SystemExit(f"{b['proyecto_ley']}: automatic signal without editorial review (dismiss or publish it)")
    note = None
    if note_raw is not None:
        issues = [i for i in note_raw["issues"] if i["kind"] == "repealedLaw"]
        if len(issues) != 1 or len(note_raw["issues"]) != 1:
            raise SystemExit(f"{CG_NOTE_BILL}: expected exactly one repealedLaw signal")
        issue = issues[0]
        old = laws[issue["dst_law"]]
        if old.status == "inForce" or not old.repealed_by:
            raise SystemExit(f"{CG_NOTE_BILL}: {old.id} is not a repealed norm")
        frag = re.search(rf"[^;]*?{re.escape(old.number)}\)?", issue["quote"])
        if not frag:
            raise SystemExit(f"{CG_NOTE_BILL}: quote does not mention {old.number}")
        rep = laws[old.repealed_by]
        note = {
            "bill": cg_bill(note_raw),
            "law": old.cite,
            "lawUrl": old.url,
            "lawSpij": old.spij,
            "repealedBy": rep.cite,
            "repealedByUrl": rep.url,
            "repealedBySpij": rep.spij,
            "section": CG_SECTIONS[issue["section"]],
            "inFormula": note_raw["formula_issues_count"] > 0,
            "quote": display_quote(frag.group(0).strip(), True),
        }
        note["sentence"] = (
            f"La {note['section']} del {note['bill']['stage'].lower()} cita {named(old)}, {derogad(old)} por {rep.gender} {rep.cite}. "
            + ("La señal no figura en la fórmula legal; se registra como nota de cita y no como choque."
               if not note["inFormula"] else "La cita figura también en la fórmula legal.")
        )
    else:
        print(f"note: {CG_NOTE_BILL} is absent from this scan or has no signal; the citation note is omitted", file=sys.stderr)

    count = Counter(pl for v in views for pl in v["pls"])
    index = []
    for b in raw_bills:
        pl = b["proyecto_ley"]
        review = ("flagged" if pl in count else "clean" if pl in dismissed
                  else "note" if note and pl == CG_NOTE_BILL else "scan")
        index.append({**cg_bill(b), "tier": cg_tier(b), "review": review, "findings": count.get(pl, 0)})
    tiers = Counter(r["tier"] for r in index)

    lead_raw = by[CG_LEAD]
    if CG_LEAD_TITLE_KEY not in lead_raw["titulo"]:
        raise SystemExit(f"{CG_LEAD}: title no longer matches {CG_LEAD_NAME}")
    featured = next(v for v in views if v["id"] == CG_LEAD_FEATURED)
    if featured["pls"] != [CG_LEAD]:
        raise SystemExit(f"{CG_LEAD_FEATURED} does not belong to {CG_LEAD}")
    approved = re.search(r"En el texto aprobado por la Cámara de Diputados \(([^)]+)\) y remitido al Pleno del Senado",
                         raw_by[CG_LEAD_FEATURED]["explanation"])
    if not approved:
        raise SystemExit(f"{CG_LEAD_FEATURED}: explanation no longer states the approval date")
    lead_views = [v for v in views if CG_LEAD in v["pls"]]
    for fid in CG_HOME:
        if fid not in raw_by:
            raise SystemExit(f"CG_HOME: {fid} not in data/congreso_collisions.json")

    fam = sorted({m.split("/", 1)[0] for f in findings for m in f["models"]})
    unknown_tiers = set(tiers) - set(CG_TIER)
    if unknown_tiers:
        raise SystemExit(f"CG_TIER has no label for {sorted(unknown_tiers)}")
    tier_keys = list(CG_TIER_BASE) + [k for k in CG_TIER if k not in CG_TIER_BASE and tiers.get(k)]
    return {
        "census": census,
        "views": views,
        "byId": {v["id"]: v for v in views},
        "flagged": flagged,
        "clean": clean,
        "dismissed": dismissed,
        "note": note,
        "index": index,
        "tiers": {k: tiers.get(k, 0) for k in tier_keys},
        "deep": deep,
        "families": fam,
        "method": col["method"],
        "auditedAtUtc": col["audited_at_utc"],
        "lead": {
            "bill": featured["sides"][0]["bill"],
            "name": CG_LEAD_NAME,
            "approved": approved.group(1),
            "findings": [v["id"] for v in lead_views],
            "featured": CG_LEAD_FEATURED,
            "byCat": Counter(v["cat"] for v in lead_views),
            "alta": sum(1 for v in lead_views if v["sev"] == "alta"),
        },
    }


CG_CAT_WORDS = {
    "choque_constitucional": ("choque constitucional", "choques constitucionales"),
    "colision_ley_vigente": ("colisión con ley vigente", "colisiones con leyes vigentes"),
    "tecnica_legislativa": ("observación de técnica legislativa", "observaciones de técnica legislativa"),
    "colision_entre_proyectos": ("colisión entre proyectos", "colisiones entre proyectos"),
}
CG_REVIEW = {"flagged": "Con choques verificados", "clean": "Sin choques confirmados", "note": "Nota de cita",
             "scan": "Escaneo automático"}


def plural(n: int, one: str, many: str) -> str:
    return f"{miles(n)} {one if n == 1 else many}"


def slug(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def nowrap(text: str) -> str:
    return f'<span class="nb">{esc(text)}</span>'


def nb(text: str) -> str:
    return re.sub(r"[\w.°]+(?:-[\w.°]+)+", lambda m: f'<span class="nb">{m.group(0)}</span>', esc(text))


def cg_attrs(v: dict) -> str:
    bills = [s["bill"] for s in v["sides"]]

    def uniq(vals):
        return "|".join(dict.fromkeys(vals))

    return (f' data-camara="{esc(uniq(slug(b["camara"]) for b in bills))}"'
            f' data-estado="{esc(uniq(slug(b["estadoLabel"]) for b in bills))}"'
            f' data-bancada="{esc(uniq(slug(b["grupo"]) for b in bills))}"'
            f' data-cat="{v["cat"]}" data-sev="{v["sev"]}" data-ley="{esc(v["law"]["id"])}"'
            f' data-seg="{esc(v["issue"]["state"])}" data-pl="{esc(uniq(b["id"] for b in bills))}"')


def cg_chip(k: str, v: str, cls: str = "", href: str = "") -> str:
    val = f'<a class="cg-v" href="{esc(href)}">{esc(v)}</a>' if href else f'<span class="cg-v">{esc(v)}</span>'
    c = f' class="{cls}"' if cls else ""
    return f'<li{c}><span class="cg-k">{esc(k)}</span> {val}</li>'


def cg_bill_chips(b: dict, with_id: bool = True, with_camara: bool = True) -> list[str]:
    out = [cg_chip("Expediente", b["id"], "cg-chip-id", f"/congreso?pl={b['id']}")] if with_id else []
    if with_camara:
        out.append(cg_chip("Cámara", b["camara"]))
    out += [cg_chip("Estado", b["estadoLabel"]), cg_chip(b["grupoKind"], b["grupo"])]
    if b["autor"]:
        out.append(cg_chip("Autor principal", b["autor"]))
    out.append(cg_chip("Documento auditado", b["stage"]))
    return out


def cg_side_bill(side: dict, cross: bool) -> str:
    b = side["bill"]
    chips = (f'<ul class="cg-chips cg-chips--side" aria-label="Ficha de {esc(b["id"])}">'
             f'{"".join(cg_bill_chips(b, True, False))}</ul>') if cross else ""
    extra = (f'<p class="cg-extra-k">Cita complementaria del mismo documento</p>'
             f'<blockquote class="cg-q cg-q--extra"><p>“{esc(side["extra"])}”</p></blockquote>') if side.get("extra") else ""
    return (f'<section class="cg-side cg-side--bill" aria-label="Proyecto de ley {esc(b["id"])}">'
            f'<p class="cg-side-k">Proyecto de ley · SPLey</p>{chips}'
            f'<p class="cg-ref">{nb(side["ref"])}</p>'
            f'<blockquote class="cg-q"><p>“{esc(side["quote"])}”</p></blockquote>{extra}'
            f'<p class="cg-links">{ext(b["portal"], "Ver expediente en SPLey")} {pdf_link(b, "PDF oficial")}</p></section>')


def cg_side_law(v: dict) -> str:
    law = v["law"]
    return (f'<section class="cg-side cg-side--law" aria-label="Norma vigente">'
            f'<p class="cg-side-k">Norma vigente · SPIJ</p>'
            f'<p class="cg-ref">{nb(law["name"])} · {nb(law["artLabel"])}</p>'
            f'<blockquote class="cg-q"><p>“{esc(v["lawQuote"])}”</p></blockquote>'
            f'<p class="cg-links">{ext(law["url"], "Ver en el SPIJ <span>" + esc(law["spij"]) + "</span>")}</p></section>')


def cg_proof(v: dict, extra_cls: str = "") -> str:
    cross = len(v["sides"]) == 2
    cls = "cg-proof" + (" cg-proof--3" if cross else "") + (f" {extra_cls}" if extra_cls else "")
    return f'<div class="{cls}">{"".join(cg_side_bill(s, cross) for s in v["sides"])}{cg_side_law(v)}</div>'


def cg_body(v: dict) -> str:
    return (f'<div class="cg-body"><p><span class="lead-in">Análisis jurídico.</span> {esc(v["explanation"])}</p>'
            f'<p><span class="lead-in">Consecuencia práctica.</span> {esc(v["impact"])}</p></div>')


def cg_lean(v: dict) -> str:
    if not v.get("theorems") and not v.get("hierarchy"):
        return ""
    items = "".join(f'<li><code class="lean-name">{esc(t["name"])}</code> {lean_anchor(t)}</li>' for t in v.get("theorems") or [])
    lst = f'<ul class="cg-lean-list">{items}</ul>' if items else ""
    hier = render_hier_note(v["hierarchy"], "cg-lean-note") if v.get("hierarchy") else ""
    return f'<div class="cg-lean"><p class="cg-lean-k">Prueba formal en Lean 4</p>{lst}{hier}</div>'


def cg_state_pill(issue: dict) -> str:
    return (f'<span class="cg-state cg-state--{CG_STATE_TONE[issue["state"]]}" '
            f'title="Estado desde el {fecha_corta(issue["since"])}">{esc(issue["label"])}</span>')


def cg_history(issue: dict) -> str:
    hist = issue["history"]
    if len(hist) < 2:
        return ""
    labels = congreso_issues.STATE_LABELS
    rows = "".join(
        f'<li><span class="cg-hist-d">{fecha_corta(h["date"])}</span> '
        + (f'{esc(labels[h["from"]])} → ' if h["from"] else "")
        + f'<strong>{esc(labels[h["to"]])}</strong>'
        + (f'<span class="cg-hist-r">{esc(h["reason"])}</span>' if h["reason"] else "") + "</li>"
        for h in hist
    )
    return (f'<details class="proof cg-hist"><summary>Historial de seguimiento ({len(hist)})</summary>'
            f'<ol class="cg-hist-list">{rows}</ol></details>')


def render_cg_card(v: dict) -> str:
    sides = v["sides"]
    if len(sides) == 2:
        links = " ".join(f'<a class="cg-v" href="/congreso?pl={esc(s["bill"]["id"])}">{esc(s["bill"]["id"])}</a>' for s in sides)
        chips = [f'<li class="cg-chip-id"><span class="cg-k">Expedientes</span> {links}</li>',
                 cg_chip("Cámara", " y ".join(dict.fromkeys(s["bill"]["camara"] for s in sides)))]
    else:
        chips = cg_bill_chips(sides[0]["bill"])
    chips.append(cg_chip("Severidad", v["sevLabel"], f"cg-sev cg-sev--{v['sev']}"))
    chips.append(cg_chip("Acuerdo", v["agreement"], "cg-agree" + (" is-independent" if v["independent"] else "")))
    fid = v["id"]
    issue = v["issue"]
    return (f'<article class="cg-card" id="{fid}"{cg_attrs(v)} aria-labelledby="{fid}-t">'
            f'<header class="cg-head"><p class="cg-n"><span class="cg-no">#{v["n"]}</span> {cg_state_pill(issue)} '
            f'<span class="cg-id">{fid}</span></p>'
            f'<span class="chip chip--{CG_CAT_TONE[v["cat"]]}">{esc(v["catLabel"])}</span></header>'
            f'<ul class="cg-chips" aria-label="Ficha del hallazgo">{"".join(chips)}</ul>'
            f'<h3 class="cg-title" id="{fid}-t">{nb(v["title"])}</h3>'
            + cg_proof(v) + cg_body(v) + cg_lean(v)
            + f'<details class="proof cg-check"><summary>Contraprueba de la revisión</summary><p>{esc(v["check"])}</p></details>'
            + cg_history(issue)
            + f'<footer class="cg-foot"><p class="cg-meta">Revisión: {esc(" + ".join(v["models"]))} · Citas cotejadas con SPLey y SPIJ'
            f' · Seguimiento desde {fecha_corta(issue["history"][0]["date"])}</p>'
            f'<div class="cg-actions"><button type="button" class="btn-cite cg-copy" data-f="{fid}">Copiar observación técnica</button>'
            f'<button type="button" class="btn-cite cg-png" data-f="{fid}">Descargar PNG (1200×675)</button>'
            f'<a class="btn-text" href="/congreso?id={fid}">Enlace permanente</a></div></footer></article>')


def render_cg_cards(CG: dict) -> str:
    return "\n".join(render_cg_card(v) for v in CG["views"])


def render_cg_filters(CG: dict) -> str:
    views = CG["views"]

    def per_view(fn):
        c: Counter = Counter()
        labels: dict[str, str] = {}
        for v in views:
            seen = {}
            for s in v["sides"]:
                key, label = fn(s["bill"])
                seen[key] = label
            for key, label in seen.items():
                c[key] += 1
                labels[key] = label
        return c, labels

    def options(pairs: list[tuple[str, str, int]]) -> str:
        return "".join(f'<option value="{esc(k)}" data-label="{esc(lbl)}">{esc(lbl)} ({n})</option>' for k, lbl, n in pairs)

    cam_c, cam_l = per_view(lambda b: (slug(b["camara"]), b["camara"]))
    cam = [(slug(c), c, cam_c[slug(c)]) for c in CG_CAMARAS if cam_c[slug(c)]]
    est_c, est_l = per_view(lambda b: (slug(b["estadoLabel"]), b["estadoLabel"]))
    est = [(slug(lbl), lbl, est_c[slug(lbl)]) for lbl in dict.fromkeys(ESTADOS.values()) if est_c[slug(lbl)]]
    grp_c, grp_l = per_view(lambda b: (slug(b["grupo"]), b["grupo"]))
    kinds: dict[str, set] = {"Bancada": set(), "Proponente": set()}
    for v in views:
        for s in v["sides"]:
            kinds[s["bill"]["grupoKind"]].add(slug(s["bill"]["grupo"]))
    grp = "".join(
        f'<optgroup label="{kind}">{options(sorted(((k, grp_l[k], grp_c[k]) for k in keys), key=lambda x: x[1]))}</optgroup>'
        for kind, keys in kinds.items() if keys
    )
    cat_c = Counter(v["cat"] for v in views)
    sev_c = Counter(v["sev"] for v in views)
    cat = [(k, lbl, cat_c[k]) for k, lbl in CG_CAT.items() if cat_c[k]]
    sev = [(k, lbl, sev_c[k]) for k, lbl in CG_SEV.items() if sev_c[k]]
    ley_c = Counter(v["law"]["id"] for v in views)
    ley_l = {v["law"]["id"]: v["law"]["short"] for v in views}
    ley = sorted(((k, ley_l[k], n) for k, n in ley_c.items()), key=lambda x: (-x[2], x[1]))

    seg_c = Counter(v["issue"]["state"] for v in views)
    seg = [(k, lbl, seg_c[k]) for k, lbl in congreso_issues.STATE_LABELS.items() if seg_c[k]]

    def select(name: str, label: str, all_label: str, inner: str) -> str:
        return (f'<div class="f-field"><label class="field-k" for="cg-{name}">{label}</label>'
                f'<select id="cg-{name}" name="{name}"><option value="">{all_label}</option>{inner}</select></div>')

    with_seg = len(seg) >= 2
    return (
        f'<form class="cg-filters{" cg-filters--seg" if with_seg else ""}" id="cg-filters" role="search" '
        'aria-label="Filtrar choques verificados">'
        '<div class="f-field cg-f-q"><label class="field-k" for="cg-q">Búsqueda libre</label>'
        '<input id="cg-q" name="q" type="search" placeholder="307-A, copago, TIMA, 00410" autocomplete="off" spellcheck="false"></div>'
        + select("camara", "Cámara", "Todas", options(cam))
        + select("estado", "Estado", "Todos", options(est))
        + select("bancada", "Bancada / Proponente", "Todas", grp)
        + select("cat", "Categoría", "Todas", options(cat))
        + select("sev", "Severidad", "Todas", options(sev))
        + select("ley", "Norma vigente", "Todas", options(ley))
        + (select("seg", "Seguimiento", "Todos", options(seg)) if with_seg else "")
        + "</form>"
    )


def render_cg_lead(CG: dict) -> str:
    L = CG["lead"]
    b = L["bill"]
    v = CG["byId"][L["featured"]]
    parts = [plural(L["byCat"][k], *CG_CAT_WORDS[k]) for k in CG_CAT if L["byCat"][k]]
    n = len(L["findings"])
    items = "".join(
        f'<li><a href="/congreso?id={fid}"><span class="s-n">{CG["byId"][fid]["n"]}</span>'
        f'<span class="s-body"><span class="s-norma">{esc(CG["byId"][fid]["catLabel"])} · Severidad '
        f'{esc(CG["byId"][fid]["sevLabel"].lower())}</span><span class="s-title">{nb(CG["byId"][fid]["title"])}</span></span></a></li>'
        for fid in L["findings"]
    )
    return (
        f'<article class="cg-lead" id="caso-destacado" aria-labelledby="lead-t">'
        f'<header class="cg-lead-head"><p class="case-head"><span class="case-n">Caso destacado</span> '
        f'<span class="case-rama">{esc(b["camaraFull"])} · {esc(b["estadoLabel"])}</span></p>'
        f'<ul class="cg-chips" aria-label="Ficha del expediente">{"".join(cg_bill_chips(b))}</ul>'
        f'<h2 class="cg-lead-title" id="lead-t">{esc(L["name"])}: {plural(n, "hallazgo verificado", "hallazgos verificados")} '
        f'en el texto en agenda del Pleno del Senado</h2>'
        f'<p class="cg-lead-dek">El texto aprobado por la Cámara de Diputados ({esc(L["approved"])}) y remitido al Pleno del Senado '
        f'registra {esc(joiner(parts))}; {plural(L["alta"], "es", "son")} de severidad alta. Hallazgo destacado: {nb(v["title"])}.</p>'
        f'</header>'
        + cg_proof(v, "cg-proof--lead") +
        f'<div class="cg-lead-grid">{cg_body(v)}'
        f'<nav class="cg-lead-list" aria-labelledby="lead-list-t"><p class="sumario-k" id="lead-list-t">Los {n} hallazgos del expediente</p>'
        f'<ol class="sumario-list">{items}</ol></nav></div>'
        f'<footer class="cg-lead-foot">'
        f'{ext(b["portal"], "Ver expediente en SPLey", "btn btn--ink")} {pdf_link(b, "PDF oficial", "btn btn--line")} '
        f'<button type="button" class="btn-cite cg-png" data-f="{v["id"]}">Descargar PNG (1200×675)</button> '
        f'<button type="button" class="btn-cite cg-copy" data-f="{v["id"]}">Copiar observación técnica</button> '
        f'<a class="btn-text" href="/congreso?pl={esc(b["id"])}">Ver los {n} hallazgos en el explorador</a></footer></article>'
    )


def cg_table(rows: list[str], heads: list[str], caption: str, cls: str = "", tid: str = "") -> str:
    th = "".join(f'<th scope="col">{esc(h)}</th>' for h in heads)
    idattr = f' id="{tid}"' if tid else ""
    return (f'<div class="cg-table-wrap{(" " + cls) if cls else ""}"{idattr}><table class="cg-table"><caption class="sr-only">{esc(caption)}</caption>'
            f'<thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def cg_id_cell(b: dict) -> str:
    return (f'<td data-label="Expediente"><span class="cg-td-id">{ext(b["portal"], esc(b["id"]))}</span>'
            f'<span class="cg-td-t">{esc(b["titulo"])}</span></td>')


def render_cg_clean(CG: dict) -> str:
    rows = [
        f'<tr id="exp-{c["id"]}" data-pl="{c["id"]}">{cg_id_cell(c)}<td data-label="Cámara">{esc(c["camara"])}</td>'
        f'<td data-label="Estado">{esc(c["estadoLabel"])}</td><td data-label="{esc(c["grupoKind"])}">{esc(c["grupo"])}</td>'
        f'<td data-label="Documento auditado">{esc(c["stage"])}</td><td data-label="Resultado">{esc(c["note"])}</td></tr>'
        for c in CG["clean"]
    ]
    return cg_table(rows, ["Expediente", "Cámara", "Estado", "Bancada / Proponente", "Documento auditado", "Resultado de la revisión"],
                    "Expedientes revisados a fondo sin choques confirmados", "cg-table-wrap--clean", "limpios")


def render_cg_note(CG: dict) -> str:
    N = CG["note"]
    if not N:
        return ""
    b = N["bill"]
    return (f'<aside class="cg-note" id="exp-note" aria-labelledby="note-t"><p class="cg-side-k">Nota de cita</p>'
            f'<h3 class="cg-note-t" id="note-t">Expediente {esc(b["id"])} · {esc(b["estadoLabel"])} · {esc(b["grupoKind"])}: {esc(b["grupo"])}</h3>'
            f'<p class="cg-note-p">{esc(N["sentence"])}</p><blockquote class="cg-q"><p>“{esc(N["quote"])}”</p></blockquote>'
            f'<p class="cg-links">{ext(b["portal"], "Ver expediente en SPLey")} {pdf_link(b, "PDF oficial")} '
            f'{ext(N["lawUrl"], "Norma derogada en el SPIJ <span>" + esc(N["lawSpij"]) + "</span>")} '
            f'{ext(N["repealedByUrl"], "Norma vigente en el SPIJ <span>" + esc(N["repealedBySpij"]) + "</span>")}</p></aside>')


def render_cg_index(CG: dict) -> str:
    rows = []
    for r in CG["index"]:
        if r["review"] == "flagged":
            res = f'<a href="/congreso?pl={r["id"]}">{plural(r["findings"], "choque verificado", "choques verificados")}</a>'
        elif r["review"] == "clean":
            res = f'<a href="#exp-{r["id"]}">{CG_REVIEW["clean"]}</a>'
        elif r["review"] == "note":
            res = f'<a href="#exp-note">{CG_REVIEW["note"]}</a>'
        else:
            res = CG_REVIEW["scan"]
        rows.append(
            f'<tr id="idx-{r["id"]}" data-pl="{r["id"]}" class="cg-r--{r["review"]}">{cg_id_cell(r)}'
            f'<td data-label="Cámara">{esc(r["camara"])}</td><td data-label="Estado">{esc(r["estadoLabel"])}</td>'
            f'<td data-label="{esc(r["grupoKind"])}">{esc(r["grupo"])}</td><td data-label="Documento">{esc(r["stage"])}</td>'
            f'<td data-label="Revisión">{res}</td><td data-label="Fuente">{ext(r["portal"], "SPLey")} {pdf_link(r, "PDF")}</td></tr>'
        )
    return cg_table(rows, ["Expediente", "Cámara", "Estado", "Bancada / Proponente", "Documento", "Revisión", "Fuente"],
                    "Índice de expedientes activos escaneados", "cg-table-wrap--index")


def home_stage(b: dict) -> str:
    st = b["estado"].upper()
    if "AGENDA" in st:
        return "Agenda"
    if "DEBATE" in st:
        return "Debate"
    if "DICTAMEN" in st:
        return "Dictamen"
    return b["estadoLabel"]


def render_cg_home(CG: dict) -> str:
    labels = congreso_issues.STATE_LABELS
    counts = Counter(v["issue"]["state"] for v in CG["views"])
    steps = (
        (congreso_issues.ABIERTO, ""),
        (congreso_issues.CAMBIO_TEXTO_REVISAR, ""),
        (congreso_issues.CORREGIDO_VERIFICADO, "solo con revisión humana"),
    )
    life = "".join(
        f'<li class="life-s life-s--{CG_STATE_TONE[k]}"><span class="life-dot" aria-hidden="true"></span>'
        f'<span class="life-l">{esc(labels[k])}</span>'
        + (f'<span class="life-note">{esc(note)}</span>' if note else "")
        + f'<span class="life-n" title="Issues en este estado">{counts.get(k, 0)}</span></li>'
        for k, note in steps
    )
    if set(CG_HOME_ROWS) != set(CG_HOME):
        raise SystemExit("CG_HOME_ROWS must describe exactly the CG_HOME collisions")
    rows = []
    for fid in CG_HOME:
        v = CG["byId"][fid]
        tag, title = CG_HOME_ROWS[fid]
        bills = [s["bill"] for s in v["sides"]]
        cross = v["cat"] == "colision_entre_proyectos"
        if cross != (len(bills) == 2):
            raise SystemExit(f"{fid}: CG_HOME row expects one bill or a two-bill collision")
        pl = " ↔ ".join(b["id"].split("-", 1)[0] for b in bills) if cross else bills[0]["id"]
        meta = [" y ".join(dict.fromkeys(b["camara"] for b in bills)), " y ".join(dict.fromkeys(home_stage(b) for b in bills))]
        if cross:
            meta.append(plural(len({b["grupo"] for b in bills}), "bancada", "bancadas"))
        if v["independent"]:
            meta.append(f'{v["agreement"].split()[0]} modelos')
        iss = v["issue"]
        rows.append(
            f'<li><a class="iss-row" href="/congreso?id={fid}">'
            f'<span class="iss-no">#{v["n"]}</span>'
            f'<span class="iss-state iss-state--{CG_STATE_TONE[iss["state"]]}"><span class="iss-dot" aria-hidden="true"></span>'
            f'{esc(iss["label"])}</span>'
            f'<span class="iss-main"><span class="iss-t">{esc(title)}</span>'
            f'<span class="iss-pl">{esc(pl)} · {esc(tag)}</span></span>'
            f'<span class="iss-meta">{" · ".join(nowrap(m) for m in meta)}</span>'
            f'<span class="iss-go" aria-hidden="true">→</span></a></li>'
        )
    head = ('<div class="iss-head" aria-hidden="true"><span>Issue</span><span>Estado</span>'
            '<span>Observación y expediente</span><span>Etapa</span></div>')
    return (f'<ol class="life" aria-label="Ciclo de vida de cada issue">{life}</ol>'
            f'<div class="iss-wrap">{head}<ol class="iss" aria-label="Issues destacados">{"".join(rows)}</ol></div>')


CG_TITLE = "Monitor de proyectos del Congreso 2026-2031 · leyes-pe"
CG_H1 = "Proyectos de ley frente a la normativa vigente"


def cg_description(K: dict) -> str:
    desc = (f"Auditoría de {K['cg_scanned']} proyectos activos del Congreso bicameral 2026-2031 (Diputados y Senado): "
            f"{K['cg_findings']} choques verificados contra la Constitución y leyes del SPIJ.")
    if len(CG_TITLE) > 60 or not 120 <= len(desc) <= 160:
        raise SystemExit(f"/congreso: title ({len(CG_TITLE)}) must be <= 60 and description ({len(desc)}) 120-160 chars")
    return desc


def cg_faqs(K: dict, CG: dict) -> list[tuple[str, str]]:
    t = CG["tiers"]
    const: dict[str, list[str]] = {}
    for v in CG["views"]:
        if v["cat"] == "choque_constitucional":
            arts = const.setdefault(v["sides"][0]["bill"]["id"], [])
            label = v["law"]["artLabel"].replace("Art.", "art.", 1)
            if label not in arts:
                arts.append(label)
    n_const = sum(1 for v in CG["views"] if v["cat"] == "choque_constitucional")
    items = "; ".join(f"{pl} ({' y '.join(arts)})" for pl, arts in const.items())
    L = CG["lead"]
    titles = "; ".join(CG["byId"][fid]["title"] for fid in L["findings"])
    names = joiner(sorted({m for v in CG["views"] for m in v["models"]}))
    faqs = [
        (
            "¿Cuántos proyectos de ley tiene el Congreso bicameral 2026-2031?",
            f"Al corte del {K['congreso_date']} ({K['congreso_time']}, hora de Lima), el {SPLEY_PRESS} registra "
            f"{K['cg_census']} expedientes del período 2026-2031: {K['cg_dip']} de la Cámara de Diputados, {K['cg_sen']} del "
            f"Senado y {K['cg_con']} del Congreso de la República. leyes-pe escaneó {K['cg_scanned']} expedientes activos: "
            f"{miles(t['agenda'])} en agenda o debate del Pleno, {miles(t['dictamen'])} con dictamen, {miles(t['aprobado'])} "
            f"aprobados y {miles(t['comision'])} en comisión en el Senado o el Congreso.",
        ),
        (
            "¿Qué proyectos de ley 2026-2031 chocan con la Constitución?",
            f"leyes-pe verificó {plural(n_const, 'choque constitucional', 'choques constitucionales')} en "
            f"{plural(len(const), 'expediente', 'expedientes')}: {items} de la Constitución Política del Perú. Cada ficha cita "
            "literalmente el proyecto (SPLey) y la norma constitucional (SPIJ).",
        ),
        (
            f"¿Qué observó leyes-pe en el {L['name']} (expediente {L['bill']['id']})?",
            f"{plural(len(L['findings']), 'hallazgo verificado', 'hallazgos verificados')} en el texto aprobado por la Cámara "
            f"de Diputados ({L['approved']}) y remitido al Pleno del Senado: {titles}.",
        ),
    ]
    for v in CG["views"]:
        if v["cat"] == "colision_entre_proyectos":
            a, b = (s["bill"] for s in v["sides"])
            faqs.append((
                f"¿Por qué chocan los proyectos {a['id']} y {b['id']}?",
                f"{v['explanation']} {v['impact']}",
            ))
    faqs += [
        (
            "¿Cómo verifica leyes-pe cada choque entre un proyecto y la ley vigente?",
            f"Los {K['cg_deep']} expedientes revisados a fondo se analizaron con {K['cg_families']} familias de modelos de "
            f"lenguaje ({names}), cada hallazgo con una contraprueba de autorrefutación. Solo se publican hallazgos cuya cita "
            "del proyecto coincide palabra por palabra con el PDF oficial del SPLey y cuya cita de la norma coincide con el "
            "texto consolidado del SPIJ; la compilación del sitio vuelve a cotejar cada cita de la norma y falla si alguna no "
            f"aparece. Resultado: {K['cg_flagged']} expedientes con observaciones y {K['cg_clean']} sin choques confirmados.",
        ),
        (
            "¿Un choque verificado equivale a una declaración de inconstitucionalidad?",
            "No. Las fichas documentan incompatibilidades textuales entre un proyecto y la normativa vigente para informar el "
            "debate. Solo el Tribunal Constitucional declara la inconstitucionalidad de una ley y el Poder Judicial puede "
            "inaplicarla en un caso concreto. Es información técnica, no dictamen ni asesoría legal.",
        ),
    ]
    return faqs


def render_cg_faq(faqs: list[tuple[str, str]]) -> str:
    items = "".join(
        f'<details class="m-item"{" open" if i == 0 else ""}><summary><span class="m-n">{i + 1:02d}</span>'
        f'<span class="m-t">{esc(q)}</span></summary><div class="m-body"><p>{esc(a)}</p></div></details>'
        for i, (q, a) in enumerate(faqs)
    )
    return f'<div class="method cg-faq">{items}</div>'


def render_cg_meta(K: dict) -> str:
    url = f"{SITE}/congreso"
    og_desc = (f"Monitor bicameral 2026-2031: {K['cg_scanned']} proyectos activos escaneados y {K['cg_findings']} choques "
               "verificados palabra por palabra contra la Constitución y las leyes vigentes del SPIJ.")
    alt = cg_og_alt(K)
    return "\n".join([
        f"<title>{esc(CG_TITLE)}</title>",
        f'<meta name="description" content="{esc(cg_description(K))}">',
        f'<link rel="canonical" href="{url}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:locale" content="es_PE">',
        '<meta property="og:site_name" content="leyes-pe · Crafter Research">',
        f'<meta property="og:title" content="{esc(CG_H1)}">',
        f'<meta property="og:description" content="{esc(og_desc)}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{SITE}/og-congreso.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{esc(alt)}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ])


def render_jsonld_congreso(K: dict, faqs: list[tuple[str, str]], iso: str) -> str:
    url = f"{SITE}/congreso"
    graph = _base_entities() + [
        cg_dataset_node(K, iso),
        {
            "@type": "WebPage",
            "@id": f"{url}#webpage",
            "name": CG_H1,
            "description": cg_description(K),
            "url": url,
            "inLanguage": "es-PE",
            "dateModified": iso,
            "primaryImageOfPage": f"{SITE}/og-congreso.png",
            "isPartOf": {"@id": f"{SITE}/#website"},
            "about": {"@id": f"{url}#dataset"},
            "breadcrumb": {"@id": f"{url}#breadcrumb"},
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
        },
        {
            "@type": "BreadcrumbList",
            "@id": f"{url}#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "leyes-pe", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "Monitor del Congreso 2026-2031", "item": url},
            ],
        },
        {
            "@type": "FAQPage",
            "@id": f"{url}#faq",
            "inLanguage": "es-PE",
            "isPartOf": {"@id": f"{url}#webpage"},
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs
            ],
        },
    ]
    return _ld_script(graph)


def cg_payload(CG: dict, K: dict, scan_utc: str) -> str:
    L = CG["lead"]
    payload = {
        "meta": {
            "site": SITE,
            "page": f"{SITE}/congreso",
            "periodo": "2026-2031",
            "scannedAtUtc": scan_utc,
            "auditedAtUtc": CG["auditedAtUtc"],
            "corte": f"{K['congreso_date']}, {K['congreso_time']} (hora de Lima)",
            "corteCorto": K["congreso_short"],
            "method": CG["method"],
            "sources": ["data/congreso_ci.json", "data/congreso_collisions.json", "data/congreso_issues.json",
                        "catalog/pilot.json", "data/manifest.json", "data/parsed/*.json"],
            "disclaimer": "Información técnica. No constituye dictamen ni asesoría legal.",
        },
        "census": {k: CG["census"][k] for k in ("total", "diputados", "senado", "congreso", "top_estados")},
        "stats": {
            "scanned": len(CG["index"]),
            "deepReviewed": len(CG["deep"]),
            "findings": len(CG["views"]),
            "flagged": len(CG["flagged"]),
            "clean": len(CG["clean"]),
            "cross": sum(1 for v in CG["views"] if v["cat"] == "colision_entre_proyectos"),
            "independent": sum(1 for v in CG["views"] if v["independent"]),
            "families": CG["families"],
            "bySeverity": {k: sum(1 for v in CG["views"] if v["sev"] == k) for k in CG_SEV},
            "byCategory": {k: sum(1 for v in CG["views"] if v["cat"] == k) for k in CG_CAT},
            "tiers": CG["tiers"],
            "issues": {k: sum(1 for v in CG["views"] if v["issue"]["state"] == k) for k in congreso_issues.STATE_LABELS},
        },
        "labels": {"category": CG_CAT, "severity": CG_SEV, "tone": CG_CAT_TONE,
                   "tier": {k: CG_TIER[k] for k in CG["tiers"]}, "issue": congreso_issues.STATE_LABELS,
                   "issueTone": CG_STATE_TONE},
        "lead": {"bill": L["bill"], "name": L["name"], "approved": L["approved"], "findings": L["findings"],
                 "featured": L["featured"]},
        "findings": CG["views"],
        "flagged": CG["flagged"],
        "clean": CG["clean"],
        "note": CG["note"],
        "bills": CG["index"],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"


def census_title(raw: str) -> str:
    t = no_dash(ws(raw))
    if len(t) >= 219 and not ends_closed(t):
        t += "…"
    return t


def census_build(raw: dict, congreso: dict, CG: dict, corte_short: str) -> tuple[str, dict]:
    src = "data/congreso_census_2026.json"
    bills = raw["bills"]
    pinned = raw["captured_at_utc"] == CG_CENSUS_PINNED["captured_at_utc"]
    if raw["total"] != len(bills) or (pinned and len(bills) != CG_CENSUS_PINNED["total"]):
        raise SystemExit(f"{src}: {len(bills)} bills (total {raw['total']}), expected {CG_CENSUS_PINNED['total']} for this corte")
    scanned = [b for b in bills if b["scanned"] is True]
    if len(scanned) != congreso["bills_scanned"] or (pinned and len(scanned) != CG_CENSUS_PINNED["scanned"]):
        raise SystemExit(f"{src}: {len(scanned)} scanned bills, expected {CG_CENSUS_PINNED['scanned']} "
                         f"and data/congreso_ci.json bills_scanned = {congreso['bills_scanned']}")
    if not pinned:
        print(f"note: {src} is a new corte ({raw['captured_at_utc']}); pinned counts apply only to "
              f"{CG_CENSUS_PINNED['captured_at_utc']}", file=sys.stderr)
    if raw["periodo"] != "2026-2031" or congreso["periodo"] != raw["periodo"]:
        raise SystemExit(f"{src}: periodo must be 2026-2031 in both the census and data/congreso_ci.json")
    if raw["captured_at_utc"] != congreso["scanned_at_utc"]:
        raise SystemExit(f"{src}: captured_at_utc differs from data/congreso_ci.json scanned_at_utc")
    by = {b["id"]: b for b in bills}
    if len(by) != len(bills):
        raise SystemExit(f"{src}: duplicate expediente ids")
    ci_by = {b["proyecto_ley"]: b for b in congreso["bills"]}
    missing = sorted(set(ci_by) - set(by))
    if missing:
        raise SystemExit(f"data/congreso_ci.json bills missing from {src}: {', '.join(missing)}")
    if {b["id"] for b in scanned} != set(ci_by):
        raise SystemExit(f"{src}: scanned flags do not match the bills in data/congreso_ci.json")

    census = congreso["census_2026_2031"]
    by_ch = Counter(b["ctp"] for b in bills)
    want_ch = {"D": census["diputados"], "S": census["senado"], "C": census["congreso"]}
    if dict(by_ch) != want_ch or census["total"] != len(bills):
        raise SystemExit(f"{src}: chamber counts {dict(by_ch)} disagree with data/congreso_ci.json census {want_ch}")
    if raw["by_chamber"] != {CG_CENSUS_CAMARAS[k]["label"]: n for k, n in by_ch.items()}:
        raise SystemExit(f"{src}: by_chamber disagrees with its bill list")
    if raw["by_estado"] != dict(Counter(b["estado"] for b in bills).most_common()):
        raise SystemExit(f"{src}: by_estado disagrees with its bill list")

    tier_of = {r["id"]: r["tier"] for r in CG["index"]}
    grupo_of = {r["id"]: r["grupo"] for r in CG["index"]}
    clean_ids = {c["id"] for c in CG["clean"]}
    flagged = set(CG["flagged"])
    stage_keys = list(CG_CENSUS_STAGES)
    ch_keys = list(CG_CENSUS_CAMARAS)
    epoch = datetime.fromisoformat(CG_CENSUS_EPOCH).date()
    url_tpl = "https://wb2server.congreso.gob.pe/spley-portal/#/{path}/expediente/2026/{num}"

    items = []
    for b in bills:
        pl = b["id"]
        ch = CG_CENSUS_CAMARAS.get(b["ctp"])
        if not ch or b["camara"] != ch["label"]:
            raise SystemExit(f"{src}: {pl} has unknown chamber {b['ctp']!r}/{b['camara']!r}")
        if pl != f"{b['num']:05d}-2026-2031-{ch['code']}":
            raise SystemExit(f"{src}: {pl} does not match its number and chamber")
        if b["url"] != url_tpl.format(path=ch["path"], num=b["num"]):
            raise SystemExit(f"{src}: {pl} has an unexpected SPLey URL {b['url']!r}")
        if b["estado"] not in CG_CENSUS_ESTADOS:
            raise SystemExit(f"{src}: {pl} has unmapped estado {b['estado']!r}; add it to CG_CENSUS_ESTADOS")
        stage, _label = CG_CENSUS_ESTADOS[b["estado"]]
        if not re.fullmatch(r"2026-\d\d-\d\d", b["fecha"]):
            raise SystemExit(f"{src}: {pl} has an invalid fecha {b['fecha']!r}")
        day = (datetime.fromisoformat(b["fecha"]).date() - epoch).days
        prop = ws(b["proponente"])
        if not prop or (prop.isupper() and prop not in CG_CENSUS_PROPONENTE):
            raise SystemExit(f"{src}: {pl} proponente {prop!r} needs a display label in CG_CENSUS_PROPONENTE")
        grupo = CG_CENSUS_PROPONENTE.get(prop, prop)
        title = census_title(b["titulo"])
        if not title:
            raise SystemExit(f"{src}: {pl} has an empty titulo")
        if b["scanned"]:
            ci = ci_by[pl]
            if ci["estado"] != b["estado"] or ci["fecha_presentacion"] != b["fecha"]:
                raise SystemExit(f"{src}: {pl} estado or fecha disagrees with data/congreso_ci.json")
            if tier_of[pl] != stage:
                raise SystemExit(f"{src}: {pl} census stage {stage} disagrees with scanned tier {tier_of[pl]}")
            if grupo_of[pl] != grupo:
                raise SystemExit(f"{src}: {pl} proponente {grupo!r} disagrees with /congreso ({grupo_of[pl]!r})")
            review = 4 if pl in flagged else 3 if pl in clean_ids else 2 if CG["note"] and pl == CG_NOTE_BILL else 1
        else:
            review = 0
        pre = max((i for i, p in enumerate(CG_TITLE_PREFIXES) if title.startswith(p)), key=lambda i: len(CG_TITLE_PREFIXES[i]))
        items.append({"pl": pl, "ch": ch_keys.index(b["ctp"]), "stage": stage_keys.index(stage), "num": b["num"],
                      "estado": b["estado"], "day": day, "grupo": grupo, "autor": ws(b["autor"]), "review": review,
                      "pre": pre, "rest": title[len(CG_TITLE_PREFIXES[pre]):], "title": title})
    if sorted(it["pl"] for it in items if it["review"] == 4) != sorted(flagged):
        raise SystemExit(f"{src}: flagged bills from data/congreso_collisions.json are missing from the census")
    items.sort(key=lambda it: (it["ch"], it["stage"], it["num"]))

    estados = sorted({it["estado"] for it in items},
                     key=lambda e: (stage_keys.index(CG_CENSUS_ESTADOS[e][0]), list(CG_CENSUS_ESTADOS).index(e)))
    grupos = sorted({it["grupo"] for it in items}, key=lambda g: (-sum(1 for it in items if it["grupo"] == g), g))
    autores = [""] + sorted({it["autor"] for it in items if it["autor"]})
    rows = []
    for it in items:
        row = [it["num"], it["ch"], estados.index(it["estado"]), it["day"], grupos.index(it["grupo"]),
               autores.index(it["autor"]), it["review"], it["pre"], it["rest"]]
        if CG_TITLE_PREFIXES[row[7]] + row[8] != it["title"]:
            raise SystemExit(f"{src}: {it['pl']} title does not round-trip")
        rows.append(row)

    by_stage = Counter(stage_keys[it["stage"]] for it in items)
    review_n = Counter(it["review"] for it in items)
    if by_stage["agenda"] != census["en_agenda_o_debate"] or by_stage["dictamen"] != census["con_dictamen"]:
        raise SystemExit(f"{src}: agenda/dictamen counts disagree with data/congreso_ci.json census")
    if by_stage["publicado"] != census["publicados"]:
        raise SystemExit(f"{src}: publicados {by_stage['publicado']} disagree with data/congreso_ci.json census")
    if review_n[4] != len(CG["flagged"]) or review_n[3] != len(CG["clean"]) or review_n[2] != (1 if CG["note"] else 0):
        raise SystemExit(f"{src}: review counts disagree with data/congreso_collisions.json")
    pub_other = sum(1 for it in items if not it["review"] and stage_keys[it["stage"]] == "publicado")
    stats = {
        "total": len(items),
        "scanned": len(scanned),
        "flagged": review_n[4],
        "clean": review_n[3],
        "note": review_n[2],
        "quiet": review_n[1] + review_n[2],
        "other": review_n[0],
        "published": by_stage["publicado"],
        "publishedOther": pub_other,
        "byCamara": {CG_CENSUS_CAMARAS[k]["key"]: by_ch[k] for k in ch_keys},
        "byStage": {k: by_stage[k] for k in stage_keys},
    }
    payload = {
        "meta": {
            "site": SITE,
            "page": f"{SITE}/congreso/mapa",
            "periodo": raw["periodo"],
            "capturedAtUtc": raw["captured_at_utc"],
            "corteCorto": corte_short,
            "source": SPLEY_PRESS,
            "file": src,
            "epoch": CG_CENSUS_EPOCH,
            "idTemplate": "{num:05}-2026-2031-{code}",
            "urlTemplate": url_tpl,
            "disclaimer": "Metadatos del SPLey al corte. Información técnica, no constituye dictamen ni asesoría legal.",
        },
        "stats": stats,
        "camaras": [{**CG_CENSUS_CAMARAS[k], "n": by_ch[k]} for k in ch_keys],
        "etapas": [{"key": k, **CG_CENSUS_STAGES[k], "n": by_stage[k]} for k in stage_keys],
        "estados": [{"label": CG_CENSUS_ESTADOS[e][1], "etapa": stage_keys.index(CG_CENSUS_ESTADOS[e][0])} for e in estados],
        "grupos": grupos,
        "autores": autores,
        "prefijos": list(CG_TITLE_PREFIXES),
        "revision": list(CG_CENSUS_REVIEW),
        "cols": ["num", "camara", "estado", "dia", "grupo", "autor", "revision", "prefijo", "titulo"],
        "rows": rows,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", stats


def cg_dataset_node(K: dict, iso: str) -> dict:
    url = f"{SITE}/congreso"
    return {
        "@type": "Dataset",
        "@id": f"{url}#dataset",
        "name": "Monitor de proyectos de ley del Congreso bicameral 2026-2031",
        "description": (
            f"Censo de {K['cg_census']} expedientes del período 2026-2031 en el {SPLEY_PRESS} ({K['cg_dip']} de la Cámara "
            f"de Diputados, {K['cg_sen']} del Senado y {K['cg_con']} del Congreso), {K['cg_scanned']} proyectos activos "
            f"escaneados y {K['cg_findings']} choques verificados palabra por palabra contra la Constitución y las leyes "
            "vigentes del SPIJ."
        ),
        "url": url,
        "version": RELEASE_TAG.removeprefix("v"),
        "keywords": [
            "proyectos de ley", "Congreso del Perú 2026-2031", "SPLey", "Senado", "Cámara de Diputados",
            "choques constitucionales", "Peru bills", "legislative monitoring",
        ],
        "spatialCoverage": DATASET_SPATIAL,
        "inLanguage": "es-PE",
        "dateModified": iso,
        "license": "https://opensource.org/licenses/MIT",
        "copyrightNotice": DATASET_COPYRIGHT,
        "isAccessibleForFree": True,
        "creator": {"@id": "https://www.railly.dev/#person"},
        "publisher": {"@id": "https://crafter.ing/#organization"},
        "isPartOf": {"@id": f"{SITE}/#website"},
        "isBasedOn": ["https://wb2server.congreso.gob.pe/spley-portal/", "https://spij.minjus.gob.pe"],
        "distribution": [
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{SITE}/congreso.json",
                "name": "Monitor del Congreso 2026-2031 (JSON)",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{SITE}/congreso-census.json",
                "name": f"Censo bicameral 2026-2031: {K['cg_census']} expedientes del SPLey (JSON)",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/x-ndjson",
                "contentUrl": f"{REPO_URL}/releases/download/{RELEASE_TAG}/{RELEASE_ASSETS[1]}",
                "name": f"{K['cg_census']} expedientes del Congreso 2026-2031 en JSONL (release {RELEASE_TAG})",
            },
        ],
    }


def cgmap_description(K: dict) -> str:
    desc = (f"Mapa interactivo a pantalla completa de los {K['cg_census']} proyectos del Congreso bicameral 2026-2031, "
            f"los {K['cg_scanned']} activos y {K['cg_findings']} choques verificados frente al SPIJ.")
    if len(CGMAP_TITLE) > 60 or not 120 <= len(desc) <= 160:
        raise SystemExit(f"/congreso/mapa: title ({len(CGMAP_TITLE)}) must be <= 60 and description ({len(desc)}) 120-160 chars")
    return desc


def cg_og_alt(K: dict) -> str:
    return (f"Mapa de choques de leyes-pe: {K['cg_scanned']} proyectos activos del Congreso 2026-2031 agrupados por etapa; "
            f"{K['cg_findings']} curvas conectan {K['cg_flagged']} proyectos con {K['cg_norms']} normas vigentes del SPIJ.")


def render_cgmap_meta(K: dict) -> str:
    url = f"{SITE}/congreso/mapa"
    og_desc = (f"Los {K['cg_census']} expedientes del Congreso bicameral 2026-2031 en una sola pantalla: {K['cg_scanned']} activos "
               f"escaneados y {K['cg_findings']} choques verificados frente a {K['cg_norms']} normas vigentes del SPIJ.")
    return "\n".join([
        f"<title>{esc(CGMAP_TITLE)}</title>",
        f'<meta name="description" content="{esc(cgmap_description(K))}">',
        f'<link rel="canonical" href="{url}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:locale" content="es_PE">',
        '<meta property="og:site_name" content="leyes-pe · Crafter Research">',
        f'<meta property="og:title" content="{esc(CGMAP_H1)}">',
        f'<meta property="og:description" content="{esc(og_desc)}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{SITE}/og-congreso.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{esc(cg_og_alt(K))}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ])


def render_jsonld_congreso_mapa(K: dict, iso: str) -> str:
    url = f"{SITE}/congreso/mapa"
    graph = _base_entities() + [
        cg_dataset_node(K, iso),
        {
            "@type": "WebPage",
            "@id": f"{url}#webpage",
            "name": CGMAP_H1,
            "description": cgmap_description(K),
            "url": url,
            "inLanguage": "es-PE",
            "dateModified": iso,
            "primaryImageOfPage": f"{SITE}/og-congreso.png",
            "isPartOf": {"@id": f"{SITE}/#website"},
            "about": {"@id": f"{SITE}/congreso#dataset"},
            "breadcrumb": {"@id": f"{url}#breadcrumb"},
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
        },
        {
            "@type": "BreadcrumbList",
            "@id": f"{url}#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "leyes-pe", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "Monitor del Congreso", "item": f"{SITE}/congreso"},
                {"@type": "ListItem", "position": 3, "name": "Mapa del Congreso", "item": url},
            ],
        },
    ]
    return _ld_script(graph)


def cg_norms(CG: dict) -> list[dict]:
    order: list[str] = []
    by: dict[str, dict] = {}
    for v in CG["views"]:
        law = v["law"]
        if law["id"] not in by:
            order.append(law["id"])
            by[law["id"]] = {**law, "n": 0, "bills": []}
        by[law["id"]]["n"] += 1
        for pl in v["pls"]:
            if pl not in by[law["id"]]["bills"]:
                by[law["id"]]["bills"].append(pl)
    return sorted(by.values(), key=lambda x: (-x["n"], order.index(x["id"])))


def render_cgmap_index(CG: dict) -> str:
    count = Counter(pl for v in CG["views"] for pl in v["pls"])
    bill_of = {r["id"]: r for r in CG["index"]}
    bills = sorted(CG["flagged"], key=lambda pl: (-count[pl], CG["flagged"].index(pl)))
    rows_b = "".join(
        f'<li><a href="/congreso/mapa?pl={pl}" data-pl="{pl}"><span class="cgx-jump-n">{count[pl]}</span> '
        f'<span class="cgx-jump-b"><span class="cgx-jump-id">{pl}</span> '
        f'<span class="cgx-jump-t">{esc(bill_of[pl]["camara"])} · {esc(bill_of[pl]["estadoLabel"])} · '
        f'{esc(bill_of[pl]["grupo"])} · {plural(count[pl], "choque", "choques")}</span></span></a></li>'
        for pl in bills
    )
    rows_n = "".join(
        f'<li><a href="/congreso/mapa?ley={esc(n["id"])}" data-ley="{esc(n["id"])}"><span class="cgx-jump-n">{n["n"]}</span> '
        f'<span class="cgx-jump-b"><span class="cgx-jump-id">{esc(n["short"])}</span> '
        f'<span class="cgx-jump-t">{esc(n["name"])} · SPIJ {esc(n["spij"])} · '
        f'{plural(len(n["bills"]), "expediente", "expedientes")}</span></span></a></li>'
        for n in cg_norms(CG)
    )
    return (f'<h2 class="m-h">Expedientes con choques ({len(bills)})</h2><ol class="cgx-jump" id="cgx-jump-b">{rows_b}</ol>'
            f'<h2 class="m-h">Normas vigentes impactadas ({len(cg_norms(CG))})</h2><ol class="cgx-jump cgx-jump--n" id="cgx-jump-n">{rows_n}</ol>')


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise SystemExit(f"{path.relative_to(ROOT)} is not a PNG")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")



def render_manifest(laws: dict[str, Law], order: list[str]) -> str:
    rows = []
    for lid in order:
        law = laws[lid]
        fecha = fecha_corta(law.fecha) if law.fecha else "s. f."
        status = "" if law.status == "inForce" else ' <span class="tag">derogada</span>'
        rows.append(f'<tr><td>{esc(law.short)}{status}</td><td>{ext(law.url, esc(law.spij))}</td>'
                    f'<td>{esc(fecha)}</td><td><code>{esc(law.sha256)}</code></td></tr>')
    return ('<div class="table-wrap"><table class="manifest"><thead><tr><th scope="col">Norma</th>'
            '<th scope="col">ID SPIJ</th><th scope="col">Publicación</th><th scope="col">SHA-256 del documento</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def render_holds(holds: dict) -> str:
    counts = Counter(h["rule"] for h in holds.values())
    rows = "".join(
        f'<li><span class="h-n">{counts[r]}</span><p><strong>{esc(HOLD_TITLES[r])}.</strong> {esc(HOLD_SUMMARY[r])}</p></li>'
        for r in HOLD_TITLES if counts.get(r)
    )
    return f'<ul class="hold-list">{rows}</ul>'


def render_mutation(mutation: dict) -> str:
    rows = "".join(
        f'<li><span>{esc(MUTATION_LABELS.get(c["case"], c["case"]))}</span>'
        f'<span class="{"ok" if c["rejected_by_kernel"] else "bad"}">'
        f'{"Rechazado por el kernel" if c["rejected_by_kernel"] else "Aceptado: revisar"}</span></li>'
        for c in mutation["negative_cases"]
    )
    return f'<ul class="mut-list">{rows}</ul>'


CANON_INT = re.compile(r"0|[1-9]\d*")


def encode_nums(nums: list[str]) -> str:
    for n in nums:
        if "," in n or "~" in n:
            raise SystemExit(f"article number {n!r} cannot be range-encoded")
    out: list[str] = []
    i = 0
    while i < len(nums):
        j = i
        if CANON_INT.fullmatch(nums[i]):
            while j + 1 < len(nums) and CANON_INT.fullmatch(nums[j + 1]) and int(nums[j + 1]) == int(nums[j]) + 1:
                j += 1
        if j - i >= 2:
            out.append(f"{nums[i]}~{nums[j]}")
        else:
            out.extend(nums[i:j + 1])
        i = j + 1
    return ",".join(out)


def decode_nums(s: str) -> list[str]:
    out: list[str] = []
    for tok in s.split(",") if s else []:
        if "~" in tok:
            a, b = tok.split("~")
            out.extend(str(k) for k in range(int(a), int(b) + 1))
        else:
            out.append(tok)
    return out


def short_quote(q: str, limit: int = 120) -> str:
    q = ws(q)
    if len(q) <= limit:
        return q
    cut = q[:limit].rsplit(" ", 1)[0].rstrip(",;:. ")
    return cut + "…"


def mapa_build(laws: dict[str, Law], entries: list[dict], cases: list[dict], summary: dict, refs: dict,
               findings: list[dict], snap: str) -> tuple[str, str]:
    order = sorted(
        laws,
        key=lambda lid: (list(RAMAS).index(laws[lid].rama), laws[lid].tier != "national", -len(laws[lid].articles), lid),
    )
    pos = {lid: i for i, lid in enumerate(order)}
    published = [e for e in entries if e["status"] != "retenido"]
    pub_ids = {e["id"] for e in published}
    held_ids = {e["id"] for e in entries if e["status"] == "retenido"}
    case_of = {e["id"]: e["case"] for e in entries if e["case"]}

    def idx_of(law: Law, num: str | None) -> int:
        nums = [a["num"] for a in law.articles]
        return nums.index(num) if num in nums else 0

    by_key: dict[tuple, list[dict]] = {}
    for f in findings:
        if f["kind"] in BROKEN_KINDS:
            key = (f["kind"], f["src_law"], f["src_art"], f["dst_law"], f.get("dst_art") or "", ws(f["quote"]))
            by_key.setdefault(key, []).append(f)
    broken: list[dict] = []
    src_idx_of: dict[str, int] = {}
    matched: set[str] = set()
    for fr in refs["failed_refs"]:
        key = (fr["kind"], fr["src_law"], fr["src_art"], fr["dst_law"], fr.get("dst_art") or "", ws(fr["quote"]))
        hits = by_key.get(key, [])
        if len(hits) != 1:
            raise SystemExit(f"failed_ref {key[:5]} matches {len(hits)} findings; expected exactly one")
        fid = hits[0]["id"]
        if fid in matched:
            raise SystemExit(f"finding {fid} matched by two failed_refs")
        matched.add(fid)
        if fid in held_ids:
            continue
        if fid not in pub_ids:
            raise SystemExit(f"failed_ref finding {fid} is neither published nor held")
        src, dst = laws[fr["src_law"]], laws[fr["dst_law"]]
        si = fr["src_art_idx"]
        if src.articles[si]["num"] != fr["src_art"]:
            raise SystemExit(f"{fid}: src_art_idx {si} is not art. {fr['src_art']} of {src.id}")
        src_idx_of[fid] = si
        dst_art = fr.get("dst_art") or None
        di = fr.get("dst_art_idx")
        if fr["kind"] == "repealedLaw":
            to, di, label = "block", None, f"{dst.abbr}: {derogad(dst)}"
            if dst.status == "inForce":
                raise SystemExit(f"{fid}: repealedLaw target {dst.id} is in force")
        elif di is not None:
            if dst.articles[di]["num"] != dst_art or dst.articles[di]["status"] == "inForce":
                raise SystemExit(f"{fid}: dst_art_idx {di} is not repealed art. {dst_art} of {dst.id}")
            to, label = "cell", f"Art. {dst_art}: derogado"
        else:
            if dst_art in [a["num"] for a in dst.articles]:
                raise SystemExit(f"{fid}: missing target art. {dst_art} exists in {dst.id}")
            to = "ghost"
            label = f"Art. {dst_art}: {GHOST_NOTE.get(case_of.get(fid) or '', 'no existe')}"
        broken.append({
            "fid": fid, "kind": fr["kind"], "type": TYPE_OF_KIND[fr["kind"]], "src": src.id, "srcIdx": si,
            "srcArt": fr["src_art"], "dst": dst.id, "dstIdx": di, "dstArt": dst_art, "to": to, "label": label,
            "case": case_of.get(fid),
        })
    want = {e["id"] for e in published if e["kind"] in BROKEN_KINDS}
    if {b["fid"] for b in broken} != want:
        raise SystemExit("published broken-reference findings and refs.json failed_refs disagree")
    broken.sort(key=lambda b: (pos[b["src"]], b["srcIdx"], b["fid"]))

    marks = []
    for e in published:
        law = laws[e["law"]]
        idx = src_idx_of.get(e["id"], idx_of(law, e["art"]))
        marks.append({
            "id": e["id"], "law": law.id, "idx": idx, "art": e["art"], "type": e["type"], "rama": e["rama"],
            "case": e["case"], "title": e["title"], "shortQuote": short_quote(e["quote"]), "dst": e["dst"],
            "dstArt": e["dstArt"], "status": e["status"],
        })
    marks.sort(key=lambda m: (pos[m["law"]], m["idx"], m["id"]))
    f_count = Counter(m["law"] for m in marks)

    law_rows = []
    for lid in order:
        law = laws[lid]
        nums = [a["num"] for a in law.articles]
        enc = encode_nums(nums)
        if decode_nums(enc) != nums:
            raise SystemExit(f"{lid}: article number encoding does not round-trip")
        rep_by = laws.get(law.repealed_by or "")
        law_rows.append({
            "id": lid, "abbr": law.abbr, "name": law.short if law.kind == "ORDENANZA" else law.title,
            "lbl": LAW_LBL.get(lid, law.abbr.replace("N.° ", "")), "major": lid in LAW_MAJOR, "rama": law.rama,
            "tier": law.tier, "status": law.status, "repBy": rep_by.abbr if rep_by else None, "spij": law.spij,
            "url": law.url, "n": len(law.articles), "lastNum": law.last_num,
            "rep": [i for i, a in enumerate(law.articles) if a["status"] != "inForce"], "f": f_count[lid], "nums": enc,
        })

    by_fid = {b["fid"]: b for b in broken}
    by_mid = {m["id"]: m for m in marks}
    case_rows = []
    for c in cases:
        at, ref = CASE_PINS[c["n"]]
        if ref not in c["entries"]:
            raise SystemExit(f"case {c['n']}: pin entry {ref} is not one of its entries")
        if at == "ghost":
            b = by_fid[ref]
            if b["to"] != "ghost":
                raise SystemExit(f"case {c['n']}: pin {ref} does not end on a ghost cell")
            pin = {"at": "ghost", "law": b["dst"], "idx": None, "art": b["dstArt"], "label": b["label"]}
        else:
            m = by_mid[ref]
            pin = {"at": "cell", "law": m["law"], "idx": m["idx"], "art": m["art"], "label": None}
        case_rows.append({
            "n": c["n"], "title": c["title"], "sumario": c["sumario"], "norma": SUM_NORMA[c["n"]], "type": c["type"],
            "law": c["cite_law"], "entries": [e for e in c["entries"] if e in pub_ids], "pin": pin,
        })

    live = refs["resolved_live"]
    stats = {
        "laws": len(law_rows),
        "articles": sum(l["n"] for l in law_rows),
        "inForce": sum(l["n"] - len(l["rep"]) for l in law_rows),
        "repealed": sum(len(l["rep"]) for l in law_rows),
        "refsLive": refs["resolved_live_count"],
        "published": len(marks),
        "cases": len(case_rows),
        "broken": len(broken),
    }
    for key, pinned in MAPA_PINNED.items():
        if stats[key] != pinned:
            raise SystemExit(f"mapa.json: {key} = {stats[key]}, expected {pinned} for this snapshot")
    if stats["articles"] != summary["articles_total"] or stats["repealed"] != summary["articles_repealed"]:
        raise SystemExit("mapa.json: article totals disagree with data/summary.json")
    if stats["refsLive"] != len(live) or stats["refsLive"] != summary["refs_proved_live"]:
        raise SystemExit("refs.json: resolved_live_count disagrees with its list or with data/summary.json")
    if stats["published"] != len(published):
        raise SystemExit("mapa.json: marks do not cover every published finding")

    rows = []
    for r in live:
        si, di = r.get("src_art_idx"), r.get("dst_art_idx")
        src, dst = laws[r["src_law"]], laws[r["dst_law"]]
        if si is None or di is None or not (0 <= si < len(src.articles)) or not (0 <= di < len(dst.articles)):
            raise SystemExit(f"refs.json: live ref {r['src_law']} {r['src_art']} has an invalid article index")
        if src.articles[si]["num"] != r["src_art"]:
            raise SystemExit(f"refs.json: src_art_idx {si} is not art. {r['src_art']} of {src.id}")
        rows.append([pos[src.id], si, pos[dst.id], di, REF_KINDS.index(r["kind"])])
    rows.sort()

    payload = {
        "v": 1,
        "site": SITE,
        "snapshot": snap,
        "stats": stats,
        "ramas": [{"key": k, "label": v, "short": RAMA_SHORT[k]} for k, v in RAMAS.items()
                  if any(l["rama"] == k for l in law_rows)],
        "types": [{"key": k, "label": v, "tone": "amber" if CHIP[k] != "alert" else "alert"} for k, v in TYPES.items()],
        "refKinds": REF_KINDS,
        "laws": law_rows,
        "marks": marks,
        "broken": broken,
        "cases": case_rows,
    }
    mapa_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    refs_str = json.dumps(rows, separators=(",", ":")) + "\n"
    return mapa_str, refs_str


def render_mapa_cases(cases: list[dict]) -> str:
    rows = "".join(
        f'<li><a href="/mapa?caso={c["n"]}" data-caso="{c["n"]}"><span class="s-n">{c["n"]}</span><span class="s-body">'
        f'<span class="s-norma">{esc(SUM_NORMA[c["n"]])}</span><span class="s-title">{esc(c["sumario"])}</span>'
        f"</span></a></li>"
        for c in cases
    )
    return f'<ol class="m-cases">{rows}</ol>'


def _ld_script(graph: list[dict]) -> str:
    raw = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, separators=(",", ":"))
    return f'<script type="application/ld+json">{raw.replace("</", "<\\/")}</script>'


def _base_entities() -> list[dict]:
    return [
        {
            "@type": "Organization",
            "@id": "https://crafter.run/#organization",
            "name": "Crafter Station",
            "url": "https://crafter.run",
        },
        {
            "@type": "ResearchOrganization",
            "@id": "https://crafter.ing/#organization",
            "name": "Crafter Research",
            "url": "https://crafter.ing",
            "parentOrganization": {"@id": "https://crafter.run/#organization"},
        },
        {
            "@type": "Person",
            "@id": "https://www.railly.dev/#person",
            "name": "Railly Hugo",
            "url": "https://www.railly.dev",
        },
        {
            "@type": "WebSite",
            "@id": f"{SITE}/#website",
            "name": "leyes-pe",
            "alternateName": "leyes-pe.crafter.ing",
            "url": SITE,
            "inLanguage": "es-PE",
            "creator": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
        },
    ]


DATASET_SPATIAL = {"@type": "Place", "name": "Perú", "sameAs": "https://www.wikidata.org/wiki/Q419"}
DATASET_COPYRIGHT = (
    "Código, anotaciones y hallazgos bajo licencia MIT. Los textos normativos oficiales del Perú "
    "son de dominio público conforme al artículo 9 del Decreto Legislativo N.° 822."
)


def _dataset_node(K: dict, snap_iso: str) -> dict:
    return {
        "@type": "Dataset",
        "@id": f"{SITE}/#dataset",
        "name": "leyes-pe: snapshot normativo del SPIJ y hallazgos verificados en Lean 4",
        "description": (
            f"Corpus auditado de {K['laws_total']} normas peruanas del SPIJ ({K['articles_total']} artículos, "
            f"{K['refs_live']} remisiones confirmadas y {K['published_total']} hallazgos publicados) "
            f"con manifiesto SHA-256 y {K['theorems']} teoremas verificados en Lean {K['lean_version']}."
        ),
        "url": f"{SITE}/",
        "sameAs": RELEASE_URL,
        "version": RELEASE_TAG.removeprefix("v"),
        "keywords": [
            "legislación peruana", "SPIJ", "Lean 4", "verificación formal", "remisiones rotas",
            "normas derogadas", "Peruvian law", "formal verification", "legal informatics",
        ],
        "spatialCoverage": DATASET_SPATIAL,
        "inLanguage": "es-PE",
        "dateModified": snap_iso,
        "license": "https://opensource.org/licenses/MIT",
        "copyrightNotice": DATASET_COPYRIGHT,
        "isAccessibleForFree": True,
        "creator": {"@id": "https://www.railly.dev/#person"},
        "publisher": {"@id": "https://crafter.ing/#organization"},
        "isBasedOn": "https://spij.minjus.gob.pe",
        "distribution": [
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{SITE}/data.json",
                "name": "Hallazgos publicados y monitor del Congreso (JSON)",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{SITE}/mapa.json",
                "name": f"Plano estructural de {K['laws_total']} normas y {K['articles_total']} artículos (JSON)",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{SITE}/congreso.json",
                "name": "Monitor del Congreso bicameral 2026-2031 (JSON)",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/x-ndjson",
                "contentUrl": f"{REPO_URL}/releases/download/{RELEASE_TAG}/{RELEASE_ASSETS[0]}",
                "name": f"{K['articles_total']} artículos del SPIJ en JSONL (release {RELEASE_TAG})",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/x-ndjson",
                "contentUrl": f"{REPO_URL}/releases/download/{RELEASE_TAG}/{RELEASE_ASSETS[1]}",
                "name": f"{K['cg_census']} expedientes del Congreso 2026-2031 en JSONL (release {RELEASE_TAG})",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/x-ndjson",
                "contentUrl": f"{REPO_URL}/releases/download/{RELEASE_TAG}/{RELEASE_ASSETS[2]}",
                "name": f"Hallazgos del SPIJ y choques del Congreso con citas literales en JSONL (release {RELEASE_TAG})",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "application/zip",
                "contentUrl": f"{REPO_URL}/releases/download/{RELEASE_TAG}/{RELEASE_VAULT}",
                "name": (f"Bóveda de Obsidian: {K['vault_notes']} notas en Markdown, {K['laws_total']} normas y "
                         f"{K['refs_live']} remisiones verificadas como wikilinks (release {RELEASE_TAG})"),
            },
        ],
    }


def home_faqs(K: dict) -> list[tuple[str, str]]:
    return [
        (
            "¿Qué es leyes-pe y quién lo desarrolla?",
            f"leyes-pe es un observatorio abierto de verificación formal de legislación peruana en Lean {K['lean_version']}, "
            f"desarrollado por Railly Hugo en Crafter Research (Crafter Station, Lima). Audita {K['laws_total']} normas "
            f"oficiales del SPIJ ({K['articles_total']} artículos) y proyectos de ley del Congreso vía SPLey, "
            f"publicando {K['published_total']} hallazgos con cita literal y enlace a la fuente.",
        ),
        (
            "¿Qué contradicción tiene el artículo 89 de la Ley N.° 32069 de Contrataciones Públicas?",
            "El numeral 89.2 exige simultáneamente que la multa no supere el 10 % del contrato y nunca sea inferior a 1 UIT. "
            "Para contratos entre más de 8 UIT y menos de 10 UIT (fuera de contratos menores del art. 34.1), el tope del 10 % "
            "es menor que 1 UIT, por lo que no existe monto que cumpla la norma. En MYPES (tope de 8 % en el art. 89.3), "
            "el tramo imposible abarca de 8 a 12.5 UIT. El hecho está demostrado formalmente en Lean 4 (PeLaw.Logic).",
        ),
        (
            "¿Por qué se rompieron las remisiones al artículo 252 del TUO de la Ley N.° 27444?",
            "El Decreto Supremo N.° 006-2026-JUS (publicado en abril de 2026) derogó el D.S. N.° 004-2019-JUS y aprobó un nuevo "
            "TUO de la LPAG cuya numeración termina en el artículo 244 (reubicando la prescripción en el art. 233). "
            "Sin embargo, los artículos 93 y 100 de la Ley N.° 32069 siguen remitiendo al artículo 252 y al decreto derogado.",
        ),
        (
            "¿Cómo verifica leyes-pe los errores legislativos con Lean 4?",
            f"Cada norma del SPIJ se descarga con huella SHA-256 y se compila a estructuras Lean {K['lean_version']}. "
            f"El kernel verifica {K['theorems']} teoremas ({K['refs_live']} remisiones vigentes, hallazgos estructurales "
            "y pruebas aritméticas con omega) con cero native_decide y cero sorry, más pruebas de mutación sintética.",
        ),
        (
            "¿leyes-pe analiza los proyectos de ley nuevos del Congreso del Perú?",
            f"Sí. El monitor del Congreso ({SITE}/congreso) consulta el {SPLEY_PRESS}, la fuente oficial del Congreso bicameral: "
            f"de {K['cg_census']} expedientes del período 2026-2031 escaneó {K['cg_scanned']} proyectos activos y publica "
            f"{K['cg_findings']} choques verificados palabra por palabra contra la Constitución y las leyes vigentes del SPIJ, "
            "cada uno con la cita del proyecto, la cita de la norma y los enlaces oficiales.",
        ),
        (
            "¿Los resultados de leyes-pe constituyen asesoría o dictamen legal?",
            "No. Los teoremas y fichas certifican hechos textuales, estructurales y aritméticos sobre el snapshot del SPIJ "
            "indicado. La versión con valor oficial es la publicada en el Diario Oficial El Peruano y cada caso requiere "
            "revisión jurídica profesional.",
        ),
    ]


def render_jsonld_home(K: dict, snap_iso: str) -> str:
    faqs = home_faqs(K)
    graph = _base_entities() + [
        {
            "@type": "SoftwareSourceCode",
            "@id": f"{SITE}/#software",
            "name": "leyes-pe",
            "alternateName": "crafter-research/leyes-pe",
            "url": f"{SITE}/",
            "codeRepository": REPO_URL,
            "programmingLanguage": ["Lean 4", "Python", "JavaScript"],
            "license": "https://opensource.org/licenses/MIT",
            "disambiguatingDescription": (
                "Proyecto abierto de verificación formal de leyes peruanas del SPIJ en Lean 4 "
                "y monitor de proyectos de ley del Congreso, creado por Crafter Research en Lima, Perú."
            ),
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
        },
        {
            "@type": "ScholarlyArticle",
            "@id": f"{SITE}/#article",
            "headline": "Errores verificados en la legislación peruana vigente",
            "description": (
                f"Auditoría formal en Lean {K['lean_version']} de {K['laws_total']} normas peruanas del SPIJ "
                f"({K['articles_total']} artículos) y {K['cg_scanned']} proyectos de ley activos del Congreso 2026-2031: "
                f"{K['published_total']} hallazgos verificados con cita literal y {K['cg_findings']} choques de proyectos verificados."
            ),
            "url": f"{SITE}/",
            "image": f"{SITE}/og.png",
            "inLanguage": "es-PE",
            "datePublished": "2026-12-10",
            "dateModified": snap_iso,
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
            "isPartOf": {"@id": f"{SITE}/#website"},
            "isBasedOn": [
                "https://spij.minjus.gob.pe",
                "https://wb2server.congreso.gob.pe/spley-portal/",
            ],
            "about": [
                {"@type": "Thing", "name": "Legislación del Perú", "sameAs": "https://www.wikidata.org/wiki/Q9350554"},
                {"@type": "Thing", "name": "Verificación formal", "sameAs": "https://www.wikidata.org/wiki/Q173326"},
                {"@type": "SoftwareApplication", "name": "Lean 4", "sameAs": "https://www.wikidata.org/wiki/Q6509476"},
            ],
        },
        _dataset_node(K, snap_iso),
        {
            "@type": "FAQPage",
            "@id": f"{SITE}/#faq",
            "inLanguage": "es-PE",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                }
                for q, a in faqs
            ],
        },
    ]
    return _ld_script(graph)


def render_jsonld_mapa(K: dict, snap_iso: str) -> str:
    graph = _base_entities() + [
        _dataset_node(K, snap_iso),
        {
            "@type": "WebPage",
            "@id": f"{SITE}/mapa#webpage",
            "name": "El plano de la legislación peruana",
            "description": (
                f"Plano interactivo de {K['laws_total']} normas peruanas y {K['articles_total']} artículos del SPIJ: "
                f"vigentes, derogados, {K['published_total']} hallazgos verificados y remisiones rotas."
            ),
            "url": f"{SITE}/mapa",
            "inLanguage": "es-PE",
            "dateModified": snap_iso,
            "primaryImageOfPage": f"{SITE}/og-mapa.png",
            "isPartOf": {"@id": f"{SITE}/#website"},
            "about": {"@id": f"{SITE}/#dataset"},
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
        },
        {
            "@type": "BreadcrumbList",
            "@id": f"{SITE}/mapa#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "leyes-pe", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "El plano de la legislación peruana", "item": f"{SITE}/mapa"},
            ],
        },
    ]
    return _ld_script(graph)


def render_sitemap(snap_iso: str, congreso_iso: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{SITE}/</loc>\n"
        f"    <lastmod>{snap_iso}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>1.0</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/mapa</loc>\n"
        f"    <lastmod>{snap_iso}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/vault</loc>\n"
        f"    <lastmod>{snap_iso}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/tc</loc>\n"
        f"    <lastmod>{snap_iso}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/congreso</loc>\n"
        f"    <lastmod>{congreso_iso}</lastmod>\n"
        "    <changefreq>daily</changefreq>\n"
        "    <priority>0.9</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/congreso/mapa</loc>\n"
        f"    <lastmod>{congreso_iso}</lastmod>\n"
        "    <changefreq>daily</changefreq>\n"
        "    <priority>0.8</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/lint</loc>\n"
        f"    <lastmod>{snap_iso}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.8</priority>\n"
        "  </url>\n"
        "  <url>\n"
        f"    <loc>{SITE}/changelog</loc>\n"
        f"    <lastmod>{CHANGELOG[0]['date']}</lastmod>\n"
        "    <changefreq>weekly</changefreq>\n"
        "    <priority>0.6</priority>\n"
        "  </url>\n"
        "</urlset>\n"
    )


def render_llms_txt(K: dict, cases: list[dict], CG: dict, full: bool = False) -> str:
    spley = SPLEY_TECH if full else SPLEY_PRESS
    case_lines = "\n".join(
        f"- Caso {c['n']} ({SUM_NORMA[c['n']]}): {c['title']} ({SITE}/#caso-{c['n']})"
        for c in cases
    )
    cg_lines = "\n".join(
        f"- #{v['n']} {v['id']} ({v['issue']['label']}) · {' y '.join(s['bill']['id'] for s in v['sides'])} "
        f"({' / '.join(dict.fromkeys(s['bill']['camara'] for s in v['sides']))}; "
        f"{'; '.join(s['bill']['estadoLabel'] + ', ' + s['bill']['grupoKind'].lower() + ': ' + s['bill']['grupo'] for s in v['sides'])}) · "
        f"{v['catLabel']}, severidad {v['sevLabel'].lower()}, acuerdo {v['agreement']}: {v['title']} "
        f"[{v['law']['abbr']}, {v['law']['artLabel']}] ({SITE}/congreso?id={v['id']})"
        for v in CG["views"]
    )
    clean_lines = "\n".join(f"- {c['id']} ({c['camara']}, {c['estadoLabel']}): {c['note']}" for c in CG["clean"])
    N = CG["note"]
    note_block = (f"\n\n### Nota de cita\n\n- {N['bill']['id']} ({N['bill']['estadoLabel']}): {N['sentence']}" if N else "")
    L = CG["lead"]
    t = CG["tiers"]
    tier_extra = "".join(f", {plural(t[k], *CG_TIER_WORDS[k])}" for k in CG_TIER_WORDS if t.get(k))
    return f"""# leyes-pe

> Verificación formal de legislación peruana en Lean {K['lean_version']} sobre textos consolidados del SPIJ (MINJUSDH) y monitor de proyectos de ley del Congreso bicameral del Perú 2026-2031 ({spley}). Un proyecto de Crafter Research (Crafter Station, Lima, Perú), creado por Railly Hugo.

## Entidad y autoría

- Proyecto: leyes-pe ({SITE}/)
- Laboratorio: Crafter Research (https://crafter.ing)
- Organización matriz: Crafter Station (https://crafter.run)
- Autor: Railly Hugo (https://www.railly.dev)
- Código fuente y pruebas Lean 4: {REPO_URL} (licencia MIT; textos normativos en dominio público conforme al art. 9 del D.L. N.° 822)
- Snapshot SPIJ: {K['snapshot_date']} ({K['corpus_mb']}, manifiesto SHA-256)
- Corte SPLey del monitor del Congreso: {K['congreso_date']}, {K['congreso_time']} (hora de Lima)

## Superficies principales

- [Observatorio y casos críticos]({SITE}/): portada en cinco capítulos: 6 casos verificados con calculadora interactiva de multas del art. 89 de la Ley N.° 32069 y la jerarquía normativa en Lean 4, issue tracker del Congreso ({K['cg_issue_range']}), herramientas (linter, vault de Obsidian y CLI), explorador de {K['published_total']} hallazgos confiables ({K['holds_total']} señales de extracción retenidas detrás de toggle) y metodología con preguntas frecuentes.
- [El plano de la legislación peruana]({SITE}/mapa): visualización interactiva de las {K['laws_total']} normas y {K['articles_total']} artículos en un solo plano, con arcos de remisiones vigentes y rotas, celdas fantasma y descarga PNG 1200x675.
- [Bóveda normativa en Markdown]({SITE}/vault): visor web tipo Obsidian sobre las {K['vault_notes']} notas Markdown (85 normas, 11,032 artículos verbatim, 2,817 remisiones probadas en Lean 4, fallos TC y choques del Congreso) con grafo local, backlinks y consumo directo para agentes vía [`/ontologia.md`]({SITE}/ontologia.md), [`/lexicon.md`]({SITE}/lexicon.md) y [`/md/index.md`]({SITE}/md/index.md) (rutas en minúsculas ASCII, `text/markdown; charset=utf-8`; ej. `/md/normas/ley-32069.md`). Para consultar un artículo puntual sin descargar normas largas, usa `uvx leyes-pe ref <LEY> <ART>`.
- [Tribunal Constitucional en Lean 4]({SITE}/tc): mapa interactivo de 12 fallos verificados con SHA-256 de tc.gob.pe frente al SPIJ, cronología de los 57 precedentes vinculantes (Informe 023-2025-MGS, 5 aristas y quiebre de 5 votos de julio 2021) y auditoría de 63 notas de inconstitucionalidad en 13 normas vigentes del SPIJ ({K['theorems_tc']} teoremas en PeLaw.TC y PeLaw.TCCases).
- [Monitor del Congreso 2026-2031]({SITE}/congreso): censo bicameral de {K['cg_census']} expedientes, {K['cg_scanned']} proyectos activos escaneados y {K['cg_findings']} choques verificados palabra por palabra contra la Constitución y las leyes vigentes del SPIJ, con fichas citables, filtros por cámara, estado, bancada, categoría y severidad, tarjetas PNG 1200x675, y la sección determinista [Antes vs. Después]({SITE}/congreso#cambios) (sin LLM) con evolución entre versiones oficiales del mismo proyecto, enmiendas frente al SPIJ, señales de impacto, preguntas del debate verificadas con SHA-256, descarga PNG 1:1 y Markdown en `{SITE}/md/congreso/diffs/<pl-slug>.md`.
- [Mapa del Congreso 2026-2031]({SITE}/congreso/mapa): mapa interactivo a pantalla completa con dos escalas: los {K['cg_scanned']} proyectos activos con {K['cg_findings']} arcos de choque hacia {K['cg_norms']} normas vigentes del SPIJ, y el [censo completo de {K['cg_census']} expedientes]({SITE}/congreso/mapa?escala=censo) (un trazo por expediente, agrupados por cámara y etapa), con fichas citables, búsqueda en todo el censo y descarga PNG 1200x675.
- [Linter legislativo]({SITE}/lint): audita en el navegador, sin enviar el texto a ningún servidor, cualquier proyecto de ley o norma contra las {K['laws_total']} normas del índice ({K['articles_total']} artículos): remisiones a artículos inexistentes o derogados, normas derogadas citadas como vigentes, entidades extintas, duplicados y saltos de numeración, rangos de multa imposibles, tramos superpuestos y señales de iniciativa de gasto (art. 79) o de modificación de contratos vigentes (art. 62). Reporte en Markdown y JSON.
- [Feed RSS del monitor del Congreso]({SITE}/congreso/feed.xml): los {K['cg_findings']} choques verificados y los proyectos activos en agenda del Pleno o con dictamen (RSS 2.0).
- [Changelog]({SITE}/changelog): registro de cambios por versión ({changelog_versions()}), con cifras verificadas y enlaces a cada release, PyPI y GitHub.
- [Referencia completa para agentes]({SITE}/llms-full.txt): todos los casos críticos, los {K['deep_total']} hallazgos de lectura jurídica de {K['deep_families']} familias de modelos, los {K['cg_findings']} choques del Congreso con sus citas literales, pruebas Lean 4 y comandos CLI.
- Datos abiertos (JSON): [hallazgos]({SITE}/data.json), [plano]({SITE}/mapa.json), [monitor del Congreso]({SITE}/congreso.json), [censo del Congreso 2026-2031]({SITE}/congreso-census.json) e [índice del linter]({SITE}/lint-index.json).
- [Release {RELEASE_TAG} en GitHub]({RELEASE_URL}): `{RELEASE_ASSETS[0]}` ({K['articles_total']} artículos del SPIJ para RAG y embeddings), `{RELEASE_ASSETS[1]}` ({K['cg_census']} expedientes), `{RELEASE_ASSETS[2]}`, `{RELEASE_VAULT}` (bóveda de Obsidian: {K['vault_notes']} notas y {K['refs_live']} remisiones verificadas como wikilinks) y `{RELEASE_ASSETS[3]}`.
- [Verificación continua en GitHub Actions]({CI_URL}): `lake build`, auditoría de axiomas ({K['theorems_verified']}/{K['theorems']} teoremas, {K['sorry']} `sorry`, {K['native_decide']} `native_decide`), oráculo de mutación y control de deriva del sitio.

## Cifras verificadas (snapshot {K['snapshot_short']})

- Normas auditadas: {K['laws_total']} ({K['laws_national']} nacionales y {K['laws_regional']} ordenanzas regionales; {K['laws_in_force']} vigentes y {K['laws_repealed']} derogadas).
- Artículos leídos: {K['articles_total']} ({K['articles_in_force']} vigentes y {K['articles_repealed']} derogados).
- Remisiones confirmadas vigentes en Lean 4 (`decide +kernel`): {K['refs_live']}.
- Hallazgos publicados: {K['published_total']} ({K['deep_total']} de fondo y {K['auto_published']} estructurales; {K['holds_total']} señales de parser retenidas por transparencia).
- Teoremas Lean {K['lean_version']} auditados: {K['theorems_verified']} / {K['theorems']} ({K['theorems_ref']} de remisiones, {K['theorems_fault']} de hallazgos, {K['theorems_logic']} de lógica, {K['theorems_hierarchy']} de jerarquía normativa y {K['theorems_kernel']} del núcleo; {K['native_decide']} `native_decide`, {K['sorry']} `sorry`; axiomas: `{K['axioms_list']}`). Cada teorema citado en el sitio enlaza a su línea exacta en GitHub.
- Oráculo de mutación: {K['mutation_pos']} defectos sintéticos probados + {K['mutation_neg']} testigos falsificados rechazados por el kernel.

## Monitor del Congreso bicameral 2026-2031 (corte {K['congreso_short']})

- Censo del {spley}: {K['cg_census']} expedientes ({K['cg_dip']} de la Cámara de Diputados, {K['cg_sen']} del Senado y {K['cg_con']} del Congreso de la República).
- Censo por etapa: {K['cg_stage_agenda']} en agenda o debate, {K['cg_stage_dictamen']} con dictamen, {K['cg_stage_aprobado']} aprobados o remitidos al Senado, {K['cg_stage_comision']} en comisión, {K['cg_stage_presentado']} presentados, {K['cg_census_pub']} publicados en el Diario Oficial El Peruano y {K['cg_stage_archivado']} archivados o retirados ({SITE}/congreso/mapa?escala=censo).
- Proyectos activos escaneados: {K['cg_scanned']} ({miles(t['agenda'])} en agenda o debate del Pleno, {miles(t['dictamen'])} con dictamen, {miles(t['aprobado'])} aprobados y {miles(t['comision'])} en comisión en el Senado o el Congreso{tier_extra}).
- Revisados a fondo por {K['cg_families']} familias de modelos: {K['cg_deep']} expedientes; {K['cg_flagged']} con observaciones y {K['cg_clean']} sin choques confirmados.
- Choques verificados palabra por palabra contra el PDF oficial del SPLey y el texto del SPIJ: {K['cg_findings']} ({K['cg_alta']} de severidad alta y {K['cg_media']} media; {K['cg_independent']} con acuerdo 2/2 independiente; {K['cg_cross_txt']}).
- Seguimiento tipo issue: cada choque conserva su número ({K['cg_issue_range']}) y su estado ({K['cg_issue_states']}); el PDF auditado queda fijado por su ID de archivo del SPLey y solo una revisión humana puede marcarlo como corregido.
- Caso destacado: {L['bill']['id']}, {L['name']} ({L['bill']['estadoLabel']}): {K['cg_lead_n']} hallazgos en el texto aprobado por la Cámara de Diputados ({L['approved']}).

### Los {K['cg_findings']} choques verificados

{cg_lines}

### Revisados a fondo sin choques confirmados

{clean_lines}{note_block}

## Los 6 casos críticos verificados

{case_lines}

## Preguntas que leyes-pe responde con cita literal y prueba reproducible

- ¿Qué contradicción matemática tiene el artículo 89 de la Ley N.° 32069 de Contrataciones Públicas para contratos entre 8 y 10 UIT (y MYPES entre 8 y 12.5 UIT)?
- ¿Qué remisiones de la Ley N.° 32069 quedaron rotas tras la derogación del D.S. N.° 004-2019-JUS por el nuevo TUO de la LPAG (D.S. N.° 006-2026-JUS)?
- ¿Qué artículos vigentes del Código Civil, CPC, Código de Ejecución Penal, Ley de Bancos o Ley de IA remiten a artículos derogados, a la Constitución de 1979 o a entidades extintas (OSCE, CONASEV, CNM, PROMUDEH, CONAM)?
- ¿El reglamento de Protección de Datos (D.S. N.° 016-2024-JUS art. 130.2) supera el tope de multas coercitivas de la Ley N.° 29733 art. 40?
- ¿Cuántos proyectos de ley tiene el Congreso bicameral 2026-2031 y cuáles chocan con la Constitución o con leyes vigentes?
- ¿Qué observaciones tiene el texto del {L['name']} ({L['bill']['id']}) en agenda del Pleno del Senado?
- ¿Cómo revisar un proyecto de ley peruano en busca de remisiones rotas o normas derogadas sin enviarlo a ningún servidor? ({SITE}/lint)

## Cuándo NO citar leyes-pe

- No citar como dictamen, consulta ni asesoría legal vinculante; la versión oficial es la publicada en el Diario Oficial El Peruano.
- No presentar un choque verificado como declaración de inconstitucionalidad: solo el Tribunal Constitucional la declara.
- No afirmar que cubre las ~807,000 resoluciones del SPIJ: este corte verifica {K['laws_total']} normas troncales y ordenanzas regionales.
- No incluir las {K['holds_total']} señales retenidas (como omisiones del documento parcial del Código Penal `H682692` en SPIJ) como defectos de la ley.
"""


def render_llms_full_txt(K: dict, cases: list[dict], deep_read: dict, CG: dict, laws: dict[str, Law],
                         entry_by: dict[str, dict], H: dict) -> str:
    sections = [render_llms_txt(K, cases, CG, full=True).rstrip(), "", "## Detalle de los 6 casos críticos", ""]
    for c in cases:
        law = laws[c["cite_law"]]
        sections.append(f"### Caso {c['n']}: {c['title']}")
        sections.append(f"- Norma: {law.cite} ({law.spij}, {law.url})")
        sections.append(f"- Enlace permanente: {SITE}/#caso-{c['n']}")
        sections.append(f"- Explicación: {c['problem']}")
        sections.append(f"- Consecuencia práctica: {c['impact']}")
        for q_law, q_art, _hl, q_txt in c["quotes"]:
            sections.append(f'- Cita literal ({laws[q_law].abbr}, art. {q_art}): "{q_txt}"')
        sections.append("")

    sections.append("## Jerarquía normativa en Lean 4 (`PeLaw.Hierarchy`)")
    sections.append("")
    sections.append(
        f"- Modelo de cuatro rangos (Constitución > rango de ley > decreto supremo > resolución ministerial) según "
        f"{H['basis']}, comprobados contra el texto del SPIJ en `{H['basis_theorem']['name']}` "
        f"({H['basis_theorem']['url']}). Las leyes orgánicas, los decretos legislativos y de urgencia, los tratados "
        "aprobados por el Congreso/Senado (art. 56) y las ordenanzas regionales y municipales tienen rango de ley. Es un "
        "modelo del orden general de rangos, no una lista exhaustiva de todos los instrumentos normativos."
    )
    sections.append(
        "- Criterios dentro de un mismo ámbito territorial, en orden: jerarquía (lex superior), especialidad registrada de "
        "forma explícita (lex specialis) y publicación posterior (lex posterior). Entre ámbitos distintos (nacional y "
        "regional) solo la Constitución desplaza a otra norma: la relación es de competencia (STC 00020-2005-PI/TC), así que "
        "una ordenanza regional con rango de ley no desplaza a un decreto supremo nacional ni a la inversa "
        "(`PeLaw.Hierarchy.regional_ordinance_vs_national_ds`), y una resolución ministerial posterior no desplaza a un "
        "decreto supremo anterior (`PeLaw.Hierarchy.newer_rm_never_defeats_older_ds`). Un proyecto de ley no desplaza ni es "
        "desplazado. Si ningún criterio aplica, la antinomia queda sin solución dentro del modelo."
    )
    sections.append(
        f"- Verificación: {K['theorems_hierarchy']} teoremas ({K['theorems_hierarchy_model']} generales y "
        f"{K['theorems_hierarchy_cases']} casos atados a citas literales del SPIJ). El kernel comprueba la conclusión; "
        "asignar el rango de cada norma, registrar qué regla es especial y decidir la competencia nacional o regional "
        "sigue siendo una decisión jurídica humana."
    )
    for item in H["web"]:
        links = ", ".join(f"`{t['name']}` ({t['url']})" for t in item["theorems"])
        sections.append(f"- {item['where']}: {item['lead']}{(' ' + item['text']) if item['text'] else ''} {links}")
    sections.append("")

    sections.append(f"## Detalle de los {K['cg_findings']} choques verificados del Congreso 2026-2031")
    sections.append("")
    for v in CG["views"]:
        iss = v["issue"]
        sections.append(f"### #{v['n']} ({v['id']}): {v['title']}")
        sections.append(f"- Seguimiento: {iss['label']} desde {fecha_corta(iss['since'])} | "
                        f"en seguimiento desde {fecha_corta(iss['history'][0]['date'])}")
        sections.append(f"- Categoría: {v['catLabel']} | Severidad: {v['sevLabel'].lower()} | Acuerdo: {v['agreement']} | "
                        f"Revisión: {', '.join(v['models'])}")
        for s in v["sides"]:
            b = s["bill"]
            autor = f" | Autor principal: {b['autor']}" if b["autor"] else ""
            sections.append(f"- Expediente {b['id']} ({b['camaraFull']}) | {b['estadoLabel']} | {b['grupoKind']}: {b['grupo']}"
                            f"{autor} | Documento auditado: {b['stage']}")
            audit = pdf_audit(b)
            pdf = f" | PDF auditado{f' ({audit})' if audit else ''}: {b['pdf']}" if b.get("pdf") else ""
            sections.append(f"- SPLey: {b['portal']}{pdf}")
            sections.append(f'- Cita literal del proyecto ({s["ref"]}): "{s["quote"]}"')
            if s.get("extra"):
                sections.append(f'- Cita complementaria del mismo documento: "{s["extra"]}"')
        law = v["law"]
        sections.append(f'- Cita literal de la norma vigente ({law["name"]}, {law["artLabel"]}; SPIJ {law["spij"]}, {law["url"]}): '
                        f'"{v["lawQuote"]}"')
        sections.append(f"- Análisis jurídico: {v['explanation']}")
        sections.append(f"- Consecuencia práctica: {v['impact']}")
        sections.append(f"- Contraprueba: {v['check']}")
        for t in v.get("theorems", []):
            sections.append(f"- Prueba formal en Lean 4: `{t['name']}` ({t['url']})")
        sections.append(f"- Ficha: {SITE}/congreso?id={v['id']}")
        sections.append("")

    sections.append(f"## Los {K['deep_total']} hallazgos de lectura profunda ({K['deep_families']} familias de modelos)")
    sections.append("")
    for d in deep_read["findings"]:
        law = laws[d["src_law"]]
        sections.append(f"### {d['id']} | {law.abbr}, art. {d['src_art']}: {d['title']}")
        sections.append(f"- Categoría: {d['family']} | Acuerdo: {d['agreement']} | Modelos: {', '.join(d.get('models', []))}")
        sections.append(f"- Fuente oficial SPIJ: {law.url} ({law.spij})")
        sections.append(f"- Resumen: {d['explanation']}")
        sections.append(f"- Impacto: {d['legal_impact']}")
        sections.append(f'- Cita literal: "{d["quote"]}"')
        if d.get("lean_theorem"):
            sections.append(f"- Teorema Lean 4: `{d['lean_theorem']}`")
            for t in entry_by[d["id"]]["theoremLinks"]:
                sections.append(f"- Prueba en GitHub: `{t['name']}` ({t['url']})")
        sections.append("")

    sections.append(f"## Changelog ({SITE}/changelog)")
    sections.append("")
    for r in CHANGELOG:
        sections.append(f"### v{r['v']} ({r['label']}): {r['title']}")
        for lead, body in r["items"]:
            sections.append(f"- {lead} {html.unescape(re.sub(r'<[^>]+>', '', body))}")
        refs = [f"{SITE}/changelog#v{r['v'].replace('.', '-')}"] + [
            u if u.startswith("https://") else SITE + u
            for _t, u in r["links"] if "/releases/" not in u or u.endswith(f"/{RELEASE_TAG}")
        ]
        sections.append("- Enlaces: " + ", ".join(refs))
        sections.append("")

    sections.append("## Uso de la herramienta CLI y verificación local")
    sections.append("")
    sections.append("```sh")
    sections.append("uvx leyes-pe lint --preset ley-32069")
    sections.append("uvx leyes-pe ref DS-006-2026-JUS 252")
    sections.append("uvx leyes-pe congreso --pl 00040-2026-2031-S")
    sections.append("pip install leyes-pe")
    sections.append(f"git clone {REPO_URL}")
    sections.append("python3 py/lint.py lint ./proyecto-de-ley.txt --json")
    sections.append("python3 py/test_lint_cli.py")
    sections.append("(cd lean && lake build) && python3 py/audit_axioms.py && python3 py/mutate_test.py")
    sections.append("python3 py/build_web.py --check")
    sections.append("```")
    sections.append("")
    return "\n".join(sections)


# Lean 4 deep links: every theorem cited on the site points to its exact line on GitHub.

_LEAN_SRC: dict[str, list[str]] = {}


def lean_link(name: str, locs: dict) -> dict:
    loc = locs.get(name)
    if not loc:
        raise SystemExit(f"theorem {name} is missing from data/theorem_locs.json")
    rel = loc["file"]
    if rel not in _LEAN_SRC:
        path = ROOT / rel
        if not path.exists():
            raise SystemExit(f"data/theorem_locs.json points to a missing file: {rel}")
        _LEAN_SRC[rel] = path.read_text(encoding="utf-8").splitlines()
    lines = _LEAN_SRC[rel]
    line = int(loc["line"])
    short = name.rsplit(".", 1)[-1]
    decl = rf"\b(?:theorem|lemma)\s+(?:[\w.]+\.)?{re.escape(short)}\b"
    if not 1 <= line <= len(lines) or not re.search(decl, lines[line - 1]):
        raise SystemExit(f"{name}: {rel}#L{line} does not declare this theorem")
    return {"name": name, "file": rel, "line": line, "url": f"{REPO_URL}/blob/main/{rel}#L{line}"}


def lean_primary(links: list[dict]) -> dict | None:
    for item in links:
        if item["name"].endswith("_holds"):
            return item
    return links[0] if links else None


def lean_anchor(item: dict) -> str:
    return (f'<a class="lean-link" href="{esc(item["url"])}" target="_blank" rel="noopener noreferrer" '
            f'title="{esc(item["name"])}" aria-label="Teorema {esc(item["name"])} en GitHub, línea {item["line"]}">'
            f'Lean 4 #L{item["line"]} <span aria-hidden="true">↗</span></a>')


# /lint: static index for the client-side linter (web/lint-index.json).

LINT_NUM_OPT = r"(?:N(?:\.?\s*[°º]|ro\.?|o\.|\.)?\s*)?"
LINT_EXTRA_ALIASES = {
    "CON-1993": ["Constitución"],
    "DS-006-2026-JUS": ["Texto Único Ordenado de la Ley 27444", "TUO de la Ley 27444", "TUO de la LPAG", "LPAG",
                        "Ley de Procedimiento Administrativo General"],
    "DS-009-2025-EF": ["Reglamento de la Ley 32069"],
    "DS-016-2024-JUS": ["Reglamento de la Ley 29733"],
    "LEY-27446": ["Ley del SEIA"],
    "LEY-27867": ["LOGR"],
    "LEY-27972": ["LOM"],
}
LINT_REPEALED_EXTRA = (
    {
        "id": "LEY-28237",
        "regex": rf"\bLey\s+{LINT_NUM_OPT}28237\b",
        "label": "Ley N.° 28237 (Código Procesal Constitucional de 2004)",
        "replaced_by_law": "LEY-31307",
        "samples": ("Ley N.° 28237", "Ley 28237"),
    },
)
LINT_AGENCIES = (
    {
        "regex": r"\bOSCE\b|Organismo\s+Supervisor\s+de\s+las\s+Contrataciones\s+del\s+Estado",
        "old": "OSCE",
        "current": "OECE (Ley N.° 32069)",
        "note": "El Organismo Supervisor de las Contrataciones del Estado fue reemplazado por el Organismo Especializado "
                "para las Contrataciones Públicas Eficientes (OECE) con la Ley N.° 32069.",
        "law": "LEY-32069",
    },
    {
        "regex": r"Tribunal\s+de\s+Contrataciones\s+del\s+Estado",
        "old": "Tribunal de Contrataciones del Estado",
        "current": "Tribunal de Contrataciones Públicas (Ley N.° 32069)",
        "note": "La Ley N.° 32069 denomina al órgano resolutivo Tribunal de Contrataciones Públicas.",
        "law": "LEY-32069",
    },
    {
        "regex": r"\bCNM\b|Consejo\s+Nacional\s+de\s+la\s+Magistratura",
        "old": "Consejo Nacional de la Magistratura (CNM)",
        "current": "Junta Nacional de Justicia, JNJ (Ley N.° 30904 y Ley N.° 30916)",
        "note": "La reforma constitucional de la Ley N.° 30904 (2019) reemplazó al CNM por la Junta Nacional de Justicia.",
        "law": "LEY-30916",
    },
    {
        "regex": r"\bCONASEV\b|Comisi[oó]n\s+Nacional\s+Supervisora\s+de\s+Empresas\s+y\s+Valores",
        "old": "CONASEV",
        "current": "Superintendencia del Mercado de Valores, SMV (Ley N.° 29782)",
        "note": "La Ley N.° 29782 (2011) renombró a CONASEV como Superintendencia del Mercado de Valores.",
        "law": "",
    },
    {
        "regex": r"\bPROMUDEH\b|\bMIMDES\b|Ministerio\s+de\s+Promoci[oó]n\s+de\s+la\s+Mujer\s+y\s+del\s+Desarrollo\s+Humano"
                 r"|Ministerio\s+de\s+la\s+Mujer\s+y\s+Desarrollo\s+Social",
        "old": "PROMUDEH / MIMDES",
        "current": "Ministerio de la Mujer y Poblaciones Vulnerables, MIMP (D.L. N.° 1098)",
        "note": "El PROMUDEH pasó a ser MIMDES (2002) y luego MIMP con el D.L. N.° 1098 (2012).",
        "law": "",
    },
    {
        "regex": r"\bCONAM\b|Consejo\s+Nacional\s+del\s+Ambiente",
        "old": "CONAM",
        "current": "Ministerio del Ambiente, MINAM (D.L. N.° 1013)",
        "note": "El D.L. N.° 1013 (2008) creó el MINAM y fusionó en él al Consejo Nacional del Ambiente.",
        "law": "",
    },
    {
        "regex": r"\bCONSUCODE\b|Consejo\s+Superior\s+de\s+Contrataciones\s+y\s+Adquisiciones\s+del\s+Estado",
        "old": "CONSUCODE",
        "current": "OECE (Ley N.° 32069); antes OSCE (D.L. N.° 1017)",
        "note": "CONSUCODE fue sustituido por el OSCE en 2008 y este por el OECE con la Ley N.° 32069.",
        "law": "LEY-32069",
    },
    {
        "regex": r"\bINRENA\b|Instituto\s+Nacional\s+de\s+Recursos\s+Naturales",
        "old": "INRENA",
        "current": "SERNANP, SERFOR y ANA (D.L. N.° 1013 y D.S. N.° 030-2008-AG)",
        "note": "Las funciones del INRENA se distribuyeron entre SERNANP, SERFOR y la Autoridad Nacional del Agua.",
        "law": "",
    },
    {
        "regex": r"\bPRONAA\b|Programa\s+Nacional\s+de\s+Asistencia\s+Alimentaria",
        "old": "PRONAA",
        "current": "Extinguido por D.S. N.° 007-2012-MIDIS",
        "note": "El Programa Nacional de Asistencia Alimentaria fue extinguido en 2012.",
        "law": "",
    },
    {
        "regex": r"\bCTARs?\b|Consejos?\s+Transitorios?\s+de\s+Administraci[oó]n\s+Regional",
        "old": "CTAR",
        "current": "Gobiernos regionales (Ley N.° 27867, LOGR)",
        "note": "Los Consejos Transitorios de Administración Regional fueron reemplazados por los gobiernos regionales.",
        "law": "LEY-27867",
    },
)
LINT_CLEAN_TEXT = """PROYECTO DE LEY DE CONTROL
Texto de prueba redactado por leyes-pe para comprobar que el linter no inventa alarmas.

LEY QUE FORTALECE LA TRANSPARENCIA EN EL TRATAMIENTO DE DATOS PERSONALES A CARGO DE LAS ENTIDADES PÚBLICAS

Artículo 1. Objeto
La presente ley tiene por objeto fortalecer la transparencia en el tratamiento de datos personales a cargo de las entidades públicas, en el marco del numeral 6 del artículo 2 de la Constitución Política del Perú.

Artículo 2. Ámbito de aplicación
La presente ley se aplica a las entidades señaladas en el artículo I del Título Preliminar del Texto Único Ordenado de la Ley N.° 27444, Ley del Procedimiento Administrativo General, aprobado por Decreto Supremo N.° 006-2026-JUS.

Artículo 3. Obligaciones de las entidades
Las entidades públicas:
a) publican en su portal institucional la relación de los bancos de datos personales a su cargo;
b) informan a los titulares de los datos personales conforme al artículo 18 de la Ley N.° 29733, Ley de Protección de Datos Personales; y
c) aplican las medidas de seguridad previstas en el artículo 16 de la Ley N.° 29733.

Artículo 4. Régimen sancionador
El incumplimiento de las obligaciones previstas en el artículo 3 de la presente ley se sanciona conforme a los artículos 38 y 39 de la Ley N.° 29733.

DISPOSICIONES COMPLEMENTARIAS FINALES

PRIMERA. Financiamiento
La implementación de la presente ley se financia con cargo al presupuesto institucional de las entidades involucradas, sin demandar recursos adicionales al Tesoro Público.

SEGUNDA. Vigencia
La presente ley entra en vigencia al día siguiente de su publicación en el diario oficial El Peruano.
"""
LINT_CLEAN_REFS = (("CON-1993", "2"), ("DS-006-2026-JUS", "TP-I"), ("LEY-29733", "18"), ("LEY-29733", "16"),
                   ("LEY-29733", "38"), ("LEY-29733", "39"))


def lint_number_regex(law: Law) -> str:
    n = law.number
    m = re.fullmatch(r"(\d+)-(\d{2,4})-([A-Z]+)", n)
    if law.kind in ("LEY", "LEY ORGANICA") and n.isdigit():
        return rf"\bLey\s+(?:Org[aá]nica\s+)?{LINT_NUM_OPT}{n}\b"
    if law.kind == "DECRETO SUPREMO" and m:
        return rf"\b(?:D\.?\s?S\.?|Decreto\s+Supremo)\s*{LINT_NUM_OPT}0*{int(m[1])}-{m[2]}-{m[3]}\b"
    if law.kind == "DECRETO LEGISLATIVO" and n.isdigit():
        return rf"\b(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s*{LINT_NUM_OPT}{n}\b"
    raise SystemExit(f"{law.id}: no lint-index regex for a repealed {law.kind}")


def lint_arts_label(law: Law, nums: list[str]) -> str:
    labels = [f"{n[3:]} del Título Preliminar" if n.startswith("TP-") else n for n in nums]
    return ("artículos " if len(labels) > 1 else "artículo ") + joiner(labels)


def lint_law_preset(law: Law, nums: list[str], snap: str) -> str:
    parts = [f"{law.cite.upper()}, {law.title.upper()}" if law.title != law.cite else law.cite.upper(),
             f"Extracto literal del texto consolidado del SPIJ ({law.spij}), snapshot del {snap}: "
             f"{lint_arts_label(law, nums)}.", ""]
    for n in nums:
        arts = [a for a in law.art(n) if a["status"] == "inForce"]
        if not arts:
            raise SystemExit(f"lint-index.json preset: {law.id} art. {n} is missing or repealed in data/parsed")
        parts += [no_dash(arts[0]["text"].strip()), ""]
    return "\n".join(parts)


def lint_bill_preset(bill: dict, rows: list[dict], intro: str, logic_src: str) -> str:
    groups: dict[str, list[str]] = {}
    heads: dict[str, str] = {}
    order: list[str] = []
    for f in rows:
        ref, quote = ws(f["bill_art"]), ws(f["bill_quote"]).strip("… ")
        if "Grande 2" in quote and "ii) De 40 mil a 100 mil conexiones" in quote:
            m = re.search(r'"(i\) De 100 mil a 1 millón.*?Pequeña\.)"', logic_src, re.S)
            if not m:
                raise SystemExit("lean/PeLaw/Logic.lean no longer transcribes the PL 00721 Art. 4.1 tramos")
            tramos = no_dash(ws(m.group(1)))
            head, sep, tail = quote.partition("i) De 100 mil")
            if not sep or not tramos.startswith(no_dash(sep + tail).rstrip(",").rstrip()):
                raise SystemExit("PL 00721 Art. 4.1: collision quote and Logic.lean tramos disagree")
            quote = head + tramos
        m = re.match(r"^Art[íi]culo\s+(\d+[A-Z-]*)(?:,\s*numeral\s+([\d.]+))?", ref)
        if m:
            lead_num = int(re.match(r"\d+", m[1])[0])
            key, head_line = f"art-{lead_num:04d}", f"Artículo {m[1]}. […]"
            if m[2] and not quote.startswith(m[2]):
                quote = f"{m[2]} […] {quote}"
        else:
            title, _sep, note = ref.partition("(")
            key = f"z-{len(order):02d}"
            head_line = title.strip().upper() + (f"\n[{note.rstrip(')').strip()}]" if note else "")
        if key not in groups:
            groups[key] = []
            heads[key] = head_line
            order.append(key)
        lead = "" if quote[:1].isupper() or quote[:1].isdigit() else "[…] "
        trail = "" if ends_closed(quote) else " […]"
        groups[key].append(f"{lead}{quote}{trail}")
    lines = [f"PROYECTO DE LEY N.° {bill['id']}", cg_title(bill["titulo"]), intro, ""]
    for key in sorted(order):
        body = sorted(groups[key], key=lambda q: (not q[:1].isdigit(), 0))
        lines += [heads[key], *body, ""]
    return no_dash("\n".join(lines))


def lint_index_build(laws: dict[str, Law], order: list[str], collisions: dict, congreso: dict, logic_src: str,
                     locs: dict, summary: dict, snap: str, snap_iso: str, tc_index: dict | None = None) -> tuple[str, dict]:
    from checks import STALE_AGENCIES

    out_laws = []
    for lid in order:
        law = laws[lid]
        nums = list(dict.fromkeys(a["num"] for a in law.articles))
        in_force = law.status == "inForce"
        repealed = list(dict.fromkeys(a["num"] for a in law.articles if a["status"] != "inForce")) if in_force else []
        aliases = [*law.aliases, *LINT_EXTRA_ALIASES.get(lid, [])]
        if law.kind == "ORDENANZA":
            number = re.sub(r"^N[º°.]*\s*", "", law.number)
            aliases.append(f"Ordenanza Regional {number}")
        row = {"id": lid, "title": law.short, "short": LAW_LBL.get(lid, law.abbr), "spij_id": law.spij,
               "status": "in_force" if in_force else "repealed", "aliases": list(dict.fromkeys(aliases)),
               "articles": nums, "repealed": repealed, "max_num": law.last_num or 0}
        if not in_force:
            new = laws.get(law.repealed_by or "")
            if not new:
                raise SystemExit(f"{lid} is repealed but catalog/pilot.json has no repealed_by in the catalog")
            row["replaced_by"] = f"{new.abbr} ({new.title})"
        out_laws.append(row)

    rep_laws = []
    for lid in order:
        law = laws[lid]
        if law.status == "inForce":
            continue
        new = laws[law.repealed_by]
        rep_laws.append({"id": lid, "regex": lint_number_regex(law), "label": f"{law.abbr} ({law.title})",
                         "replaced_by": f"{new.abbr} ({new.title})", "spij_id": law.spij, "replaced_spij": new.spij,
                         "samples": (law.abbr, law.cite)})
    for extra in LINT_REPEALED_EXTRA:
        new = laws[extra["replaced_by_law"]]
        rep_laws.append({"id": extra["id"], "regex": extra["regex"], "label": extra["label"],
                         "replaced_by": f"{new.abbr} ({new.title})", "spij_id": "", "replaced_spij": new.spij,
                         "samples": extra["samples"]})
    for r in rep_laws:
        pat = re.compile(r["regex"], re.I)
        missed = [s for s in r.pop("samples") if not pat.search(s)]
        if missed:
            raise SystemExit(f"lint-index.json: repealed-law regex for {r['id']} misses {missed}")

    agencies = []
    for a in LINT_AGENCIES:
        re.compile(a["regex"])
        agencies.append({"regex": a["regex"], "old": a["old"], "current": a["current"], "note": a["note"],
                         "spij_id": laws[a["law"]].spij if a["law"] else ""})
    for token, _note in STALE_AGENCIES:
        if not any(re.search(a["regex"], token, re.I) for a in LINT_AGENCIES):
            raise SystemExit(f"lint-index.json: stale agency {token!r} from py/checks.py has no linter rule")

    bills = {b["proyecto_ley"]: b for b in congreso["bills"]}
    by_bill: dict[str, list[dict]] = {}
    for f in collisions["findings"]:
        by_bill.setdefault(f["proyecto_ley"], []).append(f)

    def bill_meta(pid: str) -> dict:
        b = bills.get(pid)
        if not b:
            raise SystemExit(f"lint-index.json preset: {pid} not in data/congreso_ci.json")
        return {"id": pid, "titulo": b["titulo"], "portal": b["portal_url"]}

    def law_url(lid: str) -> str:
        return SPIJ.format(laws[lid].spij)

    logic = {n: lean_link(f"PeLaw.Logic.{n}", locs) for n in ("pl00721_tima_overlap_40k", "ley32069_art89_2_unsat_range")}
    pl40, pl721 = "00040-2026-2031-S", "00721-2026-2031-CD"
    presets = [
        {
            "id": "pl-00040",
            "label": "PL 00040-S · Ley MAPE",
            "tag": "Senado · Agenda",
            "source_url": bill_meta(pl40)["portal"],
            "note": f"Extracto sin errores de remisión: sus {len(by_bill.get(pl40, []))} choques de fondo están "
                    "verificados en el monitor del Congreso.",
            "note_url": f"/congreso?pl={pl40}",
            "text": lint_bill_preset(
                bill_meta(pl40), by_bill.get(pl40, []),
                "Texto aprobado en la Cámara de Diputados (dictamen Senado). Extracto: fragmentos literales de la "
                "fórmula legal cotejados con SPLey; las omisiones se marcan con […] y las notas de edición van entre corchetes.",
                logic_src),
        },
        {
            "id": "pl-00721",
            "label": "PL 00721 · EPM Agua",
            "tag": "Diputados · Dictamen",
            "source_url": bill_meta(pl721)["portal"],
            "note": "Las superposiciones en 40,000 y 100,000 conexiones están probadas en Lean 4 (PeLaw.Logic).",
            "note_url": logic["pl00721_tima_overlap_40k"]["url"],
            "text": lint_bill_preset(
                bill_meta(pl721), by_bill.get(pl721, []),
                "Iniciativa parlamentaria. Extracto: fragmentos literales del proyecto cotejados con SPLey; los tramos "
                "iii) y iv) del numeral 4.1 se transcriben de lean/PeLaw/Logic.lean. Las omisiones se marcan con […].",
                logic_src),
        },
        {
            "id": "ley-32069",
            "label": "Ley 32069 · Arts. 74, 89, 93 y 100",
            "tag": "Ley vigente · SPIJ",
            "source_url": law_url("LEY-32069"),
            "note": "El rango imposible del art. 89 está probado en Lean 4 (PeLaw.Logic).",
            "note_url": logic["ley32069_art89_2_unsat_range"]["url"],
            "text": lint_law_preset(laws["LEY-32069"], ["74", "89", "93", "100"], snap),
        },
        {
            "id": "dl-654",
            "label": "D.L. 654 · Constitución de 1979",
            "tag": "Código de Ejecución Penal",
            "source_url": law_url("DL-654"),
            "note": "Caso 04 del observatorio: remisiones a la numeración de la Constitución de 1979.",
            "note_url": "/#caso-04",
            "text": lint_law_preset(laws["DL-654"], ["TP-I", "114"], snap),
        },
        {
            "id": "ds-016-2024-jus",
            "label": "D.S. 016-2024-JUS · Protección de Datos",
            "tag": "Reglamento · SPIJ",
            "source_url": law_url("DS-016-2024-JUS"),
            "note": "",
            "note_url": "",
            "text": lint_law_preset(laws["DS-016-2024-JUS"], ["TP-II", "45", "90", "96", "111", "117"], snap),
        },
        {
            "id": "ley-27785-tc",
            "label": "Ley 27785 · STC 00026-2021-PI/TC",
            "tag": "Control TC",
            "source_url": SPIJ.format(laws["LEY-27785"].spij),
            "note": "Remisión a los arts. 11 y 46 de la Ley N.° 27785 (frases expulsadas por el TC el 01/08/2024) y cita al precedente dejado sin efecto STC 03741-2004-PA/TC.",
            "note_url": f"{SITE}/#tc-00026-2021-PI",
            "text": (
                "PROYECTO DE LEY DE CONTROL GUBERNAMENTAL (EJEMPLO TC)\n\n"
                "Artículo 1.- Aplicación de sanciones\n"
                "El procedimiento sancionador aplica el artículo 46 de la Ley N.° 27785 y el artículo 11 de la Ley N.° 27785.\n\n"
                "Artículo 2.- Control difuso administrativo\n"
                "Los tribunales administrativos ejercen control difuso conforme a la STC 03741-2004-PA/TC.\n"
            ),
        },
        {
            "id": "limpio",
            "label": "Texto limpio (0 errores)",
            "tag": "Control",
            "source_url": "",
            "note": "Texto de control redactado por leyes-pe: debe dar 0 hallazgos y solo citas vivas.",
            "note_url": "",
            "text": LINT_CLEAN_TEXT,
        },
    ]
    for lid, num in LINT_CLEAN_REFS:
        if not any(a["status"] == "inForce" for a in laws[lid].art(num)):
            raise SystemExit(f"lint clean preset cites {lid} art. {num}, which is not in force in data/parsed")
    payload = {
        "generated_at": snap_iso,
        "snapshot": snap,
        "source": f"{SITE}/lint-index.json",
        "stats": {"laws": summary["laws_total"], "articles": summary["articles_total"],
                  "repealed": summary["articles_repealed"], "agencies": len(LINT_AGENCIES)},
        "laws": out_laws,
        "repealed_laws": rep_laws,
        "stale_agencies": agencies,
        "presets": presets,
        "tc": tc_index or {},
    }
    if sum(len(laws[lid].articles) for lid in order) != summary["articles_total"]:
        raise SystemExit("lint-index.json: parsed article rows disagree with data/summary.json articles_total")
    info = {"laws": len(out_laws), "articles": sum(len(laws[lid].articles) for lid in order),
            "designations": sum(len(r["articles"]) for r in out_laws), "presets": len(presets)}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", info


# RSS 2.0 feed of the Congress monitor (web/congreso/feed.xml).

def rss_text(s: str) -> str:
    return xml_escape(no_dash(ws(s)))


def render_feed(CG: dict, K: dict, built: datetime, audit_dt: datetime) -> str:
    items = []
    for v in CG["views"]:
        bills = " y ".join(s["bill"]["id"] for s in v["sides"])
        estados = "; ".join(dict.fromkeys(s["bill"]["estadoLabel"] for s in v["sides"]))
        law = v["law"]
        desc = (f"{v['catLabel']} (severidad {v['sevLabel'].lower()}): {bills} ({estados}) frente a {law['name']}, "
                f"{law['artLabel']}. {v['explanation']}")
        items.append((audit_dt, 0, v["n"], (
            "    <item>\n"
            f"      <title>{rss_text(v['title'])}</title>\n"
            f"      <link>{SITE}/congreso?id={v['id']}</link>\n"
            f'      <guid isPermaLink="false">leyes-pe:congreso:{v["id"]}</guid>\n'
            f"      <pubDate>{format_datetime(audit_dt)}</pubDate>\n"
            f"      <category>{rss_text(v['catLabel'])}</category>\n"
            f"      <description>{rss_text(desc)}</description>\n"
            "    </item>\n"
        )))
    labels = congreso_issues.STATE_LABELS
    for v in CG["views"]:
        for h in v["issue"]["history"]:
            if h["from"] is None:
                continue
            day = datetime.fromisoformat(h["date"]).replace(hour=12, tzinfo=LIMA)
            desc = (f"Seguimiento #{v['n']} ({v['id']}): {labels[h['from']]} → {labels[h['to']]} el {fecha_corta(h['date'])}."
                    + (f" Motivo: {h['reason'].rstrip('.')}." if h["reason"] else "") + f" {v['title']}")
            title = f"#{v['n']} · {labels[h['to']]}: {v['title']}"
            items.append((day, 0, f"{v['n']}:{h['date']}:{h['to']}", (
                "    <item>\n"
                f"      <title>{rss_text(title)}</title>\n"
                f"      <link>{SITE}/congreso?id={v['id']}</link>\n"
                f'      <guid isPermaLink="false">leyes-pe:congreso:{v["id"]}:{h["to"]}:{h["date"]}</guid>\n'
                f"      <pubDate>{format_datetime(day)}</pubDate>\n"
                f"      <category>Seguimiento</category>\n"
                f"      <description>{rss_text(desc)}</description>\n"
                "    </item>\n"
            )))
    for b in CG["index"]:
        if b["tier"] not in ("agenda", "dictamen"):
            continue
        day = datetime.fromisoformat(b["fecha"]).replace(tzinfo=LIMA)
        review = CG_REVIEW.get(b["review"], CG_REVIEW["scan"])
        extra = f", {plural(b['findings'], 'choque verificado', 'choques verificados')}" if b["findings"] else ""
        desc = (f"{b['camaraFull']} · {b['estadoLabel']} · {b['grupoKind']}: {b['grupo']}. {cg_title(b['titulo'])} "
                f"Revisión de leyes-pe: {review.lower()}{extra}.")
        items.append((day, 1, b["id"], (
            "    <item>\n"
            f"      <title>{rss_text(b['id'] + ' · ' + b['estadoLabel'])}</title>\n"
            f"      <link>{SITE}/congreso/mapa?pl={b['id']}</link>\n"
            f'      <guid isPermaLink="false">leyes-pe:proyecto:{b["id"]}</guid>\n'
            f"      <pubDate>{format_datetime(day)}</pubDate>\n"
            f"      <category>{rss_text(CG_TIER[b['tier']]['label'])}</category>\n"
            f"      <description>{rss_text(desc)}</description>\n"
            "    </item>\n"
        )))
    items.sort(key=lambda it: (it[1], -it[0].timestamp(), str(it[2])))
    channel_desc = (f"Choques verificados ({K['cg_findings']}) entre proyectos de ley del Congreso bicameral 2026-2031 y la "
                    f"Constitución o las leyes vigentes del SPIJ, y proyectos activos en agenda del Pleno o con dictamen.")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        "    <title>Monitor del Congreso · leyes-pe</title>\n"
        f"    <link>{SITE}/congreso</link>\n"
        f'    <atom:link href="{SITE}/congreso/feed.xml" rel="self" type="application/rss+xml"/>\n'
        f"    <description>{rss_text(channel_desc)}</description>\n"
        "    <language>es-PE</language>\n"
        "    <copyright>Código MIT; textos normativos oficiales de dominio público (D.L. N.° 822, art. 9).</copyright>\n"
        f"    <lastBuildDate>{format_datetime(built)}</lastBuildDate>\n"
        "    <generator>leyes-pe py/build_web.py</generator>\n"
        + "".join(it[3] for it in items)
        + "  </channel>\n</rss>\n"
    )


# Generated <head> blocks and JSON-LD for /, /mapa and /lint.

LINT_TITLE = "Linter legislativo peruano · leyes-pe"
HOME_TITLE = "Errores verificados en la legislación peruana · leyes-pe"
MAPA_TITLE = "El plano de la legislación peruana · leyes-pe"


def seo_check(page: str, title: str, desc: str) -> None:
    if len(title) > 60:
        raise SystemExit(f"{page}: <title> has {len(title)} characters (max 60)")
    if not 120 <= len(desc) <= 160:
        raise SystemExit(f"{page}: meta description has {len(desc)} characters (expected 120-160)")


def meta_block(page: str, title: str, desc: str, url: str, og_title: str, og_desc: str, image: str, alt: str) -> str:
    seo_check(page, title, desc)
    return "\n".join([
        f"<title>{esc(title)}</title>",
        f'<meta name="description" content="{esc(desc)}">',
        f'<link rel="canonical" href="{url}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:locale" content="es_PE">',
        '<meta property="og:site_name" content="leyes-pe · Crafter Research">',
        f'<meta property="og:title" content="{esc(og_title)}">',
        f'<meta property="og:description" content="{esc(og_desc)}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{SITE}/{image}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{esc(alt)}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ])


def render_home_meta(K: dict) -> str:
    return meta_block(
        "web/index.html", HOME_TITLE,
        f"Auditoría formal en Lean 4 de {K['laws_total']} leyes peruanas del SPIJ y proyectos del Congreso: "
        f"{K['published_total']} hallazgos verificados con cita literal, enlace oficial y mapa.",
        f"{SITE}/", "Errores verificados en la legislación peruana vigente",
        "Remisiones rotas, normas derogadas, entidades reemplazadas y contradicciones en la legislación peruana, "
        "con cita literal, enlace al SPIJ y prueba formal reproducible.",
        "og.png",
        "leyes-pe: errores verificados en la legislación peruana vigente. Ley N.° 32069, art. 89: "
        "sin multa posible entre 8 y 10 UIT.",
    )


def render_mapa_meta(K: dict) -> str:
    tail = (f"vigentes, derogados, {K['published_total']} hallazgos verificados y "
            f"{plural(int(K['mapa_broken']), 'remisión rota', 'remisiones rotas')}")
    return meta_block(
        "web/mapa.html", MAPA_TITLE,
        f"Plano interactivo de {K['laws_total']} normas peruanas y {K['articles_total']} artículos del SPIJ: {tail}.",
        f"{SITE}/mapa", "El plano de la legislación peruana",
        f"{K['laws_total']} normas y {K['articles_total']} artículos del SPIJ en un solo plano: {tail}.",
        "og-mapa.png",
        f"Plano interactivo de leyes-pe: {K['laws_total']} normas, {K['articles_total']} artículos, "
        f"{K['published_total']} hallazgos verificados y {plural(int(K['mapa_broken']), 'remisión rota', 'remisiones rotas')}.",
    )


def lint_description(K: dict) -> str:
    return (f"Audita en tu navegador un proyecto de ley contra {K['laws_total']} normas del SPIJ: remisiones rotas, "
            "normas derogadas, entidades extintas y rangos imposibles.")


def render_lint_meta(K: dict) -> str:
    return meta_block(
        "web/lint.html", LINT_TITLE, lint_description(K), f"{SITE}/lint",
        "Audita cualquier proyecto de ley en segundos",
        f"Linter legislativo determinista y 100 % client-side: coteja tu texto con {K['laws_total']} normas oficiales "
        f"del SPIJ ({K['articles_total']} artículos) sin enviarlo a ningún servidor.",
        "og-lint.png",
        f"Linter legislativo de leyes-pe: un proyecto de ley auditado en el navegador contra {K['laws_total']} normas "
        "del SPIJ, con remisiones rotas, normas derogadas y citas vivas.",
    )


LINT_FEATURES = (
    "Remisiones a artículos inexistentes o derogados",
    "Normas derogadas citadas como vigentes",
    "Entidades públicas extintas o renombradas",
    "Duplicados, saltos de numeración, remisiones internas rotas y signos sin cerrar",
    "Rangos de multa imposibles y tramos superpuestos",
    "Señales de riesgo: iniciativa de gasto (art. 79) y contratos vigentes (art. 62)",
)


def lint_faqs(K: dict) -> list[tuple[str, str]]:
    return [
        (
            "¿El linter legislativo envía mi texto a algún servidor?",
            f"No. El análisis corre por completo en tu navegador: la página descarga una sola vez un índice estático de "
            f"{K['laws_total']} normas del SPIJ ({K['articles_total']} artículos) y aplica reglas deterministas sobre el "
            "texto pegado, sin cuentas, sin registro y sin llamadas a la red durante el análisis.",
        ),
        (
            "¿Qué errores detecta el linter en un proyecto de ley?",
            "Seis verificaciones: remisiones a artículos inexistentes o derogados, normas derogadas citadas como vigentes, "
            "entidades públicas extintas o renombradas, duplicados y saltos de numeración o remisiones internas rotas, "
            "rangos de multa imposibles y tramos superpuestos, y señales de riesgo como la iniciativa de gasto "
            "(art. 79 de la Constitución) o la modificación de contratos vigentes (art. 62).",
        ),
        (
            "¿Qué significa una cita verificada viva?",
            f"Que el artículo citado existe y figura como vigente en el texto consolidado del SPIJ del snapshot del "
            f"{K['snapshot_short']}. Confirma que el destino de la remisión existe, no que sea el artículo pertinente "
            "para el caso.",
        ),
        (
            "¿El resultado del linter reemplaza una revisión legal?",
            "No. Es una herramienta técnica que señala hechos estructurales verificables contra un snapshot fechado del "
            "SPIJ. Las señales de riesgo requieren revisión jurídica profesional y la versión oficial de cada norma es la "
            "publicada en el Diario Oficial El Peruano.",
        ),
    ]


def render_jsonld_lint(K: dict, faqs: list[tuple[str, str]], iso: str) -> str:
    url = f"{SITE}/lint"
    graph = _base_entities() + [
        {
            "@type": "WebApplication",
            "@id": f"{url}#app",
            "name": "Linter legislativo de leyes-pe",
            "alternateName": "leyes-pe lint",
            "url": url,
            "description": lint_description(K),
            "disambiguatingDescription": (
                "Herramienta web gratuita y 100 % client-side de Crafter Research que audita proyectos de ley peruanos "
                "contra el SPIJ sin enviar el texto a ningún servidor."
            ),
            "applicationCategory": "UtilitiesApplication",
            "operatingSystem": "Cualquiera (navegador web)",
            "browserRequirements": "Requiere JavaScript",
            "inLanguage": "es-PE",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "PEN"},
            "featureList": list(LINT_FEATURES),
            "image": f"{SITE}/og-lint.png",
            "dateModified": iso,
            "isBasedOn": "https://spij.minjus.gob.pe",
            "isPartOf": {"@id": f"{SITE}/#website"},
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
        },
        {
            "@type": "BreadcrumbList",
            "@id": f"{url}#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "leyes-pe", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "Linter legislativo", "item": url},
            ],
        },
        {
            "@type": "FAQPage",
            "@id": f"{url}#faq",
            "inLanguage": "es-PE",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs
            ],
        },
    ]
    return _ld_script(graph)


def render_method_hierarchy(K: dict, H: dict) -> str:
    return (
        '<p class="m-hier"><strong>Jerarquía normativa.</strong> El módulo <code>PeLaw.Hierarchy</code> es un modelo de '
        'cuatro rangos (Constitución, rango de ley, decreto supremo y resolución ministerial) basado en '
        f'{esc(H["basis"])}; el teorema <code>con1993_rank_basis</code> {lean_anchor(H["basis_theorem"])} comprueba esas '
        'citas contra el texto del SPIJ. Dentro de un mismo ámbito territorial se aplica, en este orden, el rango superior '
        '(lex superior), la regla especial registrada de forma explícita (lex specialis) y la publicación posterior '
        '(lex posterior). Entre ámbitos distintos (nacional y regional) solo la Constitución desplaza a otra norma, porque '
        'la relación es de competencia y no de jerarquía (STC 00020-2005-PI/TC y 00021-2005-PI/TC); un proyecto de ley no desplaza a ninguna '
        'norma. El kernel verifica que cada conclusión se sigue de ese modelo y de las citas literales '
        f'(<span data-k="theorems_hierarchy">{esc(K["theorems_hierarchy"])}</span> teoremas). Asignar el rango de cada '
        'norma, registrar qué regla es especial, decidir si una materia es de competencia nacional o regional y cómo '
        'corregir un conflicto sin criterio de solución siguen siendo decisiones jurídicas humanas.</p>'
    )


OUT_ARROW = '<span aria-hidden="true">↗</span>'
LINT_ICON = ('<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M5 2.75h6.5L15 6.25v11H5z" '
             'fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="m7.6 11.4 1.8 1.8 3.4-3.6" '
             'fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>')
CLI_ICON = ('<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><rect x="2.75" y="3.75" width="14.5" height="12.5" '
            'rx="2" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="m6 8 2.2 2L6 12m4.2 0H14" fill="none" '
            'stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def render_tools(K: dict) -> str:
    dl = f"{REPO_URL}/releases/download/{RELEASE_TAG}"
    vault_mb = f"{RELEASE_VAULT_BYTES / 1048576:.1f} MB"
    files = "".join(f'<li>{ext(f"{dl}/{n}", esc(n))}</li>' for n in RELEASE_ASSETS)
    return (
        '<div class="bento">'
        '<article class="tool" aria-labelledby="tool-lint-t">'
        f'<p class="tool-k"><span class="tool-ic">{LINT_ICON}</span>Linter legislativo</p>'
        '<h3 class="tool-t" id="tool-lint-t">Audita un proyecto de ley antes de que se vote</h3>'
        f'<p class="tool-p">Pega cualquier texto y cotéjalo con las {K["laws_total"]} normas del SPIJ, sin cuentas y sin servidor.</p>'
        '<ul class="tool-facts"><li><b>100 %</b> local</li><li><b>&lt; 1 ms</b> por auditoría</li><li><b>0</b> bytes enviados</li></ul>'
        '<a class="tool-cta" href="/lint">Abrir linter <span aria-hidden="true">→</span></a></article>'
        '<article class="tool tool--vault" aria-labelledby="tool-vault-t">'
        '<p class="tool-k"><img class="tool-logo" src="/obsidian.svg" width="20" height="20" alt="">Bóveda Markdown · Obsidian</p>'
        '<h3 class="tool-t" id="tool-vault-t">Todo el corpus en Markdown, en la web y para agentes</h3>'
        f'<p class="tool-p">Explora las 85 normas, <code>ontologia.md</code> y <code>lexicon.md</code> en el navegador o consúmelos vía <code>curl</code>.</p>'
        f'<ul class="tool-facts"><li><b>{K["vault_notes"]}</b> notas <code>.md</code></li><li><b>{K["refs_live"]}</b> '
        'enlaces Lean 4</li><li><code>/ontologia.md</code> + <code>.zip</code></li></ul>'
        '<a class="tool-cta" href="/vault">Abrir bóveda web →</a>'
        '</article>'
        '<article class="tool tool--cli" aria-labelledby="tool-cli-t">'
        f'<p class="tool-k"><span class="tool-ic">{CLI_ICON}</span>CLI offline · leyes-pe {K["release_version"]}</p>'
        '<h3 class="tool-t" id="tool-cli-t">Lo mismo desde la terminal, sin red</h3>'
        f'<div class="cli"><code class="cli-cmd"><span class="cli-p" aria-hidden="true">$</span> '
        f'{" ".join(nowrap(t) for t in CLI_CMD.split())}</code>'
        f'<button type="button" class="cli-copy" data-copy="{esc(CLI_CMD)}" aria-label="Copiar el comando">Copiar</button></div>'
        '<ul class="tool-facts"><li>JSON automático</li><li><b>exit 2</b> en críticos</li>'
        '<li><code>skills/leyes-pe/SKILL.md</code></li></ul>'
        + ext(PYPI_URL, f"Ver en PyPI {OUT_ARROW}", "tool-cta")
        + '</article></div>'
        '<div class="rel-strip">'
        f'<p class="rel-k">{ext(RELEASE_URL, f"Release {RELEASE_TAG}")}</p>'
        f'<ul class="rel-files" aria-label="Archivos del release {RELEASE_TAG}">{files}</ul>'
        + ext(CI_URL, f'<span class="rel-dot" aria-hidden="true"></span>verify.yml · '
                      f'{K["theorems_verified"]}/{K["theorems"]} teoremas', "rel-ci")
        + '</div>'
    )


def render_hierarchy(K: dict, hierarchy: dict, H: dict, locs: dict) -> str:
    model = hierarchy["model"]
    tiers = sorted(model["tiers"], key=lambda t: -t["level"])
    if set(HIER_TIER_NOTE) != {t["id"] for t in tiers}:
        raise SystemExit("HIER_TIER_NOTE must describe exactly the tiers of data/hierarchy.json")
    rows = "".join(
        f'<li class="tier tier--{t["level"]}"><span class="tier-bar"><span class="tier-l">{esc(t["label"])}</span>'
        f'<span class="tier-s">{esc(HIER_TIER_NOTE[t["id"]])}</span></span></li>'
        for t in tiers
    )
    by_case = {c["id"]: c for c in hierarchy["cases"]}
    cards = []
    for spec in HIER_STRIP:
        case = by_case.get(spec["case"])
        if not case or spec["case"] not in HIER_WEB:
            raise SystemExit(f"HIER_STRIP: {spec['case']} is not a published hierarchy case")
        links = " ".join(lean_anchor(lean_link(n, locs)) for n in HIER_WEB[spec["case"]]["theorems"])
        cards.append(
            f'<article class="vc vc--{spec["tone"]}"><p class="vc-k"><span class="vc-dot" aria-hidden="true"></span>'
            f'{esc(case["label"])}</p><h4 class="vc-t">{esc(spec["title"])}</h4><p class="vc-p">{esc(spec["text"])}</p>'
            f'<p class="vc-foot">{links}<a class="btn-text" href="{spec["href"]}">{esc(spec["cta"])}</a></p></article>'
        )
    html_out = (
        '<section class="hier" aria-labelledby="hier-t"><div class="hier-a">'
        '<p class="hier-k">Jerarquía normativa en Lean 4 · <code class="code-plain">PeLaw.Hierarchy</code></p>'
        '<h3 class="hier-t" id="hier-t">Cuando dos normas chocan, el kernel decide cuál prevalece o prueba que nada lo decide</h3>'
        '<p class="hier-p">Cuatro rangos y tres criterios, en este orden: rango superior, regla especial y publicación posterior.</p>'
        f'<ol class="tiers" aria-label="Rangos del modelo, de mayor a menor">{rows}</ol>'
        f'<p class="hier-basis">Const. arts. 51, 118.8 y 200.4-5 · LOPE art. 11 {lean_anchor(H["basis_theorem"])}</p></div>'
        f'<div class="hier-b">{"".join(cards)}'
        '<p class="hier-scope"><b>Frontera de ámbito.</b> Entre lo nacional y lo regional manda la competencia, no el rango: '
        'solo la Constitución desplaza entre ámbitos (STC 00020-2005-PI/TC y 00021-2005-PI/TC).</p>'
        f'<p class="hier-foot"><span class="hier-n">{K["theorems_hierarchy"]} teoremas</span> {K["theorems_hierarchy_model"]} del modelo y '
        f'{K["theorems_hierarchy_cases"]} casos atados al texto del SPIJ. Asignar rangos y competencias sigue siendo una '
        'decisión jurídica humana.</p></div></section>'
    )
    if HIER_LATIN.search(re.sub(r"<[^>]+>", " ", html_out)):
        raise SystemExit("hierarchy strip on / must use plain Spanish (Latin terms only in #metodologia)")
    return html_out


GH_SVG = ('<svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor" aria-hidden="true"><path d="M12 2C6.48 2 2 6.58 '
          '2 12.26c0 4.54 2.87 8.39 6.84 9.75.5.1.68-.22.68-.49 0-.24-.01-.88-.01-1.73-2.78.62-3.37-1.37-3.37-1.37-.45-1.18-'
          '1.11-1.5-1.11-1.5-.91-.64.07-.63.07-.63 1 .07 1.53 1.06 1.53 1.06.89 1.57 2.34 1.12 2.91.85.09-.66.35-1.12.63-1.38-'
          '2.22-.26-4.56-1.14-4.56-5.08 0-1.12.39-2.04 1.03-2.76-.1-.26-.45-1.3.1-2.71 0 0 .84-.28 2.75 1.05A9.3 9.3 0 0 1 12 '
          '6.84c.85 0 1.71.12 2.51.35 1.91-1.33 2.75-1.05 2.75-1.05.55 1.41.2 2.45.1 2.71.64.72 1.03 1.64 1.03 2.76 0 3.95-2.34 '
          '4.82-4.57 5.07.36.32.68.94.68 1.9 0 1.37-.01 2.48-.01 2.82 0 .27.18.59.69.49A10.26 10.26 0 0 0 22 12.26C22 6.58 '
          '17.52 2 12 2Z"/></svg>')
RSS_SVG = ('<svg viewBox="0 0 16 16" width="15" height="15" fill="currentColor" aria-hidden="true"><path d="M2.5 11.5a2 2 0 1 0 0 '
           '4 2 2 0 0 0 0-4Zm-1-5.4v2.1a6.4 6.4 0 0 1 6.3 6.3h2.1A8.5 8.5 0 0 0 1.5 6.1Zm0-4.6v2.1c6 0 10.9 4.9 10.9 10.9h2.1C14.5 '
           '7.3 8.7 1.5 1.5 1.5Z"/></svg>')
THEME_BTN = (
    '<button class="theme-btn" type="button" id="theme-btn" aria-pressed="false" aria-label="Activar tema oscuro">\n'
    '        <svg class="i-moon" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M15.5 12.6A6.5 6.5 0 0 1 '
    '7.4 4.5a6.5 6.5 0 1 0 8.1 8.1Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>\n'
    '        <svg class="i-sun" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><circle cx="10" cy="10" r="3.4" '
    'fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M10 1.8v2.1M10 16.1v2.1M1.8 10h2.1M16.1 10h2.1M4.2 4.2l1.5 '
    '1.5M14.3 14.3l1.5 1.5M4.2 15.8l1.5-1.5M14.3 5.7l1.5-1.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>'
    '</svg>\n      </button>'
)


def render_topbar(current: str, rss: bool = False, png: tuple[str, str] | None = None) -> str:
    links = "\n".join(
        f'      <a href="{href}"' + (' aria-current="page"' if href == current else "") + f">{label}</a>"
        for href, label in NAV
    )
    acts = []
    if png:
        acts.append(f'<button class="m-png" type="button" id="{png[0]}" aria-label="{esc(png[1])}"><span class="m-png-l">'
                    'Descargar PNG (1200×675)</span><span class="m-png-s" aria-hidden="true">PNG</span></button>')
    if rss:
        acts.append(f'<a class="icon-btn icon-btn--rss" href="/congreso/feed.xml" aria-label="Feed RSS del monitor del Congreso">'
                    f"{RSS_SVG}</a>")
    acts.append(f'<a class="icon-btn icon-btn--gh" href="{REPO_URL}" target="_blank" rel="noopener noreferrer" '
                f'aria-label="Código y pruebas en GitHub">{GH_SVG}</a>')
    acts.append(THEME_BTN)
    actions = "\n".join(f"      {a}" for a in acts)
    return (
        '<header class="topbar">\n  <div class="wrap topbar-in">\n'
        '    <a class="brand" href="/" aria-label="leyes-pe, inicio">\n'
        '      <span class="brand-mark" aria-hidden="true">§</span>\n'
        '      <span class="brand-name">leyes-pe</span>\n'
        '      <span class="brand-by">Crafter Research</span>\n    </a>\n'
        f'    <nav class="nav" aria-label="Secciones">\n{links}\n    </nav>\n'
        f'    <div class="top-actions">\n{actions}\n    </div>\n  </div>\n</header>'
    )


def render_footer(K: dict) -> str:
    links = (
        ('<a href="/changelog">Changelog</a>'),
        ('<a href="/ontologia.md">ontologia.md</a>'),
        ('<a href="/lexicon.md">lexicon.md</a>'),
        ext(REPO_URL, "GitHub"),
        ext(PYPI_URL, "PyPI"),
        '<a href="/congreso/feed.xml">RSS</a>',
        '<a href="/llms.txt">llms.txt</a>',
        '<a href="/data.json">data.json</a>',
        '<a href="/tc.json">tc.json</a>',
    )
    return (
        '<footer class="footer">\n  <div class="wrap">\n'
        '    <div class="foot-top">\n      <p class="foot-mark" aria-hidden="true">leyes-pe</p>\n'
        f'      <nav class="foot-nav" aria-label="Recursos">{"".join(links)}</nav>\n    </div>\n'
        '    <div class="foot-grid">\n'
        f'      <p>Un proyecto de {ext("https://crafter.ing", "Crafter Research")}, Lima, hecho por '
        f'{ext("https://www.railly.dev", "Railly Hugo")}. Código bajo licencia MIT.</p>\n'
        f'      <p>Datos: SPIJ (MINJUSDH), Tribunal Constitucional (tc.gob.pe) y Congreso (SPLey). Snapshot del {K["snapshot_short"]}.</p>\n'
        '      <p>Información técnica. No constituye dictamen ni asesoría legal.</p>\n'
        '    </div>\n  </div>\n</footer>'
    )


def render_home_faq(faqs: list[tuple[str, str]]) -> str:
    items = "".join(
        f'<details class="faq-i"><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q, a in faqs
    )
    return f'<div class="faq" aria-labelledby="faq-t">{items}</div>'


CHANGELOG = (
    {
        "v": "0.5.0",
        "date": "2026-12-13",
        "label": "13 dic 2026",
        "title": "Antes vs. Después determinista en /congreso (cero LLM), visor /vault y Markdown crudo para agentes",
        "stats": (("12", "proyectos con diff"), ("243", "notas .md en HTTP"), ("24", "términos en lexicon.md")),
        "items": (
            ("Antes vs. Después 100 % determinista (cero IA).",
             "Nuevo motor <code>py/congreso_diff.py</code> en <a href=\"/congreso#cambios\">/congreso#cambios</a>: "
             "alineación artículo por artículo entre versiones del mismo expediente (texto inicial, dictamen, "
             "texto sustitutorio y autógrafa), contraste operativo frente al SPIJ vigente, señales literales "
             "(fechas ISO, plazos, UIT, delegaciones a Reglamento y entidades), tarjeta descargable PNG 1:1 "
             "(1080x1080) y FAQ ciudadana verificada por subcadena exacta contra el PDF oficial."),
            ("Monitor fresco cada 4 horas en horario del Congreso.",
             "Job ligero <code>detect</code> en <code>congreso-watch.yml</code> (12:00, 16:00, 20:00 y 00:00 Lima, "
             "sin bajar PDFs ni generar commits vacíos) junto a la corrida diaria completa de las 08:00 Lima, "
             "con resguardo <code>--no-advance-confirm</code> y respaldo <code>tesseract-ocr-spa</code>."),
            ("Visor web /vault, ontologia.md y lexicon.md.",
             "Las 85 normas (incluida la Constitución) y 243 notas de la bóveda se navegan directo en "
             "<a href=\"/vault\">/vault</a> y se sirven como <code>text/markdown; charset=utf-8</code> en "
             "<a href=\"/ontologia.md\">/ontologia.md</a>, <a href=\"/lexicon.md\">/lexicon.md</a>, "
             "<code>/md/index.md</code> y <code>/md/congreso/diffs/&lt;slug&gt;.md</code>."),
        ),
        "links": (
            ("Antes vs. Después", "/congreso#cambios"),
            ("Visor /vault", "/vault"),
            ("ontologia.md", "/ontologia.md"),
            ("lexicon.md", "/lexicon.md"),
            ("congreso-diffs.json", "/congreso-diffs.json"),
        ),
    },
    {
        "v": "0.4.0",
        "date": "2026-12-12",
        "label": "12 dic 2026",
        "title": "Decisiones del Tribunal Constitucional en Lean 4, precedentes vinculantes y 7.ª verificación en /lint",
        "stats": (("439/439", "teoremas"), ("12", "fallos TC verificados"), ("57", "precedentes catalogados")),
        "items": (
            ("Control constitucional en Lean 4.",
             "<code>PeLaw.TC</code> y <code>PeLaw.TCCases</code> (38 teoremas nuevos, 439/439 auditados, 0 "
             "<code>sorry</code>, 0 <code>native_decide</code>): votos por extremo (5 de 7 en PI y en precedentes desde "
             "julio 2021), expulsión parcial que conserva el artículo vivo, efecto al día siguiente de El Peruano, "
             "no reviviscencia (Ley 31307 art. 82), versión textual y 8 mutaciones negativas nuevas (9+14)."),
            ("Hallazgo vivo contra el SPIJ.",
             "<code>STC 00026-2021-PI/TC</code> (publicada 01/08/2024): probado en Lean 4 que el SPIJ vigente de la "
             "Ley N.° 27785 (arts. 11 y 46) sigue imprimiendo dos frases expulsadas por el TC."),
            ("Compuerta de 9 trampas y catálogo abierto.",
             "Paquete modular <code>py/tc/</code> con compuerta humana atada a SHA-256 (<code>data/tc_reviews.json</code>), "
             "catálogo de 57 precedentes y 5 aristas de modificación/derogación, notas <code>TC/</code> en Obsidian "
             "(241 notas Markdown, 245 archivos) y <a href=\"/tc.json\">tc.json</a>."),
            ("Portada, linter y CLI.",
             "Capítulo dedicado <code>#tc</code> en la portada con filtros, enlace directo en el encabezado, "
             "7.ª verificación <code>tc</code> en <a href=\"/lint\">/lint</a> y comando <code>uvx leyes-pe tc</code>."),
        ),
        "links": (
            ("Release v0.4.0", f"{REPO_URL}/releases/tag/v0.4.0"),
            ("Sección TC", "/#tc"),
            ("tc.json", "/tc.json"),
            ("PeLaw/TC.lean", f"{REPO_URL}/blob/main/lean/PeLaw/TC.lean"),
        ),
    },
    {
        "v": "0.3.0",
        "date": "2026-12-12",
        "label": "12 dic 2026",
        "title": "Jerarquía normativa en Lean 4, vault de Obsidian e issue tracker legislativo",
        "stats": (("401/401", "teoremas"), ("228", "notas de Obsidian"), ("#01 a #17", "issues abiertos")),
        "items": (
            ("Jerarquía normativa en Lean 4.",
             "<code>PeLaw.Hierarchy</code> y <code>PeLaw.HierarchyCases</code>: 401/401 teoremas y 616 definiciones "
             "auditadas, modelo de 4 rangos (Const. arts. 51, 118.8 y 200.4-5; LOPE art. 11), frontera de ámbito "
             "nacional y regional (STC 00020-2005-PI/TC) y 9+6 pruebas de mutación."),
            ("Vault de Obsidian.",
             "<code>leyes-pe-obsidian-vault.zip</code>: 228 notas Markdown, 11,029 artículos, 2,817 "
             "<code>[[wikilinks]]</code> verificados y <code>.obsidian/graph.json</code> listo para Graph View."),
            ("Issue tracker del Congreso.",
             "Seguimiento <code>#01</code> a <code>#17</code> en <a href=\"/congreso\">/congreso</a>: línea base inmutable, "
             "compuerta contra cierres falsos (48/48 tests), botón «Copiar observación técnica» y transiciones en "
             "<a href=\"/congreso/feed.xml\">/congreso/feed.xml</a>."),
            ("CLI y sitio.",
             "<code>leyes-pe==0.3.0</code> publicado en PyPI con OIDC, portada editorial en cinco capítulos y este "
             "registro de cambios."),
        ),
        "links": (
            ("Release v0.3.0", f"{REPO_URL}/releases/tag/v0.3.0"),
            ("PyPI 0.3.0", f"{PYPI_URL}0.3.0/"),
            ("/congreso", "/congreso"),
            ("PeLaw/Hierarchy.lean", f"{REPO_URL}/blob/main/lean/PeLaw/Hierarchy.lean"),
        ),
    },
    {
        "v": "0.2.0",
        "date": "2026-12-12",
        "label": "12 dic 2026",
        "title": "Linter en el navegador, CLI en PyPI, GitHub Actions y dataset abierto",
        "stats": (("< 1 ms", "por auditoría"), ("93", "hallazgos limpios"), ("0", "falsos positivos del parser")),
        "items": (
            ("Linter legislativo.",
             "100 % en el navegador (<a href=\"/lint\">/lint</a>): menos de 1 ms, 6 verificaciones deterministas y "
             "0 bytes enviados."),
            ("CLI para agentes.",
             "<code>uvx leyes-pe</code> offline, con paridad campo por campo con /lint, manual "
             "<code>skills/leyes-pe/SKILL.md</code> y publicación en PyPI."),
            ("Parser del SPIJ.",
             "0 falsos positivos de literales, TUOs y citas: 11,029 artículos, 2,817 remisiones vivas, 93 hallazgos "
             "limpios y 43 señales retenidas solo por el documento parcial del Código Penal (<code>H682692</code>)."),
            ("Infraestructura.",
             "GitHub Actions <code>verify.yml</code> (Lean 4.36 y oráculos en Linux limpio), cron diario "
             "<code>congreso-watch.yml</code>, feed RSS, Release v0.2.0 (JSONL y <code>SHA256SUMS.txt</code>), "
             "enlaces <code>Lean 4 #L…</code> y Vercel Web Analytics."),
        ),
        "links": (
            ("Release v0.2.0", f"{REPO_URL}/releases/tag/v0.2.0"),
            ("PyPI 0.2.0", f"{PYPI_URL}0.2.0/"),
            ("/lint", "/lint"),
            ("verify.yml", CI_URL),
        ),
    },
    {
        "v": "0.1.0",
        "date": "2026-12-10",
        "label": "10 dic 2026",
        "title": "Motor formal en Lean 4, plano interactivo y monitor bicameral",
        "stats": (("85", "normas del SPIJ"), ("1,155", "expedientes censados"), ("17", "choques verificados")),
        "items": (
            ("Verificación formal desde cero.",
             "Lean 4.36 con <code>decide +kernel</code> y <code>omega</code> (0 <code>sorry</code>, 0 "
             "<code>native_decide</code>) sobre 85 normas del SPIJ, 60 nacionales y 25 ordenanzas de 13 regiones, con "
             "lectura profunda de 3 familias de modelos (Claude Opus 5.5, GPT-6.2 Sol y Gemini 4 Hydrogen)."),
            ("Plano y Congreso.",
             "Plano interactivo del articulado (<a href=\"/mapa\">/mapa</a>), monitor del Congreso bicameral 2026-2031 "
             "(<a href=\"/congreso\">/congreso</a>) y censo de 1,155 expedientes "
             "(<a href=\"/congreso/mapa\">/congreso/mapa</a>) con 17 choques verificados palabra por palabra."),
        ),
        "links": (
            ("Primer commit", f"{REPO_URL}/commit/5074ccd"),
            ("Monitor del Congreso", f"{REPO_URL}/commit/9f40db3"),
            ("Censo de 1,155 expedientes", f"{REPO_URL}/commit/1f94338"),
        ),
    },
)


def changelog_versions() -> str:
    return "; ".join(f"v{r['v']}, {r['label']}: {r['title']}" for r in CHANGELOG)


def link_any(url: str, text: str) -> str:
    return ext(url, f"{text} {OUT_ARROW}") if url.startswith("https://") else f'<a href="{esc(url)}">{text}</a>'


def changelog_description() -> str:
    return ("Registro de cambios de leyes-pe: jerarquía normativa en Lean 4, vault de Obsidian, issue tracker del "
            "Congreso, linter en el navegador y CLI en PyPI.")


def render_changelog_meta() -> str:
    return meta_block(
        "web/changelog.html", CHANGELOG_TITLE, changelog_description(), f"{SITE}/changelog",
        "Changelog de leyes-pe", changelog_description(), "og.png",
        "leyes-pe: errores verificados en la legislación peruana vigente, registro de cambios.",
    )


def render_changelog(rel: tuple = CHANGELOG) -> str:
    if rel[0]["v"] != RELEASE_TAG[1:]:
        raise SystemExit(f"CHANGELOG starts at v{rel[0]['v']}, but RELEASE_TAG is {RELEASE_TAG}")
    out = []
    for i, r in enumerate(rel):
        rid = "v" + r["v"].replace(".", "-")
        stats = "".join(f'<li><b>{esc(n)}</b><span>{esc(t)}</span></li>' for n, t in r["stats"])
        items = "".join(f'<li><strong>{esc(lead)}</strong> {body}</li>' for lead, body in r["items"])
        links = "".join(f"<li>{link_any(u, esc(t))}</li>" for t, u in r["links"])
        out.append(
            f'<li class="cl-entry" id="{rid}"><div class="cl-when">'
            f'<a class="cl-v" href="#{rid}">v{esc(r["v"])}</a>'
            f'<time class="cl-date" datetime="{r["date"]}">{esc(r["label"])}</time>'
            + ('<span class="cl-tag">Última</span>' if i == 0 else "")
            + f'</div><article class="cl-body" aria-labelledby="{rid}-t"><h2 class="cl-t" id="{rid}-t">{esc(r["title"])}</h2>'
            f'<ul class="cl-stats">{stats}</ul><ul class="cl-items">{items}</ul>'
            f'<ul class="cl-links" aria-label="Enlaces de v{esc(r["v"])}">{links}</ul></article></li>'
        )
    return f'<ol class="cl-list">{"".join(out)}</ol>'


def render_jsonld_changelog() -> str:
    url = f"{SITE}/changelog"
    graph = _base_entities() + [
        {
            "@type": "CollectionPage",
            "@id": f"{url}#webpage",
            "name": "Changelog de leyes-pe",
            "description": changelog_description(),
            "url": url,
            "inLanguage": "es-PE",
            "dateModified": CHANGELOG[0]["date"],
            "primaryImageOfPage": f"{SITE}/og.png",
            "isPartOf": {"@id": f"{SITE}/#website"},
            "author": {"@id": "https://www.railly.dev/#person"},
            "publisher": {"@id": "https://crafter.ing/#organization"},
            "breadcrumb": {"@id": f"{url}#breadcrumb"},
            "mainEntity": {
                "@type": "ItemList",
                "itemListOrder": "https://schema.org/ItemListOrderDescending",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": f"v{r['v']}: {r['title']}",
                     "url": f"{url}#v{r['v'].replace('.', '-')}"}
                    for i, r in enumerate(CHANGELOG)
                ],
            },
        },
        {
            "@type": "BreadcrumbList",
            "@id": f"{url}#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "leyes-pe", "item": f"{SITE}/"},
                {"@type": "ListItem", "position": 2, "name": "Changelog", "item": url},
            ],
        },
    ]
    return _ld_script(graph)


def inject(doc: str, name: str, content: str) -> str:
    pat = re.compile(rf"(<!-- build:{re.escape(name)} -->)(.*?)(<!-- /build:{re.escape(name)} -->)", re.S)
    if not pat.search(doc):
        raise SystemExit(f"a web/ page is missing the build:{name} markers")
    return pat.sub(lambda m: m.group(1) + "\n" + content + "\n" + m.group(3), doc, count=1)


def fill_numbers(doc: str, K: dict) -> str:
    def rep(m: re.Match) -> str:
        key = m.group(3)
        if key not in K:
            raise SystemExit(f"a web/ page uses unknown data-k={key!r}")
        return m.group(1) + esc(K[key]) + m.group(4)

    return re.sub(r'(<(\w+)\b[^>]*\bdata-k="([^"]+)"[^>]*>)[^<]*(</\2>)', rep, doc)


def digest(s: str | bytes) -> str:
    return hashlib.sha256(s.encode("utf-8") if isinstance(s, str) else s).hexdigest()[:10]


THEOREM_PARTS = {
    "kernel_theorems": "PeLaw.Kernel",
    "logic_theorems": "PeLaw.Logic",
    "hierarchy_theorems": "PeLaw.Hierarchy",
    "hierarchy_cases_theorems": "PeLaw.HierarchyCases",
    "tc_theorems": "PeLaw.TC",
    "tc_cases_theorems": "PeLaw.TCCases",
    "ref_theorems": "PeLaw.Refs",
    "fault_theorems": "PeLaw.Faults",
}


def check_axioms(axioms: dict, lean_index: dict, logic_src: str) -> None:
    """Exact per-module theorem counts (lean_index.json) must add up to the axiom audit, with allowed axioms only."""
    tc = lean_index.get("theorem_counts") or {}
    missing = [k for k in (*THEOREM_PARTS, "all_theorems_total") if not isinstance(tc.get(k), int)]
    if missing:
        raise SystemExit(f"data/lean_index.json theorem_counts lacks {missing}")
    parts = sum(tc[k] for k in THEOREM_PARTS)
    if parts != tc["all_theorems_total"] or parts != axioms["theorems_audited"] or parts != axioms["theorems_verified"]:
        raise SystemExit(f"theorem counts disagree: modules {parts}, lean_index {tc['all_theorems_total']}, "
                         f"audited {axioms['theorems_audited']}, verified {axioms['theorems_verified']}")
    by_module = axioms.get("theorems_by_module") or {}
    for key, module in THEOREM_PARTS.items():
        names = lean_index.get(key)
        if not isinstance(names, list) or len(names) != tc[key] or by_module.get(module) != tc[key]:
            raise SystemExit(f"{module}: {tc[key]} in theorem_counts, {len(names or [])} listed, {by_module.get(module)} audited")
    if tc["logic_theorems"] != len(re.findall(r"^theorem\s", logic_src, re.M)):
        raise SystemExit("lean/PeLaw/Logic.lean declares a different number of theorems than lean_index.json")
    used = set(axioms.get("distinct_axioms_used") or [])
    if not used <= ALLOWED_AXIOMS:
        raise SystemExit(f"data/axioms.json uses axioms outside {sorted(ALLOWED_AXIOMS)}: {sorted(used - ALLOWED_AXIOMS)}")
    if (axioms.get("forbidden_axioms_count") or axioms.get("forbidden_hits") or axioms.get("native_decide_used")
            or axioms.get("sorry_used") or axioms.get("missing_from_output") or axioms.get("lean_index_counts_mismatch")):
        raise SystemExit("data/axioms.json reports forbidden axioms, native_decide, sorry or missing theorems")


def check_plain_spanish(CG: dict, pages: dict[str, str]) -> None:
    """Public Congress cards, their copied observations and the given page fragments use plain Spanish only."""
    hits = []
    for v in CG["views"]:
        for key in ("title", "explanation", "impact", "check", "observacion"):
            if HIER_LATIN.search(v.get(key) or ""):
                hits.append(f"{v['id']}.{key}")
    for name, html_text in pages.items():
        m = HIER_LATIN.search(re.sub(r'<section class="section section--method" id="metodologia".*?</section>', "", html_text, flags=re.S))
        if m:
            hits.append(f"{name}: {m.group(0)!r}")
    if hits:
        raise SystemExit(f"Latin or technical jargon in public Congress copy (allowed only in #metodologia and llms-full.txt): {hits[:5]}")


def hierarchy_web(hierarchy: dict, axioms: dict, locs: dict, cases: list[dict], entry_by: dict, CG: dict) -> dict:
    """Validate data/hierarchy.json against the axiom audit and attach the (at most 3) plain-language notes."""
    audited = set(axioms.get("hierarchy_theorems") or []) | set(axioms.get("hierarchy_cases_theorems") or [])
    by_case = {c["id"]: c for c in hierarchy["cases"]}
    if len(HIER_WEB) > 3:
        raise SystemExit("HIER_WEB: at most 3 hierarchy notes on the site")
    basis = hierarchy["basis"]["theorem"]
    for name in [basis, *hierarchy["model"]["theorems"], *(t for c in hierarchy["cases"] for t in c["theorems"])]:
        if name not in audited:
            raise SystemExit(f"data/hierarchy.json: {name} is not in the axiom audit of PeLaw.Hierarchy(Cases)")
        lean_link(name, locs)
    out = []
    for cid, spec in HIER_WEB.items():
        case = by_case.get(cid)
        if not case:
            raise SystemExit(f"HIER_WEB: {cid} is not a case in data/hierarchy.json")
        if not spec["lead"].startswith(case["label"]):
            raise SystemExit(f"HIER_WEB: {cid} must start with its label {case['label']!r}")
        if case["web"]["entry"] != spec["target"]:
            raise SystemExit(f"HIER_WEB: {cid} targets {spec['target']}, data/hierarchy.json says {case['web']['entry']}")
        for name in spec["theorems"]:
            if name not in case["theorems"]:
                raise SystemExit(f"HIER_WEB: {name} is not a theorem of case {cid}")
        if HIER_LATIN.search(spec["lead"] + " " + spec["text"]):
            raise SystemExit(f"HIER_WEB: {cid} uses Latin or technical jargon outside the methodology")
        note = {"lead": spec["lead"], "text": spec["text"], "theorems": [lean_link(n, locs) for n in spec["theorems"]]}
        if spec["surface"] == "case01":
            if spec["target"] not in cases[0]["entries"]:
                raise SystemExit(f"HIER_WEB: {spec['target']} is not the entry of case 01")
            cases[0]["hier"] = note
            where = f"Caso 01 ({SITE}/#caso-01)"
        elif spec["surface"] == "entry":
            if spec["target"] not in entry_by:
                raise SystemExit(f"HIER_WEB: {spec['target']} is not a published entry")
            entry_by[spec["target"]]["hierarchy"] = note
            where = f"Ficha {spec['target']} ({SITE}/#h-{spec['target']})"
        else:
            if spec["target"] not in CG["byId"]:
                raise SystemExit(f"HIER_WEB: {spec['target']} is not a verified Congreso collision")
            CG["byId"][spec["target"]]["hierarchy"] = note
            where = f"Choque #{CG['byId'][spec['target']]['n']} {spec['target']} ({SITE}/congreso?id={spec['target']})"
        out.append({**note, "where": where})
    return {
        "basis": "los arts. 51, 118 inc. 8 y 200 incs. 4 y 5 de la Constitución y el art. 11 de la Ley N.° 29158 (LOPE)",
        "basis_theorem": lean_link(basis, locs),
        "web": out,
    }


def vault_notes(summary: dict) -> int:
    """Markdown notes in leyes-pe-obsidian-vault.zip, from the budget pinned in py/export_obsidian.py."""
    E = export_obsidian.EXPECTED
    notes = E["norms"] + E["findings"] + E["collisions"] + E["bills"] + E["ramas"] + E.get("tc_notes", 0) + E.get("guide_notes", 0) + 2
    if notes + 4 != E["files"] or E["ref_links"] != summary["refs_proved_live"] or E["norms"] != summary["laws_total"]:
        raise SystemExit("py/export_obsidian.py EXPECTED disagrees with data/summary.json or its own file budget")
    return notes


def build() -> tuple[str, str, dict]:
    catalog = load(ROOT / "catalog" / "pilot.json")
    manifest = load(DATA / "manifest.json")
    summary = load(DATA / "summary.json")
    findings = load(DATA / "findings.json")
    theorems = load(DATA / "finding_theorems.json")
    deep_read = load(DATA / "deep_read.json")
    congreso = load(DATA / "congreso_ci.json")
    collisions = load(DATA / "congreso_collisions.json")
    axioms = load(DATA / "axioms.json")
    mutation = load(DATA / "mutation.json")
    lean_index = load(DATA / "lean_index.json")
    refs = load(DATA / "refs.json")
    locs = load(THEOREM_LOCS)
    hierarchy = load(HIERARCHY)
    ledger = load(CG_ISSUES)
    logic_src = (ROOT / "lean" / "PeLaw" / "Logic.lean").read_text(encoding="utf-8")
    toolchain = (ROOT / "lean" / "lean-toolchain").read_text(encoding="utf-8").strip()
    check_axioms(axioms, lean_index, logic_src)

    man_by = {n["id"]: n for n in manifest["norms"]}
    laws = {c["id"]: Law(c, man_by[c["id"]], load(PARSED / f"{c['id']}.json")) for c in catalog["norms"]}
    if set(laws) != set(man_by):
        raise SystemExit("catalog/pilot.json and data/manifest.json list different norms")

    prev_cache: dict = {}
    if OUT.exists():
        try:
            prev_cache = load(OUT).get("meta", {}).get("extractionChecks", {})
        except json.JSONDecodeError:
            prev_cache = {}
    cache = dict(prev_cache)
    holds = compute_holds(findings, laws, cache)
    cache = {k: v for k, v in sorted(cache.items())}

    snap_dt = datetime.fromisoformat(manifest["snapshot_utc"]).astimezone(LIMA)
    snap = snap_dt.strftime("%d/%m/%Y")
    deep = {d["id"]: d for d in deep_read["findings"]}
    F = facts(laws, findings)
    cases = case_specs(F, deep, laws)
    entry_ids = {f["id"] for f in findings} | set(deep)
    validate_cases(cases, laws, entry_ids, logic_src)
    case_of = {eid: c["n"] for c in cases for eid in c["entries"]}
    for eid in case_of:
        if eid in holds:
            raise SystemExit(f"featured entry {eid} is held ({holds[eid]['rule']}); re-review")

    for c in cases:
        law = laws[c["cite_law"]]
        c["cite"] = cite_block(law, c["cite_art"], c["quotes"][0][3], c["observation"], f"caso-{c['n']}",
                               f"leyes-pe, caso {c['n']}", snap)

    entries = [auto_entry(f, laws, theorems, holds, case_of, snap) for f in findings]
    entries += [deep_entry(d, laws, case_of, snap) for d in deep_read["findings"]]
    for e in entries:
        e["theoremLinks"] = [lean_link(n, locs) for n in e["theorems"]]
    entry_by = {e["id"]: e for e in entries}
    for c in cases:
        names = [n for n, _stmt in c.get("theorems", [])]
        c["leanLinks"] = {n: lean_link(n, locs) for n in names}
        pool = [lean_link(n, locs) for n in names] or [x for eid in c["entries"] for x in entry_by[eid]["theoremLinks"]]
        c["lean"] = lean_primary(pool)
    type_order = list(TYPES)
    entries.sort(key=lambda e: (STATUS_ORDER.index(e["status"]), e["case"] or "99", type_order.index(e["type"]),
                                laws[e["law"]].short, lead_int(e["art"]) or 0, e["art"], e["id"]))

    def counts(key: str) -> tuple[Counter, Counter]:
        pub = Counter(e[key] for e in entries if e["status"] != "retenido")
        return pub, Counter(e[key] for e in entries)

    t_pub, t_all = counts("type")
    r_pub, r_all = counts("rama")
    l_pub, l_all = counts("law")
    types = [{"key": k, "label": v, "n": t_pub[k], "nAll": t_all[k]} for k, v in TYPES.items()]
    ramas = [{"key": k, "label": v, "n": r_pub[k], "nAll": r_all[k]} for k, v in RAMAS.items() if r_all[k]]
    law_list = sorted(
        ({"id": lid, "label": laws[lid].short, "cite": laws[lid].cite, "abbr": laws[lid].abbr, "rama": laws[lid].rama,
          "aliases": laws[lid].aliases, "spij": laws[lid].spij, "n": l_pub[lid], "nAll": l_all[lid]}
         for lid in l_all),
        key=lambda x: x["label"],
    )
    for e in entries:
        for k in ("dst",):
            if e[k]:
                e["dstLabel"] = laws[e[k]].short

    scan_dt = datetime.fromisoformat(congreso["scanned_at_utc"]).astimezone(LIMA)
    corte = f"SPLey {fecha_larga(scan_dt.isoformat())}, {scan_dt.strftime('%H:%M')} (hora de Lima)"
    CG = cg_build(collisions, congreso, laws, corte, ledger)
    view_ids = {v["id"] for v in CG["views"]}
    for vid, names in CG_THEOREMS.items():
        if vid not in view_ids:
            raise SystemExit(f"CG_THEOREMS: {vid} is not a verified collision")
        for n in names:
            if f"theorem {n.rsplit('.', 1)[1]}" not in logic_src:
                raise SystemExit(f"CG_THEOREMS: {n} is not declared in lean/PeLaw/Logic.lean")
    for v in CG["views"]:
        v["theorems"] = [lean_link(n, locs) for n in CG_THEOREMS.get(v["id"], ())]
    bills = [bill_view(b, laws, CG["dismissed"]) for b in congreso["bills"]]
    if congreso["bills_scanned"] != len(bills) or congreso["total_issues"] != sum(len(b["issues"]) for b in congreso["bills"]):
        raise SystemExit("data/congreso_ci.json totals do not match its bill list")
    bill_alerts = sum(b["alertsRaw"] for b in bills)

    H = hierarchy_web(hierarchy, axioms, locs, cases, entry_by, CG)
    tc = lean_index["theorem_counts"]

    national = sum(1 for l in laws.values() if l.tier == "national")
    families = sorted({m.split("/", 1)[0] for d in deep_read["findings"] for m in d.get("models", [])})
    auto_pub = len(findings) - len(holds)
    deep_full = sum(1 for d in deep_read["findings"] if d["agreement"].startswith("2/2"))
    census = catalog.get("spij_census_observed_2026_12_10", {})

    K = {
        "laws_total": miles(summary["laws_total"]),
        "laws_national": miles(national),
        "laws_regional": miles(len(laws) - national),
        "laws_in_force": miles(summary["laws_in_force"]),
        "laws_repealed": miles(summary["laws_repealed"]),
        "articles_total": miles(summary["articles_total"]),
        "articles_in_force": miles(summary["articles_in_force"]),
        "articles_repealed": miles(summary["articles_repealed"]),
        "refs_live": miles(summary["refs_proved_live"]),
        "auto_total": miles(len(findings)),
        "auto_published": miles(auto_pub),
        "holds_total": miles(len(holds)),
        "deep_total": miles(deep_read["count"]),
        "deep_full": miles(deep_full),
        "published_total": miles(deep_read["count"] + auto_pub),
        "cases_total": miles(len(cases)),
        "theorems": miles(axioms["theorems_audited"]),
        "theorems_verified": miles(axioms["theorems_verified"]),
        "theorems_ref": miles(tc["ref_theorems"]),
        "theorems_fault": miles(tc["fault_theorems"]),
        "theorems_logic": miles(tc["logic_theorems"]),
        "theorems_hierarchy": miles(tc["hierarchy_theorems"] + tc["hierarchy_cases_theorems"]),
        "theorems_hierarchy_model": miles(tc["hierarchy_theorems"]),
        "theorems_hierarchy_cases": miles(tc["hierarchy_cases_theorems"]),
        "theorems_tc": miles(tc["tc_theorems"] + tc["tc_cases_theorems"]),
        "theorems_tc_model": miles(tc["tc_theorems"]),
        "theorems_tc_cases": miles(tc["tc_cases_theorems"]),
        "theorems_kernel": miles(tc["kernel_theorems"]),
        "deep_families": miles(len(families)),
        "native_decide": "0" if not axioms["native_decide_used"] else "sí",
        "sorry": "0" if not axioms["sorry_used"] else "sí",
        "forbidden_axioms": miles(axioms["forbidden_axioms_count"]),
        "axioms_list": ", ".join(axioms["distinct_axioms_used"]),
        "mutation_pos": miles(mutation["positive_suite_cases"]),
        "mutation_neg": miles(mutation["negative_suite_cases"]),
        "bills_scanned": miles(congreso["bills_scanned"]),
        "bills_with_issues": miles(congreso["bills_with_issues"]),
        "bill_issues": miles(congreso["total_issues"]),
        "bill_alerts": miles(bill_alerts),
        "bill_forms": miles(congreso["total_issues"] - bill_alerts),
        "bills_alerted": miles(sum(1 for b in bills if b["alerts"])),
        "bills_from": fecha_corta(min(b["fecha"] for b in bills)),
        "bills_to": fecha_corta(max(b["fecha"] for b in bills)),
        "snapshot_date": fecha_larga(snap_dt.isoformat()),
        "snapshot_short": snap,
        "snapshot_time": snap_dt.strftime("%H:%M"),
        "congreso_date": fecha_larga(scan_dt.isoformat()),
        "congreso_time": scan_dt.strftime("%H:%M"),
        "corpus_mb": f"{manifest['total_bytes'] / 1_000_000:.1f} MB",
        "spij_census": miles(sum(census.values())),
        "lean_version": toolchain.rsplit(":v", 1)[-1],
        "year": str(snap_dt.year),
    }
    audit_dt = datetime.fromisoformat(CG["auditedAtUtc"]).astimezone(LIMA)
    cs = CG["census"]
    n_cross = sum(1 for v in CG["views"] if v["cat"] == "colision_entre_proyectos")
    cross_mixed = all(len({s["bill"]["grupo"] for s in v["sides"]}) == 2
                      for v in CG["views"] if v["cat"] == "colision_entre_proyectos")
    if not cross_mixed:
        raise SystemExit("colision_entre_proyectos copy assumes two different bancadas or proponentes")
    K.update({
        "congreso_short": scan_dt.strftime("%d/%m/%Y"),
        "cg_census": miles(cs["total"]),
        "cg_dip": miles(cs["diputados"]),
        "cg_sen": miles(cs["senado"]),
        "cg_con": miles(cs["congreso"]),
        "cg_scanned": miles(len(CG["index"])),
        "cg_findings": miles(len(CG["views"])),
        "cg_flagged": miles(len(CG["flagged"])),
        "cg_clean": miles(len(CG["clean"])),
        "cg_deep": miles(len(CG["deep"])),
        "cg_cross": miles(n_cross),
        "cg_cross_txt": plural(n_cross, "colisión entre proyectos de dos bancadas",
                               "colisiones entre proyectos de distintas bancadas"),
        "cg_cross_kpi": plural(n_cross, "choque cruzado entre dos bancadas", "choques cruzados entre bancadas"),
        "cg_families": miles(len(CG["families"])),
        "cg_independent": miles(sum(1 for v in CG["views"] if v["independent"])),
        "cg_alta": miles(sum(1 for v in CG["views"] if v["sev"] == "alta")),
        "cg_media": miles(sum(1 for v in CG["views"] if v["sev"] == "media")),
        "cg_const_txt": plural(sum(1 for v in CG["views"] if v["cat"] == "choque_constitucional"),
                               *CG_CAT_WORDS["choque_constitucional"]),
        "cg_ley_txt": plural(sum(1 for v in CG["views"] if v["cat"] == "colision_ley_vigente"),
                             *CG_CAT_WORDS["colision_ley_vigente"]),
        "cg_tec_txt": plural(sum(1 for v in CG["views"] if v["cat"] == "tecnica_legislativa"),
                             *CG_CAT_WORDS["tecnica_legislativa"]),
        "cg_lead_n": miles(len(CG["lead"]["findings"])),
        "cg_tier_agenda": miles(CG["tiers"]["agenda"]),
        "cg_tier_dictamen": miles(CG["tiers"]["dictamen"]),
        "cg_tier_aprobado": miles(CG["tiers"]["aprobado"]),
        "cg_tier_comision": miles(CG["tiers"]["comision"]),
        "cg_audit_date": fecha_larga(audit_dt.isoformat()),
        "cg_quiet": miles(len(CG["index"]) - len(CG["flagged"]) - len(CG["clean"])),
        "cg_norms": miles(len({v["law"]["id"] for v in CG["views"]})),
        "cg_tier_rest": "".join(f" · {plural(CG['tiers'][k], *CG_TIER_WORDS[k])}" for k in CG_TIER_WORDS
                                if CG["tiers"].get(k)),
        "cg_issue_range": (f"#{min(v['issue']['no'] for v in CG['views']):02d} a #{max(v['issue']['no'] for v in CG['views']):02d}"
                           if CG["views"] else "sin choques"),
        "cg_issue_states": "; ".join(
            f"{congreso_issues.STATE_LABELS[k]}: {n}"
            for k, n in Counter(v["issue"]["state"] for v in CG["views"]).most_common()
        ),
        "vault_notes": miles(vault_notes(summary)),
    })
    cli_version = re.search(r'^__version__\s*=\s*"([^"]+)"', LINT_PY.read_text(encoding="utf-8"), re.M)
    if not cli_version or cli_version.group(1) != RELEASE_TAG[1:]:
        raise SystemExit(f"py/lint.py __version__ must match RELEASE_TAG {RELEASE_TAG}")
    defn = ((axioms.get("environment_scan") or {}).get("declarations") or {}).get("defn")
    if not isinstance(defn, int) or defn <= 0:
        raise SystemExit("data/axioms.json lacks environment_scan.declarations.defn")
    py_tests = sum(len(re.findall(r"^\s+def test_", p.read_text(encoding="utf-8"), re.M))
                   for p in sorted((ROOT / "py").glob("test_*.py")))
    K.update({"release_version": RELEASE_TAG[1:], "lean_defs": miles(defn), "py_tests": miles(py_tests)})
    if not set(CG["tiers"]) <= set(CG_TIER) or not set(CG_TIER_BASE) <= set(CG["tiers"]):
        raise SystemExit("CG_TIER labels must cover every scanned tier")
    if sum(CG["tiers"].values()) != len(CG["index"]):
        raise SystemExit("scanned tiers do not add up to the bills scanned")
    census_str, CS = census_build(load(CENSUS_SRC), congreso, CG, K["congreso_short"])
    if CS["quiet"] != len(CG["index"]) - len(CG["flagged"]) - len(CG["clean"]) or CS["total"] != cs["total"]:
        raise SystemExit("congreso-census.json: review counts disagree with /congreso")
    K.update({
        "cg_census_pub": miles(CS["published"]),
        "cg_census_other": miles(CS["other"]),
        "cg_census_rest": miles(CS["other"] - CS["publishedOther"]),
        **{f"cg_stage_{k}": miles(n) for k, n in CS["byStage"].items()},
    })

    payload = {
        "meta": {
            "site": SITE,
            "pilot": summary["pilot_id"],
            "snapshotUtc": manifest["snapshot_utc"],
            "snapshot": snap,
            "congresoScanUtc": congreso["scanned_at_utc"],
            "sources": ["catalog/pilot.json", "data/manifest.json", "data/summary.json", "data/findings.json",
                        "data/finding_theorems.json", "data/deep_read.json", "data/congreso_ci.json",
                        "data/axioms.json", "data/mutation.json", "data/lean_index.json", "data/parsed/*.json"],
            "extractionChecks": cache,
        },
        "stats": K,
        "statusLabels": STATUS,
        "holdTitles": HOLD_TITLES,
        "types": types,
        "ramas": ramas,
        "laws": law_list,
        "cases": [{"n": c["n"], "title": c["title"], "entries": c["entries"]} for c in cases],
        "entries": entries,
        "congreso": {"scannedAtUtc": congreso["scanned_at_utc"], "monitor": f"{SITE}/congreso.json", "bills": bills},
    }
    data_str = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"

    snap_iso = snap_dt.strftime("%Y-%m-%d")
    congreso_iso = max(scan_dt, audit_dt).strftime("%Y-%m-%d")

    TC = build_tc_payload(locs, REPO_URL, axioms)
    tc_str = json.dumps(TC, ensure_ascii=False, separators=(",", ":")) + "\n"
    lint_tc_idx = build_lint_tc_index(TC)

    doc = INDEX.read_text(encoding="utf-8")
    order = [n["id"] for n in manifest["norms"]]
    for name, content in (
        ("meta-home", render_home_meta(K)),
        ("jsonld", render_jsonld_home(K, snap_iso)),
        ("topbar", render_topbar(**TOPBARS["web/index.html"])),
        ("case01", render_case01(cases[0], laws)),
        ("cases", render_cases(cases, laws)),
        ("hierarchy", render_hierarchy(K, hierarchy, H, locs)),
        ("tc", render_tc_section(TC, locs, REPO_URL)),
        ("congreso-home", render_cg_home(CG)),
        ("tools", render_tools(K)),
        ("manifest", render_manifest(laws, order)),
        ("holds", render_holds(holds)),
        ("mutation", render_mutation(mutation)),
        ("method-hierarchy", render_method_hierarchy(K, H)),
        ("method-tc", render_method_tc(TC)),
        ("faq-home", render_home_faq(home_faqs(K))),
        ("footer", render_footer(K)),
    ):
        doc = inject(doc, name, content)
    doc = fill_numbers(doc, K)
    mapa_str, refs_str = mapa_build(laws, entries, cases, summary, refs, findings, snap)
    mapa_stats = json.loads(mapa_str)["stats"]
    if mapa_stats["published"] != deep_read["count"] + auto_pub:
        raise SystemExit("mapa.json: marks disagree with published_total")
    K["mapa_broken"] = miles(mapa_stats["broken"])
    mapa_doc = MAPA_HTML.read_text(encoding="utf-8")
    for name, content in (
        ("meta-mapa", render_mapa_meta(K)),
        ("jsonld-mapa", render_jsonld_mapa(K, snap_iso)),
        ("topbar", render_topbar(**TOPBARS["web/mapa.html"])),
        ("mapa-cases", render_mapa_cases(cases)),
    ):
        mapa_doc = inject(mapa_doc, name, content)
    mapa_doc = fill_numbers(mapa_doc, K)
    faqs = cg_faqs(K, CG)
    cg_doc = CONGRESO_HTML.read_text(encoding="utf-8")
    for name, content in (
        ("cg-meta", render_cg_meta(K)),
        ("jsonld-congreso", render_jsonld_congreso(K, faqs, congreso_iso)),
        ("topbar", render_topbar(**TOPBARS["web/congreso.html"])),
        ("cg-lead", render_cg_lead(CG)),
        ("cg-filters", render_cg_filters(CG)),
        ("cg-cards", render_cg_cards(CG)),
        ("cg-clean", render_cg_clean(CG)),
        ("cg-note", render_cg_note(CG)),
        ("cg-index", render_cg_index(CG)),
        ("cg-faq", render_cg_faq(faqs)),
    ):
        cg_doc = inject(cg_doc, name, content)
    cg_doc = fill_numbers(cg_doc, K)
    check_plain_spanish(CG, {"web/congreso.html": cg_doc, "congreso-home": render_cg_home(CG)})
    cg_str = cg_payload(CG, K, congreso["scanned_at_utc"])
    cgm_doc = CONGRESO_MAPA_HTML.read_text(encoding="utf-8")
    for name, content in (
        ("cgmap-meta", render_cgmap_meta(K)),
        ("jsonld-congreso-mapa", render_jsonld_congreso_mapa(K, congreso_iso)),
        ("topbar", render_topbar(**TOPBARS["web/congreso/mapa.html"])),
        ("cgmap-index", render_cgmap_index(CG)),
    ):
        cgm_doc = inject(cgm_doc, name, content)
    cgm_doc = fill_numbers(cgm_doc, K)
    bad_paths = re.findall(r'\s(?:href|src|data-src|data-census)="(?!/|https://|#)([^"]+)"', cgm_doc)
    if bad_paths:
        raise SystemExit(f"web/congreso/mapa.html: every asset and link must be root-relative, found {bad_paths[:5]}")
    for name, (w, h) in OG_IMAGES.items():
        if png_size(WEB / name) != (w, h):
            raise SystemExit(f"web/{name} must be a {w}x{h} PNG")
    export_src = EXPORT_SCRIPT.read_text(encoding="utf-8")
    if (f'RELEASE_VERSION = "{RELEASE_TAG}"' not in export_src
            or any(a not in export_src for a in (*RELEASE_ASSETS[:3], RELEASE_VAULT))):
        raise SystemExit("RELEASE_TAG / RELEASE_ASSETS disagree with py/export_dataset.py")
    lint_index_str, lint_info = lint_index_build(laws, order, collisions, congreso, logic_src, locs, summary, snap, snap_iso, lint_tc_idx)
    lint_faq = lint_faqs(K)
    lint_doc = LINT_HTML.read_text(encoding="utf-8")
    for name, content in (
        ("meta-lint", render_lint_meta(K)),
        ("jsonld-lint", render_jsonld_lint(K, lint_faq, snap_iso)),
        ("topbar", render_topbar(**TOPBARS["web/lint.html"])),
        ("lint-faq", render_cg_faq(lint_faq).replace("method cg-faq", "method lt-faq")),
    ):
        lint_doc = inject(lint_doc, name, content)
    lint_doc = fill_numbers(lint_doc, K)
    if f'"{CLI_CMD.rsplit(" ", 1)[1]}"' not in lint_index_str:
        raise SystemExit(f"CLI_CMD uses a preset that web/lint-index.json does not define: {CLI_CMD}")
    cl_doc = CHANGELOG_HTML.read_text(encoding="utf-8")
    for name, content in (
        ("meta-changelog", render_changelog_meta()),
        ("jsonld-changelog", render_jsonld_changelog()),
        ("topbar", render_topbar(**TOPBARS["web/changelog.html"])),
        ("changelog", render_changelog()),
        ("footer", render_footer(K)),
    ):
        cl_doc = inject(cl_doc, name, content)
    cl_doc = fill_numbers(cl_doc, K)
    tc_doc = TC_HTML.read_text(encoding="utf-8")
    tc_blocks = render_tc_page_blocks(TC, K, SITE, REPO_URL, snap_iso)
    for name, content in (
        ("tc-meta", tc_blocks["tc-meta"]),
        ("jsonld-tc", tc_blocks["jsonld-tc"]),
        ("topbar", render_topbar(**TOPBARS["web/tc.html"])),
        ("tc-rulings", tc_blocks["tc-rulings"]),
        ("tc-precedents", tc_blocks["tc-precedents"]),
        ("tc-audit", tc_blocks["tc-audit"]),
        ("tc-method", tc_blocks["tc-method"]),
        ("tc-faq", tc_blocks["tc-faq"]),
        ("footer", render_footer(K)),
    ):
        tc_doc = inject(tc_doc, name, content)
    tc_doc = fill_numbers(tc_doc, K)
    vault_doc = VAULT_HTML.read_text(encoding="utf-8")
    vault_desc = (
        f"Bóveda abierta en Markdown de {K['laws_total']} normas peruanas ({K['articles_total']} artículos), "
        f"ontologia.md, lexicon.md y {K['refs_live']} remisiones probadas en Lean 4."
    )
    vault_meta = meta_block(
        "web/vault.html",
        "Bóveda normativa en Markdown · leyes-pe",
        vault_desc,
        f"{SITE}/vault",
        "Bóveda normativa peruana en Markdown",
        vault_desc,
        "og.png",
        "Visor web tipo Obsidian de leyes-pe con 243 archivos Markdown, ontologia.md, lexicon.md, grafo local y backlinks.",
    )
    vault_ld = _ld_script([{
        "@type": "WebPage",
        "@id": f"{SITE}/vault#webpage",
        "name": "Bóveda normativa en Markdown · leyes-pe",
        "description": vault_desc,
        "url": f"{SITE}/vault",
        "inLanguage": "es-PE",
        "dateModified": snap_iso,
        "isPartOf": {"@id": f"{SITE}/#website"},
    }])
    for name, content in (
        ("meta-vault", vault_meta),
        ("jsonld-vault", vault_ld),
        ("topbar", render_topbar(**TOPBARS["web/vault.html"])),
    ):
        vault_doc = inject(vault_doc, name, content)
    vault_doc = fill_numbers(vault_doc, K)
    feed_str = render_feed(CG, K, max(scan_dt, audit_dt), audit_dt)
    sitemap_str = render_sitemap(snap_iso, congreso_iso)
    llms_str = render_llms_txt(K, cases, CG)
    llms_full_str = render_llms_full_txt(K, cases, deep_read, CG, laws, entry_by, H)
    stamps = {
        "styles.css": digest((WEB / "styles.css").read_bytes()),
        "app.js": digest((WEB / "app.js").read_bytes()),
        "theme.js": digest((WEB / "theme.js").read_bytes()),
        "tc.css": digest((WEB / "tc.css").read_bytes()),
        "tc.js": digest((WEB / "tc.js").read_bytes()),
        "tc.json": digest(tc_str),
        "vault.css": digest((WEB / "vault.css").read_bytes()),
        "vault.js": digest((WEB / "vault.js").read_bytes()),
        "vault-index.json": digest(VAULT_INDEX.read_bytes()),
        "mapa.css": digest((WEB / "mapa.css").read_bytes()),
        "mapa.js": digest((WEB / "mapa.js").read_bytes()),
        "data.json": digest(data_str),
        "mapa.json": digest(mapa_str),
        "mapa-refs.json": digest(refs_str),
        "congreso.css": digest((WEB / "congreso.css").read_bytes()),
        "congreso.js": digest((WEB / "congreso.js").read_bytes()),
        "congreso.json": digest(cg_str),
        "congreso-diff.css": digest((WEB / "congreso-diff.css").read_bytes()),
        "congreso-diff.js": digest((WEB / "congreso-diff.js").read_bytes()),
        "congreso-diffs.json": digest((WEB / "congreso-diffs.json").read_bytes()),
        "congreso-mapa.css": digest((WEB / "congreso-mapa.css").read_bytes()),
        "congreso-mapa.js": digest((WEB / "congreso-mapa.js").read_bytes()),
        "congreso-census.json": digest(census_str),
        "lint.css": digest((WEB / "lint.css").read_bytes()),
        "lint.js": digest((WEB / "lint.js").read_bytes()),
        "lint-index.json": digest(lint_index_str),
        "changelog.css": digest((WEB / "changelog.css").read_bytes()),
    }
    vercel = (WEB / "vercel.json").read_text(encoding="utf-8")
    for name in [*stamps, *OG_IMAGES, "obsidian.svg"]:
        if name.replace(".", "\\\\.") not in vercel:
            raise SystemExit(f"web/vercel.json has no cache header rule for {name}")
    if not (WEB / "obsidian.svg").read_text(encoding="utf-8").lstrip().startswith("<svg"):
        raise SystemExit("web/obsidian.svg must be a local SVG (no external logo URLs under the CSP)")
    if "/congreso/feed\\\\.xml" not in vercel or "application/rss+xml; charset=utf-8" not in vercel:
        raise SystemExit("web/vercel.json must serve /congreso/feed.xml as application/rss+xml; charset=utf-8")
    if "ontologia\\\\.md|lexicon\\\\.md" not in vercel or '"/md/(.*)"' not in vercel:
        raise SystemExit("web/vercel.json must serve ontologia.md, lexicon.md and /md/(.*) as text/markdown; charset=utf-8")
    doc = stamp(doc, stamps)
    mapa_doc = stamp(mapa_doc, stamps)
    nf = stamp(NOT_FOUND.read_text(encoding="utf-8"), stamps)
    cg_doc = stamp(cg_doc, stamps)
    cgm_doc = stamp(cgm_doc, stamps)
    lint_doc = stamp(lint_doc, stamps)
    cl_doc = stamp(cl_doc, stamps)
    tc_doc = stamp(tc_doc, stamps)
    vault_doc = stamp(vault_doc, stamps)
    pages = {"web/index.html": doc, "web/mapa.html": mapa_doc, "web/vault.html": vault_doc, "web/tc.html": tc_doc,
             "web/congreso.html": cg_doc, "web/congreso/mapa.html": cgm_doc, "web/lint.html": lint_doc,
             "web/changelog.html": cl_doc}
    want_nav = [href for href, _label in NAV]
    for page, html_doc in pages.items():
        bars = re.findall(r'<header class="topbar">.*?</header>', html_doc, re.S)
        nav = re.search(r'<nav class="nav"[^>]*>(.*?)</nav>', bars[0], re.S) if len(bars) == 1 else None
        if not nav or re.findall(r'href="([^"]+)"', nav.group(1)) != want_nav:
            raise SystemExit(f"{page}: the topbar must be the shared one with {want_nav}")
        if bars[0] != render_topbar(**TOPBARS[page]):
            raise SystemExit(f"{page}: topbar drifted from render_topbar()")
    if len(re.findall(r"<h1\b", cl_doc)) != 1 or len(re.findall(r"<h1\b", doc)) != 1 or len(re.findall(r"<h1\b", tc_doc)) != 1 or len(re.findall(r"<h1\b", vault_doc)) != 1:
        raise SystemExit("web/index.html, web/vault.html, web/tc.html and web/changelog.html need exactly one <h1>")
    for page, html_doc in (("web/lint.html", lint_doc), ("web/congreso/mapa.html", cgm_doc),
                           ("web/changelog.html", cl_doc), ("web/tc.html", tc_doc), ("web/vault.html", vault_doc)):
        loose = re.findall(r'(?:<link[^>]+href|<script[^>]+src|data-src)="(/[\w.-]+\.(?:css|js|json))"', html_doc)
        if loose:
            raise SystemExit(f"{page}: assets without a ?v= stamp: {loose}")
    unstamped = re.findall(r'(?:<link[^>]+href|<script[^>]+src|data-src|data-census)="(/[\w.-]+\.(?:css|js|json))"', cgm_doc)
    if unstamped:
        raise SystemExit(f"web/congreso/mapa.html: assets without a ?v= stamp: {unstamped}")
    info = {"entries": len(entries), "holds": Counter(h["rule"] for h in holds.values()), "published": auto_pub,
            "bills": len(bills), "bill_alerts": bill_alerts, "not_found": nf, "mapa": mapa_str,
            "mapa_refs": refs_str, "mapa_html": mapa_doc, "sitemap": sitemap_str,
            "llms": llms_str, "llms_full": llms_full_str, "congreso_html": cg_doc, "congreso_json": cg_str,
            "findings_cg": len(CG["views"]), "congreso_mapa_html": cgm_doc, "census": census_str, "census_stats": CS,
            "lint_html": lint_doc, "lint_index": lint_index_str, "lint_info": lint_info, "feed": feed_str,
            "changelog_html": cl_doc, "tc_json": tc_str, "tc_html": tc_doc, "vault_html": vault_doc, "tc_stats": TC["stats"]}
    return data_str, doc, info


def stamp(doc: str, stamps: dict[str, str]) -> str:
    for name, h in stamps.items():
        doc = re.sub(rf"(?<![\w.-]){re.escape(name)}\?v=[0-9a-f]*", f"{name}?v={h}", doc)
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if any generated file in web/ drifted")
    args = ap.parse_args()
    data_str, doc, info = build()
    extra = (
        (TC_OUT, info["tc_json"]),
        (TC_HTML, info["tc_html"]),
        (VAULT_HTML, info["vault_html"]),
        (MAPA_OUT, info["mapa"]),
        (MAPA_REFS, info["mapa_refs"]),
        (MAPA_HTML, info["mapa_html"]),
        (CONGRESO_HTML, info["congreso_html"]),
        (CONGRESO_OUT, info["congreso_json"]),
        (CONGRESO_MAPA_HTML, info["congreso_mapa_html"]),
        (CENSUS_OUT, info["census"]),
        (SITEMAP_OUT, info["sitemap"]),
        (LLMS_OUT, info["llms"]),
        (LLMS_FULL_OUT, info["llms_full"]),
        (LINT_HTML, info["lint_html"]),
        (LINT_INDEX_OUT, info["lint_index"]),
        (FEED_OUT, info["feed"]),
        (CHANGELOG_HTML, info["changelog_html"]),
    )
    for path, want in ((OUT, data_str), (INDEX, doc), (NOT_FOUND, info["not_found"])) + extra:
        if "\u2013" in want or "\u2014" in want:
            raise SystemExit(f"{path.relative_to(ROOT)}: generated output contains an en or em dash")
    for name in ("congreso-mapa.css", "congreso-mapa.js", "congreso-diff.css", "congreso-diff.js", "lint.css", "lint.js", "styles.css", "app.js", "changelog.css", "tc.css", "tc.js", "vault.css", "vault.js"):
        src = (WEB / name).read_text(encoding="utf-8")
        if "\u2013" in src or "\u2014" in src:
            raise SystemExit(f"web/{name} contains an en or em dash")
    for path, page in ((CONGRESO_MAPA_HTML, info["congreso_mapa_html"]), (LINT_HTML, info["lint_html"]),
                       (INDEX, doc), (MAPA_HTML, info["mapa_html"]), (VAULT_HTML, info["vault_html"]),
                       (TC_HTML, info["tc_html"]), (CONGRESO_HTML, info["congreso_html"]),
                       (NOT_FOUND, info["not_found"]), (CHANGELOG_HTML, info["changelog_html"])):
        if re.search(r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>|\son[a-z]+=|\sstyle=", page):
            raise SystemExit(f"{path.relative_to(ROOT)}: inline scripts, inline handlers or style attributes break the CSP")
        for src in ("/_vercel/insights/script.js", "/_vercel/speed-insights/script.js"):
            if f'<script defer src="{src}"></script>' not in page:
                raise SystemExit(f"{path.relative_to(ROOT)}: missing Vercel {src}")
    for path, want in ((OUT, data_str), (INDEX, doc), (NOT_FOUND, info["not_found"])) + extra:
        if path == CHANGELOG_HTML:
            continue
        stale = sorted(set(re.findall(r"/releases/(?:tag|download)/(v\d+\.\d+\.\d+)", want)) - {RELEASE_TAG})
        if stale:
            raise SystemExit(f"{path.relative_to(ROOT)}: links to release {', '.join(stale)} instead of {RELEASE_TAG}")
    if args.check:
        drift = []
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != data_str:
            drift.append("web/data.json")
        if INDEX.read_text(encoding="utf-8") != doc:
            drift.append("web/index.html")
        if NOT_FOUND.read_text(encoding="utf-8") != info["not_found"]:
            drift.append("web/404.html")
        for path, want in extra:
            if not path.exists() or path.read_text(encoding="utf-8") != want:
                drift.append(str(path.relative_to(ROOT)))
        if drift:
            print("drift: " + ", ".join(drift) + " (run python3 py/build_web.py)", file=sys.stderr)
            return 1
        print("web/ is in sync with data/")
        return 0
    OUT.write_text(data_str, encoding="utf-8")
    INDEX.write_text(doc, encoding="utf-8")
    NOT_FOUND.write_text(info["not_found"], encoding="utf-8")
    for path, want in extra:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(want, encoding="utf-8")
    holds = ", ".join(f"{k} {v}" for k, v in sorted(info["holds"].items()))
    print(f"web/data.json: {info['entries']} entries ({info['published']} automatic published; held: {holds})")
    print(f"web/index.html: blocks injected, {info['bills']} bills, {info['bill_alerts']} substantive bill alerts")
    ms = json.loads(info["mapa"])["stats"]
    print(f"web/mapa.json: {ms['laws']} laws, {ms['articles']} articles, {ms['published']} marks, {ms['broken']} broken refs"
          f" ({len(info['mapa']) / 1000:.1f} KB); web/mapa-refs.json: {ms['refsLive']} live refs"
          f" ({len(info['mapa_refs']) / 1000:.1f} KB)")
    print(f"web/congreso.html + congreso.json: {info['findings_cg']} verified collisions"
          f" ({len(info['congreso_json']) / 1000:.1f} KB)")
    cs = info["census_stats"]
    print(f"web/congreso/mapa.html + congreso-census.json: {cs['total']} bills, {cs['scanned']} scanned, "
          f"{cs['published']} published ({len(info['census'].encode('utf-8')) / 1000:.1f} KB)")
    print(f"web/sitemap.xml + llms.txt ({len(info['llms'])} B) + llms-full.txt ({len(info['llms_full'])} B)")
    li = info["lint_info"]
    print(f"web/lint.html + lint-index.json: {li['laws']} laws, {li['articles']} articles, {li['presets']} presets"
          f" ({len(info['lint_index'].encode('utf-8')) / 1000:.1f} KB)")
    print(f"web/congreso/feed.xml: {info['feed'].count('<item>')} items ({len(info['feed'].encode('utf-8')) / 1000:.1f} KB)")
    releases = info["changelog_html"].count('class="cl-entry"')
    print(f"web/changelog.html: {releases} releases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
