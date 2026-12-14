---
type: "ontologia"
id: "ontologia"
title: "Ontología normativa de leyes-pe"
release: "v0.5.0"
snapshot: "2026-12-10"
theorems_verified: 439
license: "MIT"
canonical_url: "https://leyes-pe.crafter.ing/ontologia.md"
---

# Ontología normativa de leyes-pe

Especificación legible por agentes y humanos del modelo formal de legislación peruana verificado en Lean 4.36.0 (`439` teoremas auditados, `0 sorry`, `0 native_decide`, cero Mathlib). Complemento directo de [lexicon.md](/md/lexicon.md).

> Aviso epistémico: esta ontología fija hechos estructurales, temporales, aritméticos y de vigencia probables en máquina. No elimina la interpretación política ni judicial (nivel L4), reservada por la Constitución al Parlamento y a los tribunales.

## 0. Frontera epistémica (Bommarito L0 a L4)

| Nivel | Qué cubre en leyes-pe | Quién verifica |
| --- | --- | --- |
| L0 Procedencia oficial | Hashes SHA-256 de `85` normas SPIJ, `12` fallos `tc.gob.pe` y PDFs SPLey | Verificadores Python SHA-256 |
| L1 Estructura y remisiones | `11,032` artículos y `2,817` remisiones probadas vivas + `31` rotas | Kernel Lean 4 (`PeLaw.Kernel`, `Refs`, `Faults`) |
| L2 Cantidades, fechas y quórum | Tramos UIT, calendario `YYYYMMDD` (`nextDay`) y quórum 5 de 7 | Kernel Lean 4 (`PeLaw.Logic`, `Hierarchy`, `TC`) |
| L3 Reglas ejecutables | Jerarquía de 4 rangos, competencia territorial, expulsión total/parcial TC, no reviviscencia y precedentes | Kernel Lean 4 (`defeats`, `defeatsTC`, `liveAt`, `bindingAt`) |
| L4 Juicio jurídico y textura abierta | Proporcionalidad, derogación tácita, doctrina no vinculante, ECI y ponderación de hechos | Fuera de alcance formal (solo humanos y cortes) |

## 1. Entidades del modelo

| Entidad | Tipo Lean 4 | Carpeta del vault | Descripción |
| --- | --- | --- | --- |
| Norma | `Law` | `Normas/` | Texto consolidado oficial del SPIJ con ID, fecha, estado y SHA-256. |
| Artículo | `Art` | `Normas/<ID>.md#Artículo N` | Unidad numerada con estado `inForce`, `repealed`, `omitted` o `notYetInForce`. |
| Remisión | `Ref` | Línea `Remite a:` | Enlace dirigido verificado entre artículos del catálogo. |
| Falla estructural | `FaultKind` + `Evidence` | `Hallazgos/` | Inconsistencia textual, numérica o referencial certificada con cita literal. |
| Disposición jerárquica | `Prov` (`Tier`, `Scope`) | `PeLaw.Hierarchy` | Provisión con rango (1 a 4), ámbito territorial y fecha `YYYYMMDD`. |
| Sentencia TC | `PIRuling` + `Count` | `TC/` | Fallo oficial con votos por extremo, fecha en El Peruano y efecto total o parcial. |
| Precedente TC | `PrecRule` (`NodeKind`) | `TC/Precedentes.md` | Regla vinculante expresa (`bindingPrecedent`), modificación o precisión. |
| Proyecto y Choque | Registro SPLey | `Congreso/` | Expediente bicameral (`-CD`, `-S`, `-CR`) y observación congelada `#01` a `#17`. |

## 2. Relaciones dirigidas e invariantes probados

