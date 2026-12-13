<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/mark-dark.svg">
  <img alt="leyes-pe" src="brand/mark-light.svg" width="56">
</picture>

# leyes-pe

Verificación formal de legislación peruana en Lean 4 sobre MINJUSDH SPIJ, fallos del Tribunal Constitucional y monitor legislativo sobre SPLey del Congreso.

[![web](https://img.shields.io/badge/web-leyes--pe.crafter.ing-9e2a2b?style=flat-square&labelColor=141413)](https://leyes-pe.crafter.ing)
[![pypi](https://img.shields.io/pypi/v/leyes-pe?style=flat-square&label=pypi&color=9a6324&labelColor=141413)](https://pypi.org/project/leyes-pe/)
[![verify](https://github.com/crafter-research/leyes-pe/actions/workflows/verify.yml/badge.svg)](https://github.com/crafter-research/leyes-pe/actions/workflows/verify.yml)
[![lean](https://img.shields.io/badge/lean_4.36-439_theorems-1b5e4a?style=flat-square&labelColor=141413)](lean-toolchain)
[![controls](https://img.shields.io/badge/mutations-9_pos_%2B_14_neg-1b5e4a?style=flat-square&labelColor=141413)](py/mutate_test.py)
[![spij](https://img.shields.io/badge/SPIJ-85_normas_%C2%B7_11029_arts-9a6324?style=flat-square&labelColor=141413)](data/manifest.json)
[![scope](https://img.shields.io/badge/scope-what_lean_proves-141413?style=flat-square&labelColor=141413)](WHAT_LEAN_PROVES.md)
[![license](https://img.shields.io/badge/license-MIT-141413?style=flat-square&labelColor=141413)](LICENSE)
[![release](https://img.shields.io/badge/dataset-v0.5.0-141413?style=flat-square&labelColor=141413)](https://github.com/crafter-research/leyes-pe/releases/tag/v0.5.0)

</div>

> **Nuevo repositorio espejo:** [`crafter-research/congreso-pe`](https://github.com/crafter-research/congreso-pe) versiona los **102 proyectos activos del Congreso 2026-2031** como commits Git (`git diff` por PDF oficial) y permite suscribirse a alertas vía GitHub Issues y Sub-issues.

Auditoría normativa reproducible de [Crafter Research](https://crafter.ing) en Core Lean 4.36.0 sin Mathlib (`decide +kernel` + `omega`, cero `sorry`, cero `native_decide`), sobre textos oficiales del SPIJ, fallos de `tc.gob.pe` y proyectos del SPLey. Ver alcance formal en [`WHAT_LEAN_PROVES.md`](WHAT_LEAN_PROVES.md), registro de cambios en [`CORRECTIONS.md`](CORRECTIONS.md) y preregistro en [`PREREG.md`](PREREG.md).

## Enlaces rápidos

- **Observatorio:** [leyes-pe.crafter.ing](https://leyes-pe.crafter.ing) · [plano de 11,029 artículos](https://leyes-pe.crafter.ing/mapa) · [bóveda Markdown `/vault`](https://leyes-pe.crafter.ing/vault) · [Tribunal Constitucional `/tc`](https://leyes-pe.crafter.ing/tc) · [Congreso y Antes vs. Después `/congreso`](https://leyes-pe.crafter.ing/congreso) · [mapa Congreso](https://leyes-pe.crafter.ing/congreso/mapa) · [linter `/lint`](https://leyes-pe.crafter.ing/lint) · [changelog](https://leyes-pe.crafter.ing/changelog) · [RSS](https://leyes-pe.crafter.ing/congreso/feed.xml)
- **Archivo Git del Congreso (bot):** [crafter-research/congreso-pe](https://github.com/crafter-research/congreso-pe) (commits por versión oficial + suscripción en Issues)
- **Para agentes (HTTP `text/markdown`):** [ontologia.md](https://leyes-pe.crafter.ing/ontologia.md) · [lexicon.md](https://leyes-pe.crafter.ing/lexicon.md) · [llms.txt](https://leyes-pe.crafter.ing/llms.txt) · manual [`SKILL.md`](skills/leyes-pe/SKILL.md)
- **Datos abiertos ([Release v0.5.0](https://github.com/crafter-research/leyes-pe/releases/tag/v0.5.0)):** `leyes-pe-articulos.jsonl` (11,029 artículos del SPIJ listos para RAG y embeddings), `leyes-pe-congreso-2026.jsonl` (1,155 expedientes), `leyes-pe-hallazgos.jsonl`, `leyes-pe-obsidian-vault.zip` (243 notas de Obsidian: 85 normas enlazadas por las 2,817 remisiones probadas en Lean como `[[wikilinks]]`) y `SHA256SUMS.txt`
- **CI:** [`verify.yml`](https://github.com/crafter-research/leyes-pe/actions/workflows/verify.yml) compila Lean 4 y audita los 439 teoremas y las 1020 definiciones de `PeLaw` (0 `sorry`, 0 `native_decide`) en cada push

## Uso rápido (CLI y agentes)

```sh
uvx leyes-pe lint --preset ley-27785-tc
uvx leyes-pe ref DS-006-2026-JUS 252
uvx leyes-pe tc 00026-2021-PI
uvx leyes-pe congreso --pl 00040-2026-2031-S

# Lectura directa en Markdown puro
curl -fsSL https://leyes-pe.crafter.ing/ontologia.md
curl -fsSL https://leyes-pe.crafter.ing/lexicon.md
curl -fsSL https://leyes-pe.crafter.ing/md/normas/con-1993.md
```

## Hallazgos destacados

- **TC vs. SPIJ (`STC 00026-2021-PI/TC`):** probado en Lean 4 (`PeLaw.TC`) que el SPIJ vigente de `LEY-27785` (arts. 11 y 46) sigue imprimiendo dos frases expulsadas el 01/08/2024; además se minaron 63 notas de inconstitucionalidad en artículos marcados vigentes de 13 normas.
- **Multa imposible (`LEY-32069` arts. 89.2 y 89.3):** para contratos en `(8 UIT, 10 UIT)` el tope del 10 % es menor que el piso de 1 UIT (probado en `PeLaw.Logic`).
- **Reglamento por encima de la ley (`DS-016-2024-JUS` art. 130.2 vs. `LEY-29733` art. 40):** el reglamento sube el tope coercitivo de 10 a 100 UIT; `PeLaw.HierarchyCases` prueba que prevalece la ley.
- **Rotura por el TUO LPAG 2026 (`D.S. 006-2026-JUS`):** al reemplazar el `D.S. 004-2019-JUS` dejó rotas las citas al art. 252 en `LEY-32069` (arts. 93 y 100), junto a 48 menciones a entidades extintas y citas a la Constitución de 1979.
- **Congreso 2026-2031 (`PL 00040-2026-2031-S` Ley MAPE y 102 expedientes):** seguimiento determinista `Antes vs. Después` (`/congreso#cambios`, 0 LLM) e historial Git en [`congreso-pe`](https://github.com/crafter-research/congreso-pe): de 6 observaciones en MAPE, `#01` y `#06` se corrigieron antes del voto y `#02` a `#05` pasaron a Autógrafa.

## Números verificados (corte 2026-12-10)

| Métrica | Valor |
| --- | --- |
| Normas modeladas en Lean 4 | 85 (82 vigentes, 3 derogadas) |
| Artículos modelados | 11,029 (10,388 vigentes, 641 derogados) |
| Referencias cruzadas examinadas en catálogo (`data/refs.json`) | 2,848 (2,817 probadas vivas + 31 rotas: 20 confirmadas, 11 retenidas por `DL-635`; tasa confirmada 7.0 por 1,000; más 271 fuera de catálogo, 3,119 extraídas) |
| Referencias cruzadas probadas vivas (`decide +kernel`) | 2,817 |
| Inconsistencias certificadas con `Evidence` en Lean 4 | 122 |
| Hallazgos lógicos/jurídicos verificados (3 familias de modelos) | 14 (100% citas literales en SPIJ) |
| Hallazgos publicados en la web | 93 (14 de lectura profunda + 79 automáticos; 43 señales retenidas, todas por el documento parcial del Código Penal `H682692` en el SPIJ) |
| Teoremas Lean auditados (`py/audit_axioms.py`) | 439 / 439 (0 `native_decide`, 0 `sorry`) |
| Oráculo de mutación (`py/mutate_test.py`) | 9 positivos probados + 14 negativos rechazados |
| Jerarquía normativa (`PeLaw.Hierarchy` + `PeLaw.HierarchyCases`) | 30 teoremas (16 del modelo de 4 rangos + 14 casos atados al texto del SPIJ) |
| Control constitucional (`PeLaw.TC` + `PeLaw.TCCases`) | 38 teoremas (21 del modelo TC + 17 casos verificados contra `tc.gob.pe` y SPIJ) |
| Proyectos de Ley 2026-2031 escaneados en vivo (SPLey v3.5.0) | 102 activos de alto impacto (de 1,155 bicamerales; 17 choques verificados) |
| Seguimiento tipo issue de los choques (`data/congreso_issues.json`) | 17 (#01 a #17; Abierto: 11; Aprobado con la observación vigente: 4; Corregido · verificado: 2) |

<details>
<summary>Reproducir el pipeline completo y estructura del repositorio</summary>

Requiere Python 3.11+ (solo stdlib) y Lean 4.36.0 (`elan`, fijado en `lean-toolchain`).

```sh
(cd lean && lake build)
python3 py/audit_axioms.py && python3 py/mutate_test.py
python3 py/build_web.py --check && python3 py/check_docs.py
python3 py/congreso_diff.py check && python3 py/test_congreso_diff.py
python3 py/export_dataset.py --out /tmp/leyes-pe-release-v0.5.0
```

- `lean/PeLaw/`: `Kernel.lean`, `Logic.lean`, `Hierarchy.lean`, `TC.lean`, `TCCases.lean` y shards generados (`Data/`, `Refs/`, `Faults/`)
- `py/`: pipeline SPIJ, auditoría/mutación, paquete `py/tc/`, monitor y diffs deterministas del Congreso (`congreso_ci.py`, `congreso_issues.py`, `congreso_diff.py`, `sync_congreso_repo.py`), proyección Markdown (`vault_web.py`, `export_obsidian.py`), CLI (`lint.py`) y generador web (`build_web.py`)
- `data/` y `catalog/`: manifiestos SHA-256, remisiones, hallazgos, fallos TC, precedentes, lexicón y diffs/versiones del Congreso
- `web/`: observatorio estático desplegado en `https://leyes-pe.crafter.ing`

</details>

## Licencia

Código bajo [MIT](LICENSE). Los textos normativos y resoluciones oficiales del Perú son de dominio público conforme al artículo 9 del Decreto Legislativo N.° 822 (ver [`NOTICE`](NOTICE)). Información técnica sobre textos oficiales; no constituye asesoría legal.
