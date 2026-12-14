#!/usr/bin/env python3
"""Build the deterministic leyes-pe open dataset release (Python stdlib only).

Reads the audited artifacts in this repository and writes six ready-to-load files:

  leyes-pe-articulos.jsonl      one row per SPIJ article (85 norms, 11 032 rows)
  leyes-pe-congreso-2026.jsonl  one row per 2026-2031 bicameral bill (1 155 rows)
  leyes-pe-hallazgos.jsonl      published SPIJ findings + Congress collisions
  leyes-pe-obsidian-vault.zip   Obsidian vault built by py/export_obsidian.py
  manifest.json                 SPIJ SHA-256 snapshot manifest + release metadata
  SHA256SUMS.txt                sha256sum-compatible checksums of the five files above

Every row is sorted and serialized deterministically, so two runs over the same
inputs produce byte-identical files. Descriptive metadata is normalized to ASCII
hyphens (no em/en dashes); statutory `text` and `quote` fields stay verbatim.
`--check` compares the JSONL/manifest bytes and verifies the vault through
`export_obsidian.check()` (its internal vault-manifest.json), so the zip
container metadata never causes cross-platform false drift.

Usage:
  python3 py/export_dataset.py --out /tmp/leyes-pe-release-v0.3.0
  python3 py/export_dataset.py --out /tmp/leyes-pe-release-v0.3.0 --check
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_obsidian  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PARSED = DATA / "parsed"
CATALOG_PATH = ROOT / "catalog" / "pilot.json"
MANIFEST_PATH = DATA / "manifest.json"
CENSUS_PATH = DATA / "congreso_census_2026.json"
COLLISIONS_PATH = DATA / "congreso_collisions.json"
WEB_DATA_PATH = ROOT / "web" / "data.json"
BUILD_WEB_PATH = ROOT / "py" / "build_web.py"

RELEASE_NAME = "leyes-pe"
RELEASE_VERSION = "v0.5.0"
SITE = "https://leyes-pe.crafter.ing"
LICENSE_CODE = "MIT"
LICENSE_DATA = (
    "Dominio público: textos oficiales del Estado peruano (Decreto Legislativo N.° 822, artículo 9). "
    "Se distribuyen sin fines de lucro, con cita de la fuente oficial SPIJ (MINJUSDH) y SPLey (Congreso)."
)

F_ARTS = "leyes-pe-articulos.jsonl"
F_CONGRESO = "leyes-pe-congreso-2026.jsonl"
F_FINDINGS = "leyes-pe-hallazgos.jsonl"
F_VAULT = "leyes-pe-obsidian-vault.zip"
F_MANIFEST = "manifest.json"
F_SUMS = "SHA256SUMS.txt"

CHAMBER_ORDER = {"Diputados": 0, "Senado": 1, "Congreso": 2}


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _meta(value):
    """Normalize descriptive metadata: ASCII hyphens, no em/en dashes."""
    if not isinstance(value, str):
        return value
    return value.replace("\u2014", "-").replace("\u2013", "-")


def _ramas(manifest: dict) -> dict[str, str]:
    """Law id -> rama key. Authoritative map lives in py/build_web.py (RAMA_OF)."""
    rama_of: dict[str, str] = {}
    if BUILD_WEB_PATH.exists():
        src = BUILD_WEB_PATH.read_text(encoding="utf-8")
        block = re.search(r"^RAMA_OF = \{(.*?)^\}", src, re.S | re.M)
        if block:
            rama_of = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block.group(1)))
    if not rama_of and WEB_DATA_PATH.exists():
        for law in _load_json(WEB_DATA_PATH).get("laws") or []:
            if law.get("rama"):
                rama_of[law["id"]] = law["rama"]
    for norm in manifest.get("norms") or []:
        if norm.get("tier") == "regional" and norm["id"] not in rama_of:
            rama_of[norm["id"]] = "descentralizacion"
    return rama_of


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_articles(manifest: dict) -> tuple[list[dict], int]:
    rama_of = _ramas(manifest)
    catalog = _load_json(CATALOG_PATH)
    rows: list[dict] = []
    unknown_rama: list[str] = []
    for norm in catalog["norms"]:
        path = PARSED / f"{norm['id']}.json"
        if not path.exists():
            continue
        parsed = _load_json(path)
        rama = rama_of.get(norm["id"])
        if rama is None:
            unknown_rama.append(norm["id"])
        spij_id = parsed.get("spij_id") or norm.get("spij_id") or ""
        titulo = parsed.get("short_name") or norm.get("short_name") or norm["id"]
        for art in parsed.get("articles") or []:
            rows.append(
                {
                    "law_id": norm["id"],
                    "titulo": _meta(titulo),
                    "rama": rama,
                    "spij_id": spij_id,
                    "spij_url": f"https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/{spij_id}",
                    "art": art.get("num", ""),
                    "heading": art.get("header", ""),
                    "status": art.get("status", ""),
                    "text": art.get("text", ""),
                }
            )
    if unknown_rama:
        print(f"WARN: {len(unknown_rama)} norms without rama: {', '.join(sorted(unknown_rama))}", file=sys.stderr)
    return rows, len(unknown_rama)


def build_congreso() -> tuple[list[dict], dict]:
    census = _load_json(CENSUS_PATH)
    rows = [
        {
            "id": bill.get("id", ""),
            "camara": _meta(bill.get("camara", "")),
            "fecha": bill.get("fecha", ""),
            "estado": _meta(bill.get("estado", "")),
            "proponente": _meta(bill.get("proponente", "")),
            "autor": _meta(bill.get("autor", "")),
            "titulo": _meta(bill.get("titulo", "")),
            "url": bill.get("url", ""),
            "scanned": bool(bill.get("scanned")),
        }
        for bill in census.get("bills") or []
    ]
    rows.sort(key=lambda r: (CHAMBER_ORDER.get(r["camara"], 9), r["id"]))
    meta = {
        "captured_at_utc": census.get("captured_at_utc", ""),
        "periodo": census.get("periodo", ""),
        "by_chamber": census.get("by_chamber", {}),
    }
    return rows, meta


def build_findings() -> tuple[list[dict], dict]:
    web = _load_json(WEB_DATA_PATH)
    entries = web.get("entries") or []
    collisions = _load_json(COLLISIONS_PATH).get("findings") or []

    rowsa: list[dict] = []
    for entry in entries:
        theorems = [t for t in (entry.get("theorems") or []) if t]
        rowsa.append(
            {
                "id": entry.get("id", ""),
                "fuente": "spij",
                "origen": entry.get("origin", ""),
                "estado": entry.get("status", ""),
                "tipo": _meta(entry.get("type", "")),
                "kind": entry.get("kind", ""),
                "rama": entry.get("rama", ""),
                "law_id": entry.get("law", ""),
                "art": entry.get("art", ""),
                "dst_law_id": entry.get("dst"),
                "dst_art": entry.get("dstArt"),
                "agency": entry.get("agency"),
                "titulo": _meta(entry.get("title", "")),
                "resumen": _meta(entry.get("summary", "")),
                "impacto": _meta(entry.get("impact") or ""),
                "cita_literal": entry.get("quote", ""),
                "cita_oficial": _meta(entry.get("cite", "")),
                "procedencia": _meta(entry.get("provenance", "")),
                "note": _meta(entry.get("note") or ""),
                "retenido": bool(entry.get("hold")),
                "theorems": theorems,
                "url": f"{SITE}/#h-{entry.get('id', '')}",
            }
        )
    rowsa.sort(key=lambda r: r["id"])

    rowsb: list[dict] = []
    for col in collisions:
        rowsb.append(
            {
                "id": col.get("id", ""),
                "fuente": "congreso",
                "proyecto_ley": col.get("proyecto_ley", ""),
                "categoria": _meta(col.get("category", "")),
                "severidad": _meta(col.get("severity", "")),
                "titulo": _meta(col.get("title", "")),
                "bill_art": col.get("bill_art", ""),
                "bill_quote": col.get("bill_quote", ""),
                "law_id": col.get("law_id", ""),
                "law_art": col.get("law_art", ""),
                "law_quote": col.get("law_quote", ""),
                "explicacion": _meta(col.get("explanation", "")),
                "impacto_practico": _meta(col.get("practical_impact", "")),
                "autocritica": _meta(col.get("self_refutation_check", "")),
                "modelos": sorted(col.get("models") or []),
                "acuerdo": _meta(col.get("agreement", "")),
                "cita_verificada": bool(col.get("quote_verified")),
                "theorems": [],
            }
        )
    rowsb.sort(key=lambda r: r["id"])

    meta = {
        "spij": len(rowsa),
        "congreso": len(rowsb),
        "spij_by_status": _count(rowsa, "estado"),
        "congreso_by_severidad": _count(rowsb, "severidad"),
    }
    return rowsa + rowsb, meta


def _lemmas_audited() -> int | None:
    path = DATA / "lean_index.json"
    if not path.exists():
        return None
    index = _load_json(path)
    return (index.get("theorem_counts") or {}).get("all_theorems_total") or index.get("total_theorems")


def _count(rows: list[dict], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        out[row.get(key, "")] = out.get(row.get(key, ""), 0) + 1
    return dict(sorted(out.items()))


def _jsonl(rows: list[dict]) -> bytes:
    return "".join(_dumps(row) + "\n" for row in rows).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def build_vault() -> bytes:
    """Build the Obsidian vault zip through py/export_obsidian.py (validated before it is written)."""
    with tempfile.TemporaryDirectory(prefix="leyes-pe-vault-") as tmp:
        target = Path(tmp) / F_VAULT
        export_obsidian.build(target, tag=RELEASE_VERSION)
        return target.read_bytes()


def vault_stats(payload: bytes) -> dict:
    """Stats read back from the zip itself, so a verified on-disk vault yields the same manifest and sums."""
    with zipfile.ZipFile(io.BytesIO(payload)) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        inner = zf.read(f"{export_obsidian.VAULT_DIR}/{export_obsidian.MANIFEST_NAME}")
    return {"files": len(names), "ref_links": export_obsidian.EXPECTED["ref_links"], "manifest_sha256": _sha256(inner)}


def build(vault: bytes | None = None) -> tuple[dict[str, bytes], dict]:
    manifest_src = _load_json(MANIFEST_PATH)
    articles, unknown_rama = build_articles(manifest_src)
    if not articles:
        raise SystemExit("data/parsed is empty; run py/fetch_spij.py and py/parse_spij.py first")
    summary_path = DATA / "summary.json"
    if summary_path.exists():
        expected = _load_json(summary_path).get("articles_total")
        if expected and expected != len(articles):
            print(f"WARN: {len(articles)} articles parsed vs {expected} in data/summary.json", file=sys.stderr)
    congreso, congreso_meta = build_congreso()
    if not congreso:
        raise SystemExit("data/congreso_census_2026.json has no bills; run py/congreso_ci.py first")
    findings, findings_meta = build_findings()

    if vault is None:
        vault = build_vault()
    vstats = vault_stats(vault)
    payloads = {
        F_ARTS: _jsonl(articles),
        F_CONGRESO: _jsonl(congreso),
        F_FINDINGS: _jsonl(findings),
        F_VAULT: vault,
    }
    files = [
        {
            "name": name,
            "rows": rows,
            "bytes": len(payloads[name]),
            "sha256": _sha256(payloads[name]),
        }
        for name, rows in ((F_ARTS, len(articles)), (F_CONGRESO, len(congreso)), (F_FINDINGS, len(findings)))
    ]
    files.append({
        "name": F_VAULT,
        "files": vstats["files"],
        "bytes": len(vault),
        "sha256": _sha256(vault),
        "vault_manifest_sha256": vstats["manifest_sha256"],
    })

    release = {
        "name": RELEASE_NAME,
        "version": RELEASE_VERSION,
        "site": SITE,
        "license": {"code": LICENSE_CODE, "data": LICENSE_DATA},
        "sources": {
            "spij": "MINJUSDH SPIJ (spij.minjus.gob.pe), snapshot per data/manifest.json",
            "spley": "Congreso de la República, SPLey v3.5.0, periodo 2026-2031",
            "repo": "https://github.com/crafter-research/leyes-pe",
        },
        "counts": {
            "norms": len({row["law_id"] for row in articles}),
            "articulos": len(articles),
            "congreso_bills": len(congreso),
            "hallazgos_spij": findings_meta["spij"],
            "hallazgos_congreso": findings_meta["congreso"],
            "hallazgos_total": len(findings),
            "lemmas_auditados": _lemmas_audited(),
            "vault_files": vstats["files"],
            "vault_wikilinks": vstats["ref_links"],
        },
        "schema": {
            F_ARTS: ["law_id", "titulo", "rama", "spij_id", "spij_url", "art", "heading", "status", "text"],
            F_CONGRESO: ["id", "camara", "fecha", "estado", "proponente", "autor", "titulo", "url", "scanned"],
            F_FINDINGS: "SPIJ rows carry `theorems` (Lean 4 names); Congress rows cite bill and law quotes verbatim",
            F_VAULT: "leyes-pe-vault/: Normas/, Hallazgos/, Congreso/, Ramas/, .obsidian/ and vault-manifest.json (SHA-256 per file)",
        },
        "notes": [
            "`text` and `*_quote` fields are verbatim official text; descriptive metadata uses ASCII hyphens only.",
            "Congress collisions are verified by verbatim quote matching, not by Lean certificates.",
            "Vault wikilinks are emitted only from the remisiones proved live in Lean 4; verify the zip with its vault-manifest.json.",
        ],
        "finding_status": findings_meta["spij_by_status"],
        "collision_severity": findings_meta["congreso_by_severidad"],
        "congreso_census": congreso_meta,
        "norms_without_rama": unknown_rama,
        "files": files,
        "checksums": F_SUMS,
        "manifest": F_MANIFEST,
    }

    manifest = dict(manifest_src)
    manifest["release"] = release
    payloads[F_MANIFEST] = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")

    sums = [(files_row["name"], files_row["sha256"]) for files_row in files]
    sums.append((F_MANIFEST, _sha256(payloads[F_MANIFEST])))
    payloads[F_SUMS] = "".join(f"{digest}  {name}\n" for name, digest in sums).encode("utf-8")
    return payloads, release


def _summary(out: Path, release: dict) -> None:
    print(f"leyes-pe {RELEASE_VERSION} -> {out}")
    print(f"  normas            {release['counts']['norms']}")
    print(f"  articulos         {release['counts']['articulos']:,}")
    print(f"  congreso bills    {release['counts']['congreso_bills']:,}")
    print(f"  hallazgos spij    {release['counts']['hallazgos_spij']:,}")
    print(f"  hallazgos congreso{release['counts']['hallazgos_congreso']:>4}")
    print(f"  vault files       {release['counts']['vault_files']:>4} ({release['counts']['vault_wikilinks']:,} wikilinks)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the leyes-pe open dataset release.")
    ap.add_argument("--out", default=f"/tmp/leyes-pe-release-{RELEASE_VERSION}", help="output directory")
    ap.add_argument("--check", action="store_true", help="exit 1 if the release in --out differs from a fresh build")
    args = ap.parse_args()
    out = Path(args.out).expanduser().resolve()

    if args.check:
        if not out.is_dir():
            print(f"CHECK FAILED: {out} does not exist")
            return 1
        drift = []
        vault_path = out / F_VAULT
        vault = None
        if not vault_path.exists():
            drift.append(f"{F_VAULT}: missing")
        elif export_obsidian.check(vault_path, RELEASE_VERSION) != 0:
            drift.append(f"{F_VAULT}: vault-manifest.json or a note differs from a fresh build")
        else:
            vault = vault_path.read_bytes()
        payloads, release = build(vault)
        _summary(out, release)
        for name, payload in payloads.items():
            if name == F_VAULT:
                continue
            target = out / name
            if not target.exists():
                drift.append(f"{name}: missing")
            elif target.read_bytes() != payload:
                drift.append(f"{name}: differs")
        for item in drift:
            print(f"  DRIFT {item}")
        if drift:
            print(f"CHECK FAILED: {len(drift)} file(s) drifted")
            return 1
        print(f"CHECK PASSED: {len(payloads)} files match a fresh build ({F_VAULT} verified by its vault-manifest.json)")
        return 0

    payloads, release = build()
    _summary(out, release)
    out.mkdir(parents=True, exist_ok=True)
    for name, payload in sorted(payloads.items()):
        (out / name).write_bytes(payload)
    for name, payload in sorted(payloads.items()):
        print(f"  {name:<32} {len(payload):>12,} bytes  {_sha256(payload)[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
