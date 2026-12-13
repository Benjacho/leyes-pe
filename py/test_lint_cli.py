#!/usr/bin/env python3
"""Contract tests for the leyes-pe CLI (py/lint.py). Standard library only.

    python3 py/test_lint_cli.py

Covers: parity with web/lint.js on every preset and on adversarial fixtures (pinned table, plus a
live diff against the real JS engine when Node is installed), fresh-clone isolation with an audit
hook that fails on any read of data/ or catalog/, any network call and any write, the packaged
layout used by the wheel, ref/cite, congreso filters, schema, exit codes and stream hygiene.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINT = ROOT / "py" / "lint.py"
WEB = ROOT / "web"
ANSI = re.compile(r"\x1b\[")
CLEAN_ENV = ("NO_COLOR", "FORCE_COLOR", "LEYES_PE_DATA_DIR", "COLUMNS")

# Parity table: what web/lint.js reports for each preset of web/lint-index.json.
# counts = (critical, warnings, live, unverifiable); findings = (kind, severity, start, end).
PRESETS = {
    "pl-00040": {
        "counts": (0, 0, 0, 1),
        "articles": 4, "citations": 1,
        "findings": [],
        "unverifiable": ["art. 307-A del Código Penal"],
    },
    "pl-00721": {
        "counts": (2, 1, 0, 0),
        "articles": 2, "citations": 0,
        "findings": [("overlappingBrackets", "alta", 874, 904), ("overlappingBrackets", "alta", 922, 951),
                     ("spendingInitiative", "media", 1323, 1458)],
        "unverifiable": [],
    },
    "ley-32069": {
        "counts": (6, 2, 0, 0),
        "articles": 4, "citations": 11,
        "findings": [("impossibleRange", "alta", 1707, 1724), ("impossibleRange", "alta", 1992, 2017),
                     ("missingArt", "alta", 3067, 3120), ("repealedLaw", "alta", 3186, 3214),
                     ("missingArt", "alta", 4600, 4653), ("repealedLaw", "alta", 4719, 4747),
                     ("staleAgency", "media", 328, 365), ("staleAgency", "media", 852, 889)],
        "unverifiable": [],
    },
    "dl-654": {
        "counts": (2, 0, 0, 0),
        "articles": 2, "citations": 2,
        "findings": [("missingArt", "alta", 225, 256), ("missingArt", "alta", 735, 766)],
        "unverifiable": [],
    },
    "ds-016-2024-jus": {
        "counts": (0, 0, 6, 0),
        "articles": 6, "citations": 6,
        "findings": [("liveRef", "ok", 399, 428), ("liveRef", "ok", 970, 1000), ("liveRef", "ok", 1338, 1369),
                     ("liveRef", "ok", 2131, 2164), ("liveRef", "ok", 2537, 2568), ("liveRef", "ok", 3005, 3036)],
        "unverifiable": [],
    },
    "ley-27785-tc": {
        "counts": (0, 3, 2, 0),
        "articles": 2, "citations": 2,
        "findings": [("tcPartialExpulsion", "media", 131, 162), ("tcPartialExpulsion", "media", 168, 199),
                     ("tcOverruledPrecedent", "media", 313, 333),
                     ("liveRef", "ok", 131, 162), ("liveRef", "ok", 168, 199)],
        "unverifiable": [],
    },
    "limpio": {
        "counts": (0, 0, 7, 0),
        "articles": 4, "citations": 7,
        "findings": [("liveRef", "ok", 407, 436), ("liveRef", "ok", 548, 625), ("liveRef", "ok", 948, 979),
                     ("liveRef", "ok", 1074, 1105), ("liveSelf", "ok", 1194, 1223), ("liveRef", "ok", 1261, 1263),
                     ("liveRef", "ok", 1266, 1268)],
        "unverifiable": [],
    },
}

FIXTURES = {
    "repealed": (
        "Artículo 1.- Normas aplicables\n"
        "Se aplican la Ley N.° 30225, el Decreto Supremo N.° 082-2019-EF, el D.S. N.° 004-2019-JUS y la Ley N.° 28237, "
        "Código Procesal Constitucional.\n"
        "Artículo 2.- Remisión\n"
        "El artículo 5 de la Ley 30225 y el artículo 10 del Decreto Supremo N.° 004-2019-JUS rigen supletoriamente.\n"
        "Artículo 3.- Antecedente\n"
        "La Ley 30225, derogada por la Ley 32069, se menciona solo como antecedente.\n"
    ),
    "citations": (
        "PROYECTO DE LEY N.° 01234-2026-2031-CD\n\nLEY QUE MODIFICA DIVERSAS NORMAS\n\n"
        "Artículo 1.- Objeto\n"
        "La presente ley modifica el artículo 5 de la Ley N.° 30225, Ley de Contrataciones del Estado, y deroga la Ley 28237.\n\n"
        "Artículo 2.- Remisiones\n"
        "Conforme al Decreto Supremo N.° 082-2019-EF y al D.S. 004-2019-JUS, se aplica el artículo 2 de la Constitución "
        "Política del Perú y los artículos 1, 2 y 307 de la Constitución. También el artículo IV del Título Preliminar del "
        "Código Civil y el artículo XII del Título Preliminar del Código Civil.\n\n"
        "Artículo 3.- Código Penal\n"
        "Se aplica el artículo 307-A del Código Penal, el artículo 999 del Código Penal, el artículo 580 del Código Civil y "
        "el artículo 7-B de la Constitución. Además, el artículo 252 de la Ley del Procedimiento Administrativo General y el "
        "artículo 206 de la Constitución de 1979.\n\n"
        "Artículo 5.- Remisión interna\n"
        "Lo dispuesto en el artículo 9 de la presente ley y en el artículo 2 de la presente ley; véase el artículo 12.\n\n"
        "Artículo 5.- Duplicado\n"
        "Texto (incompleto.\n"
        "a) primero; b) segundo; I) tercero; 1.1) cuarto.\n"
        "Cierre sobrante) aquí.\n"
        "“Texto entre comillas sin cerrar\n"
    ),
    "agencies": (
        "Artículo 1.- Entidades\n"
        "El OSCE, el Organismo Supervisor de las Contrataciones del Estado y el Tribunal de Contrataciones del Estado "
        "coordinan con el CNM y el Consejo Nacional de la Magistratura.\n"
        "La CONASEV y la Comisión Nacional Supervisora de Empresas y Valores informan al PROMUDEH, al MIMDES y al "
        "Ministerio de la Mujer y Desarrollo Social.\n"
        "El CONAM, el Consejo Nacional del Ambiente, el CONSUCODE, el INRENA, el PRONAA y los CTARs, así como el Consejo "
        "Transitorio de Administración Regional.\n"
        "El ex OSCE y el antiguo CONSUCODE quedan extinguidos; el osce en minúsculas no cuenta.\n"
        "Artículo 2.- Vigencia\nRige desde el día siguiente.\n"
    ),
    "arithmetic": (
        "Artículo 1.- Multas\n"
        "1.1. La multa no puede ser menor de 2 UIT ni mayor del 5 % del monto del contrato.\n"
        "1.2. En ningún caso la sanción será inferior a cinco (5) Unidades Impositivas Tributarias, y no podrá exceder el "
        "10 por ciento del valor del contrato, salvo contratos menores.\n\n"
        "Artículo 2.- Categorías\n"
        "Las empresas se clasifican según sus ventas anuales: de S/ 0 a S/ 10,000: categoría A; de S/ 10,000 a 50 mil "
        "soles: categoría B; más de 50 mil soles: categoría C.\n"
        "Los tramos de usuarios son: de 1.000 a 5.000 usuarios, entre 5.000 y 20.000 usuarios, y más de 20.000 usuarios.\n\n"
        "Artículo 3.- Plazos\n"
        "El periodo de 2020 a 2025 se evalúa entre 5 y 10 días; la multa hasta 3 UIT y menos de 2 UIT.\n"
    ),
    "risk": (
        "PROYECTO DE LEY N.° 00999-2026-2031-CR\n\nFÓRMULA LEGAL\n\nEL CONGRESO DE LA REPÚBLICA\nHa dado la Ley siguiente:\n\n"
        "Artículo 1.- Plazas\n"
        "Autorízase la creación de nuevas plazas y una bonificación especial para el personal. Exonérase a las entidades "
        "de las restricciones previstas en la Ley de Presupuesto del Sector Público para el Año Fiscal 2027.\n\n"
        "Artículo 2.- Contratos\n"
        "Los contratos vigentes se adecúan a la presente ley en un plazo de noventa días. Asimismo, modifícanse los "
        "términos de los contratos suscritos con el Estado.\n\n"
        "Artículo 3.- Financiamiento\n"
        "La implementación se financia sin demandar recursos adicionales al Tesoro Público. Constituye iniciativa de gasto "
        "del Poder Ejecutivo.\n\n"
        "EXPOSICIÓN DE MOTIVOS\n"
        "La iniciativa de gasto se sustenta en el artículo 79 de la Constitución y el artículo 300 de la Constitución.\n"
    ),
    "unicode": (
        "LEY DE PRUEBA\n"
        "**Artículo 1.** Objeto\n"
        "Se aplica el artículo IV del Título Preliminar\u2074 del Código Civil y la Ley N.° 30225\u00b9 y la Ley\u00a030225 y "
        "el artículo 2\u00b2 de la Constitución y el artículo 3 de la Constitución\ufeffPolítica.\n"
        "## Artículo 2: Alcance\n"
        "Según el art. 7-A de la Constitución y el Art. 14-A de la Constitución, y los arts. 1, 2 y 3 de la Constitución.\n"
        "ARTÍCULO TERCERO.- Remisión\n"
        "El artículo 4 de la presente ley y el artículo único.\n"
        "Artículo 3°.- Duplicado ordinal\n"
        "> Artículo 4 Texto en blockquote con «cita» y “otra”.\n"
        "“Artículo 10.- Texto modificado entre comillas”\n"
        "Artículo 5 bis.- Incorporación\n"
        "Artículo único.- Final\n"
        "Superíndice \u00b9\u00b2\u00b3 y fracción \u00bd junto a OSCE\u00bd y CNM\u00b2.\n"
    ),
    "no_articles": "Texto sin artículos que menciona la Ley 30225 y el CONSUCODE (sin cerrar.",
}

# What web/lint.js reports for each fixture: (critical, warnings, live, unverifiable) and the sorted kinds.
FIXTURE_EXPECT: dict[str, tuple[tuple[int, int, int, int], list[str]]] = {
    "repealed": ((6, 0, 0, 0), ["repealedLaw"] * 4 + ["repealedLawRef"] * 2),
    "citations": ((9, 6, 4, 2), ["brokenSelfRef", "dubiousSelfRef", "duplicateArt", "liveRef", "liveRef", "liveRef", "liveSelf",
                                 "missingArt", "missingArt", "missingArt", "repealedArt", "repealedLaw", "repealedLaw",
                                 "repealedLawRef", "skippedArt", "unbalancedParen", "unbalancedParen", "unbalancedQuote",
                                 "unregisteredArt"]),
    "agencies": ((0, 17, 0, 0), ["staleAgency"] * 17),
    "arithmetic": ((4, 0, 0, 0), ["impossibleRange", "impossibleRange", "overlappingBrackets", "overlappingBrackets"]),
    "risk": ((1, 5, 1, 0), ["contractModification", "contractModification", "liveRef", "missingArt", "spendingInitiative",
                            "spendingInitiative", "spendingInitiative"]),
    "unicode": ((3, 2, 6, 0), ["duplicateArt", "liveRef", "liveRef", "liveRef", "liveRef", "liveRef", "liveSelf", "repealedLaw",
                               "repealedLaw", "staleAgency", "staleAgency"]),
    "no_articles": ((1, 2, 0, 0), ["repealedLaw", "staleAgency", "unbalancedParen"]),
}


def clean_env(extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in CLEAN_ENV}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra or {})
    return env


def run(*args: str, stdin: bytes | None = None, env: dict | None = None, cwd: Path | None = None,
        script: Path = LINT, pre: tuple[str, ...] = ()) -> tuple[int, str, str]:
    p = subprocess.run([sys.executable, "-B", *pre, str(script), *args], input=stdin if stdin is not None else b"",
                       capture_output=True, env=clean_env(env), cwd=cwd or ROOT, timeout=120)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


def run_json(*args: str, **kw) -> tuple[int, dict, str]:
    code, out, err = run(*args, **kw)
    try:
        return code, json.loads(out), err
    except json.JSONDecodeError as exc:
        raise AssertionError(f"stdout is not JSON for {args}: {exc}\nstdout={out[:400]!r}\nstderr={err[:400]!r}") from exc


def load_engine():
    spec = importlib.util.spec_from_file_location("leyes_pe_lint_under_test", LINT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AUDIT_BOOT = r"""
