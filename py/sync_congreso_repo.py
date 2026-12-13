#!/usr/bin/env python3
"""One-way deterministic mirror from leyes-pe to crafter-research/congreso-pe.

Maintains two clean projections of Peruvian bicameral Congress bills (2026-2031):
  1. Git history (2026-2031/<pl>/):
       - texto.md       : 1 legislative unit per line (pdftotext only, clean git diff/blame)
       - metadata.md    : bill metadata filtered to that version's date and stage
       - versiones.json : append-only ledger of official SPLey archivo_ids + SHA-256
       - ocr/<aid>.md   : OCR versions stored outside texto.md so scanner noise never pollutes git diff
     One chronological commit per (pl, archivo_id) with deterministic timestamps and trailers.
  2. Hybrid GitHub Issues + Native Sub-issues:
       - 1 Parent Issue per observed bill (today 7) -> 1 subscription per law, 1 bot comment per new pdf_sha256
       - 1 Native Sub-issue per verified finding (#01..#17) -> 1-to-1 mirror of data/congreso_issues.json
         (#01/#06 closed as completed; #02..#05 open with estado:aprobado-con-error; #17 parented under 00019 + linked in 00410)
       - Bot issues locked without harsh reason; human review contributions live in Discussions.

CLI:
  python3 py/sync_congreso_repo.py backfill --target-dir /path/to/congreso-pe [--max-bills 102]
  python3 py/sync_congreso_repo.py sync-issues --repo crafter-research/congreso-pe [--dry-run]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB = ROOT / "web"

sys.path.insert(0, str(ROOT / "py"))
import congreso_ci  # noqa: E402
import congreso_diff  # noqa: E402
import congreso_issues  # noqa: E402

BOT_NAME = "leyes-pe[bot]"
BOT_EMAIL = "leyes-pe-bot@crafter.ing"
PERIOD = "2026-2031"
SITE = "https://leyes-pe.crafter.ing"

LABELS: list[tuple[str, str, str]] = [
    ("expediente", "141413", "Issue padre de seguimiento cronológico por expediente"),
    ("choque", "9E2A2B", "Sub-issue espejo de un choque jurídico verificado (#01..#N)"),
    ("senado", "3A3935", "Expediente en el Senado de la República"),
    ("diputados", "57534E", "Expediente en la Cámara de Diputados"),
    ("congreso", "44403C", "Expediente del Congreso de la República"),
    ("estado:abierto", "B45309", "Observación vigente en trámite"),
    ("estado:en-revision", "D97706", "El texto cambió y requiere verificación humana"),
    ("estado:aprobado-con-error", "9E2A2B", "Aprobado o en autógrafa con la observación vigente"),
    ("estado:archivado", "6E6B63", "Expediente archivado o desaprobado"),
    ("estado:corregido-verificado", "1B5E4A", "Corrección confirmada por revisión humana con SHA-256"),
    ("ocr", "8A5A12", "Última versión del PDF procesada por OCR"),
]

STATE_TO_LABEL = {
    "abierto": "estado:abierto",
    "cambio_texto_revisar": "estado:en-revision",
    "aprobado_con_error": "estado:aprobado-con-error",
    "archivado": "estado:archivado",
    "corregido_verificado": "estado:corregido-verificado",
}


def sanitize_pdf_quote(text: str) -> str:
    """Neutralize GitHub mentions, issue refs, and HTML comment markers inside untrusted PDF quotes."""
    s = (text or "").replace("<!--", "<\\!--").replace("-->", "--\\>")
    s = re.sub(r"(?<!\w)@([A-Za-z0-9_-]+)", r"`@\1`", s)
    s = re.sub(r"(?<!\w)#(\d+)\b", r"`#\1`", s)
    return s.strip()


def poppler_version() -> str:
    try:
        out = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True, timeout=5)
        txt = (out.stderr or out.stdout or "").splitlines()
        return txt[0].strip() if txt else "unknown"
    except Exception:
        return "unknown"


def git(cwd: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(["git", *args], cwd=str(cwd), env=merged, capture_output=True, text=True, check=check)


def existing_archivo_ids(repo_dir: Path) -> set[int]:
    if not (repo_dir / ".git").exists():
        return set()
    res = git(repo_dir, "log", "--format=%B", check=False)
    if res.returncode != 0:
        return set()
    return {int(m.group(1)) for m in re.finditer(r"^Archivo-Id:\s*(\d+)\s*$", res.stdout, re.M)}


def format_texto_md(pl: str, ver: dict[str, Any], raw_text: str) -> str:
    """Format operative formula with 1 legislative unit per line (zero 80-col wrap -> crisp git diff/blame)."""
    formula = congreso_diff.extract_formula_legal(raw_text, ver["stage"])
    units = congreso_diff.segment_formula_units(formula) if formula else []
    lines = [
        f"# {pl}",
        "",
        f"> Versión: {ver['stage_label']} · Fecha SPLey: {ver['fecha'] or 's/f'} · Archivo: `{ver['archivo_id']}` · SHA-256: `{ver['sha256'][:16]}`",
        "",
    ]
    if units:
        for u in units:
            lines.append(f"## {u['id']} · {u['label']}")
            lines.append(congreso_diff.normalize_for_diff(u["text"]))
            lines.append("")
    else:
        cleaned = congreso_diff.clean_pdf_lines(formula or raw_text[:20000])
        for para in re.split(r"\n{2,}", cleaned):
            one = re.sub(r"\s+", " ", para).strip()
            if one:
                lines.append(one)
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_metadata_md(bill: dict[str, Any], ver: dict[str, Any]) -> str:
    """Version-dated metadata.md (us-congress-pipeline pattern: never back-contaminate past commits)."""
    comisiones = ", ".join(bill.get("comisiones") or []) or "Sin comisión registrada"
    return "\n".join([
        f"# Metadatos de versión · {bill['proyecto_ley']}",
        "",
        f"- **Expediente:** `{bill['proyecto_ley']}`",
        f"- **Título:** {bill.get('titulo') or ''}",
        f"- **Cámara:** {bill.get('camara_full') or bill.get('camara') or ''}",
        f"- **Proponente / Bancada:** {bill.get('bancada') or bill.get('proponente') or ''}",
        f"- **Autor principal:** {bill.get('autor_principal') or 'No especificado'}",
        f"- **Comisiones:** {comisiones}",
        f"- **Presentación:** {bill.get('fecha_presentacion') or 's/f'}",
        f"- **Etapa de este commit:** {ver['stage_label']} (`{ver['stage']}`)",
        f"- **Fecha de este documento en SPLey:** {ver['fecha'] or 's/f'}",
        f"- **Archivo SPLey:** [{ver['archivo_id']}]({ver['pdf_url']}) (`{ver['nombre']}`)",
        f"- **Método de extracción:** `{ver['method']}`",
        f"- **PDF SHA-256:** `{ver['sha256']}`",
        f"- **Portal oficial:** {bill.get('portal_url') or ''}",
        f"- **Observatorio leyes-pe:** {SITE}/congreso?pl={bill['proyecto_ley']}#cambios",
        "",
    ])


def render_scaffold_files(repo_dir: Path) -> None:
    (repo_dir / "LICENSE").write_text((ROOT / "LICENSE").read_text(encoding="utf-8"), encoding="utf-8")
    (repo_dir / "NOTICE").write_text((ROOT / "NOTICE").read_text(encoding="utf-8"), encoding="utf-8")

    (repo_dir / "CONTRIBUTING.md").write_text(
        """# Cómo contribuir a `congreso-pe`

