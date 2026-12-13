#!/usr/bin/env python3
"""Generate sharded parallel Lean 4.36.0 modules (`PeLaw.Data.*`, `PeLaw.Refs.*`, `PeLaw.Faults.*`)
and `PeLaw.HierarchyCases` (from `data/hierarchy.json`), verified strictly with `decide +kernel`
(zero `native_decide`).

Also writes `data/theorem_locs.json`: the exact 1-based `file:line` of every theorem in the Lean
package (hand-written `PeLaw/Kernel.lean`, `PeLaw/Logic.lean` and `PeLaw/Hierarchy.lean` plus the
generated modules), read back from the files on disk, for GitHub deep links such as
`lean/PeLaw/Faults/F00.lean#L42`."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalog" / "pilot.json"
PARSED_DIR = ROOT / "data" / "parsed"
REFS_PATH = ROOT / "data" / "refs.json"
FINDINGS_PATH = ROOT / "data" / "findings.json"
LEAN_DIR = ROOT / "lean"
PELAW_DIR = LEAN_DIR / "PeLaw"
THEOREM_LOCS_PATH = ROOT / "data" / "theorem_locs.json"
HIERARCHY_PATH = ROOT / "data" / "hierarchy.json"
MANIFEST_PATH = ROOT / "data" / "manifest.json"
HAND_WRITTEN_MODULES = ("Kernel.lean", "Logic.lean", "Hierarchy.lean", "TC.lean")
GENERATED_MODULES = ("HierarchyCases.lean", "TCCases.lean")

CASES_NS = "PeLaw.HierarchyCases"
HIERARCHY_NS = "PeLaw.Hierarchy"
LOGIC_NS = "PeLaw.Logic"
TIERS = ("resolucionMinisterial", "decretoSupremo", "rangoLey", "constitucional")
CRITERIA = ("superior", "specialis", "posterior")
INSTRUMENT_TIER = {
    "CONSTITUCION POLITICA DEL PERU": "constitucional",
    "LEY": "rangoLey",
    "LEY ORGANICA": "rangoLey",
    "DECRETO LEGISLATIVO": "rangoLey",
    "DECRETO DE URGENCIA": "rangoLey",
    "ORDENANZA": "rangoLey",
    "DECRETO SUPREMO": "decretoSupremo",
    "RESOLUCION MINISTERIAL": "resolucionMinisterial",
}
LEAN_NAME_RE = re.compile(r"[a-z][A-Za-z0-9_]*")
DECIDE = "by decide +kernel"
CHUNK_MAX = 200
QUOTE_CHUNK_MAX = 400

DATA_SHARDS = 8
REFS_SHARDS = 8
REFS_BATCH_SIZE = 50
FAULTS_SHARDS = 6


def lean_ident(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", s)


def lean_str(s: str) -> str:
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 32:
            out.append(f"\\x{ord(ch):02x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def lean_status(st: str) -> str:
    return {
        "inForce": "Status.inForce",
        "repealed": "Status.repealed",
        "omitted": "Status.omitted",
        "notYetInForce": "Status.notYetInForce",
    }[st]


def split_str(hay: str, needle: str, pos: int) -> tuple[str, str]:
    assert hay[pos : pos + len(needle)] == needle
    return hay[:pos], hay[pos + len(needle) :]


def clean_dir(d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("*.lean"):
        old.unlink()


def generate_data(catalog: dict) -> dict[str, tuple[str, str]]:
    """Emit sharded PeLaw/Data/D00..D07.lean and umbrella PeLaw/Data.lean."""
    data_dir = PELAW_DIR / "Data"
    clean_dir(data_dir)

    norms = catalog["norms"]
    buckets: list[list[dict]] = [[] for _ in range(DATA_SHARDS)]
    for i, n in enumerate(norms):
        buckets[i % DATA_SHARDS].append(n)

    law_vars: dict[str, tuple[str, str]] = {}
    shard_mods: list[str] = []

    for s_idx, bucket in enumerate(buckets):
        if not bucket:
            continue
        mod = f"PeLaw.Data.D{s_idx:02d}"
        shard_mods.append(mod)
        lines = [
            "import PeLaw.Kernel",
            "",
            f"namespace {mod}",
            "open PeLaw",
            "",
        ]
        for norm in bucket:
            lid = norm["id"]
            var = f"law_{lean_ident(lid)}"
            law_vars[lid] = (mod, var)
            law = json.loads((PARSED_DIR / f"{lid}.json").read_text(encoding="utf-8"))
            lines.append(f"def {var} : Law := {{")
            lines.append(f"  id := {lean_str(lid)}")
            lines.append(f"  spijId := {lean_str(law['spij_id'])}")
            lines.append(f"  status := {lean_status(law['status'])}")
            lines.append("  arts := [")
            for art in law["articles"]:
                lines.append(f"    ⟨{lean_str(art['num'])}, {lean_status(art['status'])}, []⟩,")
            lines.append("  ]")
            lines.append("}")
            lines.append("")
        lines.append(f"end {mod}")
        lines.append("")
        (data_dir / f"D{s_idx:02d}.lean").write_text("\n".join(lines), encoding="utf-8")

    umbrella = [f"import {m}" for m in shard_mods] + [
        "",
        "namespace PeLaw.Data",
    ] + [f"export {m} ({var})" for _, (m, var) in sorted(law_vars.items())] + [
        "end PeLaw.Data",
        "",
    ]
    (PELAW_DIR / "Data.lean").write_text("\n".join(umbrella), encoding="utf-8")
    return law_vars


def generate_refs(refs_data: dict, law_vars: dict[str, tuple[str, str]]) -> list[str]:
    """Emit sharded PeLaw/Refs/R00..R07.lean compiled in parallel by Lake."""
    refs_dir = PELAW_DIR / "Refs"
    clean_dir(refs_dir)

    resolved = refs_data["resolved_live"]
    batches = [resolved[i : i + REFS_BATCH_SIZE] for i in range(0, len(resolved), REFS_BATCH_SIZE)]
    shard_buckets: list[list[tuple[int, list[dict]]]] = [[] for _ in range(REFS_SHARDS)]
    for b_idx, batch in enumerate(batches):
        shard_buckets[b_idx % REFS_SHARDS].append((b_idx, batch))

    shard_mods: list[str] = []
    theorem_names: list[str] = []

    for s_idx, bucket in enumerate(shard_buckets):
        if not bucket:
            continue
        mod = f"PeLaw.Refs.R{s_idx:02d}"
        shard_mods.append(mod)
        needed_data_mods = sorted({law_vars[r["dst_law"]][0] for _, batch in bucket for r in batch})
        lines = (
            ["import PeLaw.Kernel"]
            + [f"import {dm}" for dm in needed_data_mods]
            + ["", f"namespace {mod}", "open PeLaw"]
            + [f"open {dm}" for dm in needed_data_mods]
            + [""]
        )
        for b_idx, chunk in bucket:
            data_name = f"refs_batch_{b_idx:04d}"
            thm_name = f"refs_batch_{b_idx:04d}_ok"
            sound_name = f"refs_batch_{b_idx:04d}_sound"
            lines.append(f"def {data_name} : List Ref := [")
            for r in chunk:
                _, var = law_vars[r["dst_law"]]
                lines.append(
                    f"  ⟨{lean_str(r['src_law'])}, {lean_str(r['src_art'])}, "
                    f"{var}, {r['dst_art_idx']}, {lean_str(r['dst_art_num'])}, none, \"\"⟩,"
                )
            lines.append("]")
            lines.append(f"theorem {thm_name} : {data_name}.all Ref.checkLive = true := by decide +kernel")
            lines.append(
                f"theorem {sound_name} : ∀ r ∈ {data_name}, LawLive r.dstLaw r.dstArtNum r.dstSubPath :="
            )
            lines.append(f"  refs_all_sound {thm_name}")
            lines.append("")
            theorem_names.append(f"{mod}.{thm_name}")
            theorem_names.append(f"{mod}.{sound_name}")
        lines.append(f"end {mod}")
        lines.append("")
        (refs_dir / f"R{s_idx:02d}.lean").write_text("\n".join(lines), encoding="utf-8")

    (PELAW_DIR / "Refs.lean").write_text("\n".join(f"import {m}" for m in shard_mods) + "\n", encoding="utf-8")
    return theorem_names


def generate_faults(findings: list[dict], law_vars: dict[str, tuple[str, str]]) -> list[str]:
    """Emit sharded PeLaw/Faults/F00..F05.lean compiled in parallel by Lake."""
    faults_dir = PELAW_DIR / "Faults"
    clean_dir(faults_dir)

    shard_buckets: list[list[dict]] = [[] for _ in range(FAULTS_SHARDS)]
    for i, f in enumerate(findings):
        shard_buckets[i % FAULTS_SHARDS].append(f)

    shard_mods: list[str] = []
    theorem_names: list[str] = []
    finding_theorems: dict[str, tuple[str, str]] = {}

    for s_idx, bucket in enumerate(shard_buckets):
        if not bucket:
            continue
        mod = f"PeLaw.Faults.F{s_idx:02d}"
        shard_mods.append(mod)
        needed_data_mods = sorted({law_vars[f["dst_law"]][0] for f in bucket if f.get("dst_law") in law_vars})
        lines = (
            ["import PeLaw.Kernel"]
            + [f"import {dm}" for dm in needed_data_mods]
            + ["", f"namespace {mod}", "open PeLaw"]
            + [f"open {dm}" for dm in needed_data_mods]
            + [""]
        )
        for f in bucket:
            fid = lean_ident(f["id"])
            ev_name = f"ev_{fid}"
            thm_name = f"fault_{fid}_ok"
            holds_name = f"fault_{fid}_holds"
            kind = f["kind"]
            dst_var = law_vars[f["dst_law"]][1] if f.get("dst_law") in law_vars else ""

            if kind == "missingArt":
                pre, post = split_str(f["art_text"], f["quote"], f["quote_pos"])
                ev_expr = (
                    f"Evidence.missingArt {dst_var} {lean_str(f['dst_art'])} "
                    f"{lean_str(pre)} {lean_str(f['quote'])} {lean_str(post)} {lean_str(f['art_text'])}"
                )
            elif kind == "repealedArt":
                pre, post = split_str(f["art_text"], f["quote"], f["quote_pos"])
                ev_expr = (
                    f"Evidence.repealedArt {dst_var} {f['dst_art_idx']} {lean_str(f['dst_art'])} "
                    f"{lean_str(pre)} {lean_str(f['quote'])} {lean_str(post)} {lean_str(f['art_text'])}"
                )
            elif kind == "repealedLaw":
                pre, post = split_str(f["art_text"], f["quote"], f["quote_pos"])
                ev_expr = (
                    f"Evidence.repealedLaw {dst_var} "
                    f"{lean_str(pre)} {lean_str(f['quote'])} {lean_str(post)} {lean_str(f['art_text'])}"
                )
            elif kind == "duplicateArt":
                ev_expr = f"Evidence.duplicateArt {dst_var} {lean_str(f['dst_art'])}"
            elif kind == "skippedArt":
                ev_expr = (
                    f"Evidence.skippedArt {dst_var} {f['prev_idx']} {f['next_idx']} "
                    f"{lean_str(f['prev_num'])} {lean_str(f['next_num'])} {lean_str(f['missing_num'])}"
                )
            elif kind == "unbalancedDelims":
                ev_expr = f"Evidence.unbalancedDelims {lean_str(f['art_text'])}"
            elif kind == "staleAgency":
                a_pre, a_post = split_str(f["quote"], f["agency"], f["agency_pos"])
                q_pre, q_post = split_str(f["art_text"], f["quote"], f["quote_pos"])
                ev_expr = (
                    f"Evidence.staleAgency {lean_str(a_pre)} {lean_str(f['agency'])} {lean_str(a_post)} "
                    f"{lean_str(f['quote'])} {lean_str(q_pre)} {lean_str(q_post)} {lean_str(f['art_text'])}"
                )
            else:
                pre, post = split_str(f["art_text"], f["quote"], f["quote_pos"])
                ev_expr = (
                    f"Evidence.verbatimQuote {lean_str(pre)} {lean_str(f['quote'])} "
                    f"{lean_str(post)} {lean_str(f['art_text'])}"
                )

            lines.append(f"/-- {f['kind']} in {f['src_law']} Art. {f['src_art']}: {f['reason']} -/")
            lines.append(f"def {ev_name} : Evidence := {ev_expr}")
            lines.append(f"theorem {thm_name} : {ev_name}.check = true := by decide +kernel")
            lines.append(f"theorem {holds_name} : {ev_name}.Holds := Evidence.check_sound {thm_name}")
            lines.append("")
            theorem_names.append(f"{mod}.{thm_name}")
            theorem_names.append(f"{mod}.{holds_name}")
            finding_theorems[f["id"]] = (f"{mod}.{thm_name}", f"{mod}.{holds_name}")

        lines.append(f"end {mod}")
        lines.append("")
        (faults_dir / f"F{s_idx:02d}.lean").write_text("\n".join(lines), encoding="utf-8")

    (PELAW_DIR / "Faults.lean").write_text("\n".join(f"import {m}" for m in shard_mods) + "\n", encoding="utf-8")
    (ROOT / "data" / "finding_theorems.json").write_text(
        json.dumps(finding_theorems, indent=2) + "\n", encoding="utf-8"
    )
    return theorem_names


def iso_date(value: str, where: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise SystemExit(f"{where}: expected a YYYY-MM-DD date, got {value!r}")
    return int(value.replace("-", ""))


def short_name(full: str, ns: str, where: str) -> str:
    prefix = ns + "."
    short = full[len(prefix) :] if isinstance(full, str) and full.startswith(prefix) else ""
    if not LEAN_NAME_RE.fullmatch(short):
        raise SystemExit(f"{where}: {full!r} is not a plain theorem name in {ns}")
    return short


def lean_doc(text: str, where: str) -> str:
    if "/-" in text or "-/" in text:
        raise SystemExit(f"{where}: docstring text cannot contain '/-' or '-/'")
    return f"/-- {text} -/"


def logic_statement(logic_src: str, full: str) -> str:
    """Closed statement (`∀ binders, body`) of a theorem declared in `lean/PeLaw/Logic.lean`."""
    short = short_name(full, LOGIC_NS, "data/hierarchy.json logic link")
    m = re.search(rf"^theorem\s+{re.escape(short)}\s(.*?):=", logic_src, re.S | re.M)
    if not m:
        raise SystemExit(f"{full} is not declared in lean/PeLaw/Logic.lean")
    sig = " ".join(m.group(1).split())
    groups: list[tuple[list[str], str]] = []
    while sig.startswith("("):
        depth, end = 0, -1
        for j, ch in enumerate(sig):
            depth += {"(": 1, ")": -1}.get(ch, 0)
            if depth == 0:
                end = j
                break
        names, sep, typ = sig[1:end].partition(" : ")
        if end < 0 or not sep or not names.split():
            raise SystemExit(f"{full}: unsupported binder in lean/PeLaw/Logic.lean")
        groups.append((names.split(), typ.strip()))
        sig = sig[end + 1 :].strip()
    if not sig.startswith(":"):
        raise SystemExit(f"{full}: unsupported signature in lean/PeLaw/Logic.lean")
    body = sig[1:].strip()
    out = ""
    for k, (names, typ) in enumerate(groups):
        rest = " ".join(t for _, t in groups[k + 1 :]) + " " + body
        if any(re.search(rf"(?<![\w.']){re.escape(n)}(?![\w'])", rest) for n in names):
            out += f"∀ ({' '.join(names)} : {typ}), "
        else:
            out += f"({typ}) → "
    return out + body


def text_chunks(text: str, spans: list[tuple[int, int]]) -> list[str]:
    """Split an article at line and sentence ends (long sentences also at `, ` / `; `), never inside a quote."""
    cuts = {0, len(text)} | {m.end() for m in re.finditer(r"\n|\. ", text)}
    ordered = sorted(cuts)
    for a, b in zip(ordered, ordered[1:]):
        if b - a > CHUNK_MAX:
            cuts |= {a + m.end() for m in re.finditer(r", |; ", text[a:b])}
    kept = sorted(c for c in cuts if not any(s < c < e for s, e in spans))
    chunks = [text[a:b] for a, b in zip(kept, kept[1:])]
    if "".join(chunks) != text:
        raise SystemExit("text_chunks: chunks do not rebuild the article text")
    return chunks


def theorem_block(doc: str, name: str, conj: list[tuple[str, str]], where: str) -> list[str]:
    if not conj:
        raise SystemExit(f"{where}: theorem {name} has no statement")
    lines = [lean_doc(doc, where), f"theorem {name} :"]
    lines += [f"    {stmt}" + (" ∧" if k < len(conj) - 1 else " :=") for k, (stmt, _) in enumerate(conj)]
    if len(conj) == 1:
        lines.append(f"  {conj[0][1]}")
    else:
        lines += [("  ⟨" if k == 0 else "    ") + proof + ("," if k < len(conj) - 1 else "⟩") for k, (_, proof) in enumerate(conj)]
    lines.append("")
    return lines


def generate_hierarchy_cases(law_vars: dict[str, tuple[str, str]]) -> tuple[list[str], list[str]]:
    """Emit PeLaw/HierarchyCases.lean from data/hierarchy.json, data/manifest.json and data/parsed.

    Returns the generated theorem names and the `PeLaw.Hierarchy` theorems the registry cites."""
    reg = json.loads(HIERARCHY_PATH.read_text(encoding="utf-8"))
    manifest = {n["id"]: n for n in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["norms"]}
    logic_src = (PELAW_DIR / "Logic.lean").read_text(encoding="utf-8")
    model_tiers = {t["id"]: t["level"] for t in reg["model"]["tiers"]}
    if model_tiers != {t: i + 1 for i, t in enumerate(TIERS)}:
        raise SystemExit(f"data/hierarchy.json model.tiers {model_tiers} must match PeLaw.Hierarchy.Tier.level {TIERS}")
    hier_src = (PELAW_DIR / "Hierarchy.lean").read_text(encoding="utf-8")
    for i, t in enumerate(TIERS):
        if f"| .{t} => {i + 1}" not in hier_src:
            raise SystemExit(f"lean/PeLaw/Hierarchy.lean: Tier.level must map .{t} to {i + 1}")
    parsed: dict[str, dict] = {}
    used_mods: set[str] = set()

    def article(norm: str, art: str, where: str) -> tuple[str, int, str]:
        if norm not in law_vars or norm not in manifest:
            raise SystemExit(f"{where}: {norm} is not a norm of PeLaw.Data / data/manifest.json")
        if norm not in parsed:
            parsed[norm] = json.loads((PARSED_DIR / f"{norm}.json").read_text(encoding="utf-8"))
        law = parsed[norm]
        hits = [i for i, a in enumerate(law["articles"]) if a["num"] == art]
        if len(hits) != 1:
            raise SystemExit(f"{where}: {norm} art. {art} matches {len(hits)} articles in data/parsed")
        a = law["articles"][hits[0]]
        if law["status"] != "inForce" or a["status"] != "inForce":
            raise SystemExit(f"{where}: {norm} art. {art} is not in force in data/parsed")
        mod, var = law_vars[norm]
        used_mods.add(mod)
        return var, hits[0], a["text"]

    spans: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for q in reg["basis"]["quotes"] + [q for c in reg["cases"] for q in c["quotes"]]:
        _, _, text = article(q["norm"], q["art"], "data/hierarchy.json quotes")
        quote = q["quote"]
        if not quote or text.count(quote) != 1:
            raise SystemExit(f"data/hierarchy.json: quote {quote!r} occurs {text.count(quote)} times in {q['norm']} art. {q['art']} (need 1)")
        start = text.index(quote)
        spans.setdefault((q["norm"], q["art"]), []).append((start, start + len(quote)))
    texts = {
        key: (f"text_{lean_ident(key[0])}_{lean_ident(key[1])}", text_chunks(article(*key, "texts")[2], s))
        for key, s in spans.items()
    }

    def live_ref(norm: str, art: str, src: str, where: str) -> str:
        var, idx, _ = article(norm, art, where)
        return f"(Ref.mk \"hierarchy\" {lean_str(src)} {var} {idx} {lean_str(art)} none \"\").checkLive = true"

    def quote_def(name: str, q: dict, where: str) -> tuple[str, list[str]]:
        _, _, text = article(q["norm"], q["art"], where)
        quote = q["quote"]
        tname, chunks = texts[(q["norm"], q["art"])]
        start, offset = text.index(quote), 0
        for idx, chunk in enumerate(chunks):
            if offset <= start and start + len(quote) <= offset + len(chunk):
                break
            offset += len(chunk)
        else:
            raise SystemExit(f"{where}: quote is not inside a single chunk of {tname}")
        if len(chunk) > QUOTE_CHUNK_MAX:
            raise SystemExit(f"{where}: quote chunk has {len(chunk)} chars (max {QUOTE_CHUNK_MAX} for kernel checking)")
        pre, post = split_str(chunk, quote, start - offset)
        fields = [
            f"chunks := {tname}",
            f"idx := {idx}",
            f"pre := {lean_str(pre)}",
            f"quote := {lean_str(quote)}",
            f"post := {lean_str(post)}",
        ]
        typ = "VerbatimQuote"
        if "word" in q:
            word, value = q["word"], q["value"]
            if not word or quote.count(word) != 1:
                raise SystemExit(f"{where}: numeral {word!r} must occur exactly once in its quote")
            if not isinstance(value, int) or isinstance(value, bool):
                raise SystemExit(f"{where}: numeral value must be an integer")
            w_pre, w_post = split_str(quote, word, quote.index(word))
            fields += [f"wPre := {lean_str(w_pre)}", f"word := {lean_str(word)}", f"wPost := {lean_str(w_post)}", f"value := {value}"]
            typ = "NumeralQuote"
        body = [f"def {name} : {typ} := {{"] + [f"  {f}," for f in fields[:-1]] + [f"  {fields[-1]} }}"]
        return typ, body

    provs: dict[str, dict] = {}
    prov_lines: list[str] = []
    for p in reg["provisions"]:
        pid = p["id"]
        where = f"data/hierarchy.json provision {pid}"
        if not LEAN_NAME_RE.fullmatch(pid) or pid in provs:
            raise SystemExit(f"{where}: invalid or duplicate provision id")
        if p["tier"] is None:
            if p["norm"] in manifest:
                raise SystemExit(f"{where}: {p['norm']} is in data/manifest.json, so it is not a bill (tier null)")
            if p["published"] is not None or p["scope"] != "national":
                raise SystemExit(f"{where}: a bill has published null and national scope")
            tier_l, scope_l, published = "none", ".national", None
        else:
            if p["tier"] not in TIERS:
                raise SystemExit(f"{where}: unknown tier {p['tier']!r}")
            n = manifest.get(p["norm"])
            if n is None:
                raise SystemExit(f"{where}: {p['norm']} is not in data/manifest.json")
            default = INSTRUMENT_TIER.get(n["dispositivoLegal"])
            if p["tier"] != default and not p.get("tier_override_reason"):
                raise SystemExit(f"{where}: {n['dispositivoLegal']} has tier {default}; add tier_override_reason to use {p['tier']}")
            fecha = n["fechaPublicacion"] or None
            if p["published"] != fecha:
                raise SystemExit(f"{where}: published {p['published']!r} != data/manifest.json fechaPublicacion {fecha!r}")
            published = iso_date(fecha, f"data/manifest.json {p['norm']}") if fecha else None
            scope = "national" if n["tier"] == "national" else f"regional:{n['region']}"
            if p["scope"] != scope:
                raise SystemExit(f"{where}: scope {p['scope']!r} != data/manifest.json scope {scope!r}")
            scope_l = ".national" if n["tier"] == "national" else f".regional {lean_str(n['region'])}"
            tier_l = f"some .{p['tier']}"
            article(p["norm"], p["art"], where)
        provs[pid] = {"norm": p["norm"], "unit": p["unit"], "tier": p["tier"], "published": published}
        pub_l = "none" if published is None else f"some {published}"
        prov_lines.append(lean_doc(f"{p['label']}. {p['rank_reason']}", where))
        prov_lines.append(
            f"def {pid} : Prov := {{ norm := {lean_str(p['norm'])}, unit := {lean_str(p['unit'])}, "
            f"tier := {tier_l}, scope := {scope_l}, published := {pub_l} }}"
        )
        prov_lines.append("")

    def prov(pid: str, where: str) -> str:
        if pid not in provs:
            raise SystemExit(f"{where}: unknown provision {pid!r}")
        return pid

    pairs: list[str] = []
    for sp in reg["special_pairs"]:
        s, g = prov(sp["special"], "special_pairs"), prov(sp["general"], "special_pairs")
        if s == g:
            raise SystemExit("data/hierarchy.json special_pairs: a provision cannot be special to itself")
        pairs.append(
            f"(({lean_str(provs[s]['norm'])}, {lean_str(provs[s]['unit'])}), "
            f"({lean_str(provs[g]['norm'])}, {lean_str(provs[g]['unit'])}))"
        )

    body: list[str] = []
    theorem_names: list[str] = []

    basis = reg["basis"]
    basis_name = short_name(basis["theorem"], CASES_NS, "basis")
    conj = [(live_ref(r["norm"], r["art"], "basis", "basis"), DECIDE) for r in basis["live"]]
    body += ["/-! ## Constitutional basis of the rank model -/", ""]
    for q in basis["quotes"]:
        if not LEAN_NAME_RE.fullmatch(q["def"]) or "word" in q:
            raise SystemExit(f"basis quote {q['def']!r}: invalid def name or unexpected numeral")
        _, lines = quote_def(q["def"], q, f"basis quote {q['def']}")
        body += lines + [""]
        conj.append((f"{q['def']}.Holds", f"VerbatimQuote.check_sound ({DECIDE})"))
    body += theorem_block(basis["doc"], basis_name, conj, "basis")
    theorem_names.append(f"{CASES_NS}.{basis_name}")

    for case in reg["cases"]:
        cid = case["id"]
        where = f"data/hierarchy.json case {cid}"
        case_thms: list[str] = []
        numeral_quotes: dict[str, tuple[str, int]] = {}
        body += [f"/-! ## Case `{cid}`: {case['label']} -/", ""]
        for prov_id in case["provisions"]:
            prov(prov_id, where)
        for r in case["live"]:
            name = short_name(r["theorem"], CASES_NS, where)
            doc = f"{r['norm']} art. {r['art']} is in force in PeLaw.Data (SPIJ snapshot of data/manifest.json)."
            body += theorem_block(doc, name, [(live_ref(r["norm"], r["art"], cid, where), DECIDE)], where)
            case_thms.append(name)
        for q in case["quotes"]:
            name = short_name(q["theorem"], CASES_NS, where)
            if not name.endswith("_quote"):
                raise SystemExit(f"{where}: quote theorem {name} must end in _quote")
            prov(q["provision"], where)
            def_name = name.removesuffix("_quote") + "_q"
            typ, lines = quote_def(def_name, q, f"{where} quote {name}")
            body += lines + [""]
            body += theorem_block(q["doc"], name, [(f"{def_name}.Holds", f"{typ}.check_sound ({DECIDE})")], where)
            if typ == "NumeralQuote":
                numeral_quotes[q["theorem"]] = (def_name, q["value"])
            case_thms.append(name)
        for claim in case["claims"]:
            name = short_name(claim["theorem"], CASES_NS, where)
            conj = []
            for a, b, crit in claim.get("defeats", []):
                if crit is not None and crit not in CRITERIA:
                    raise SystemExit(f"{where}: unknown criterion {crit!r}")
                rhs = "none" if crit is None else f"some .{crit}"
                conj.append((f"defeats specialPairs {prov(a, where)} {prov(b, where)} = {rhs}", DECIDE))
            for pid, tier in claim.get("tiers", []):
                if tier != provs[prov(pid, where)]["tier"]:
                    raise SystemExit(f"{where}: {pid} tier is {provs[pid]['tier']!r}, not {tier!r}")
                conj.append((f"{pid}.tier = {'none' if tier is None else f'some .{tier}'}", DECIDE))
            for pid, date in claim.get("published", []):
                prov(pid, where)
                conj.append((f"{pid}.published = {'none' if date is None else f'some {iso_date(date, where)}'}", DECIDE))
            for a, b in claim.get("same", []):
                conj += [(f"{prov(a, where)}.{fld} = {prov(b, where)}.{fld}", DECIDE) for fld in ("norm", "tier", "scope", "published")]
            if "published_before" in claim:
                a, b = (prov(x, where) for x in claim["published_before"])
                da, db = provs[a]["published"], provs[b]["published"]
                if da is None or db is None:
                    raise SystemExit(f"{where}: published_before needs verified publication dates")
                conj += [(f"{a}.published = some {da}", DECIDE), (f"{b}.published = some {db}", DECIDE), (f"{da} < {db}", DECIDE)]
            if "exceeds" in claim:
                (cap_def, cap), (up_def, up) = (numeral_quotes[t] for t in claim["exceeds"])
                conj += [
                    (f"{cap_def}.value = {cap}", DECIDE),
                    (f"{up_def}.value = {up}", DECIDE),
                    (f"exceeds {cap} {up}", f"(exceeds_iff {cap} {up}).2 (by omega)"),
                ]
            for full in claim.get("logic", []):
                conj.append((f"({logic_statement(logic_src, full)})", full))
            body += theorem_block(claim["doc"], name, conj, where)
            case_thms.append(name)
        full_names = [f"{CASES_NS}.{n}" for n in case_thms]
        if case["theorems"] != full_names or case["theorem"] not in full_names:
            raise SystemExit(f"{where}: theorems/theorem do not match the generated theorems {full_names}")
        theorem_names += full_names

    shard_mods = sorted(used_mods)
    lines = (
        ["import PeLaw.Kernel"]
        + [f"import {m}" for m in shard_mods]
        + ["import PeLaw.Logic", "import PeLaw.Hierarchy", ""]
        + [
            "/-!",
            "# PeLaw.HierarchyCases: SPIJ conflicts resolved (or left open) by `PeLaw.Hierarchy`",
            "",
            "Generated by `py/gen_lean.py` from `data/hierarchy.json`, `data/manifest.json` and `data/parsed`.",
            "Do not edit by hand. Article texts are the SPIJ snapshot in `data/parsed`, liveness is checked",
            "against `PeLaw.Data`, and `published` is `fechaPublicacion` in `data/manifest.json` (`YYYYMMDD`).",
            "Every decision is checked by the Lean kernel with `decide +kernel`.",
            "-/",
            "",
            f"namespace {CASES_NS}",
            "open PeLaw PeLaw.Hierarchy",
        ]
        + [f"open {m}" for m in shard_mods]
        + ["", lean_doc("Explicit special-rule registry from data/hierarchy.json: ((special norm, unit), (general norm, unit)).", "special_pairs")]
        + ["def specialPairs : List ((String × String) × (String × String)) := ["]
        + [f"  {p}" + ("," if k < len(pairs) - 1 else "") for k, p in enumerate(pairs)]
        + ["]", "", "/-! ## Provisions -/", ""]
        + prov_lines
        + ["/-! ## SPIJ article texts (data/parsed), as consecutive chunks -/", ""]
    )
    for (norm, art), (tname, chunks) in texts.items():
        lines += [
            lean_doc(f"SPIJ text of {norm} art. {art} (data/parsed/{norm}.json): joinChunks {tname} is the article text.", "texts"),
            f"def {tname} : List String := [",
        ]
        lines += [f"  {lean_str(c)}" + ("," if k < len(chunks) - 1 else "") for k, c in enumerate(chunks)]
        lines += ["]", ""]
    lines += body + [f"end {CASES_NS}", ""]
    (PELAW_DIR / "HierarchyCases.lean").write_text("\n".join(lines), encoding="utf-8")

    model_thms = [f"{HIERARCHY_NS}.{short_name(t, HIERARCHY_NS, 'model.theorems')}" for t in reg["model"]["theorems"]]
    return theorem_names, model_thms


THEOREM_DECL_RE = re.compile(
    r"^\s*(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable)\s+)*theorem\s+([^\s:({\[]+)"
)
NAMESPACE_RE = re.compile(r"^\s*namespace\s+([^\s]+)\s*$")
SECTION_RE = re.compile(r"^\s*section(?:\s+([^\s]+))?\s*$")
END_RE = re.compile(r"^\s*end(?:\s+([^\s]+))?\s*$")


def code_lines(src: str) -> list[str]:
    """Each source line with comments and string literals blanked, so only real declarations match."""
    out: list[str] = []
    depth = 0
    in_str = False
    for line in src.split("\n"):
        buf: list[str] = []
        i = 0
        while i < len(line):
            ch, nxt = line[i], line[i + 1 : i + 2]
            if depth > 0:
                if ch == "/" and nxt == "-":
                    depth += 1
                    i += 2
                    continue
                if ch == "-" and nxt == "/":
                    depth -= 1
                    i += 2
                    continue
                buf.append(" ")
            elif in_str:
                if ch == "\\":
                    buf.append("  ")
                    i += 2
                    continue
                if ch == '"':
                    in_str = False
                buf.append(" ")
            elif ch == "/" and nxt == "-":
                depth += 1
                i += 2
                buf.append("  ")
                continue
            elif ch == "-" and nxt == "-":
                break
            elif ch == "'" and not (buf and (buf[-1].isalnum() or buf[-1] in "_'!?.")):
                # Char literal (`'"'`, `'\n'`, `'“'`), never the prime of an identifier such as `d'`.
                end = line.find("'", i + 3) if nxt == "\\" else (i + 2 if line[i + 2 : i + 3] == "'" else -1)
                if end == -1:
                    buf.append(ch)
                    i += 1
                    continue
                buf.append(" " * (end + 1 - i))
                i = end + 1
                continue
            elif ch == '"':
                in_str = True
                buf.append(" ")
            else:
                buf.append(ch)
            i += 1
        out.append("".join(buf))
    return out


def scan_theorems(path: Path) -> list[tuple[str, int]]:
    """Fully qualified name and 1-based line of every `theorem` declared in a Lean file."""
    scopes: list[tuple[str, str]] = []
    found: list[tuple[str, int]] = []
    for lineno, line in enumerate(code_lines(path.read_text(encoding="utf-8")), start=1):
        if m := NAMESPACE_RE.match(line):
            scopes.append(("namespace", m.group(1)))
        elif m := SECTION_RE.match(line):
            scopes.append(("section", m.group(1) or ""))
        elif m := END_RE.match(line):
            if scopes:
                scopes.pop()
        elif m := THEOREM_DECL_RE.match(line):
            ns = ".".join(name for kind, name in scopes if kind == "namespace")
            found.append((f"{ns}.{m.group(1)}" if ns else m.group(1), lineno))
    return found


def write_theorem_locs(expected: list[str]) -> dict[str, dict]:
    """Locate every theorem on disk, verify each line by reading it back, and write data/theorem_locs.json."""
    files = [PELAW_DIR / name for name in HAND_WRITTEN_MODULES]
    files += sorted((PELAW_DIR / "Refs").glob("*.lean")) + sorted((PELAW_DIR / "Faults").glob("*.lean"))
    files += [PELAW_DIR / name for name in GENERATED_MODULES]
    locs: dict[str, dict] = {}
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        file_lines = path.read_text(encoding="utf-8").split("\n")
        for full, lineno in scan_theorems(path):
            short = full.rsplit(".", 1)[-1] if "." in full else full
            decl = file_lines[lineno - 1]
            if not re.match(rf"^\s*(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable)\s+)*theorem\s+(?:\S+\.)?{re.escape(short)}(?=[\s:({{\[]|$)", decl):
                raise SystemExit(f"{rel}:{lineno} does not declare theorem {full}: {decl!r}")
            if full in locs:
                raise SystemExit(f"theorem {full} declared twice ({locs[full]['file']}:{locs[full]['line']} and {rel}:{lineno})")
            locs[full] = {"file": rel, "line": lineno}
    missing = [t for t in expected if t not in locs]
    if missing:
        raise SystemExit(f"generated theorems not found on disk: {missing[:5]}")
    THEOREM_LOCS_PATH.write_text(json.dumps(locs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return locs


def main() -> int:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    refs_data = json.loads(REFS_PATH.read_text(encoding="utf-8"))
    findings = json.loads(FINDINGS_PATH.read_text(encoding="utf-8"))

    law_vars = generate_data(catalog)
    ref_thms = generate_refs(refs_data, law_vars)
    fault_thms = generate_faults(findings, law_vars)
    case_thms, model_thms = generate_hierarchy_cases(law_vars)
    from tc.lean_gen import generate_tc_cases
    tc_case_thms = generate_tc_cases(law_vars)

    (LEAN_DIR / "PeLaw.lean").write_text(
        "import PeLaw.Kernel\nimport PeLaw.Data\nimport PeLaw.Refs\nimport PeLaw.Faults\nimport PeLaw.Logic\n"
        "import PeLaw.Hierarchy\nimport PeLaw.HierarchyCases\nimport PeLaw.TC\nimport PeLaw.TCCases\n",
        encoding="utf-8",
    )

    locs = write_theorem_locs(ref_thms + fault_thms + case_thms + model_thms + tc_case_thms)

    def in_file(name: str) -> list[str]:
        return [t for t, loc in locs.items() if loc["file"] == f"lean/PeLaw/{name}"]

    kernel_thms = in_file("Kernel.lean")
    logic_thms = in_file("Logic.lean")
    hierarchy_thms = in_file("Hierarchy.lean")
    hierarchy_cases_thms = in_file("HierarchyCases.lean")
    tc_thms = in_file("TC.lean")
    tc_cases_thms = in_file("TCCases.lean")
    if hierarchy_cases_thms != case_thms:
        raise SystemExit("lean/PeLaw/HierarchyCases.lean theorems differ from data/hierarchy.json")
    if tc_cases_thms != tc_case_thms:
        raise SystemExit("lean/PeLaw/TCCases.lean theorems differ from py/tc/lean_gen.py")
    if not set(model_thms) <= set(hierarchy_thms):
        raise SystemExit("data/hierarchy.json model.theorems are not all declared in lean/PeLaw/Hierarchy.lean")

    counts = {
        "kernel_theorems": len(kernel_thms),
        "logic_theorems": len(logic_thms),
        "hierarchy_theorems": len(hierarchy_thms),
        "hierarchy_cases_theorems": len(hierarchy_cases_thms),
        "tc_theorems": len(tc_thms),
        "tc_cases_theorems": len(tc_cases_thms),
        "ref_theorems": len(ref_thms),
        "fault_theorems": len(fault_thms),
        "all_theorems_total": len(locs),
    }
    if sum(v for k, v in counts.items() if k != "all_theorems_total") != len(locs):
        raise SystemExit("data/theorem_locs.json has theorems outside the known PeLaw modules")

    index = {
        "ref_theorems": ref_thms,
        "fault_theorems": fault_thms,
        "total_theorems": len(ref_thms) + len(fault_thms),
        "kernel_theorems": kernel_thms,
        "logic_theorems": logic_thms,
        "hierarchy_theorems": hierarchy_thms,
        "hierarchy_cases_theorems": hierarchy_cases_thms,
        "tc_theorems": tc_thms,
        "tc_cases_theorems": tc_cases_thms,
        "theorem_counts": counts,
        "all_theorems_total": len(locs),
    }
    (ROOT / "data" / "lean_index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print(
        f"Generated sharded Lean modules: {len(law_vars)} laws, "
        f"{len(ref_thms)} ref theorems, {len(fault_thms)} fault theorems, "
        f"{len(hierarchy_cases_thms)} hierarchy case theorems, "
        f"{len(tc_cases_thms)} TC case theorems; "
        f"data/theorem_locs.json: {len(locs)} theorems ({len(kernel_thms)} kernel, {len(logic_thms)} logic, "
        f"{len(hierarchy_thms)} hierarchy, {len(tc_thms)} tc)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