import os, sys, runpy
FORBIDDEN = ("/data/parsed", "/data/raw", "/catalog/")
WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
NET = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.__new__", "urllib.Request",
       "http.client.connect", "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn"}
def hook(event, args):
    if event == "open":
        path = os.path.abspath(os.fsdecode(args[0])) if isinstance(args[0], (str, bytes, os.PathLike)) else ""
        if any(f in path.replace(os.sep, "/") for f in FORBIDDEN):
            raise RuntimeError(f"forbidden read: {path}")
        mode, flags = (args[1] if len(args) > 1 else None), (args[2] if len(args) > 2 else 0)
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (mode is None and isinstance(flags, int) and flags & WRITE):
            raise RuntimeError(f"forbidden write: {path}")
    elif event in NET:
        raise RuntimeError(f"forbidden call: {event}")
sys.addaudithook(hook)
script = sys.argv[1]
sys.argv = [script, *sys.argv[2:]]
runpy.run_path(script, run_name="__main__")
"""


def run_audited(script: Path, *args: str, cwd: Path, stdin: bytes | None = None) -> tuple[int, str, str]:
    p = subprocess.run([sys.executable, "-B", "-c", AUDIT_BOOT, str(script), *args], input=stdin if stdin is not None else b"",
                       capture_output=True, env=clean_env(), cwd=cwd, timeout=120)
    return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")


ORACLE_JS = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
const tok = "(() => {";
const s = src.indexOf(tok) + tok.length;
const e = src.indexOf("/* ui */");
if (s < tok.length || e < 0) { console.error("cannot locate the engine block in web/lint.js"); process.exit(3); }
const stub = "const document = { getElementById: () => ({}), documentElement: {}, querySelector: () => null, querySelectorAll: () => [] };\nconst matchMedia = () => ({ matches: false, addEventListener() {} });\n";
const eng = new Function(stub + src.slice(s, e) + "\nreturn { applyIndex, lint };")();
if (!eng.applyIndex(JSON.parse(fs.readFileSync(process.argv[3], "utf8")), "full")) process.exit(4);
const docs = JSON.parse(fs.readFileSync(0, "utf8"));
const out = {};
for (const [id, text] of Object.entries(docs)) {
  const r = eng.lint(text);
  out[id] = {
    counts: r.counts, citations: r.citations, outside: r.outside, articles: r.doc.billHeads.length, excerpt: r.doc.excerpt,
    unverifiable: r.unverifiable.map((u) => [u.label, u.start, u.end]),
    findings: r.findings.map((f) => ({ id: f.id, check: f.check, sev: f.sev, kind: f.kind, start: f.start, end: f.end, occ: f.occ,
      cat: f.cat, badge: f.badge, title: f.title, explain: f.explain, fix: f.fix, spans: f.spans, links: f.links })),
  };
}
process.stdout.write(JSON.stringify(out));
"""