Este repositorio es un espejo público de solo lectura operado automáticamente por `leyes-pe[bot]` a partir de los documentos oficiales del Portal de Proyectos de Ley del Congreso del Perú (SPLey) y del motor determinista [`crafter-research/leyes-pe`](https://github.com/crafter-research/leyes-pe).

## Qué está reservado al bot
- Todos los commits en `2026-2031/` y los GitHub Issues de seguimiento son escritos exclusivamente por el bot desde los datos verificados en `leyes-pe`.
- Ningún comentario ni issue externo modifica automáticamente la fuente de verdad.

## Cómo aportar revisiones jurídicas o preguntas del debate
Abre un hilo en **GitHub Discussions** usando una de estas dos plantillas:

### 1. Revisión jurídica de un choque (`#01..#N`)
- **Expediente:** p. ej. `00040-2026-2031-S`
- **Identificador del choque:** p. ej. `#01` / `PL_MAPE_4`
- **Archivo oficial SPLey (`archivo_id` y enlace PDF)**
- **Artículo y cita literal anterior**
- **Artículo y cita literal vigente o corregida**

### 2. Pregunta verificable del debate ciudadano
- **Expediente:**
- **Pregunta concreta:**
- **Artículo exacto del PDF oficial:**
- **Cita literal palabra por palabra:**
- **Enlace al PDF oficial SPLey:**

Un mantenedor verificará el hash `SHA-256` y la subcadena literal contra el PDF oficial e incorporará la revisión vía PR en `crafter-research/leyes-pe` (`data/congreso_issue_reviews.json` o `data/congreso_qa.json`).

## Reglas editoriales y de conducta
- Solo hechos verificables con número de artículo y enlace a PDF oficial del SPLey o norma del SPIJ.
- Sin adjetivos calificativos, propaganda, ataques personales ni debate partidario.
- Los aportes sin fuente oficial o que incumplan estas reglas serán ocultados o moderados.
- **Aviso:** iniciativa técnica independiente y de código abierto (MIT). No es oficial ni constituye asesoría legal.
""",
        encoding="utf-8",
    )

    (repo_dir / "CODE_OF_CONDUCT.md").write_text(
        """# Código de Conducta

`crafter-research/congreso-pe` es un observatorio técnico neutral sobre textos legislativos públicos del Perú.

1. **Evidencia primero:** toda observación debe citar expediente, artículo y documento oficial (SPLey, SPIJ o El Peruano).
2. **Neutralidad estricta:** no se permiten insultos, acoso, proselitismo ni atribución de intenciones a personas o bancadas.
3. **Moderación transparente:** comentarios fuera de norma serán ocultados; la reincidencia conlleva bloqueo. Toda corrección propia queda registrada públicamente en [`CORRECTIONS.md`](https://github.com/crafter-research/leyes-pe/blob/main/CORRECTIONS.md).
""",
        encoding="utf-8",
    )


def render_dashboard_readme(
    ci_doc: dict[str, Any],
    iss_doc: dict[str, Any],
    diffs_idx: dict[str, Any],
    bills_committed: dict[str, list[dict[str, Any]]],
    issue_urls: dict[str, str] | None = None,
) -> str:
    issue_urls = issue_urls or {}
    issues = iss_doc.get("issues") or []
    by_pl: dict[str, list[dict[str, Any]]] = {}
    for it in issues:
        for pl in it.get("pls") or []:
            by_pl.setdefault(pl, []).append(it)

    ci_by = {b["proyecto_ley"]: b for b in ci_doc.get("bills") or []}
    total_vers = sum(len(v) for v in bills_committed.values())
    scanned_at = (ci_doc.get("scanned_at_utc") or "")[:10]

    lines = [
        "# Congreso Perú (`congreso-pe`)",
        "",
        "> **Historial Git automático de proyectos de ley del Congreso bicameral del Perú (2026-2031).**",
        "> `leyes-pe` investiga y verifica en Lean 4. `congreso-pe` versiona cada PDF oficial como commit y notifica cambios.",
        "",
        f"**{len(bills_committed)} expedientes versionados** (`{total_vers}` commits oficiales) · "
        f"**{len(issues)} observaciones verificadas** en **{len(by_pl)} expedientes** · "
        f"**{diffs_idx.get('count', 0)} comparaciones Antes vs. Después** · corte `{scanned_at}`",
        "",
        f"[Explorar Antes vs. Después]({SITE}/congreso#cambios) · "
        f"[Motor Lean 4 (`leyes-pe`)](https://github.com/crafter-research/leyes-pe) · "
        f"[Bóveda Markdown (`/vault`)]({SITE}/vault) · "
        f"[RSS]({SITE}/congreso/feed.xml)",
        "",
        "## Cómo suscribirte a cambios",
        "",
        "- **Seguir un proyecto puntual:** abre su Issue padre en la pestaña [Issues](../../issues) y pulsa **`Subscribe`** (recibes 1 correo cuando llega un nuevo PDF oficial).",
        "- **Seguir todos los proyectos observados:** pulsa **`Watch -> Custom -> Issues`** arriba a la derecha.",
        "- **Aportar una revisión con cita oficial:** abre una [Discussion](../../discussions) (ver [`CONTRIBUTING.md`](CONTRIBUTING.md)).",
        "",
        "## Expedientes con observaciones verificadas",
        "",
        "| Expediente | Cámara | Estado | Observaciones | Historial Git | Seguimiento |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for pl in sorted(by_pl):
        b = ci_by.get(pl) or {}
        pl_issues = by_pl[pl]
        fixed = sum(1 for x in pl_issues if x["state"] == "corregido_verificado")
        standing = sum(1 for x in pl_issues if x["state"] == "aprobado_con_error")
        open_n = sum(1 for x in pl_issues if x["state"] in ("abierto", "cambio_texto_revisar"))
        parts = []
        if open_n:
            parts.append(f"{open_n} abiertas")
        if standing:
            parts.append(f"{standing} vigentes en autógrafa")
        if fixed:
            parts.append(f"{fixed} corregidas")
        obs_str = ", ".join(parts) or f"{len(pl_issues)} registradas"
        vers_n = len(bills_committed.get(pl) or [])
        git_lnk = f"[{vers_n} vers.]({PERIOD}/{pl}/)"
        iss_lnk = f"[Ver issue]({issue_urls[pl]})" if pl in issue_urls else f"[Ver en web]({SITE}/congreso?pl={pl}#cambios)"
        lines.append(
            f"| `{pl}` | {b.get('camara', '')} | {b.get('estado', '')} | {obs_str} | {git_lnk} | {iss_lnk} |"
        )

    lines += [
        "",
        "## Estructura del repositorio",
        "",
        "```text",
        "2026-2031/",
        "  00040-2026-2031-S/",
        "    texto.md         # 1 unidad legal por línea (solo pdftotext: git diff y git blame limpios)",
        "    metadata.md      # metadatos fechados exactamente a la etapa del commit",
        "    versiones.json   # manifiesto append-only con archivo_id, método y SHA-256",
        "    ocr/417936.md    # documentos escaneados por OCR separados de texto.md",
        "```",
        "",
        "Los textos PDF oficiales del Congreso no se commitean como binarios: cada commit registra su `Archivo-Id` y `PDF-SHA256` verificables contra `api.congreso.gob.pe`.",
        "",
        "---",
        "",
        "**Aviso legal:** proyecto independiente de [Crafter Research](https://crafter.ing) bajo licencia [MIT](LICENSE). "
        "Los textos normativos oficiales del Perú son de dominio público (D.L. N.° 822 art. 9, ver [`NOTICE`](NOTICE)). "
        "Información técnica verificable sobre textos del SPLey y SPIJ; no constituye dictamen ni asesoría legal.",
        "",
    ]
    return "\n".join(lines)


def fetch_bill_versions_metadata(bill: dict[str, Any]) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    pl = bill["proyecto_ley"]
    try:
        path = (
            f"/expediente/{congreso_ci.aes_param(str(bill['per_par_id']))}/"
            f"{congreso_ci.aes_param(str(bill['pley_num']))}?codTipoParl={bill['cod_tipo_parl']}"
        )
        detail = congreso_ci.get_json(path).get("data") or {}
        vers = congreso_diff.pick_stage_versions(congreso_diff.collect_versions_from_detail(detail))
        return pl, bill, vers
    except Exception as exc:
        print(f"  [meta warn] {pl}: {exc}", file=sys.stderr)
        return pl, bill, []


def fetch_pdf_fast(pl: str, ver: dict[str, Any], cache_dir: Path, allow_ocr: bool) -> tuple[str, str, str] | None:
    """Fetch/extract PDF with cache reuse; skips heavy OCR on non-tracked bills to keep 102-bill backfill fast."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    aid = ver["archivo_id"]
    meta_p = cache_dir / f"{pl}__{aid}.meta.json"
    txt_p = cache_dir / f"{pl}__{aid}.txt"
    if meta_p.exists() and txt_p.exists():
        m = json.loads(meta_p.read_text(encoding="utf-8"))
        return txt_p.read_text(encoding="utf-8"), m["sha256"], m["method"]
    try:
        req = urllib.request.Request(ver["pdf_url"], headers={"User-Agent": "leyes-pe-mirror/0.5.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            pdf_bytes = r.read()
    except Exception as exc:
        print(f"  [pdf warn] {pl} {aid}: {exc}", file=sys.stderr)
        return None
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    txt, err = congreso_ci.run_pdftotext(pdf_bytes)
    if len(txt.strip()) >= 400 and err is None:
        method = "pdftotext"
    elif allow_ocr:
        txt, method = congreso_diff.extract_version_text(pdf_bytes, allow_ocr=True, max_ocr_pages=8)
    else:
        method = "pdf_scanned_no_ocr"
    txt_p.write_text(txt, encoding="utf-8")
    meta_p.write_text(congreso_diff.dump_pretty({"sha256": sha, "method": method, "bytes": len(pdf_bytes)}), encoding="utf-8")
    return txt, sha, method


def cmd_backfill(args: argparse.Namespace) -> int:
    target_dir = Path(args.target_dir).resolve()
    cache_dir = Path(args.cache_dir)
    ci_doc = json.loads((DATA / "congreso_ci.json").read_text(encoding="utf-8"))
    iss_doc = json.loads((DATA / "congreso_issues.json").read_text(encoding="utf-8"))
    diffs_idx = json.loads((WEB / "congreso-diffs.json").read_text(encoding="utf-8"))
    tracked = {p for i in iss_doc.get("issues") or [] for p in i.get("pls") or []}
    pop_ver = poppler_version()

    target_dir.mkdir(parents=True, exist_ok=True)
    if not (target_dir / ".git").exists():
        git(target_dir, "init", "-b", "main")
        git(target_dir, "config", "user.name", BOT_NAME)
        git(target_dir, "config", "user.email", BOT_EMAIL)

    done_aids = existing_archivo_ids(target_dir)
    if not done_aids:
        render_scaffold_files(target_dir)
        git(target_dir, "add", "LICENSE", "NOTICE", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md")
        env = {
            "GIT_AUTHOR_NAME": BOT_NAME, "GIT_AUTHOR_EMAIL": BOT_EMAIL,
            "GIT_COMMITTER_NAME": BOT_NAME, "GIT_COMMITTER_EMAIL": BOT_EMAIL,
            "GIT_AUTHOR_DATE": "2026-08-01T08:00:00-05:00",
            "GIT_COMMITTER_DATE": "2026-08-01T08:00:00-05:00",
        }
        git(target_dir, "commit", "-m", "chore: initialize congreso-pe 2026-2031 legislative archive", env=env)

    bills = list(ci_doc.get("bills") or [])[: args.max_bills]
    print(f"Probing SPLey metadata for {len(bills)} active bills (4 workers)...", flush=True)
    meta_rows: list[tuple[str, dict[str, Any], list[dict[str, Any]]]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for res in ex.map(fetch_bill_versions_metadata, bills):
            meta_rows.append(res)

    # Flatten all version events and fetch PDFs politely
    events: list[tuple[str, int, int, str, dict[str, Any], dict[str, Any]]] = []
    for pl, bill, vers in meta_rows:
        for v in vers:
            events.append((v["fecha"] or "2026-12-13", v["stage_order"], v["archivo_id"], pl, bill, v))
    events.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    print(f"Discovered {len(events)} stage versions across {sum(1 for _, _, vs in meta_rows if vs)} bills.", flush=True)

    # Download/extract missing versions (parallel 4 workers; OCR only for tracked bills to stay fast)
    pending = [ev for ev in events if ev[2] not in done_aids]
    print(f"Fetching/extracting {len(pending)} new versions (reusing {cache_dir})...", flush=True)
    fetched: dict[int, tuple[str, str, str]] = {}

    def _job(ev: tuple[str, int, int, str, dict[str, Any], dict[str, Any]]) -> tuple[int, tuple[str, str, str] | None]:
        _f, _so, aid, pl, _b, ver = ev
        allow_ocr = (not args.disable_ocr) and (pl in tracked)
        return aid, fetch_pdf_fast(pl, ver, cache_dir, allow_ocr=allow_ocr)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for idx, (aid, res) in enumerate(ex.map(_job, pending), 1):
            if res is not None:
                fetched[aid] = res
            if idx % 25 == 0 or idx == len(pending):
                print(f"  extracted {idx}/{len(pending)}", flush=True)

    # Commit chronologically, 1 commit per (pl, archivo_id)
    committed_by_pl: dict[str, list[dict[str, Any]]] = {}
    # Seed already committed bills from existing versiones.json files
    period_dir = target_dir / PERIOD
    if period_dir.exists():
        for vp in period_dir.glob("*/versiones.json"):
            doc = json.loads(vp.read_text(encoding="utf-8"))
            committed_by_pl[vp.parent.name] = list(doc.get("versions") or [])

    new_commits = 0
    date_seq: dict[str, int] = {}
    for fecha, _so, aid, pl, bill, ver in events:
        if aid in done_aids or aid not in fetched:
            continue
        raw_txt, sha, method = fetched[aid]
        ver_full = dict(ver)
        ver_full["sha256"] = sha
        ver_full["method"] = method
        ver_full["poppler"] = pop_ver
        ver_full["chars"] = len(raw_txt)

        bdir = target_dir / PERIOD / pl
        bdir.mkdir(parents=True, exist_ok=True)

        # Append to versiones.json
        vlist = committed_by_pl.setdefault(pl, [])
        if not any(int(x["archivo_id"]) == aid for x in vlist):
            vlist.append({
                "archivo_id": aid,
                "fecha": ver_full["fecha"],
                "stage": ver_full["stage"],
                "stage_label": ver_full["stage_label"],
                "nombre": ver_full["nombre"],
                "pdf_url": ver_full["pdf_url"],
                "method": method,
                "sha256": sha,
                "chars": len(raw_txt),
                "poppler": pop_ver,
            })
        (bdir / "versiones.json").write_text(
            congreso_diff.dump_pretty({"pl": pl, "period": PERIOD, "versions": vlist}),
            encoding="utf-8",
        )
        (bdir / "metadata.md").write_text(format_metadata_md(bill, ver_full), encoding="utf-8")

        if method == "pdftotext" and len(raw_txt.strip()) >= 400:
            (bdir / "texto.md").write_text(format_texto_md(pl, ver_full, raw_txt), encoding="utf-8")
        elif congreso_diff.is_ocr_method(method) and len(raw_txt.strip()) >= 200:
            ocr_dir = bdir / "ocr"
            ocr_dir.mkdir(parents=True, exist_ok=True)
            (ocr_dir / f"{aid}.md").write_text(format_texto_md(pl, ver_full, raw_txt), encoding="utf-8")

        seq = date_seq.get(fecha, 0)
        date_seq[fecha] = seq + 1
        hh = 12 + (seq // 3600)
        mm = (seq % 3600) // 60
        ss = seq % 60
        ts = f"{fecha}T{hh:02d}:{mm:02d}:{ss:02d}-05:00"
        msg = (
            f"{pl}: {ver_full['stage_label']} (archivo {aid})\n\n"
            f"Archivo-Id: {aid}\n"
            f"Fecha-SPLey: {fecha}\n"
            f"Etapa: {ver_full['stage']}\n"
            f"Metodo: {method}\n"
            f"PDF-SHA256: {sha}\n"
        )
        git(target_dir, "add", f"{PERIOD}/{pl}")
        env = {
            "GIT_AUTHOR_NAME": BOT_NAME, "GIT_AUTHOR_EMAIL": BOT_EMAIL,
            "GIT_COMMITTER_NAME": BOT_NAME, "GIT_COMMITTER_EMAIL": BOT_EMAIL,
            "GIT_AUTHOR_DATE": ts, "GIT_COMMITTER_DATE": ts,
        }
        git(target_dir, "commit", "-m", msg, env=env)
        done_aids.add(aid)
        new_commits += 1

    # Write fresh README dashboard
    readme_p = target_dir / "README.md"
    new_readme = render_dashboard_readme(ci_doc, iss_doc, diffs_idx, committed_by_pl)
    if not readme_p.exists() or readme_p.read_text(encoding="utf-8") != new_readme:
        readme_p.write_text(new_readme, encoding="utf-8")
        git(target_dir, "add", "README.md")
        ts_now = (ci_doc.get("scanned_at_utc") or "2026-12-13T12:00:00Z")
        env = {
            "GIT_AUTHOR_NAME": BOT_NAME, "GIT_AUTHOR_EMAIL": BOT_EMAIL,
            "GIT_COMMITTER_NAME": BOT_NAME, "GIT_COMMITTER_EMAIL": BOT_EMAIL,
            "GIT_AUTHOR_DATE": ts_now, "GIT_COMMITTER_DATE": ts_now,
        }
        git(target_dir, "commit", "-m", f"chore(readme): update 2026-2031 dashboard ({len(committed_by_pl)} bills)", env=env)

    print(
        f"Backfill OK: {new_commits} new version commits, "
        f"{len(committed_by_pl)} bills archived, "
        f"{sum(len(v) for v in committed_by_pl.values())} total versions in {target_dir}"
    )
    return 0


# ---------------------------------------------------------------------------
# Phase B: Hybrid GitHub Issues (Parent per observed bill + Native Sub-issues)
# ---------------------------------------------------------------------------

def gh_api(method: str, endpoint: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    url = f"https://api.github.com{endpoint}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "leyes-pe-mirror/0.5.0",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def resolve_github_token() -> str:
    for key in ("CONGRESO_MIRROR_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        val = (os.environ.get(key) or "").strip()
        if val:
            return val
    res = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    raise SystemExit("No GitHub token available (set CONGRESO_MIRROR_TOKEN or authenticate with gh)")


def list_all_issues(repo: str, token: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = gh_api("GET", f"/repos/{repo}/issues?state=all&per_page=100&page={page}", token)
        if not batch:
            break
        out.extend(x for x in batch if "pull_request" not in x)
        if len(batch) < 100:
            break
        page += 1
    return out


def ensure_labels(repo: str, token: str, dry_run: bool) -> None:
    existing = {x["name"] for x in gh_api("GET", f"/repos/{repo}/labels?per_page=100", token)}
    for name, color, desc in LABELS:
        if name in existing:
            continue
        if dry_run:
            print(f"  [dry-run label] create {name}")
        else:
            gh_api("POST", f"/repos/{repo}/labels", token, {"name": name, "color": color, "description": desc})


def build_parent_body(
    pl: str,
    bill: dict[str, Any],
    pl_issues: list[dict[str, Any]],
    finding_by_id: dict[str, dict[str, Any]],
    diff_doc: dict[str, Any] | None,
    sub_nums: dict[str, int],
) -> str:
    fixed = sum(1 for x in pl_issues if x["state"] == "corregido_verificado")
    lines = [
        f"<!-- leyes-pe:parent={pl} -->",
        f"**{bill.get('camara_full') or bill.get('camara', '')}** · Estado actual: **{bill.get('estado', '')}** · Proponente: {bill.get('bancada') or bill.get('proponente', '')}",
        "",
        f"[Expediente oficial SPLey]({bill.get('portal_url', '')}) · "
        f"[Comparador Antes vs. Después]({SITE}/congreso?pl={pl}#cambios) · "
        f"[Historial Git](https://github.com/crafter-research/congreso-pe/tree/main/{PERIOD}/{pl})",
        "",
        f"### Observaciones jurídicas verificadas ({fixed} de {len(pl_issues)} corregidas)",
        "",
    ]
    for it in sorted(pl_issues, key=lambda x: x["no"]):
        fid = it["id"]
        f = finding_by_id.get(fid) or {}
        chk = "x" if it["state"] == "corregido_verificado" else " "
        title = sanitize_pdf_quote(f.get("title") or fid)
        st_lbl = congreso_issues.STATE_LABELS.get(it["state"], it["state"])
        ref = f" · Sub-issue #{sub_nums[fid]}" if fid in sub_nums else ""
        cross = " *(cruzado con " + ", ".join(p for p in it["pls"] if p != pl) + ")*" if len(it["pls"]) > 1 else ""
        lines.append(f"- [{chk}] **`#{it['no']:02d}`** ({st_lbl}): {title}{cross}{ref} · [ficha web]({SITE}/congreso#{fid})")

    if diff_doc and diff_doc.get("versions"):
        lines += ["", "### Versiones oficiales registradas", "", "| Etapa | Fecha | Archivo SPLey | Método | SHA-256 |", "| --- | --- | --- | --- | --- |"]
        for v in diff_doc["versions"]:
            sha_s = f"`{v['sha256'][:12]}`" if v.get("sha256") else "n/d"
            lines.append(f"| {v['stage_label']} | {v['fecha']} | [{v['archivo_id']}]({v['pdf_url']}) | `{v.get('method', '')}` | {sha_s} |")

    lines += [
        "",
        "---",
        "*Issue gestionado automáticamente por `leyes-pe[bot]`. Pulsa **Subscribe** para recibir 1 notificación cuando ingrese una nueva versión oficial del PDF. Para aportar una revisión jurídica o pregunta con cita literal, abre una [Discussion](../../discussions). Información técnica, no asesoría legal.*",
    ]
    return "\n".join(lines)


def build_subissue_body(it: dict[str, Any], finding: dict[str, Any], parent_pl: str) -> str:
    fid = it["id"]
    st_lbl = congreso_issues.STATE_LABELS.get(it["state"], it["state"])
    bill_q = sanitize_pdf_quote(finding.get("bill_quote") or "")
    law_q = sanitize_pdf_quote(finding.get("law_quote") or "")
    lines = [
        f"<!-- leyes-pe:issue={fid} -->",
        f"<!-- leyes-pe:pl={parent_pl} -->",
        f"**Choque `#{it['no']:02d}` (`{fid}`)** · Estado: **{st_lbl}** (desde `{it['since']}`) · Expediente(s): " + ", ".join(f"`{p}`" for p in it["pls"]),
        "",
        f"- **Artículo observado en el proyecto:** {sanitize_pdf_quote(finding.get('bill_art') or '')}",
        f"- **Norma vigente contrastada:** `{finding.get('law_id', '')}` · {sanitize_pdf_quote(finding.get('law_art') or '')}",
        f"- **Ficha completa en observatorio:** {SITE}/congreso#{fid}",
        "",
    ]
    if bill_q:
        lines += ["#### Cita literal del proyecto (SPLey)", "", f"> {bill_q}", ""]
    if law_q:
        lines += ["#### Cita literal de la norma vigente (SPIJ)", "", f"> {law_q}", ""]

    lines += ["#### Historial de transiciones verificadas", ""]
    for h in it.get("history") or []:
        frm = h.get("from") or "inicio"
        lines.append(f"- `{h.get('date', '')}`: `{frm}` -> `{h.get('to', '')}`: {sanitize_pdf_quote(h.get('reason') or '')}")

    lines += [
        "",
        "---",
        "*Espejo 1-a-1 de `data/congreso_issues.json` (`crafter-research/leyes-pe`). Solo una revisión humana con SHA-256 en `data/congreso_issue_reviews.json` cierra este sub-issue como `completed`.*",
    ]
    return "\n".join(lines)


def build_version_comment(pl: str, diff_doc: dict[str, Any]) -> tuple[str, str] | None:
    vd = diff_doc.get("version_diff")
    if not vd:
        return None
    marker = f"<!-- leyes-pe:diff={pl}:{vd['from_id']}>{vd['to_id']} -->"
    lines = [
        marker,
        f"### Evolución detectada: {vd['from_label']} -> {vd['to_label']}",
        "",
        f"**Resumen determinista (0 LLM):** {vd['summary']}",
        "",
    ]
    if vd.get("signal_changes"):
        lines.append("**Cambios clave en señales:**")
        for sc in vd["signal_changes"]:
            lines.append(f"- {sanitize_pdf_quote(sc['label'])}")
        lines.append("")
    lines.append(
        f"[Ver diff palabra por palabra]({SITE}/congreso?pl={pl}#cambios) · "
        f"[Markdown crudo]({SITE}/md/congreso/diffs/{diff_doc['slug']}.md) · "
        f"SHA-256 destino: `{(vd.get('to_sha') or '')[:12]}`"
    )
    return marker, "\n".join(lines)


def cmd_sync_issues(args: argparse.Namespace) -> int:
    repo = args.repo
    token = resolve_github_token()
    ci_doc = json.loads((DATA / "congreso_ci.json").read_text(encoding="utf-8"))
    iss_doc = json.loads((DATA / "congreso_issues.json").read_text(encoding="utf-8"))
    col_doc = json.loads((DATA / "congreso_collisions.json").read_text(encoding="utf-8"))

    ci_by = {b["proyecto_ley"]: b for b in ci_doc.get("bills") or []}
    finding_by_id = {f["id"]: f for f in col_doc.get("findings") or []}
    issues = sorted(iss_doc.get("issues") or [], key=lambda x: x["no"])

    # Group issues by observed bill (parent issues); canonical parent for multi-PL finding (#17) is oldest PL (sorted[0])
    by_pl: dict[str, list[dict[str, Any]]] = {}
    canonical_parent: dict[str, str] = {}
    for it in issues:
        pls = sorted(it.get("pls") or [])
        canonical_parent[it["id"]] = pls[0]
        for pl in pls:
            by_pl.setdefault(pl, []).append(it)

    ensure_labels(repo, token, args.dry_run)
    existing = list_all_issues(repo, token)
    parent_by_pl: dict[str, dict[str, Any]] = {}
    sub_by_fid: dict[str, dict[str, Any]] = {}
    for ex in existing:
        body = ex.get("body") or ""
        mp = re.search(r"<!-- leyes-pe:parent=([A-Z0-9-]+) -->", body)
        if mp:
            parent_by_pl[mp.group(1)] = ex
        ms = re.search(r"<!-- leyes-pe:issue=([A-Za-z0-9_.-]+) -->", body)
        if ms:
            sub_by_fid[ms.group(1)] = ex

    def load_diff(pl: str) -> dict[str, Any] | None:
        p = WEB / "diffs" / f"{congreso_diff.pl_slug(pl)}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    # 1. Create/update Parent Issues (7 observed bills)
    for pl in sorted(by_pl):
        bill = ci_by.get(pl) or {"proyecto_ley": pl, "titulo": pl, "camara": "", "estado": ""}
        diff_doc = load_diff(pl)
        short_title = re.sub(r"^(?:PROPUESTA|PROPOSICI[ÓO]N)\s+LEGISLATIVA\s+(?:REMITIDA\s+POR\s+LA\s+C[ÁA]MARA\s+DE\s+DIPUTADOS\s*-\s*)?", "", bill.get("titulo") or "", flags=re.I).strip()
        title = f"[{pl}] {short_title[:105]}"
        cam_lbl = "senado" if pl.endswith("-S") else "congreso" if pl.endswith("-CR") else "diputados"
        labels = ["expediente", cam_lbl]
        if diff_doc and (diff_doc.get("version_diff") or {}).get("quality") == "ocr":
            labels.append("ocr")
        sub_nums = {fid: sub_by_fid[fid]["number"] for fid in sub_by_fid}
        body = build_parent_body(pl, bill, by_pl[pl], finding_by_id, diff_doc, sub_nums)

        est_cls = congreso_issues.classify_estado(bill.get("estado") or "")
        want_state = "closed" if est_cls in (congreso_issues.EC_PUBLICADA, congreso_issues.EC_ARCHIVADO, congreso_issues.EC_DESAPROBADO) else "open"
        want_reason = "completed" if est_cls == congreso_issues.EC_PUBLICADA else "not_planned" if want_state == "closed" else None

        if pl not in parent_by_pl:
            if args.dry_run:
                print(f"  [dry-run parent +] {title}")
                continue
            created = gh_api("POST", f"/repos/{repo}/issues", token, {"title": title, "body": body, "labels": labels})
            parent_by_pl[pl] = created
            print(f"  [parent +] #{created['number']} {pl}", flush=True)
            time.sleep(0.8)
        else:
            ex = parent_by_pl[pl]
            patch: dict[str, Any] = {"title": title, "body": body, "labels": labels, "state": want_state}
            if want_reason:
                patch["state_reason"] = want_reason
            if not args.dry_run:
                gh_api("PATCH", f"/repos/{repo}/issues/{ex['number']}", token, patch)

    # 2. Create/update 17 Native Sub-issues & link to parent via /sub_issues API
    for it in issues:
        fid = it["id"]
        f = finding_by_id.get(fid) or {}
        ppl = canonical_parent[fid]
        short_t = sanitize_pdf_quote(f.get("title") or fid)[:105]
        title = f"[#{it['no']:02d}] {short_t}"
        cam_lbl = "senado" if ppl.endswith("-S") else "congreso" if ppl.endswith("-CR") else "diputados"
        st_lbl = STATE_TO_LABEL.get(it["state"], "estado:abierto")
        labels = ["choque", cam_lbl, st_lbl]
        body = build_subissue_body(it, f, ppl)

        # Opus consensus closing rules:
        #   corregido_verificado -> closed (completed)
        #   archivado            -> closed (not_planned)
        #   aprobado_con_error / abierto / cambio_texto_revisar -> open
        if it["state"] == "corregido_verificado":
            want_state, want_reason = "closed", "completed"
        elif it["state"] == "archivado":
            want_state, want_reason = "closed", "not_planned"
        else:
            want_state, want_reason = "open", None

        is_new = fid not in sub_by_fid
        if is_new:
            if args.dry_run:
                print(f"  [dry-run sub +] {title} (parent={ppl}, state={want_state})")
                continue
            created = gh_api("POST", f"/repos/{repo}/issues", token, {"title": title, "body": body, "labels": labels})
            sub_by_fid[fid] = created
            print(f"  [sub +] #{created['number']} (#{it['no']:02d} {fid}) -> parent {ppl}", flush=True)
            time.sleep(0.8)
            if want_state == "closed":
                gh_api("PATCH", f"/repos/{repo}/issues/{created['number']}", token, {"state": "closed", "state_reason": want_reason})
            # Attach native GitHub Sub-issue relationship
            parent_ex = parent_by_pl.get(ppl)
            if parent_ex:
                try:
                    gh_api(
                        "POST",
                        f"/repos/{repo}/issues/{parent_ex['number']}/sub_issues",
                        token,
                        {"sub_issue_id": int(created["id"])},
                    )
                except urllib.error.HTTPError as exc:
                    print(f"  [sub_issues warn] #{created['number']} -> #{parent_ex['number']}: {exc}", file=sys.stderr)
            if args.lock_issues:
                try:
                    gh_api("PUT", f"/repos/{repo}/issues/{created['number']}/lock", token, {})
                except urllib.error.HTTPError:
                    pass
        else:
            ex = sub_by_fid[fid]
            if not args.dry_run:
                patch = {"title": title, "body": body, "labels": labels, "state": want_state}
                if want_reason:
                    patch["state_reason"] = want_reason
                gh_api("PATCH", f"/repos/{repo}/issues/{ex['number']}", token, patch)

    # 3. Refresh parent bodies with live sub-issue numbers + post 1 idempotent diff comment per parent + lock
    sub_nums = {fid: sub_by_fid[fid]["number"] for fid in sub_by_fid}
    for pl in sorted(by_pl):
        parent_ex = parent_by_pl.get(pl)
        if not parent_ex or args.dry_run:
            continue
        bill = ci_by.get(pl) or {"proyecto_ley": pl, "titulo": pl, "camara": "", "estado": ""}
        diff_doc = load_diff(pl)
        body = build_parent_body(pl, bill, by_pl[pl], finding_by_id, diff_doc, sub_nums)
        gh_api("PATCH", f"/repos/{repo}/issues/{parent_ex['number']}", token, {"body": body})

        if diff_doc:
            vc = build_version_comment(pl, diff_doc)
            if vc:
                marker, cbody = vc
                comments = gh_api("GET", f"/repos/{repo}/issues/{parent_ex['number']}/comments?per_page=100", token)
                if not any(marker in (c.get("body") or "") for c in comments):
                    gh_api("POST", f"/repos/{repo}/issues/{parent_ex['number']}/comments", token, {"body": cbody})
                    print(f"  [comment +] parent #{parent_ex['number']} ({pl})", flush=True)
                    time.sleep(0.6)
        if args.lock_issues and not parent_ex.get("locked"):
            try:
                gh_api("PUT", f"/repos/{repo}/issues/{parent_ex['number']}/lock", token, {})
            except urllib.error.HTTPError:
                pass

    # Save parent issue URLs map if requested
    if args.issue_map_out and not args.dry_run:
        imap = {pl: parent_by_pl[pl]["html_url"] for pl in sorted(parent_by_pl)}
        Path(args.issue_map_out).write_text(congreso_diff.dump_pretty(imap), encoding="utf-8")

    print(f"Issue sync OK: {len(parent_by_pl)} parents + {len(sub_by_fid)} native sub-issues on {repo}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_bf = sub.add_parser("backfill", help="Backfill or incrementally sync chronological git history")
    p_bf.add_argument("--target-dir", required=True)
    p_bf.add_argument("--max-bills", type=int, default=102)
    p_bf.add_argument("--cache-dir", default="/tmp/spley_diff_cache")
    p_bf.add_argument("--disable-ocr", action="store_true")

    p_is = sub.add_parser("sync-issues", help="Idempotently sync Parent + Native Sub-issues to GitHub")
    p_is.add_argument("--repo", default="crafter-research/congreso-pe")
    p_is.add_argument("--dry-run", action="store_true")
    p_is.add_argument("--lock-issues", action="store_true")
    p_is.add_argument("--issue-map-out", default=None)

    args = ap.parse_args(argv)
    if args.cmd == "backfill":
        return cmd_backfill(args)
    if args.cmd == "sync-issues":
        return cmd_sync_issues(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
