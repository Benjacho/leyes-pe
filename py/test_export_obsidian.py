#!/usr/bin/env python3
"""Tests for py/export_obsidian.py (Python stdlib only).

Run: python3 py/test_export_obsidian.py
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import export_obsidian as eo  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
VAULT = eo.VAULT_DIR
EM_DASH = "\u2014"
EN_DASH = "\u2013"
HEADING_RE = re.compile(r"^(#{1,6}) +(.*)$")
ARTICLE_RE = re.compile(r"^## Artículo (\S+?)(?: \((\d+)\))?$")
LINK_RE = re.compile(r"\[\[([^\]\|#]*)(?:#([^\]\|]*))?(?:\|([^\]]*))?\]\]")

_CACHE: dict = {}


def _build_once() -> dict:
    if not _CACHE:
        tmp = Path(tempfile.mkdtemp(prefix="leyes-obsidian-test-"))
        out = tmp / "vault.zip"
        stats = eo.build(out)
        with zipfile.ZipFile(out) as zf:
            files = {n[len(VAULT) + 1:]: zf.read(n) for n in zf.namelist() if not n.endswith("/")}
        _CACHE.update({"dir": tmp, "zip": out, "stats": stats, "files": files, "raw_zip": out.read_bytes()})
    return _CACHE


def vault_files() -> dict[str, bytes]:
    return _build_once()["files"]


def vault_texts() -> dict[str, str]:
    return {rel: data.decode("utf-8") for rel, data in vault_files().items() if rel.endswith(".md")}


def stats() -> dict:
    return _build_once()["stats"]


def sources() -> dict:
    if "ctx" not in _CACHE:
        _CACHE["ctx"] = eo.load_sources()
    return _CACHE["ctx"]


def parse_frontmatter(text: str) -> tuple[dict, str]:
    assert text.startswith("---\n"), "note does not start with frontmatter"
    end = text.index("\n---\n", 4)
    block = text[4:end]
    data: dict = {}
    for line in block.split("\n"):
        key, _, raw = line.partition(": ")
        assert key and raw, f"malformed frontmatter line: {line!r}"
        data[key] = json.loads(raw)
    return data, text[end + 5 :]


def headings(text: str) -> list[str]:
    return [m.group(2).strip() for m in (HEADING_RE.match(ln) for ln in text.split("\n")) if m]


def note_paths(prefix: str) -> list[str]:
    return sorted(rel for rel in vault_files() if rel.startswith(prefix) and rel.endswith(".md"))


class TestZipShape(unittest.TestCase):
    def test_expected_file_count(self):
        self.assertEqual(len(vault_files()), eo.EXPECTED["files"])
        self.assertLessEqual(len(vault_files()), eo.EXPECTED["max_files"])

    def test_required_top_level_files(self):
        files = vault_files()
        for rel in ("README.md", "00 Inicio.md", "Ontologia.md", "Lexicon.md", "TC/Precedentes.md", "vault-manifest.json"):
            self.assertIn(rel, files)
        for rel in (".obsidian/app.json", ".obsidian/core-plugins.json", ".obsidian/graph.json"):
            self.assertIn(rel, files)
        self.assertNotIn(".obsidian/workspace.json", files)

    def test_folder_inventory(self):
        self.assertEqual(len(note_paths("Normas/")), 85)
        self.assertEqual(len(note_paths("Hallazgos/")), 93)
        self.assertEqual(len(note_paths("Ramas/")), 15)
        self.assertEqual(len(note_paths("Congreso/Choques/")), 17)
        self.assertEqual(len(note_paths("Congreso/Proyectos/")), 16)
        self.assertEqual(len(note_paths("TC/")), eo.EXPECTED["tc_notes"])

    def test_zip_entries_are_sorted_and_normalized(self):
        with zipfile.ZipFile(_build_once()["zip"]) as zf:
            names = zf.namelist()
            self.assertEqual(names, sorted(names))
            for info in zf.infolist():
                self.assertEqual(info.date_time, eo.ZIP_DATE_TIME)
                self.assertEqual(info.external_attr >> 16, eo.FILE_MODE)
                self.assertTrue(info.filename.startswith(VAULT + "/"))
                self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)

    def test_zip_and_note_budgets(self):
        stats_ = stats()
        self.assertLessEqual(stats_["zip_bytes"], eo.EXPECTED["max_zip_bytes"])
        for rel, data in vault_files().items():
            if rel.endswith(".md"):
                self.assertLessEqual(len(data), eo.EXPECTED["max_note_bytes"], rel)

    def test_manifest_matches_every_inner_file(self):
        files = vault_files()
        manifest = json.loads(files["vault-manifest.json"])
        self.assertEqual(list(manifest), sorted(manifest))
        self.assertEqual(len(manifest), len(files) - 1)
        for rel, digest in manifest.items():
            self.assertEqual(eo._sha256(files[rel]), digest, rel)
        self.assertNotIn("vault-manifest.json", manifest)

    def test_obsidian_configs(self):
        files = vault_files()
        graph = json.loads(files[".obsidian/graph.json"])
        self.assertTrue(graph["showArrow"])
        self.assertTrue(graph["hideUnresolved"])
        self.assertFalse(graph["showOrphans"])
        self.assertEqual(graph["search"], '-file:"00 Inicio"')
        self.assertEqual(len(graph["colorGroups"]), 8)
        queries = {g["query"]: g["color"]["rgb"] for g in graph["colorGroups"]}
        self.assertEqual(queries["tag:#hallazgo"], 0x9E2A2B)
        self.assertEqual(queries["tag:#choque"], 0x9A6324)
        core = json.loads(files[".obsidian/core-plugins.json"])
        for plugin in ("backlink", "graph", "outline", "switcher", "global-search"):
            self.assertTrue(core[plugin], plugin)
        app = json.loads(files[".obsidian/app.json"])
        self.assertEqual(app["newLinkFormat"], "shortest")


class TestCounts(unittest.TestCase):
    def test_stats_contract(self):
        s = stats()
        self.assertEqual(s["norms"], 85)
        self.assertEqual(s["articles"], 11032)
        self.assertEqual(s["ref_links"], 2817)
        self.assertEqual(s["findings"], 93)
        self.assertEqual(s["held"], 43)
        self.assertEqual(s["collisions"], 17)
        self.assertEqual(s["bills"], 16)
        self.assertEqual(s["ramas"], 15)

    def test_article_headings_total(self):
        total = 0
        for rel in note_paths("Normas/"):
            total += sum(1 for h in headings(vault_texts()[rel]) if ARTICLE_RE.match(f"## {h}"))
        self.assertEqual(total, 11032)

    def test_readme_has_exact_counts(self):
        readme = vault_texts()["README.md"]
        for fragment in (
            "Normas: 85",
            "Artículos: 11,032",
            "Remisiones probadas en Lean 4: 2,817",
            "Hallazgos publicados: 93",
            "Señales retenidas y excluidas: 43",
            "Choques verificados del Congreso: 17",
            "Proyectos con lectura profunda: 16",
            "Ramas: 15",
            "2026-12-10",
            "Decreto Legislativo N.° 822, artículo 9",
            "MIT",
        ):
            self.assertIn(fragment, readme)


class TestHeadings(unittest.TestCase):
    def test_headings_unique_in_every_note(self):
        for rel, text in vault_texts().items():
            heads = headings(text)
            self.assertEqual(len(heads), len(set(heads)), f"{rel} has duplicated headings")

    def test_article_heading_shape_and_charset(self):
        for rel in note_paths("Normas/"):
            for head in headings(vault_texts()[rel]):
                if not ARTICLE_RE.match(f"## {head}"):
                    continue
                self.assertRegex(head, r"^Artículo \S+( \(\d+\))?$", rel)
                for char in "[]#|^":
                    self.assertNotIn(char, head, f"{rel}: {head!r}")

    def test_duplicate_suffixes_are_dense_from_two(self):
        ctx = sources()
        for lid, parsed in ctx["parsed"].items():
            text = vault_texts()[f"Normas/{lid}.md"]
            seen: Counter[str] = Counter()
            for art in parsed["articles"]:
                token = eo.sanitize_num(art["num"])
                seen[token] += 1
                expected = f"Artículo {token}" if seen[token] == 1 else f"Artículo {token} ({seen[token]})"
                self.assertIn(f"## {expected}\n", text, f"{lid}: missing {expected}")
            for token, count in seen.items():
                if count == 1:
                    continue
                for k in range(2, count + 1):
                    self.assertIn(f"## Artículo {token} ({k})\n", text, f"{lid}: missing suffix {k} for {token}")
                self.assertNotIn(f"## Artículo {token} ({count + 1})\n", text)

    def test_all_32_duplicate_groups_resolved(self):
        ctx = sources()
        groups = 0
        for lid, parsed in ctx["parsed"].items():
            counts = Counter(a["num"] for a in parsed["articles"])
            groups += sum(1 for c in counts.values() if c > 1)
            self.assertTrue(counts)
        self.assertEqual(groups, 32)


class TestStatutoryText(unittest.TestCase):
    def _assert_verbatim(self, lid: str) -> None:
        ctx = sources()
        parsed = ctx["parsed"][lid]
        text = vault_texts()[f"Normas/{lid}.md"]
        lines = text.split("\n")
        heads = [h for h in headings(text) if ARTICLE_RE.match(f"## {h}")]
        self.assertEqual(len(heads), len(parsed["articles"]))
        for heading, art in zip(heads, parsed["articles"]):
            start = lines.index(f"## {heading}")
            cursor = start + 1
            if art["status"] == "repealed":
                self.assertEqual(lines[cursor], "*Derogado en el SPIJ.*", f"{lid} {heading}")
                cursor += 1
            body = art["text"].split("\n")
            self.assertEqual(lines[cursor : cursor + len(body)], body, f"{lid} {heading} text drifted")
            after = lines[cursor + len(body)]
            self.assertTrue(after == "" or after.startswith("Remite a: "), f"{lid} {heading} tail: {after!r}")

    def test_verbatim_constitucion(self):
        self._assert_verbatim("CON-1993")

    def test_verbatim_codigo_penal(self):
        self._assert_verbatim("DL-635")

    def test_verbatim_ley_32069(self):
        self._assert_verbatim("LEY-32069")

    def test_verbatim_every_norm(self):
        for lid in sorted(sources()["parsed"]):
            self._assert_verbatim(lid)

    def test_no_wikilinks_inside_statutory_text(self):
        ctx = sources()
        for lid, parsed in ctx["parsed"].items():
            for art in parsed["articles"]:
                self.assertNotIn("[[", art["text"], f"{lid} art. {art['num']}")
                self.assertNotIn("]]", art["text"])

    def test_repealed_articles_marked(self):
        ctx = sources()
        marked = 0
        for lid, parsed in ctx["parsed"].items():
            text = vault_texts()[f"Normas/{lid}.md"]
            for art in parsed["articles"]:
                if art["status"] != "repealed":
                    continue
                marked += 1
                self.assertIn(art["text"].split("\n")[0], text)
        self.assertEqual(marked, 641)


class TestWikilinks(unittest.TestCase):
    def _index(self) -> tuple[dict[str, str], dict[str, set[str]]]:
        texts = vault_texts()
        targets: dict[str, str] = {}
        for rel in texts:
            targets[rel[:-3]] = rel
            targets.setdefault(Path(rel).stem, rel)
        heads = {rel: set(headings(text)) for rel, text in texts.items()}
        return targets, heads

    def test_zero_unresolved_wikilinks(self):
        targets, heads = self._index()
        broken: list[str] = []
        for rel, text in vault_texts().items():
            for match in LINK_RE.finditer(text):
                file_part, heading = match.group(1).strip(), match.group(2)
                target = rel if not file_part else targets.get(file_part)
                if target is None:
                    broken.append(f"{rel} -> [[{file_part}]]")
                elif heading and heading.strip() not in heads[target]:
                    broken.append(f"{rel} -> [[{file_part}#{heading}]]")
        self.assertEqual(broken, [], f"{len(broken)} unresolved links")

    def test_exactly_2817_ref_links(self):
        total = 0
        for rel in note_paths("Normas/"):
            for line in vault_texts()[rel].split("\n"):
                if line.startswith("Remite a: "):
                    total += len(LINK_RE.findall(line))
        self.assertEqual(total, 2817)

    def test_ref_links_match_refs_json_one_to_one(self):
        refs = json.loads((ROOT / "data" / "refs.json").read_text(encoding="utf-8"))["resolved_live"]
        ctx = sources()
        expected: Counter[tuple[str, str]] = Counter()
        for rec in refs:
            heading = ctx["headings"][rec["dst_law"]][rec["dst_art_idx"]]
            expected[(rec["src_law"], f"[[{rec['dst_law']}#{heading}|")] += 1
        observed: Counter[tuple[str, str]] = Counter()
        for rel in note_paths("Normas/"):
            lid = rel[len("Normas/") : -3]
            for line in vault_texts()[rel].split("\n"):
                if not line.startswith("Remite a: "):
                    continue
                for match in LINK_RE.finditer(line):
                    observed[(lid, f"[[{match.group(1)}#{match.group(2)}|")] += 1
        self.assertEqual(sum(observed.values()), len(refs))
        for key, count in expected.items():
            self.assertEqual(observed.get(key, 0), count, f"{key} expected {count}")

    def test_ref_links_only_from_resolved_live(self):
        refs = json.loads((ROOT / "data" / "refs.json").read_text(encoding="utf-8"))
        self.assertEqual(len(refs["resolved_live"]), 2817)
        ctx = sources()
        allowed = {
            (rec["src_law"], f"[[{rec['dst_law']}#{ctx['headings'][rec['dst_law']][rec['dst_art_idx']]}|")
            for rec in refs["resolved_live"]
        }
        for rel in note_paths("Normas/"):
            lid = rel[len("Normas/") : -3]
            for line in vault_texts()[rel].split("\n"):
                if not line.startswith("Remite a: "):
                    continue
                for match in LINK_RE.finditer(line):
                    key = (lid, f"[[{match.group(1)}#{match.group(2)}|")
                    self.assertIn(key, allowed, f"unproven remisión emitted in {rel}")

    def test_broken_refs_never_linked(self):
        entries = {e["id"]: e for e in sources()["entries"]}
        texts = vault_texts()
        checked = 0
        for eid, entry in entries.items():
            dst, dst_art = entry.get("dst"), entry.get("dstArt")
            if not dst or not dst_art:
                continue
            checked += 1
            self.assertNotIn(f"[[{dst}#", texts[f"Hallazgos/{eid}.md"], f"{eid} linked a broken remisión")
        self.assertGreater(checked, 0)

    def test_missing_and_repealed_art_are_plain_text(self):
        texts = vault_texts()
        ctx = sources()
        seen = 0
        for entry in ctx["entries"]:
            if entry.get("kind") not in ("missingArt", "repealedArt"):
                continue
            note = texts[f"Hallazgos/{entry['id']}.md"]
            self.assertIn("Remisión citada", note)
            self.assertIn("no se enlaza", note)
            for match in LINK_RE.finditer(note):
                self.assertNotEqual(match.group(1), entry.get("dst"))
            seen += 1
        self.assertGreater(seen, 0)


class TestFindings(unittest.TestCase):
    def test_only_published_findings(self):
        ctx = sources()
        published = {e["id"] for e in ctx["entries"]}
        held = {e["id"] for e in ctx["held"]}
        self.assertEqual(len(published), 93)
        self.assertEqual(len(held), 43)
        on_disk = {Path(rel).stem for rel in note_paths("Hallazgos/")}
        self.assertEqual(on_disk, published)
        self.assertEqual(on_disk & held, set())

    def test_held_signals_absent_from_vault(self):
        held = {e["id"] for e in sources()["held"]}
        for rel, text in vault_texts().items():
            for hid in held:
                self.assertNotIn(hid, text, f"held signal {hid} leaked into {rel}")
                self.assertNotIn(hid, rel)

    def test_no_held_status_in_frontmatter(self):
        for rel in note_paths("Hallazgos/"):
            fm, _ = parse_frontmatter(vault_texts()[rel])
            self.assertNotEqual(fm["estado"], "retenido", rel)
            self.assertIn(fm["estado"], ("certificado", "verificado", "lectura"), rel)

    def test_each_finding_links_its_norm_and_article(self):
        ctx = sources()
        texts = vault_texts()
        for entry in ctx["entries"]:
            note = texts[f"Hallazgos/{entry['id']}.md"]
            self.assertIn(f"[[{entry['law']}|", note)
            self.assertIn(f"[[{entry['law']}#Artículo ", note)

    def test_finding_frontmatter_is_json_scalars(self):
        for rel in note_paths("Hallazgos/"):
            fm, body = parse_frontmatter(vault_texts()[rel])
            self.assertEqual(fm["type"], "hallazgo")
            self.assertIsInstance(fm["teoremas"], list)
            self.assertIn("hallazgo", fm["tags"])
            self.assertTrue(body.startswith("\n# "), rel)


class TestNormFrontmatter(unittest.TestCase):
    def test_dl635_partial_document(self):
        fm, body = parse_frontmatter(vault_texts()["Normas/DL-635.md"])
        self.assertTrue(fm["texto_parcial"])
        self.assertIn("> [!warning] Documento SPIJ parcial (H682692)", body)
        self.assertIn("solo una parte del Código Penal", body)

    def test_texto_parcial_only_for_partial_docs(self):
        for rel in note_paths("Normas/"):
            fm, _ = parse_frontmatter(vault_texts()[rel])
            if rel == "Normas/DL-635.md":
                continue
            self.assertNotIn("texto_parcial", fm, rel)

    def test_dispositivo_comes_from_spij_manifest(self):
        manifest = json.loads((ROOT / "data" / "manifest.json").read_text(encoding="utf-8"))
        for norm in manifest["norms"]:
            fm, _ = parse_frontmatter(vault_texts()[f"Normas/{norm['id']}.md"])
            self.assertEqual(fm["dispositivo"], norm["dispositivoLegal"])
            self.assertEqual(fm["spij_id"], norm["spij_id"])
            self.assertGreater(fm["articulos"], 0)

    def test_every_scalar_round_trips_as_json(self):
        for rel in note_paths("Normas/"):
            fm, _ = parse_frontmatter(vault_texts()[rel])
            for key, value in fm.items():
                self.assertIsInstance(key, str)
                self.assertIsInstance(value, (str, int, bool, list, type(None)), f"{rel}:{key}")
            self.assertEqual(fm["rama"], fm["tags"][1].split("/", 1)[1])


class TestLeanLinks(unittest.TestCase):
    def test_links_pinned_to_release_tag(self):
        tag = stats()["tag"]
        urls = set()
        for text in vault_texts().values():
            urls.update(re.findall(r"https://github\.com/crafter-research/leyes-pe/blob/[^)\s]+", text))
        self.assertTrue(urls)
        for url in urls:
            self.assertIn(f"/blob/{tag}/", url)
            self.assertRegex(url, r"#L\d+$")
        self.assertNotIn("/blob/main/", "\n".join(vault_texts().values()))

    def test_lean_links_come_from_theorem_locs(self):
        locs = json.loads((ROOT / "data" / "theorem_locs.json").read_text(encoding="utf-8"))
        tag = stats()["tag"]
        valid = {f"{eo.REPO_URL}/blob/{tag}/{loc['file']}#L{loc['line']}" for loc in locs.values()}
        for rel, text in vault_texts().items():
            for url in re.findall(r"https://github\.com/crafter-research/leyes-pe/blob/[^)\s]+", text):
                self.assertIn(url, valid, f"{rel}: {url}")

    def test_custom_tag_is_honored(self):
        tmp = Path(tempfile.mkdtemp(prefix="leyes-obsidian-tag-"))
        out = tmp / "tag.zip"
        eo.build(out, tag="v9.9.9")
        with zipfile.ZipFile(out) as zf:
            note = zf.read(f"{VAULT}/Hallazgos/DR_32069_89_UNSAT.md").decode("utf-8")
        self.assertIn("/blob/v9.9.9/lean/PeLaw/Logic.lean#L18", note)
        self.assertNotIn("/blob/v0.3.0/", note)


class TestProse(unittest.TestCase):
    def test_no_em_or_en_dash_in_generated_files(self):
        for rel, text in vault_texts().items():
            self.assertNotIn(EM_DASH, text, rel)
            self.assertNotIn(EN_DASH, text, rel)

    def test_no_dash_in_filenames(self):
        for rel in vault_files():
            self.assertNotIn(EM_DASH, rel)
            self.assertNotIn(EN_DASH, rel)

    def test_collision_filenames(self):
        names = [Path(rel).name for rel in note_paths("Congreso/Choques/")]
        self.assertEqual(len(names), 17)
        for name in names:
            self.assertNotIn("#", name)
            self.assertRegex(name, r"^Choque \d{2} - [A-Za-z0-9_]+\.md$")
        expected = [f"{eo.choque_name(col)}.md" for col in sorted(sources()["congreso"]["findings"], key=lambda c: c["n"])]
        self.assertEqual(sorted(names), sorted(expected))

    def test_collision_numbers_follow_frozen_order(self):
        ctx = sources()
        expected = [f["n"] for f in sorted(ctx["congreso"]["findings"], key=lambda f: f["n"])]
        self.assertEqual(expected, [f"{i:02d}" for i in range(1, 18)])
        numbers = sorted(Path(rel).name.split(" ")[1] for rel in note_paths("Congreso/Choques/"))
        self.assertEqual(sorted(set(numbers)), sorted(set(expected)))
        self.assertEqual(eo.ISSUES_PATH, ROOT / "data" / "congreso_issues.json")
        ledger = json.loads(eo.ISSUES_PATH.read_text(encoding="utf-8"))
        frozen = {row["id"]: f"{row['no']:02d}" for row in ledger["issues"]}
        self.assertEqual(eo._frozen_numbers(), frozen)
        self.assertEqual({col["id"]: col["n"] for col in ctx["congreso"]["findings"]},
                         {fid: no for fid, no in frozen.items() if fid in {c["id"] for c in ctx["congreso"]["findings"]}})
        self.assertEqual(len(frozen), 17)
        for col in ctx["congreso"]["findings"]:
            self.assertEqual(col["n"], frozen[col["id"]])
            self.assertIn(f"Congreso/Choques/Choque {frozen[col['id']]} - {col['id']}.md", vault_files())

    def test_no_tmp_dependency(self):
        for path in (ROOT / "py" / "export_obsidian.py", ROOT / "py" / "test_export_obsidian.py"):
            self.assertNotIn("/" + "tmp/", path.read_text(encoding="utf-8"), path.name)

    def test_secondary_bill_quote_is_rendered_under_its_source(self):
        ctx = sources()
        col = next(c for c in ctx["congreso"]["findings"] if c["id"] == "PL_MED_1")
        side = next(sd for sd in col["sides"] if sd.get("extra"))
        note = vault_texts()[f"Congreso/Choques/{eo.choque_name(col)}.md"]
        head = f"- Cita complementaria del mismo documento (expediente {side['bill']['id']})"
        self.assertIn(head, note)
        block = note.split(head, 1)[1].split("\n\n", 1)[0].strip("\n")
        self.assertEqual(block, eo._blockquote(side["extra"]))
        self.assertLess(note.index(eo._blockquote(side["quote"])), note.index(head))
        self.assertLess(note.index(head), note.index("## Cita de la norma"))
        for other in ctx["congreso"]["findings"]:
            if not any(sd.get("extra") for sd in other["sides"]):
                self.assertNotIn("Cita complementaria", vault_texts()[f"Congreso/Choques/{eo.choque_name(other)}.md"])


class TestMocs(unittest.TestCase):
    def test_inicio_links_every_rama(self):
        inicio = vault_texts()["00 Inicio.md"]
        for short in sources()["rama_short"].values():
            self.assertIn(f"[[Ramas/{short}|", inicio)
        self.assertIn("[[README|", inicio)

    def test_every_norm_is_reachable_from_its_rama(self):
        ctx = sources()
        texts = vault_texts()
        for lid, rama in ctx["rama_of"].items():
            short = ctx["rama_short"][rama]
            self.assertIn(f"[[{lid}|", texts[f"Ramas/{short}.md"], f"{lid} missing from {short}")

    def test_inicio_links_hallazgo_tree(self):
        inicio = vault_texts()["00 Inicio.md"]
        self.assertIn("[[Hallazgos/", inicio)
        ctx = sources()
        for entry in ctx["entries"]:
            if entry.get("origin") == "lectura":
                self.assertIn(f"[[Hallazgos/{entry['id']}|", inicio)

    def test_every_finding_is_reachable_from_its_rama(self):
        ctx = sources()
        texts = vault_texts()
        for entry in ctx["entries"]:
            short = ctx["rama_short"][entry["rama"]]
            self.assertIn(f"[[Hallazgos/{entry['id']}|", texts[f"Ramas/{short}.md"])

    def test_every_bill_and_collision_is_reachable(self):
        inicio = vault_texts()["00 Inicio.md"]
        for rel in note_paths("Congreso/Proyectos/"):
            target = rel[:-3]
            self.assertIn(f"[[{target}|", inicio)
        for rel in note_paths("Congreso/Choques/"):
            self.assertIn(f"[[{rel[:-3]}|", inicio)


class TestDeterminism(unittest.TestCase):
    def test_two_builds_are_byte_identical(self):
        second = Path(tempfile.mkdtemp(prefix="leyes-obsidian-det-")) / "vault.zip"
        eo.build(second)
        self.assertEqual(second.read_bytes(), _build_once()["raw_zip"])

    def test_manifest_is_byte_identical(self):
        second = Path(tempfile.mkdtemp(prefix="leyes-obsidian-det2-")) / "vault.zip"
        eo.build(second)
        first = _build_once()["files"]["vault-manifest.json"]
        with zipfile.ZipFile(second) as zf:
            again = zf.read(f"{VAULT}/vault-manifest.json")
        self.assertEqual(first, again)
        self.assertEqual(stats()["manifest_sha256"], eo._sha256(again))

    def test_check_passes_on_fresh_zip(self):
        self.assertEqual(eo.check(_build_once()["zip"]), 0)

    def test_check_detects_tampering(self):
        tampered = Path(tempfile.mkdtemp(prefix="leyes-obsidian-tamper-")) / "vault.zip"
        with zipfile.ZipFile(_build_once()["zip"]) as src, zipfile.ZipFile(tampered, "w") as dst:
            for info in src.infolist():
                data = src.read(info.filename)
                if info.filename.endswith("Normas/CON-1993.md"):
                    data = data.replace(b"Art\xc3\xadculo 1\n", b"Art\xc3\xadculo 1 bis\n")
                dst.writestr(info, data)
        self.assertEqual(eo.check(tampered), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
