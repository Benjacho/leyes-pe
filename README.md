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

Auditoría normativa reproducible de [Crafter Research](https://crafter.ing) (Lima). Modela textos consolidados oficiales del SPIJ y fallos del Tribunal Constitucional en Core Lean 4 sin Mathlib (`leanprover/lean4:v4.36.0` fijado en [`lean-toolchain`](lean-toolchain) y [`lean/lean-toolchain`](lean/lean-toolchain), `decide +kernel` + `omega`, cero `native_decide`, cero `sorry`), cruza referencias vigentes y derogadas, verifica jerarquía normativa y control constitucional, y escanea en vivo proyectos de ley del Congreso vía SPLey v3.5.0.

- **Observatorio público**: [leyes-pe.crafter.ing](https://leyes-pe.crafter.ing) ([plano de 11,029 artículos](https://leyes-pe.crafter.ing/mapa), [bóveda Markdown tipo Obsidian](https://leyes-pe.crafter.ing/vault), [Tribunal Constitucional en Lean 4](https://leyes-pe.crafter.ing/tc), [monitor del Congreso 2026-2031](https://leyes-pe.crafter.ing/congreso), [mapa del Congreso](https://leyes-pe.crafter.ing/congreso/mapa), [linter legislativo en el navegador](https://leyes-pe.crafter.ing/lint), [feed RSS del Congreso](https://leyes-pe.crafter.ing/congreso/feed.xml), [changelog](https://leyes-pe.crafter.ing/changelog), [ontologia.md](https://leyes-pe.crafter.ing/ontologia.md), [lexicon.md](https://leyes-pe.crafter.ing/lexicon.md), [llms.txt](https://leyes-pe.crafter.ing/llms.txt))
- **Frontera epistémica y correcciones**: [`WHAT_LEAN_PROVES.md`](WHAT_LEAN_PROVES.md) (niveles Bommarito L0 a L4: L1 estructural + L2 cantidades/fechas/quórum + L3 reglas ejecutables de jerarquía y TC; L4 fuera de alcance) · [`CORRECTIONS.md`](CORRECTIONS.md) · [`PREREG.md`](PREREG.md) · [`CITATION.cff`](CITATION.cff)
- **Datos abiertos**: [Release v0.5.0](https://github.com/crafter-research/leyes-pe/releases/tag/v0.5.0) con `leyes-pe-articulos.jsonl` (11,029 artículos del SPIJ listos para RAG y embeddings), `leyes-pe-congreso-2026.jsonl` (1,155 expedientes), `leyes-pe-hallazgos.jsonl`, `leyes-pe-obsidian-vault.zip` (243 notas de Obsidian: 85 normas enlazadas por las 2,817 remisiones probadas en Lean como `[[wikilinks]]`), más `ontologia.md`, `lexicon.md`, 13 notas `TC/` y `SHA256SUMS.txt` (`python3 py/export_dataset.py`)
- **Verificación continua**: [GitHub Actions `verify.yml`](https://github.com/crafter-research/leyes-pe/actions/workflows/verify.yml) recompila con `lake build`, audita los 439 teoremas y las 1020 definiciones de `PeLaw` (0 `sorry`, 0 `native_decide`), corre el oráculo de mutación (`9+14`) y paridad Python/JS en Node, y bloquea la deriva del sitio; cada teorema citado en la web enlaza a su línea exacta (`#L…`) en GitHub
- **Snapshot oficial**: [`data/manifest.json`](data/manifest.json) (85 normas de MINJUSDH SPIJ con SHA-256, corte 2026-12-10) + [`data/tc_catalog.json`](data/tc_catalog.json) (12 fallos del TC con SHA-256 de `tc.gob.pe` y 57 precedentes catalogados)
- **Aviso legal**: los teoremas certifican hechos estructurales, aritméticos y textuales sobre el snapshot oficial; no constituyen dictamen ni asesoría legal

## Cifras verificadas (`pe-v2-full`, 2026-12-10)

| Métrica | Valor |
|---|---:|
| Normas modeladas en Lean 4 | 85 (82 vigentes, 3 derogadas) |
| Artículos modelados | 11,029 (10,388 vigentes, 641 derogados) |
| Referencias cruzadas examinadas en catálogo (`data/refs.json`) | 2,848 (2,817 probadas vivas + 31 rotas: 20 confirmadas, 11 retenidas por `DL-635`; tasa confirmada 7.0 por 1,000; más 271 fuera de catálogo, 3,119 extraídas) |
| Referencias cruzadas probadas vivas (`decide +kernel`) | 2,817 |
| Inconsistencias certificadas con `Evidence` en Lean 4 | 122 |
| Inconsistencias automáticas confirmadas vs. retenidas | 79 confirmadas publicadas + 43 retenidas (artefacto del documento parcial `DL-635` `H682692` en SPIJ; 0 falsos positivos publicados) |
| Hallazgos lógicos/jurídicos verificados (3 familias de modelos) | 14 (100% citas literales en SPIJ) |
| Hallazgos publicados en la web | 93 (14 de lectura profunda + 79 automáticos; 43 señales retenidas, todas por el documento parcial del Código Penal `H682692` en el SPIJ) |
| Teoremas Lean auditados (`py/audit_axioms.py`) | 439 / 439 (0 `native_decide`, 0 `sorry`) |
| Jerarquía normativa (`PeLaw.Hierarchy` + `PeLaw.HierarchyCases`) | 30 teoremas (16 del modelo de 4 rangos + 14 casos atados al texto del SPIJ) |
| Control constitucional (`PeLaw.TC` + `PeLaw.TCCases`) | 38 teoremas (21 del modelo TC + 17 casos verificados contra `tc.gob.pe` y SPIJ) |
| Oráculo de mutación (`py/mutate_test.py`) | 9 positivos probados + 14 negativos rechazados |
| Proyectos de Ley 2026-2031 escaneados en vivo (SPLey v3.5.0) | 102 activos de alto impacto (de 1,155 bicamerales; 17 choques verificados) |
| Seguimiento tipo issue de los choques (`data/congreso_issues.json`) | 17 (#01 a #17; Abierto: 11; Aprobado con la observación vigente: 4; Corregido · verificado: 2) |

## Hallazgos críticos

- **Control constitucional (`PeLaw.TC` + `PeLaw.TCCases`):** capa superpuesta de 38 teoremas (0 `sorry`, 0 `native_decide`) sobre 12 fallos verificados con SHA-256 oficial de `tc.gob.pe`, 57 precedentes catalogados del Informe `023-2025-MGS` (5 aristas de modificación/derogación) y 986 notas editoriales del TC minadas en el SPIJ (`63` notas de inconstitucionalidad en artículos marcados vigentes de `13` normas). Destaca **`STC 00026-2021-PI/TC`** (publicada el 01/08/2024, 5 votos de 7), donde Lean prueba con `TCEvidence` que el SPIJ vigente de `LEY-27785` (arts. 11 y 46) sigue imprimiendo dos frases expulsadas por el TC (conservando vivo el resto del artículo), junto a **`STC 00020-2015-PI/TC`** (`later_reenactment_survives`), **`STC 04293-2012-PA/TC`** dejando sin efecto el f.j. 50 de `03741-2004-PA/TC` mientras el f.j. 41 subsiste, y **`STC 01124-2001-AA/TC`** probando que el control difuso en amparo no expulsa normas.
- **Multa imposible (`LEY-32069` Arts. 89.2 y 89.3):** para contratos en `(8 UIT, 10 UIT)` el tope del 10 % es menor que el piso obligatorio de 1 UIT; en MYPE (tope 8 %) el tramo imposible abarca `(8 UIT, 12.5 UIT)`. Probado formalmente en [`PeLaw.Logic`](lean/PeLaw/Logic.lean).
- **Tope coercitivo 10x por encima de la ley (`DS-016-2024-JUS` Art. 130.2 vs `LEY-29733` Art. 40):** la ley fija un techo de 10 UIT y el reglamento autoriza duplicaciones hasta 100 UIT (`PeLaw.Logic.ds016_art130_exceeds_ley29733_art40`); prevalece la ley sobre el reglamento aunque este se publicó después (`PeLaw.HierarchyCases.ds016_130_2_defeated_by_ley29733_40`).
- **Remisión imposible (`DS-016-2024-JUS` Art. 66.5):** cita literalmente al `"párrafo 65.1 del presente artículo"` y contradice el plazo de 3 días del 66.4 con `"de inmediato"`.
- **Rotura por el TUO LPAG 2026 (`D.S. N.° 006-2026-JUS`):** la derogación del `D.S. N.° 004-2019-JUS` por el `D.S. N.° 006-2026-JUS` (publicado el 30 abr 2026) restauró la numeración hasta el Art. 244 (prescripción en el Art. 233), dejando rotas las citas al Art. 252 en `LEY-32069` Arts. 93 y 100.
- **Artículos derogados aún citados:** Código Civil Art. 549 inc. 4 -> Art. 580 (derogado D.L. 1384); TUO LPAG 2026 Art. 194 -> CPC Art. 713; CPC Arts. 478 y 491 -> Art. 471; Ley de Bancos Arts. 289 y 333 -> Arts. 290 y 332; Ley Concursal Arts. 74 y 105 -> Art. 34.
- **Constitución de 1979 en códigos vigentes:** `DL-654` (Arts. TP-I y 114) y `DL-635` citan los Arts. 233, 234 y 285 de la Constitución de 1979 (la de 1993 tiene 206 artículos).
- **Ley de IA (`LEY-31814` Art. 3 a/c):** definición circular entre `"Inteligencia artificial"` y `"Tecnologías emergentes"`, y `DS-115-2025-PCM` Art. 3 citando al derogado `D.S. 004-2019-JUS`.
- **Entidades reemplazadas (48 menciones):** `PROMUDEH` (15), `Consejo Nacional de la Magistratura` (14), `CONASEV` (12), `CONAM` (5), `OSCE` (2), y `"Tribunal de Contrataciones del Estado"` en `LEY-32069` Arts. 74 y 75.
- **Jerarquía normativa (`PeLaw.Hierarchy`):** modelo de 4 rangos (Constitución, rango de ley, decreto supremo, resolución ministerial) basado en los arts. 51, 118 inc. 8 y 200 incs. 4 y 5 de la Constitución y el art. 11 de la Ley N.° 29158 (LOPE), con citas comprobadas contra el SPIJ (`con1993_rank_basis`). Los tratados con rango de ley son los aprobados por el Congreso/Senado (art. 56). Dentro de un mismo ámbito resuelve por rango superior, regla especial registrada y fecha posterior; entre ámbitos (nacional y regional) solo la Constitución desplaza, porque la relación es de competencia (`STC 00020-2005-PI/TC y 00021-2005-PI/TC`), así que una ordenanza regional no desplaza a un decreto supremo nacional ni a la inversa. Una resolución ministerial posterior nunca desplaza a un decreto supremo anterior, y un proyecto de ley nunca desplaza una norma. Los numerales 89.2 y 89.3 de la Ley 32069 y los tramos del `PL 00721-2026-2031-CD` quedan sin criterio de solución dentro del modelo.
- **Monitor del Congreso bicameral 2026-2031 (`/congreso`, SPLey v3.5.0):** 102 expedientes de alto impacto (de 1,155 totales en Diputados, Senado y Congreso), 17 choques verificados palabra por palabra contra la Constitución y el SPIJ, motor determinista `Antes vs. Después` (`/congreso#cambios`, cero LLM) y archivo Git commit-por-versión en [`crafter-research/congreso-pe`](https://github.com/crafter-research/congreso-pe). Destacan la **Ley MAPE (`00040-2026-2031-S`, Autógrafa)**, donde 2 de 6 observaciones fueron corregidas antes del voto (`#01` Art. 307-A y `#06` arts. 13.6/13.8) y 4 pasaron vigentes (`#02` a `#05`), **Medicamentos (`00184-2026-2031-CD`, acuerdo `2/2`)** frente al Art. 62 de la Constitución, **EPM (`00721-2026-2031-CD`)** con iniciativa de gasto (Art. 79) e intervalos superpuestos en 40,000 y 100,000 conexiones, y la colisión cruzada entre **`00019`** y **`00410`** sobre el literal i) del Art. 60 de la LOGR (`Ley 27867`). Cada choque es un issue con número congelado (`#01` a `#17`), estado público (`Abierto`, `Texto cambió · en revisión`, `Aprobado con la observación vigente`, `Archivado`, `Corregido · verificado`) y PDF auditado fijado por su ID de archivo del SPLey; el bot nunca cierra un issue: `Corregido · verificado` exige una revisión humana en `data/congreso_issue_reviews.json`.

## Run

Requiere Python 3.11+ (solo librería estándar) y Lean 4.36.0 (`elan`, fijado en `lean-toolchain`).

```sh
python3 py/fetch_spij.py
python3 py/parse_spij.py
python3 py/extract_refs.py
python3 py/checks.py
python3 py/gen_lean.py
(cd lean && lake build)
python3 py/audit_axioms.py
python3 py/mutate_test.py
python3 -m py.tc.fetch --check
python3 -m py.tc.gate
python3 py/test_tc.py
python3 py/congreso_ci.py
python3 py/test_congreso_issues.py
python3 py/build_web.py
python3 py/check_docs.py
python3 py/test_export_obsidian.py
python3 py/export_dataset.py --out /tmp/leyes-pe-release-v0.5.0
```

Linter de una norma o proyecto de ley: en el navegador, sin servidor, en [leyes-pe.crafter.ing/lint](https://leyes-pe.crafter.ing/lint) (índice estático `web/lint-index.json` generado por `py/build_web.py`), o desde la terminal con el CLI `leyes-pe` (100 % offline, JSON automático sin TTY, exit code `2` en hallazgos críticos para CI y `skills/leyes-pe/SKILL.md` para agentes):

```sh
# Directo desde PyPI (sin clonar el repo)
uvx leyes-pe lint --preset ley-32069
uvx leyes-pe lint --preset ley-27785-tc
uvx leyes-pe ref DS-006-2026-JUS 252
uvx leyes-pe tc 00026-2021-PI
uvx leyes-pe congreso --pl 00040-2026-2031-S
uvx leyes-pe schema
# o: pip install leyes-pe

# Desde un clon limpio (sin descargar data/raw ni data/parsed)
python3 py/lint.py lint ./proyecto.txt --json
cat ./proyecto.txt | python3 py/lint.py lint -
python3 py/test_lint_cli.py
```

Manual para agentes (`npx skills add crafter-research/leyes-pe`): [`skills/leyes-pe/SKILL.md`](skills/leyes-pe/SKILL.md).

## Layout

- `lean-toolchain` y `lean/lean-toolchain`: versión exacta de Lean 4 (`leanprover/lean4:v4.36.0`)
- `WHAT_LEAN_PROVES.md`, `CORRECTIONS.md`, `PREREG.md`, `CITATION.cff`, `NOTICE`: frontera epistémica L0 a L4, registro público de correcciones, preregistro y aviso de dominio público
- `catalog/`: `pilot.json` (85 normas: 60 nacionales + 25 ordenanzas regionales de 13 regiones) y `tc_precedents.json` (57 precedentes vinculantes del Informe `023-2025-MGS` y 5 aristas)
- `lean/PeLaw/`: kernel manual (`Kernel.lean`), pruebas aritméticas (`Logic.lean`), jerarquía normativa (`Hierarchy.lean`, `HierarchyCases.lean`), control constitucional (`TC.lean`, `TCCases.lean`) y shards generados (`Data/`, `Refs/`, `Faults/`)
- `leyes_pe/` y `pyproject.toml`: paquete instalable del CLI `leyes-pe` (`lint`, `ref`/`cite`, `tc`, `congreso`, `schema`)
- `skills/leyes-pe/SKILL.md`: manual del CLI para agentes de codificación e investigación
- `py/`: pipeline SPIJ (`fetch_spij.py`, `parse_spij.py`, `extract_refs.py`, `checks.py`, `gen_lean.py`), auditoría y mutación (`audit_axioms.py`, `mutate_test.py`), paquete modular de control constitucional (`py/tc/{ids,spij_notes,fetch,gate,lean_gen,web,cli_cmd,obsidian}.py` + `py/test_tc.py`), CI y diffs deterministas del Congreso (`congreso_ci.py`, `congreso_issues.py`, `congreso_diff.py`, `test_congreso_diff.py`), CLI y paridad JS (`lint.py`, `test_lint_cli.py`), generador del sitio (`build_web.py`), proyección Markdown web (`vault_web.py`, `test_vault_web.py`), dataset (`export_dataset.py`) y bóveda de Obsidian (`export_obsidian.py`)
- `data/`: manifiesto SHA-256, remisiones (`refs.json`), hallazgos, lectura profunda de 3 familias, salida de SPLey, issues y versiones/QA del Congreso (`congreso_issues.json`, `congreso_versions.json`, `congreso_qa.json`), lexicón verificado (`lexicon.json`), casos de jerarquía (`hierarchy.json`), catálogo/fallos/revisiones/extractos del TC (`tc_catalog.json`, `tc_rulings.json`, `tc_reviews.json`, `tc_text/`, `spij_tc_notes.json`), reporte de axiomas, mutación y `theorem_locs.json`
- `web/`: sitio estático jurista-first desplegado en `https://leyes-pe.crafter.ing` (`/`, `/mapa`, `/vault`, `/ontologia.md`, `/lexicon.md`, `/md/**/*.md`, `/tc`, `/congreso`, `/congreso#cambios`, `/congreso/mapa`, `/lint`, `/changelog`, `/congreso/feed.xml`, `tc.json`, `congreso-diffs.json`, `diffs/*.json`)

## License

Código bajo [MIT](LICENSE). Los textos normativos y resoluciones oficiales del Perú son de dominio público conforme al artículo 9 del Decreto Legislativo N.° 822 (ver [`NOTICE`](NOTICE)). Inspirado en la metodología de `lexifina/lean-us-law` (CC0-1.0) y `team-mirai/jp-law-lean`, con implementación limpia desde cero para la legislación peruana.
