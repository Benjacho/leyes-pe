#!/usr/bin/env python3
"""Contract tests for /vault, /ontologia.md, /lexicon.md and /md/**/*.md.

Runs cleanly both with and without `data/parsed/` so CI always enforces every invariant.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py"))
import vault_web as vw  # noqa: E402

WEB = ROOT / "web"
MD_DIR = WEB / "md"
INDEX_PATH = WEB / "vault-index.json"
SLUG_RE = re.compile(r"^[a-z0-9._-]+(?:/[a-z0-9._-]+)*$")
MD_LINK_RE = re.compile(r"\]\(/md/([a-z0-9._/-]+)\.md(?:#([a-z0-9-]+))?\)")


class TestSlugsAndLexicon(unittest.TestCase):
    def test_slug_rules_and_heading_parity(self) -> None:
        self.assertEqual(vw.vault_rel_to_web_slug("00 Inicio.md"), "index")
        self.assertEqual(vw.vault_rel_to_web_slug("Ontologia.md"), "ontologia")
        self.assertEqual(vw.vault_rel_to_web_slug("Lexicon.md"), "lexicon")
        self.assertEqual(vw.vault_rel_to_web_slug("Ramas/Regional y local.md"), "ramas/regional-y-local")
        self.assertEqual(vw.vault_rel_to_web_slug("Ramas/Contratación.md"), "ramas/contratacion")
        self.assertEqual(vw.vault_rel_to_web_slug("Normas/DL-295.md"), "normas/dl-295")
        self.assertEqual(
            vw.vault_rel_to_web_slug("Congreso/Choques/Choque 01 - PL_MAPE_4.md"),
            "congreso/choques/choque-01-pl_mape_4",
        )
        self.assertEqual(vw.heading_slug("Artículo 5 (2)"), "articulo-5-2")
        self.assertEqual(vw.heading_slug("Artículo 307-A"), "articulo-307-a")
        self.assertEqual(vw.heading_slug("Artículo TP-XV"), "articulo-tp-xv")

    def test_lexicon_validates_cleanly(self) -> None:
        errs = vw.validate_lexicon(check_parsed=True)
        self.assertEqual(errs, [], f"Lexicon errors: {errs}")


class TestProjectedWebVault(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw_idx = INDEX_PATH.read_bytes()
        cls.idx = json.loads(cls.raw_idx.decode("utf-8"))
        cls.notes = cls.idx["notes"]

    def test_index_budget_and_schema(self) -> None:
        self.assertLess(len(self.raw_idx), 100 * 1024, "vault-index.json exceeds 100 KB budget")
        self.assertEqual(self.idx["v"], 1)
        self.assertEqual(self.idx["notes_count"], len(self.notes))
        self.assertEqual(len(self.notes), 241)

    def test_slugs_injective_lowercase_ascii_and_files_exist(self) -> None:
        seen: set[str] = set()
        for n in self.notes:
            p = n["p"]
            self.assertRegex(p, SLUG_RE, p)
            self.assertNotIn(p, seen, f"duplicate slug {p}")
            seen.add(p)
            fp = MD_DIR / f"{p}.md"
            self.assertTrue(fp.is_file(), f"missing projected file {fp}")
            data = fp.read_bytes()
            self.assertEqual(len(data), n["b"], p)
            self.assertEqual(hashlib.sha256(data).hexdigest()[:12], n["h"], p)

    def test_zero_leftover_wikilinks_and_valid_edges(self) -> None:
        n_total = len(self.notes)
        valid_paths = {n["p"] for n in self.notes}
        for i, n in enumerate(self.notes):
            for ti, w in n["o"]:
                self.assertTrue(0 <= ti < n_total and ti != i, (n["p"], ti))
                self.assertGreaterEqual(w, 1)
            txt = (MD_DIR / f"{n['p']}.md").read_text(encoding="utf-8")
            self.assertNotIn("[[", txt, f"leftover [[ in {n['p']}.md")
            for m in MD_LINK_RE.finditer(txt):
                self.assertIn(m.group(1), valid_paths, f"dangling link {m.group(0)} in {n['p']}.md")

    def test_root_guides_and_vercel_markdown_headers(self) -> None:
        for name in ("ontologia.md", "lexicon.md"):
            p = WEB / name
            self.assertTrue(p.is_file(), f"missing web/{name}")
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("\u2013", txt, name)
            self.assertNotIn("\u2014", txt, name)
            self.assertNotIn("[[", txt, name)
        vercel = json.loads((WEB / "vercel.json").read_text(encoding="utf-8"))
        sources = {h["source"]: {x["key"]: x["value"] for x in h["headers"]} for h in vercel["headers"]}
        md_root = [v for k, v in sources.items() if "ontologia" in k and "lexicon" in k]
        self.assertTrue(md_root and md_root[0].get("Content-Type") == "text/markdown; charset=utf-8")
        self.assertEqual(sources.get("/md/(.*)", {}).get("Content-Type"), "text/markdown; charset=utf-8")

    def test_vault_js_never_uses_innerhtml_or_inline_style_attr(self) -> None:
        js = (WEB / "vault.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("outerHTML", js)
        self.assertNotIn("insertAdjacentHTML", js)
        self.assertNotIn('setAttribute("style"', js)


if __name__ == "__main__":
    unittest.main(verbosity=2)