ORACLE_KEYS = ("id", "check", "sev", "kind", "start", "end", "occ", "cat", "badge", "title", "explain", "fix", "spans", "links")


def py_summary(engine, index, text: str) -> dict:
    r = engine.lint(text, index)
    return {
        "counts": r["counts"], "citations": r["citations"], "outside": r["outside"],
        "articles": len(r["doc"]["bill_heads"]), "excerpt": r["doc"]["excerpt"],
        "unverifiable": [[u["label"], u["start"], u["end"]] for u in r["unverifiable"]],
        "findings": [{k: ([list(x) for x in f[k]] if k == "spans" else f[k]) for k in ORACLE_KEYS} for f in r["findings"]],
    }


class EngineParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = load_engine()
        cls.index = cls.engine.load_index()

    def test_presets_match_pinned_table(self):
        self.assertEqual(sorted(p["id"] for p in self.index.presets), sorted(PRESETS))
        for pid, want in PRESETS.items():
            with self.subTest(preset=pid):
                code, env, err = run_json("lint", "--preset", pid, "--json")
                s = env["summary"]
                self.assertEqual((s["critical"], s["warnings"], s["live_citations"], s["unverifiable"]), want["counts"])
                self.assertEqual((s["articles_detected"], s["citations"]), (want["articles"], want["citations"]))
                got = sorted([(f["kind"], f["severity"], f["start"], f["end"]) for f in env["findings"]]
                             + [(c["kind"], "ok", c["start"], c["end"]) for c in env["live_citations"]])
                self.assertEqual(got, sorted(want["findings"]))
                self.assertEqual([u["label"] for u in env["unverifiable"]], want["unverifiable"])
                self.assertEqual(code, 2 if want["counts"][0] else 0)
                self.assertEqual(env["ok"], code == 0)
                self.assertEqual(err, "", "no stderr output on a successful piped run")

    def test_fixtures_match_pinned_table(self):
        self.assertEqual(sorted(FIXTURE_EXPECT), sorted(FIXTURES))
        for name, (counts, kinds) in FIXTURE_EXPECT.items():
            with self.subTest(fixture=name):
                r = self.engine.lint(FIXTURES[name], self.index)
                c = r["counts"]
                self.assertEqual((c["alta"], c["media"], c["ok"], len(r["unverifiable"])), counts)
                self.assertEqual(sorted(f["kind"] for f in r["findings"]), kinds)

    def test_fixtures_cover_every_family(self):
        kinds = set()
        for text in FIXTURES.values():
            kinds |= {f["kind"] for f in self.engine.lint(text, self.index)["findings"]}
        for name in ("missingArt", "repealedArt", "repealedLawRef", "unregisteredArt", "repealedLaw", "staleAgency",
                     "duplicateArt", "skippedArt", "brokenSelfRef", "dubiousSelfRef", "unbalancedParen", "unbalancedQuote",
                     "impossibleRange", "overlappingBrackets", "spendingInitiative", "contractModification", "liveRef", "liveSelf"):
            self.assertIn(name, kinds)

    def test_all_repealed_decrees_and_ten_agencies(self):
        r = self.engine.lint(FIXTURES["repealed"], self.index)
        rep = {f["law_id"] for f in r["findings"] if f["kind"] == "repealedLaw"}
        self.assertEqual(rep, {"LEY-30225", "DS-082-2019-EF", "DS-004-2019-JUS", "LEY-28237"})
        refs = {(f["law_id"], f["article"]) for f in r["findings"] if f["kind"] == "repealedLawRef"}
        self.assertEqual(refs, {("LEY-30225", "5"), ("DS-004-2019-JUS", "10")})
        quotes = [r["text"][f["start"]:f["end"]] for f in r["findings"]]
        self.assertFalse(any("derogada por" in q for q in quotes))
        a = self.engine.lint(FIXTURES["agencies"], self.index)
        olds = {ag["old"] for ag in self.index.agencies}
        self.assertEqual(len(olds), 10)
        hits = {f["title"] for f in a["findings"] if f["kind"] == "staleAgency"}
        self.assertEqual(len(hits), 17)
        self.assertFalse(any("osce" in t for t in hits), "lowercase acronyms are ignored")
        self.assertEqual(sum(1 for t in hits if "«OSCE»" in t), 1, "ex OSCE is historical, not flagged")

    def test_partial_law_is_unverifiable_not_critical(self):
        r = self.engine.lint(FIXTURES["citations"], self.index)
        labels = [u["label"] for u in r["unverifiable"]]
        self.assertIn("art. 307-A del Código Penal", labels)
        self.assertIn("art. 999 del Código Penal", labels)
        self.assertFalse(any(f["law_id"] == "DL-635" and f["sev"] == "alta" for f in r["findings"]))

    def test_live_js_oracle(self):
        node = shutil.which("node")
        if not node or not (WEB / "lint.js").is_file():
            self.skipTest("node or web/lint.js not available; the pinned table above still ran")
        docs = {f"preset:{p['id']}": p["text"] for p in self.index.presets}
        docs.update({f"fixture:{k}": v for k, v in FIXTURES.items()})
        with tempfile.TemporaryDirectory() as tmp:
            js = Path(tmp) / "oracle.cjs"
            js.write_text(ORACLE_JS, encoding="utf-8")
            p = subprocess.run([node, str(js), str(WEB / "lint.js"), str(WEB / "lint-index.json")],
                               input=json.dumps(docs).encode("utf-8"), capture_output=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
        oracle = json.loads(p.stdout)
        for name, text in docs.items():
            with self.subTest(doc=name):
                self.assertEqual(py_summary(self.engine, self.index, text), oracle[name])


class Isolation(unittest.TestCase):
    def test_fresh_clone_without_data_or_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "leyes-pe"
            (clone / "py" / "tc").mkdir(parents=True)
            (clone / "web").mkdir()
            shutil.copy2(LINT, clone / "py" / "lint.py")
            shutil.copy2(ROOT / "py" / "tc" / "cli_cmd.py", clone / "py" / "tc" / "cli_cmd.py")
            for name in ("lint-index.json", "congreso.json", "tc.json"):
                shutil.copy2(WEB / name, clone / "web" / name)
            script = clone / "py" / "lint.py"
            for pid, want in PRESETS.items():
                code, out, err = run_audited(script, "lint", "--preset", pid, "--json", cwd=Path(tmp))
                self.assertEqual(code, 2 if want["counts"][0] else 0, err)
                env = json.loads(out)
                self.assertEqual(env["index"]["origin"], "repo")
                self.assertTrue(env["index"]["path"].startswith(str(clone.resolve())) or env["index"]["path"].startswith(str(clone)))
            for args, want_code in ((("ref", "DS-006-2026-JUS", "252"), 2), (("congreso", "--pl", "40"), 0), (("tc", "00026-2021-PI"), 0), (("schema",), 0)):
                code, out, err = run_audited(script, *args, "--json", cwd=Path(tmp))
                self.assertEqual(code, want_code, err)
                json.loads(out)

    def test_real_checkout_never_touches_data_parsed(self):
        code, out, err = run_audited(LINT, "lint", "--preset", "ley-32069", "--json", cwd=ROOT)
        self.assertEqual(code, 2, err)
        self.assertEqual(json.loads(out)["summary"]["critical"], 6)
        code, out, err = run_audited(LINT, "lint", "-", "--json", cwd=ROOT, stdin=FIXTURES["citations"].encode("utf-8"))
        self.assertEqual(code, 2, err)

    def test_packaged_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "site" / "leyes_pe"
            (pkg / "data").mkdir(parents=True)
            for name in ("__init__.py", "cli.py"):
                shutil.copy2(ROOT / "leyes_pe" / name, pkg / name)
            shutil.copy2(LINT, pkg / "_lint.py")
            shutil.copy2(ROOT / "py" / "tc" / "cli_cmd.py", pkg / "_tc_cli.py")
            for name in ("lint-index.json", "congreso.json", "tc.json"):
                shutil.copy2(WEB / name, pkg / "data" / name)
            boot = ("import sys; sys.path.insert(0, sys.argv[1]); from leyes_pe.cli import main; "
                    "raise SystemExit(main(sys.argv[2:]))")
            p = subprocess.run([sys.executable, "-B", "-I", "-c", boot, str(pkg.parent), "lint", "--preset", "ley-32069", "--json"],
                               capture_output=True, cwd=tmp, env=clean_env(), timeout=120)
            self.assertEqual(p.returncode, 2, p.stderr.decode())
            env = json.loads(p.stdout)
            self.assertEqual(env["index"]["origin"], "package")
            self.assertEqual(env["summary"]["critical"], 6)
            p_tc = subprocess.run([sys.executable, "-B", "-I", "-c", boot, str(pkg.parent), "tc", "00026-2021-PI", "--json"],
                                  capture_output=True, cwd=tmp, env=clean_env(), timeout=60)
            self.assertEqual(p_tc.returncode, 0, p_tc.stderr.decode())
            self.assertEqual(json.loads(p_tc.stdout)["rulings"][0]["id"], "00026-2021-PI")
            p = subprocess.run([sys.executable, "-B", "-I", "-c",
                                "import sys; sys.path.insert(0, sys.argv[1]); import leyes_pe; print(leyes_pe.__version__)", str(pkg.parent)],
                               capture_output=True, cwd=tmp, env=clean_env(), timeout=60)
            self.assertEqual(p.stdout.decode().strip(), "0.4.0")

    def test_data_dir_override_is_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, env, err = run_json("lint", "--preset", "limpio", env={"LEYES_PE_DATA_DIR": tmp})
            self.assertEqual(code, 3)
            self.assertEqual(env["error"]["code"], "DATA_NOT_FOUND")


class RefCommand(unittest.TestCase):
    CASES = [
        (("ref", "DS-006-2026-JUS", "252"), 2, "missing", "DS-006-2026-JUS", "252"),
        (("ref", "DL-295", "580"), 2, "repealed", "DL-295", "580"),
        (("ref", "CON-1993", "206"), 0, "in_force", "CON-1993", "206"),
        (("ref", "CON-1993", "285"), 2, "missing", "CON-1993", "285"),
        (("ref", "DL-295", "TP-I"), 0, "in_force", "DL-295", "TP-I"),
        (("ref", "DL-635", "307-A"), 0, "unverifiable", "DL-635", "307-A"),
        (("cite", "DS-006-2026-JUS", "252"), 2, "missing", "DS-006-2026-JUS", "252"),
        (("ref", "LPAG", "Art. 252"), 2, "missing", "DS-006-2026-JUS", "252"),
        (("ref", "TUO LPAG 2026", "1"), 0, "in_force", "DS-006-2026-JUS", "1"),
        (("ref", "Código Civil", "TP-I"), 0, "in_force", "DL-295", "TP-I"),
        (("ref", "Ley 32069", "89"), 0, "in_force", "LEY-32069", "89"),
        (("ref", "Constitución", "7-A"), 0, "in_force", "CON-1993", "7-A"),
        (("ref", "Ley N.° 27444", "1"), 0, "in_force", "DS-006-2026-JUS", "1"),
        (("ref", "LEY-30225", "5"), 2, "repealed", "LEY-30225", "5"),
        (("ref", "Ley 28237", "1"), 2, "repealed", "LEY-28237", "1"),
        (("ref", "DL-295", "IV del Título Preliminar"), 0, "in_force", "DL-295", "TP-IV"),
        (("ref", "CON-1993", "90-A"), 2, "repealed", "CON-1993", "90-A"),
    ]

    def test_cases(self):
        for args, want_code, status, law_id, article in self.CASES:
            with self.subTest(args=args):
                code, env, _ = run_json(*args)
                self.assertEqual(code, want_code)
                self.assertEqual((env["status"], env["law_id"], env["article"]), (status, law_id, article))
                self.assertEqual(env["ok"], code == 0)
                for key in ("title", "spij_id", "spij_url", "max_num", "index_complete", "nextSteps", "explanation"):
                    self.assertIn(key, env)

    def test_details(self):
        _, env, _ = run_json("ref", "DS-006-2026-JUS", "252")
        self.assertEqual((env["max_num"], env["index_complete"], env["spij_id"]), (244, True, "H1437910"))
        self.assertEqual(env["spij_url"], "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/H1437910")
        _, env, _ = run_json("ref", "CON-1993", "285")
        self.assertIn("1979", env["explanation"])
        _, env, _ = run_json("ref", "DL-635", "307-A")
        self.assertFalse(env["index_complete"])
        _, env, _ = run_json("ref", "LEY-30225", "5")
        self.assertIn("leyes-pe ref LEY-32069 5", env["nextSteps"])

    def test_errors(self):
        for args, err_code in ((("ref", "LEY-99999", "1"), "UNKNOWN_LAW"), (("ref", "CON-1993", "abc"), "INVALID_ARTICLE"),
                               (("ref", "CON-1993"), "USAGE")):
            with self.subTest(args=args):
                code, env, err = run_json(*args)
                self.assertEqual(code, 1)
                self.assertFalse(env["ok"])
                self.assertEqual(env["error"]["code"], err_code)
                self.assertIn(err_code, err)
                for step in env["nextSteps"]:
                    self.assertNotIn("<", step, "next steps must be runnable as printed")


class CongresoCommand(unittest.TestCase):
    def test_filters(self):
        for args, n in ((("--pl", "00040-2026-2031-S"), 6), (("--pl", "40"), 6), (("--ley", "CON-1993"), 7),
                        (("--ley", "Constitución"), 7), (("--sev", "alta"), 10), (("--sev", "media"), 7),
                        (("--cat", "tecnica_legislativa"), 6), ((), 17)):
            with self.subTest(args=args):
                code, env, _ = run_json("congreso", *args)
                self.assertEqual(code, 0)
                self.assertEqual(env["summary"]["findings"], n)
                self.assertEqual(env["summary"]["clean_bills"], 9)
                self.assertEqual(env["summary"]["scanned"], 102)
        _, env, _ = run_json("congreso", "--sev", "alta")
        self.assertTrue(all(f["severity"] == "alta" for f in env["findings"]))

    def test_theorem_links_and_quotes(self):
        _, env, _ = run_json("congreso", "--pl", "00721-2026-2031-CD")
        f = next(x for x in env["findings"] if x["id"] == "PL_00721_2")
        self.assertEqual([t["url"].rsplit("#", 1)[1] for t in f["theorems"]], ["L52", "L58", "L64"])
        self.assertTrue(f["sides"][0]["quote"] and f["law_quote"])
        self.assertTrue(f["sides"][0]["spley_url"].startswith("https://wb2server.congreso.gob.pe/"))
        self.assertTrue(f["law"]["spij_url"].startswith("https://spij.minjus.gob.pe/"))
        self.assertIn("leyes-pe lint --preset pl-00721", env["nextSteps"])

    def test_issue_lifecycle_passthrough(self):
        _, env, _ = run_json("congreso")
        nos = [f["issue"]["no"] for f in env["findings"]]
        self.assertEqual(sorted(nos), list(range(1, 18)))
        for f in env["findings"]:
            self.assertEqual(f["n"], f"{f['issue']['no']:02d}")
            self.assertIn(f["issue"]["state"], ("abierto", "cambio_texto_revisar", "aprobado_con_error", "archivado",
                                                "corregido_verificado"))
            self.assertTrue(f["issue"]["label"] and f["issue"]["since"])
            self.assertIsNone(f["issue"]["history"][0]["from"])
        f = next(x for x in env["findings"] if x["id"] == "PL_00721_2")
        self.assertEqual((f["issue"]["no"], f["issue"]["state"], f["issue"]["label"]), (10, "abierto", "Abierto"))
        code, out, _ = run("congreso", "--pl", "00721-2026-2031-CD", "--human")
        self.assertEqual(code, 0)
        self.assertIn("#10 · Abierto · PL_00721_2", out)

    def test_clean_and_unscanned_bills(self):
        _, env, _ = run_json("congreso", "--pl", "00559-2026-2031-CD")
        self.assertEqual([b["review"] for b in env["bills"]], ["clean"])
        _, env, _ = run_json("congreso", "--pl", "01155-2026-2031-CD")
        self.assertEqual(env["bills"], [])
        self.assertTrue(env["notes"])

    def test_errors(self):
        for args, err_code in ((("--sev", "baja"), "USAGE"), (("--cat", "nope"), "INVALID_CATEGORY"),
                               (("--pl", "abc"), "INVALID_PL"), (("--ley", "NOPE-1"), "UNKNOWN_LAW")):
            with self.subTest(args=args):
                code, env, _ = run_json("congreso", *args)
                self.assertEqual((code, env["error"]["code"]), (1, err_code))


class SchemaCommand(unittest.TestCase):
    def test_schema(self):
        code, env, err = run_json("schema")
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual((env["schema_version"], env["cli_version"], env["read_only"]), ("1.0", "0.4.0", True))
        for cmd in ("lint", "ref", "congreso", "tc", "schema"):
            self.assertIn(cmd, env["commands"])
        self.assertEqual(set(env["exit_codes"]), {"0", "1", "2", "3"})
        code, out, _ = run("schema", "--human")
        json.loads(out)


class TcCommand(unittest.TestCase):
    def test_tc_lookup_and_ref_enrichment(self):
        code, env, err = run_json("tc", "26-2021-PI/TC")
        self.assertEqual(code, 0, err)
        self.assertEqual(env["rulings"][0]["id"], "00026-2021-PI")
        code, env, err = run_json("tc", "--ley", "LEY-27785", "--art", "46")
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(len(env["rulings"]), 2)
        code, env, _ = run_json("tc", "99999-2025-PI")
        self.assertEqual(code, 1)
        self.assertEqual(env["error"]["code"], "TC_NOT_IN_CATALOG")
        code, env, err = run_json("ref", "LEY-27785", "46")
        self.assertEqual(code, 0, err)
        self.assertGreaterEqual(len(env.get("tc") or []), 2)
        # Regression (Sol P1): citing Const. art. 206 must produce ZERO TC expulsion findings!
        code, env, err = run_json("lint", "-", stdin=b"Articulo 1.- Reforma\nConforme al articulo 206 de la Constitucion Politica del Peru.\n")
        self.assertEqual(code, 0, err)
        self.assertEqual([f for f in env["findings"] if f["check"] == 7], [])
        # Regression (Sol P6): full-width Unicode digits do not diverge between CLI and web/lint.js
        uni = "Articulo 1.- Cita\nConforme a la STC \uff10\uff13\uff17\uff14\uff11-\uff12\uff10\uff10\uff14-PA/TC.\n".encode("utf-8")
        code, env, err = run_json("lint", "-", stdin=uni)
        self.assertEqual(code, 0, err)
        self.assertEqual([f for f in env["findings"] if f["check"] == 7], [])


class Streams(unittest.TestCase):
    def test_piped_output_is_json_without_ansi(self):
        for args in (("lint", "--preset", "ley-32069"), ("ref", "CON-1993", "2"), ("congreso",), ("schema",)):
            with self.subTest(args=args):
                _, out, err = run(*args, env={"FORCE_COLOR": "1"})
                json.loads(out)
                self.assertIsNone(ANSI.search(out))
                self.assertEqual(err, "")

    def test_human_mode_color_rules(self):
        args = ("lint", "--preset", "ley-32069", "--human")
        _, plain, _ = run(*args, env={"COLUMNS": "100"})
        _, forced, _ = run(*args, env={"COLUMNS": "100", "FORCE_COLOR": "1"})
        _, nocolor, _ = run(*args, env={"COLUMNS": "100", "FORCE_COLOR": "1", "NO_COLOR": "1"})
        self.assertIsNone(ANSI.search(plain))
        self.assertIsNotNone(ANSI.search(forced))
        self.assertIsNone(ANSI.search(nocolor))
        strip = re.sub(r"\x1b\[[0-9;]*m", "", forced)
        self.assertEqual(re.sub(r"\d+\.\d ms", "", strip), re.sub(r"\d+\.\d ms", "", plain))
        self.assertEqual(re.sub(r"\d+\.\d ms", "", nocolor), re.sub(r"\d+\.\d ms", "", plain))
        for extra in ((), ("congreso", "--pl", "00040-2026-2031-S", "--human"), ("congreso", "--human"),
                      ("ref", "CON-1993", "285", "--human")):
            _, out, _ = run(*(extra or args), env={"COLUMNS": "100", "FORCE_COLOR": "1"})
            for ln in out.splitlines():
                visible = re.sub(r"\x1b\[[0-9;]*m", "", ln)
                self.assertTrue(len(visible) <= 100 or "↗" in visible, f"{extra}: {visible!r}")

    def test_input_errors_exit_1(self):
        cases = [
            ((("lint", "-"), b""), "EMPTY_INPUT"),
            ((("lint", "-"), b"   \n\t "), "EMPTY_INPUT"),
            ((("lint", "-"), b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"), "BINARY_INPUT"),
            ((("lint", "-"), "Artículo 1.- café".encode("latin-1")), "NOT_UTF8"),
            ((("lint", "/nonexistent/proyecto.txt"), None), "FILE_NOT_FOUND"),
            ((("lint", str(ROOT / "py")), None), "NOT_A_FILE"),
            ((("lint",), None), "MISSING_INPUT"),
            ((("lint", "--preset", "nope"), None), "UNKNOWN_PRESET"),
            ((("lint", "--preset", "limpio", "x.txt"), None), "USAGE"),
            ((("lint", "--bogus"), None), "USAGE"),
            ((("--spij-id", "H1379381"), None), "SPIJ_LIVE_REMOVED"),
            ((("--json", "--human", "schema"), None), "USAGE"),
            (((), None), "MISSING_COMMAND"),
            ((("frobnicate",), None), "USAGE"),
        ]
        for (args, stdin), err_code in cases:
            with self.subTest(args=args, err=err_code):
                code, out, err = run(*args, stdin=stdin)
                if err_code == "USAGE" and "--human" in args:
                    self.assertEqual(code, 1)
                    continue
                self.assertEqual(code, 1, out)
                env = json.loads(out)
                self.assertFalse(env["ok"])
                self.assertEqual(env["error"]["code"], err_code)
                self.assertTrue(env["error"]["message"])
                self.assertIn(f"error[{err_code}]", err)
                self.assertIsNone(ANSI.search(out + err))

    def test_too_large_input(self):
        code, env, _ = run_json("lint", "-", stdin=b"a" * (2 * 1024 * 1024 + 10))
        self.assertEqual((code, env["error"]["code"]), (1, "INPUT_TOO_LARGE"))

    def test_human_errors_go_to_stderr_only(self):
        code, out, err = run("ref", "LEY-99999", "1", "--human")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("UNKNOWN_LAW", err)

    def test_strict_gate_and_legacy_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agencias.md"
            path.write_text(FIXTURES["agencies"], encoding="utf-8")
            code, env, _ = run_json("lint", str(path))
            self.assertEqual((code, env["summary"]["critical"], env["summary"]["warnings"]), (0, 0, 17))
            code, env, _ = run_json("lint", str(path), "--strict")
            self.assertEqual((code, env["ok"]), (2, False))
            code, env, _ = run_json("--file", str(path), "--json")
            self.assertEqual((code, env["summary"]["warnings"], env["source"]["kind"]), (0, 17, "file"))
            code, out, _ = run("--file", str(path), "--human")
            self.assertIn("WARNINGS", out)
            crlf = Path(tmp) / "crlf.txt"
            crlf.write_bytes(b"\xef\xbb\xbf" + FIXTURES["repealed"].replace("\n", "\r\n").encode("utf-8"))
            _, a, _ = run_json("lint", str(crlf))
            _, b, _ = run_json("lint", "-", stdin=FIXTURES["repealed"].encode("utf-8"))
            self.assertEqual([(f["kind"], f["start"]) for f in a["findings"]], [(f["kind"], f["start"]) for f in b["findings"]])
            code, env, _ = run_json("--stdin", stdin=FIXTURES["repealed"].encode("utf-8"))
            self.assertEqual(code, 2)

    def test_next_steps_are_runnable(self):
        for args in (("lint", "--preset", "pl-00040"), ("lint", "--preset", "limpio"), ("ref", "DL-635", "307-A"), ("congreso", "--pl", "40")):
            with self.subTest(args=args):
                _, env, _ = run_json(*args)
                self.assertTrue(env["nextSteps"])
                for step in env["nextSteps"]:
                    self.assertTrue(step.startswith("leyes-pe "))
                    self.assertNotIn("<", step)
                    code, _, _ = run(*step.split()[1:], "--json")
                    self.assertIn(code, (0, 2), step)


class StaticContract(unittest.TestCase):
    OWNED = ("py/lint.py", "py/test_lint_cli.py", "leyes_pe/__init__.py", "leyes_pe/cli.py", "pyproject.toml",
             "skills/leyes-pe/SKILL.md", ".github/workflows/verify.yml")

    def test_stdlib_only_and_no_network_or_credentials(self):
        src = LINT.read_text(encoding="utf-8")
        mods = set()
        for node in ast.walk(ast.parse(src)):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                mods.add(node.module.split(".")[0])
        self.assertTrue(mods <= set(sys.stdlib_module_names) | {"__future__"}, mods)
        self.assertFalse(mods & {"urllib", "http", "socket", "ssl", "subprocess", "requests"}, mods)
        for banned in ("spijext", "password", "authenticate", "data/parsed", "catalog/pilot"):
            self.assertNotIn(banned, src)

    def test_pyproject(self):
        cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(cfg["project"]["scripts"]["leyes-pe"], "leyes_pe.cli:main")
        self.assertEqual(cfg["project"]["requires-python"], ">=3.11")
        self.assertEqual(cfg["project"].get("dependencies", []), [])
        inc = cfg["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
        self.assertEqual(inc, {
            "py/lint.py": "leyes_pe/_lint.py",
            "py/tc/cli_cmd.py": "leyes_pe/_tc_cli.py",
            "web/lint-index.json": "leyes_pe/data/lint-index.json",
            "web/congreso.json": "leyes_pe/data/congreso.json",
            "web/tc.json": "leyes_pe/data/tc.json",
        })
        self.assertIn('__version__ = "0.4.0"', LINT.read_text(encoding="utf-8"))

    def test_skill_frontmatter(self):
        text = (ROOT / "skills" / "leyes-pe" / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        self.assertIsNotNone(m)
        fields = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line and not line.startswith(" "))
        self.assertEqual(fields["name"].strip(), "leyes-pe")
        self.assertGreater(len(fields["description"].strip()), 40)
        for cmd in ("leyes-pe lint", "leyes-pe ref", "leyes-pe congreso", "leyes-pe schema"):
            self.assertIn(cmd, text)

    def test_no_em_dashes_in_owned_files(self):
        for rel in self.OWNED:
            path = ROOT / rel
            if path.exists():
                self.assertNotIn("\u2014", path.read_text(encoding="utf-8"), rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
