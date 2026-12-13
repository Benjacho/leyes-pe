"""Deterministic TC document fetcher, fallo extractor and SHA-256 verifier.

Host-allowlisted (tc.gob.pe, elperuano.pe, spij.minjus.gob.pe, datosabiertos.gob.pe).
Zero OCR fallback: native PDF text (`pdftotext`) or official TC HTML (`cp1252`/UTF-8) only.
"""

from __future__ import annotations

import argparse
import hashlib
import html as html_mod
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from .ids import is_allowed_host

ROOT = Path(__file__).resolve().parent.parent.parent
CATALOG_PATH = ROOT / "data" / "tc_catalog.json"
RAW_DIR = ROOT / "data" / "tc_raw"
TEXT_DIR = ROOT / "data" / "tc_text"

USER_AGENT = "leyes-pe/0.4.0 (+https://leyes-pe.crafter.ing)"
FALLO_RE = re.compile(r"(?:III\.|VII\.)?\s*FALLO|HA\s+RESUELTO|REVOCA\s+en\s+el\s+extremo", re.IGNORECASE)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def extract_text_from_html(raw: bytes) -> str:
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw.decode("cp1252", errors="replace")
    decoded = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", decoded, flags=re.S | re.I)
    decoded = re.sub(r"<br\s*/?>", "\n", decoded, flags=re.I)
    decoded = re.sub(r"</(?:p|div|li|tr|h\d)>", "\n", decoded, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", decoded)
    txt = html_mod.unescape(txt).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.splitlines()]
    return "\n".join(ln for ln in lines if ln) + "\n"


def extract_text_from_pdf(pdf_path: Path) -> str:
    proc = subprocess.run(
        ["pdftotext", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def extract_fallo_excerpt(full_text: str, max_chars: int = 4500) -> str:
    """Slice deterministic fallo region starting near HA RESUELTO / FALLO."""
    m = re.search(r"HA\s+RESUELTO", full_text, re.IGNORECASE)
    if m:
        start = max(0, m.start() - 180)
        return full_text[start : m.start() + max_chars].strip() + "\n"
    m2 = FALLO_RE.search(full_text)
    if m2:
        start = max(0, m2.start() - 120)
        return full_text[start : m2.start() + max_chars].strip() + "\n"
    return full_text[-max_chars:].strip() + "\n"


def fetch_url(url: str, timeout: int = 25) -> bytes:
    if not is_allowed_host(url):
        raise ValueError(f"Host not in TC allowlist: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def verify_catalog(catalog_path: Path = CATALOG_PATH, raw_dir: Path = RAW_DIR, text_dir: Path = TEXT_DIR) -> list[str]:
    """Verify catalog allowlist, SHA-256 integrity of cached raw docs, and committed fallo text."""
    errors: list[str] = []
    cat = json.loads(catalog_path.read_text(encoding="utf-8"))
    for entry in cat.get("entries", []):
        eid = entry["id"]
        for doc in entry.get("docs", []):
            url = doc.get("url", "")
            if not is_allowed_host(url):
                errors.append(f"{eid}: disallowed host in {url}")
            sha = doc.get("sha256", "")
            if len(sha) != 64 or not re.fullmatch(r"[0-9a-f]{64}", sha):
                errors.append(f"{eid}: invalid sha256 {sha!r}")
            ext = ".html" if url.lower().endswith((".html", ".htm")) else ".pdf"
            raw_file = raw_dir / f"{eid}{ext}"
            if doc.get("kind") == "sentencia" and raw_file.is_file():
                actual = sha256_bytes(raw_file.read_bytes())
                if actual != sha:
                    errors.append(f"{eid}: raw file sha mismatch ({actual[:12]} != {sha[:12]})")
        fallo_file = text_dir / f"{eid}.fallo.txt"
        if not fallo_file.is_file():
            errors.append(f"{eid}: missing committed fallo text {fallo_file.relative_to(ROOT)}")
        else:
            tsha = sha256_bytes(fallo_file.read_bytes())
            if entry.get("fallo_sha256") and entry["fallo_sha256"] != tsha:
                errors.append(f"{eid}: fallo_sha256 mismatch ({tsha[:12]} != {entry['fallo_sha256'][:12]})")
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify or fetch TC catalog documents.")
    ap.add_argument("--check", action="store_true", help="Verify catalog allowlist and hashes offline")
    args = ap.parse_args(argv)
    if args.check:
        errs = verify_catalog()
        if errs:
            for e in errs:
                print("FAIL:", e)
            return 1
        print("tc_fetch --check PASSED")
        return 0
    print("Use --check to verify catalog integrity.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
