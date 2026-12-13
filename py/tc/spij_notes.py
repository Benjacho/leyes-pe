"""Seed 1 miner: extract TC editorial notes from raw SPIJ JSON without altering parse_spij.py."""

from __future__ import annotations

import html as html_mod
import json
import re
from pathlib import Path

from .ids import EXP_FIND_RE, try_canonical_exp_id

ROOT = Path(__file__).resolve().parent.parent.parent
RAW_DIR = ROOT / "data" / "raw"
PARSED_DIR = ROOT / "data" / "parsed"
OUT_PATH = ROOT / "data" / "spij_tc_notes.json"

MONTHS_ES = {
    "enero": "01",
    "febrero": "02",
    "marzo": "03",
    "abril": "04",
    "mayo": "05",
    "junio": "06",
    "julio": "07",
    "agosto": "08",
    "setiembre": "09",
    "septiembre": "09",
    "octubre": "10",
    "noviembre": "11",
    "diciembre": "12",
}

PUB_DATE_RE = re.compile(
    r"publicad[oa]\s+el\s+(\d{1,2})\s+(?:de\s+)?"
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|se(?:p)?tiembre|octubre|noviembre|diciembre)"
    r"\s+(?:de\s+|del\s+)?(\d{4})",
    re.IGNORECASE,
)

ART_SPLIT_RE = re.compile(
    r"(?:Art[íi]culo\s+(\d+(?:-[A-Z])?|[IVXLCDM]+)\s*[\.°º\-])",
    re.IGNORECASE,
)

TC_CUE_RE = re.compile(
    r"(?:inconstitucional|PI[-/]TC|AI[-/]TC|PA[-/]TC|AA[-/]TC|PHC[-/]TC|PC[-/]TC|Tribunal\s+Constitucional)",
    re.IGNORECASE,
)


def _strip_html(raw_html: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw_html)
    txt = html_mod.unescape(txt).replace("\xa0", " ")
    return re.sub(r"\s+", " ", txt).strip()


def _extract_pub_date(snippet: str) -> str | None:
    m = PUB_DATE_RE.search(snippet)
    if not m:
        return None
    day = int(m.group(1))
    month = MONTHS_ES[m.group(2).lower()]
    year = int(m.group(3))
    return f"{year:04d}-{month}-{day:02d}"


def _classify_cue(snippet: str) -> str:
    low = snippet.lower()
    if "inconstitucional" in low:
        if "frase" in low or "extremo" in low or "concepto" in low or "referencia" in low:
            return "inconstitucional_parcial"
        if "por conexidad" in low or "por consecuencia" in low:
            return "inconstitucional_conexidad"
        return "inconstitucional"
    if "interpretar" in low or "se interpreta" in low:
        return "interpretativa"
    if "infundada" in low:
        return "infundada"
    return "mencion_tc"


def mine_spij_tc_notes(
    raw_dir: Path = RAW_DIR,
    parsed_dir: Path = PARSED_DIR,
) -> dict:
    """Scan all 85 raw SPIJ JSON files and return deterministic TC note index."""
    notes: list[dict] = []
    by_exp: dict[str, set[str]] = {}
    inconstitucional_by_norm: dict[str, int] = {}

    for raw_path in sorted(raw_dir.glob("*.json")):
        norm_id = raw_path.stem.split("_")[0]
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        blob = raw.get("data", {}).get("texto", "")
        if not isinstance(blob, str) or not blob:
            blob = json.dumps(raw, ensure_ascii=False)
        plain = _strip_html(blob)

        parsed_statuses: dict[str, str] = {}
        parsed_path = parsed_dir / f"{norm_id}.json"
        if parsed_path.is_file():
            pdata = json.loads(parsed_path.read_text(encoding="utf-8"))
            for a in pdata.get("articles", []):
                parsed_statuses[str(a.get("num", ""))] = str(a.get("status", ""))

        # Track article positions across plain text so each TC note binds to its nearest article.
        art_marks = [(m.start(), m.group(1)) for m in ART_SPLIT_RE.finditer(plain)]

        seen_pairs: set[tuple[str, str, str]] = set()
        inc_count = 0
        for m in EXP_FIND_RE.finditer(plain):
            raw_exp = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            cid = try_canonical_exp_id(raw_exp)
            if not cid:
                continue
            start = max(0, m.start() - 220)
            end = min(len(plain), m.end() + 260)
            snippet = plain[start:end].strip()
            if not TC_CUE_RE.search(snippet):
                continue

            # Nearest preceding article marker
            art_num = None
            for pos, anum in art_marks:
                if pos <= m.start():
                    art_num = anum
                else:
                    break

            cue = _classify_cue(snippet)
            if cue.startswith("inconstitucional"):
                inc_count += 1
            pub_date = _extract_pub_date(snippet)
            dedup = (norm_id, cid, art_num or "")
            if dedup in seen_pairs:
                continue
            seen_pairs.add(dedup)
            by_exp.setdefault(cid, set()).add(norm_id)
            notes.append({
                "norm_id": norm_id,
                "article": art_num,
                "article_status_spij": parsed_statuses.get(art_num or "", None) if art_num else None,
                "exp_id": cid,
                "raw_exp": raw_exp,
                "cue": cue,
                "pub_date_note": pub_date,
                "snippet": snippet[:320],
            })

        if inc_count:
            inconstitucional_by_norm[norm_id] = inc_count

    notes.sort(key=lambda r: (r["norm_id"], r["exp_id"], r["article"] or ""))
    pi_exps = sorted(e for e in by_exp if e.endswith("-PI"))
    return {
        "schema": 1,
        "snapshot": "2026-12-10",
        "norms_scanned": len(list(raw_dir.glob("*.json"))),
        "notes_total": len(notes),
        "unique_expedientes": len(by_exp),
        "unique_pi_expedientes": len(pi_exps),
        "norms_with_inconstitucional_notes": len(inconstitucional_by_norm),
        "inconstitucional_by_norm": dict(sorted(inconstitucional_by_norm.items())),
        "pi_expedientes": {e: sorted(by_exp[e]) for e in pi_exps},
        "notes": notes,
    }


def main() -> int:
    report = mine_spij_tc_notes()
    OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"spij_tc_notes: scanned={report['norms_scanned']} notes={report['notes_total']} "
        f"unique_exps={report['unique_expedientes']} pi_exps={report['unique_pi_expedientes']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