| Relación | Dominio -> Rango | Regla probada | Teorema Lean 4 |
| --- | --- | --- | --- |
| `remiteA` | `Art -> Art` | Solo citas verificadas vivas se enlazan (`2,817` enlaces) | `PeLaw.Kernel.refs_all_sound` |
| `desplaza(c)` | `Prov -> Prov` | Relación asimétrica e irreflexiva por rango, especialidad o fecha | [`defeats_asymm`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/Hierarchy.lean#L275), [`defeats_irrefl`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/Hierarchy.lean#L266) |
| `deroga` | `UnitV -> UnitV` | La derogación legislativa es permanente; expulsar al derogador no revive lo derogado | [`no_revival_when_repealer_expelled`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L424) |
| `expulsa(whole/phrase)` | `PIRuling -> UnitV` | Exige `>= 5` votos conformes de `7`; expulsar frase conserva vivo el resto del artículo | [`expel_requires_quorum`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L373), [`phrase_expulsion_keeps_unit_live`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L440) |
| `overrules` / `specifies` | `PrecRule -> PrecRule` | Grafo estrictamente acíclico por fecha; un precedente derogado deja de ser vinculante | [`precedent_acyclic`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L533), [`overruled_not_binding`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L541) |

## 3. Jerarquía normativa y frontera de competencia

Basada en [Const. art. 51](/md/normas/con-1993.md#articulo-51), [art. 118 inc. 8](/md/normas/con-1993.md#articulo-118), [art. 200 incs. 4 y 5](/md/normas/con-1993.md#articulo-200) y [LOPE art. 11](/md/normas/ley-29158.md#articulo-11):

1. **Nivel 4 (`constitucional`):** Constitución Política de 1993 y tratados de derechos humanos con jerarquía constitucional.
2. **Nivel 3 (`rangoLey`):** leyes ordinarias, leyes orgánicas, decretos legislativos, decretos de urgencia, tratados aprobados por el Congreso y ordenanzas regionales en su circunscripción.
3. **Nivel 2 (`decretoSupremo`):** decretos supremos y TUO aprobados por el Poder Ejecutivo.
4. **Nivel 1 (`resolucionMinisterial`):** resoluciones ministeriales sectoriales.

**Frontera territorial (competencia, no jerarquía):** conforme a la STC 00020-2005-PI/TC y 00021-2005-PI/TC (acumulados), entre el ámbito nacional y el regional solo la Constitución desplaza ([`no_cross_scope_below_constitutional`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/Hierarchy.lean#L214), [`regional_ordinance_vs_national_ds`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/Hierarchy.lean#L234)). Un proyecto de ley (`tier = none`) nunca desplaza ni es desplazado ([`bill_never_defeats`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/Hierarchy.lean#L255)).

## 4. Vigencia en el tiempo y Tribunal Constitucional

- **Derogación ([Const. art. 103](/md/normas/con-1993.md#articulo-103)):** acto legislativo; nunca se mezcla con la expulsión judicial.
- **Quórum de inconstitucionalidad ([LOTC art. 5](/md/normas/ley-28301.md#articulo-5)):** se exigen 5 votos conformes de 7 por extremo; con 4 votos la demanda se declara infundada y no expulsa ([`below_quorum_never_expels`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L388)).
- **Entrada en vigor ([Const. art. 204](/md/normas/con-1993.md#articulo-204)):** corre al día siguiente de la publicación en El Peruano (`nextDay`), sin retroactividad salvo modulación tributaria expresa del art. 74 ([Ley 31307 art. 80](/md/normas/ley-31307.md#articulo-80)).
- **Expulsión parcial y reedición:** expulsar una frase deja vigente el resto del artículo ([`phrase_expulsion_keeps_unit_live`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L440)); una versión posterior (`UnitV.since > pub`) sobrevive a una sentencia anterior ([`later_reenactment_survives`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L562)).
- **Conexidad ([Ley 31307 art. 77](/md/normas/ley-31307.md#articulo-77)):** solo válida cuando existe una expulsión principal en el mismo fallo.
- **No reviviscencia ([Ley 31307 art. 82](/md/normas/ley-31307.md#articulo-82) y [CC art. I TP](/md/normas/dl-295.md#articulo-tp-i)):** expulsar una norma derogatoria no devuelve vigencia a la norma derogada antes ([`no_revival_when_repealer_expelled`](https://github.com/crafter-research/leyes-pe/blob/v0.5.0/lean/PeLaw/TC.lean#L424)).
- **Precedentes vinculantes ([Ley 31307 art. VI TP](/md/normas/ley-31307.md#articulo-tp-vi)):** desde el 24/07/2021 exigen 5 votos conformes para crearse, modificarse o dejarse sin efecto (`57` catalogados del Informe 023-2025-MGS).

## 5. Ciclo parlamentario bicameral 2026-2031 (L0 SPLey)

Basado en [Const. arts. 105](/md/normas/con-1993.md#articulo-105) y [108](/md/normas/con-1993.md#articulo-108) y el seguimiento de SPLey (`py/congreso_issues.py`):

- **Flujo ordinario:** `presentado / en comisión` -> `con dictamen` -> `aprobado primera cámara (-CD)` -> `remitido al Senado` -> `aprobado final (-S / -CR)` -> `autógrafa` (15 días útiles para promulgación u observación presidencial) -> `publicada en El Peruano`.
- **Estados del Issue Tracker (`#01` a `#17`):** `abierto`, `cambio_texto_revisar`, `aprobado_con_error`, `archivado` y `corregido_verificado` (exclusivo de revisión humana con cita corregida literal y SHA-256).

## 6. Consumo recomendado para agentes

- Índice Markdown de la bóveda: `https://leyes-pe.crafter.ing/md/index.md`
- Lexicón legal verificado: `https://leyes-pe.crafter.ing/lexicon.md`
- Norma completa en Markdown: `https://leyes-pe.crafter.ing/md/normas/<id-en-minusculas>.md` (ej. `/md/normas/ley-32069.md`)
- Artículo puntual sin bajar una norma grande: `uvx leyes-pe ref <LEY> <ART>`
