"""Pure anti-false-positive gate for Tribunal Constitucional (TC) rulings and precedents.

Hardened after 2-family independent review (GPT-6.2 Sol + Claude Opus 5.5):
  1. Five affirmative votes (LOTC art. 5) for PI expulsions; non-expelling PI counts < 5 votes;
     5 votes for post-2021 precedents (Ley 31307 art. VI TP) or explicit `quorum_verificado: false`.
  2. Exact next day after El Peruano (Const. art. 204) when `diferido == "ninguno"` and `not tax74`.
  3. Explicit structured `diferido` (`{hasta, tipo, cita}`) and explicit `tax74_cita` when `tax74=true`.
  4. Partial phrase expulsion (`expulsa_frase`) requires non-empty `objetivo.frase` verbatim inside `cita_fallo`.
  5. Text version (`version_objetivo.since`) mandatory for expulsions and `<= el_peruano`.
  6. Precedent graph closure, chronological acyclicity, overrule consistency, and post-2021 quorum flag.
  7. Subsequent autos + binding review to BOTH `sentencia_sha256` AND `fallo_sha256` + host allowlist check.
  8. Scanned OCR requires explicit `transcripcion_manual=true`.
  9. `concordancia_spij == "sin_nota"` requires `reviewer_role == "abogado"`.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .ids import is_allowed_host, next_day, parse_iso_yyyymmdd, try_canonical_exp_id

ROOT = Path(__file__).resolve().parent.parent.parent
TC_TEXT_DIR = ROOT / "data" / "tc_text"

REQUIRED_CHECKS = (
    "votos",
    "publicacion",
    "diferido",
    "alcance",
    "version_objetivo",
    "posteriores",
)

EXPEL_EFECTOS = frozenset({
    "expulsa_norma",
    "expulsa_articulo",
    "expulsa_unidad",
    "expulsa_frase",
})

VALID_EFECTOS = EXPEL_EFECTOS | frozenset({
    "expulsa_sentido",
    "interpreta",
    "exhorta",
    "precedente",
    "deja_sin_efecto_precedente",
    "precisa_precedente",
    "control_difuso_inter_partes",
    "ninguno",
})

VALID_SENTIDOS = frozenset({
    "fundada",
    "fundada_en_parte",
    "infundada",
    "infundada_sin_cinco_votos",
    "improcedente",
})

VALID_CONCORDANCIA = frozenset({
    "nota_y_texto_limpio",
    "nota_con_texto",
    "sin_nota",
    "no_aplica",
})

FALLO_MARKER_RE = re.compile(r"\b(?:HA\s+RESUELTO|FALLA|RESUELVE|REVOCA)\b", re.IGNORECASE)
DEFERRED_CUE_RE = re.compile(r"\b(?:vacatio|diferir|exhortar|hasta\s+que)\b", re.IGNORECASE)
LEY_31307_EFFECTIVE = 20210724


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _fallo_region(text: str) -> str | None:
    m = FALLO_MARKER_RE.search(text or "")
    if not m:
        return None
    return text[m.start():]


def _quote_in_fallo(quote: str, fallo_text: str) -> bool:
    if not quote or not fallo_text:
        return False
    if quote in fallo_text:
        return True
    return _norm_ws(quote) in _norm_ws(fallo_text)


def _check_fundada_substring_trap(quote: str, sentido: str) -> bool:
    """Prevent 'FUNDADA' matching inside 'INFUNDADA' when asserting a founded ruling."""
    if sentido in ("fundada", "fundada_en_parte") and "FUNDADA" in quote.upper():
        if re.search(r"INFUNDADA", quote, re.IGNORECASE) and not re.search(r"(?<!IN)FUNDADA", quote, re.IGNORECASE):
            return False
    return True


def validate_precedent_graph(precedents_doc: dict) -> list[str]:
    """Validate precedent catalog closure, chronological acyclicity, overrule consistency and post-2021 quorum."""
    errors: list[str] = []
    entries = precedents_doc.get("precedents", [])
    by_id: dict[str, dict] = {}
    for row in entries:
        rid = row.get("id", "")
        if not rid or try_canonical_exp_id(rid) != rid:
            errors.append(f"precedent invalid canonical id: {rid!r}")
            continue
        if rid in by_id:
            errors.append(f"duplicate precedent id: {rid}")
        by_id[rid] = row

    overruled_ids: set[str] = set()
    for edge in precedents_doc.get("edges", []):
        kind = edge.get("kind")
        newer_id = edge.get("newer")
        older_id = edge.get("older")
        if kind not in ("overrules", "specifies"):
            errors.append(f"invalid precedent edge kind: {kind!r}")
            continue
        if newer_id not in by_id or older_id not in by_id:
            errors.append(f"precedent edge references unknown node: {newer_id} -> {older_id}")
            continue
        n_pub = parse_iso_yyyymmdd(by_id[newer_id]["pub_date"])
        o_pub = parse_iso_yyyymmdd(by_id[older_id]["pub_date"])
        if not (o_pub < n_pub):
            errors.append(f"precedent edge not strictly newer: {newer_id} ({n_pub}) -> {older_id} ({o_pub})")
        if kind == "overrules":
            overruled_ids.add(older_id)

    for rid, row in by_id.items():
        if rid in overruled_ids and row.get("status") == "vigente" and not row.get("partial_overrule"):
            errors.append(f"overruled precedent still marked vigente without partial_overrule: {rid}")
        pub = parse_iso_yyyymmdd(row["pub_date"])
        votes = row.get("votes")
        node_kind = row.get("node_kind", "precedente_vinculante")
        if pub >= LEY_31307_EFFECTIVE and node_kind != "precision_jurisprudencial":
            if votes is None:
                if row.get("quorum_verificado") is not False:
                    errors.append(
                        f"post-2021 precedent {rid} has votes=None without explicit quorum_verificado=false"
                    )
            elif votes < 5:
                errors.append(f"post-2021 precedent {rid} has votes={votes} < 5 (Ley 31307 art. VI TP)")

    return errors


def evaluate_ruling(
    ruling: dict,
    cat_entry: dict | None,
    review: dict | None,
    fallo_text: str | None,
) -> tuple[bool, list[str]]:
    """Pure decision gate for a single TC ruling. Returns `(publishable, reasons)`."""
    reasons: list[str] = []
    rid = ruling.get("id", "")

    if cat_entry is None:
        return False, [f"{rid}: missing from tc_catalog.json"]
    if review is None:
        return False, [f"{rid}: no human review in tc_reviews.json"]
    if review.get("verdict") != "confirmado":
        return False, [f"{rid}: review verdict is {review.get('verdict')!r}, not 'confirmado'"]

    docs = cat_entry.get("docs", [])
    sent_docs = [d for d in docs if d.get("kind") == "sentencia"]
    if not sent_docs:
        return False, [f"{rid}: catalog has no sentencia document"]
    sent_doc = sent_docs[0]
    if not is_allowed_host(sent_doc.get("url", "")):
        reasons.append(f"{rid}: sentencia URL host not in allowlist: {sent_doc.get('url')!r}")

    expected_sha = sent_doc.get("sha256", "")
    if not expected_sha or len(expected_sha) != 64:
        reasons.append(f"{rid}: invalid sentencia sha256")
    if ruling.get("sentencia_sha256") != expected_sha:
        reasons.append(f"{rid}: ruling sentencia_sha256 mismatch with catalog")
    if review.get("sentencia_sha256") != expected_sha:
        reasons.append(f"{rid}: review sentencia_sha256 mismatch with catalog")

    # Bind review to verified fallo excerpt hash too (Sol P3)
    expected_fallo_sha = cat_entry.get("fallo_sha256") or ruling.get("fallo_sha256")
    if expected_fallo_sha and review.get("fallo_sha256") != expected_fallo_sha:
        reasons.append(f"{rid}: review fallo_sha256 mismatch with extracted fallo")

    # Trap 8: OCR text cannot back exact fallo witness unless explicitly marked manual transcription
    if sent_doc.get("text_method") == "ocr" and not review.get("transcripcion_manual"):
        reasons.append(f"{rid}: OCR-only document requires transcripcion_manual=true")

    checks = review.get("checks") or {}
    missing_checks = [k for k in REQUIRED_CHECKS if checks.get(k) is not True]
    if missing_checks:
        reasons.append(f"{rid}: incomplete review checks: {missing_checks}")

    # Trap 7: subsequent autos
    post_shas = {
        d.get("sha256")
        for d in docs
        if d.get("kind") in ("aclaracion", "subsanacion", "nulidad", "ejecucion") and d.get("sha256")
    }
    reviewed_posts = set(review.get("posteriores_revisados") or [])
    unreviewed = sorted(post_shas - reviewed_posts)
    if unreviewed:
        reasons.append(f"{rid}: unreviewed subsequent TC autos: {unreviewed}")

    pub = ruling.get("publicacion") or {}
    pub_iso = pub.get("el_peruano")
    eff_iso = pub.get("efecto_desde")
    tax74 = bool(pub.get("tax74"))
    is_pi = rid.endswith("-PI")

    # Trap 3: diferido structure validation (Sol P4)
    diferido = pub.get("diferido")
    if diferido is None:
        reasons.append(f"{rid}: publicacion.diferido is null (must be 'ninguno' or explicit object)")
    elif diferido != "ninguno":
        if not isinstance(diferido, dict) or not (diferido.get("hasta") and diferido.get("cita")) or diferido.get("tipo") not in ("plazo", "condicion"):
            reasons.append(f"{rid}: publicacion.diferido object must define hasta, tipo (plazo|condicion), and cita")

    if tax74 and not (pub.get("tax74_cita") or "").strip():
        reasons.append(f"{rid}: tax74=true requires explicit publicacion.tax74_cita (Ley 31307 art. 80)")

    fallo_region = _fallo_region(fallo_text or "")
    if fallo_region is None:
        reasons.append(f"{rid}: fallo text missing HA RESUELTO / FALLA / REVOCA marker")
    elif diferido == "ninguno" and DEFERRED_CUE_RE.search(fallo_region) and not (review.get("nota") or "").strip():
        reasons.append(f"{rid}: fallo mentions vacatio/exhortar/diferir but diferido='ninguno' has no review nota")

    votos = ruling.get("votos") or {}
    conformes = votos.get("conformes", 0)
    magistrados = votos.get("magistrados", 0)
    if magistrados and conformes > magistrados:
        reasons.append(f"{rid}: votos.conformes ({conformes}) > votos.magistrados ({magistrados})")

    disps = ruling.get("disposiciones") or []
    if not disps:
        reasons.append(f"{rid}: empty disposiciones list")

    has_expulsion = any(d.get("efecto") in EXPEL_EFECTOS for d in disps)
    has_conexidad = any(d.get("conexidad") for d in disps)
    has_primary_expel = any((not d.get("conexidad")) and d.get("efecto") in EXPEL_EFECTOS for d in disps)
    if has_conexidad and not has_primary_expel:
        reasons.append(f"{rid}: conexidad count requires at least one primary non-conexidad expelling count (Ley 31307 art. 77)")

    if has_expulsion:
        if not is_pi:
            reasons.append(f"{rid}: non-PI ruling cannot have expulsion effect")
        if conformes < 5:
            reasons.append(f"{rid}: expulsion requires >= 5 affirmative votes (got {conformes})")
        if not pub_iso or not eff_iso:
            reasons.append(f"{rid}: expulsion requires verified el_peruano and efecto_desde dates")
        else:
            pub_num = parse_iso_yyyymmdd(pub_iso)
            eff_num = parse_iso_yyyymmdd(eff_iso)
            expected_next = next_day(pub_num)
            if not tax74:
                if eff_num < expected_next:
                    reasons.append(f"{rid}: efecto_desde ({eff_iso}) before next day after El Peruano ({pub_iso})")
                elif diferido == "ninguno" and eff_num != expected_next:
                    reasons.append(
                        f"{rid}: efecto_desde ({eff_iso}) != next day ({expected_next}) while diferido='ninguno'"
                    )

    for d in disps:
        sentido = d.get("sentido", "")
        efecto = d.get("efecto", "")
        conc = d.get("concordancia_spij", "")
        if sentido not in VALID_SENTIDOS:
            reasons.append(f"{rid}#{d.get('n')}: invalid sentido {sentido!r}")
        if efecto not in VALID_EFECTOS:
            reasons.append(f"{rid}#{d.get('n')}: invalid efecto {efecto!r}")
        if conc not in VALID_CONCORDANCIA:
            reasons.append(f"{rid}#{d.get('n')}: invalid concordancia_spij {conc!r}")
        if conc == "sin_nota" and review.get("reviewer_role") != "abogado":
            reasons.append(f"{rid}#{d.get('n')}: concordancia_spij='sin_nota' requires reviewer_role='abogado'")

        count_votes = d.get("votos_conformes", conformes)
        if efecto in EXPEL_EFECTOS and count_votes < 5:
            reasons.append(f"{rid}#{d.get('n')}: count votes ({count_votes}) < 5 for {efecto}")
        if is_pi and efecto not in EXPEL_EFECTOS and count_votes >= 5:
            reasons.append(f"{rid}#{d.get('n')}: non-expelling PI count cannot have {count_votes} >= 5 votes for unconstitutionality")

        # Trap 4: expulsa_frase must carry frase verbatim inside cita_fallo (Opus P1)
        obj = d.get("objetivo") or {}
        cita = d.get("cita_fallo", "")
        if efecto == "expulsa_frase":
            frase = (obj.get("frase") or "").strip()
            if not frase:
                reasons.append(f"{rid}#{d.get('n')}: expulsa_frase requires non-empty objetivo.frase")
            elif not _quote_in_fallo(frase, cita):
                reasons.append(f"{rid}#{d.get('n')}: objetivo.frase not found verbatim inside cita_fallo")

        # Trap 5: version_objetivo.since is mandatory on expulsions (Sol P3)
        ver = d.get("version_objetivo") or {}
        if efecto in EXPEL_EFECTOS:
            if not ver.get("since"):
                reasons.append(f"{rid}#{d.get('n')}: expulsion requires version_objetivo.since")
            elif pub_iso and parse_iso_yyyymmdd(ver["since"]) > parse_iso_yyyymmdd(pub_iso):
                reasons.append(f"{rid}#{d.get('n')}: version_objetivo.since is after ruling publication")

        if not _check_fundada_substring_trap(cita, sentido):
            reasons.append(f"{rid}#{d.get('n')}: substring trap ('FUNDADA' inside 'INFUNDADA')")
        if fallo_region and not _quote_in_fallo(cita, fallo_region):
            reasons.append(f"{rid}#{d.get('n')}: cita_fallo not found verbatim after fallo marker")

    return len(reasons) == 0, reasons


def publishable(
    catalog: dict,
    rulings: dict,
    reviews: dict,
    precedents: dict | None = None,
    texts: dict[str, str] | None = None,
    text_dir: Path = TC_TEXT_DIR,
) -> dict:
    """Evaluate every ruling and precedent catalog; return publishable items and gate diagnostics."""
    cat_map = {e["id"]: e for e in catalog.get("entries", [])}
    rev_map = {r["ruling_id"]: r for r in reviews.get("reviews", [])}

    published: list[dict] = []
    rejected: list[dict] = []

    for r in rulings.get("rulings", []):
        rid = r["id"]
        if texts is not None:
            fallo_txt = texts.get(rid)
        else:
            p = text_dir / f"{rid}.fallo.txt"
            fallo_txt = p.read_text(encoding="utf-8") if p.is_file() else None
        ok, reasons = evaluate_ruling(r, cat_map.get(rid), rev_map.get(rid), fallo_txt)
        if ok:
            published.append({**r, "catalog": cat_map[rid], "review": rev_map[rid]})
        else:
            rejected.append({"id": rid, "reasons": reasons})

    prec_errors = validate_precedent_graph(precedents) if precedents is not None else []
    return {
        "published": published,
        "rejected": rejected,
        "precedent_errors": prec_errors,
        "ok": len(prec_errors) == 0,
    }


def main(argv: list[str] | None = None) -> int:
    catalog = json.loads((ROOT / "data" / "tc_catalog.json").read_text(encoding="utf-8"))
    rulings = json.loads((ROOT / "data" / "tc_rulings.json").read_text(encoding="utf-8"))
    reviews = json.loads((ROOT / "data" / "tc_reviews.json").read_text(encoding="utf-8"))
    precedents = json.loads((ROOT / "catalog" / "tc_precedents.json").read_text(encoding="utf-8"))
    res = publishable(catalog, rulings, reviews, precedents)
    print(
        f"tc_gate: published={len(res['published'])} rejected={len(res['rejected'])} "
        f"precedent_errors={len(res['precedent_errors'])}"
    )
    for item in res["rejected"]:
        print(f"  REJECTED {item['id']}: {item['reasons']}")
    for err in res["precedent_errors"]:
        print(f"  PREC_ERROR: {err}")
    return 1 if res["precedent_errors"] or res["rejected"] else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
