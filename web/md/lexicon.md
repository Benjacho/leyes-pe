---
type: "lexicon"
id: "lexicon"
title: "Lexicón jurídico y parlamentario peruano"
release: "v0.5.0"
snapshot: "2026-12-10"
terms_count: 24
license: "MIT"
canonical_url: "https://leyes-pe.crafter.ing/lexicon.md"
---

# Lexicón jurídico y parlamentario peruano

Glosario de `24` términos operativos del ordenamiento peruano verificados contra el texto consolidado del SPIJ (`2026-12-10`). Cada entrada enlaza al artículo exacto que la sustenta y a su nodo en [ontologia.md](/md/ontologia.md).

| Término | Nivel | Base legal | Nodo en la ontología |
| --- | --- | --- | --- |
| Unidad Impositiva Tributaria (UIT) | `L2` | [DS-133-2013-EF · art. TP-XV](/md/normas/ds-133-2013-ef.md#articulo-tp-xv) | `PeLaw.Logic (cantidades tipadas)` |
| Texto Único Ordenado (TUO) | `L1` | [DS-006-2026-JUS · art. 1](/md/normas/ds-006-2026-jus.md#articulo-1) | `Law (consolidación normativa)` |
| Ley orgánica | `L2` | [CON-1993 · art. 106](/md/normas/con-1993.md#articulo-106) | `Tier.rangoLey` |
| Decreto legislativo | `L2` | [CON-1993 · art. 104](/md/normas/con-1993.md#articulo-104) | `Tier.rangoLey` |
| Decreto de urgencia | `L2` | [CON-1993 · art. 118](/md/normas/con-1993.md#articulo-118) | `Tier.rangoLey` |
| Decreto supremo | `L2` | [CON-1993 · art. 118](/md/normas/con-1993.md#articulo-118) | `Tier.decretoSupremo` |
| Resolución ministerial | `L2` | [LEY-29158 · art. 25](/md/normas/ley-29158.md#articulo-25) | `Tier.resolucionMinisterial` |
| Ordenanza regional | `L2` | [LEY-27867 · art. 38](/md/normas/ley-27867.md#articulo-38) | `Scope.regional + Tier.rangoLey` |
| Silencio administrativo positivo | `L2` | [DS-006-2026-JUS · art. 33](/md/normas/ds-006-2026-jus.md#articulo-33) | `Procedimiento administrativo (TUO LPAG)` |
| Silencio administrativo negativo | `L2` | [DS-006-2026-JUS · art. 34](/md/normas/ds-006-2026-jus.md#articulo-34) | `Procedimiento administrativo (TUO LPAG)` |
| Principio de tipicidad sancionadora | `L2` | [DS-006-2026-JUS · art. 230](/md/normas/ds-006-2026-jus.md#articulo-230) | `Potestad sancionadora + STC 00020-2015-PI/TC` |
| Dictamen de comisión | `L0` | [CON-1993 · art. 105](/md/normas/con-1993.md#articulo-105) | `Ciclo bicameral SPLey (stage_rank 2)` |
| Texto sustitutorio | `L0` | Operativo (SPLey) | `Ciclo bicameral SPLey (stage_rank 4)` |
| Autógrafa de ley | `L0` | [CON-1993 · art. 108](/md/normas/con-1993.md#articulo-108) | `Ciclo bicameral SPLey (EC_AUTOGRAFA)` |
| Observación presidencial | `L0` | [CON-1993 · art. 108](/md/normas/con-1993.md#articulo-108) | `Ciclo bicameral SPLey (retorno a activo)` |
| Vigencia diferida (vacatio legis / sententiae) | `L2` | [CON-1993 · art. 109](/md/normas/con-1993.md#articulo-109) | `PIRuling.effectiveFrom` |
| Derogación | `L3` | [CON-1993 · art. 103](/md/normas/con-1993.md#articulo-103) | `Repeal + Status.repealed` |
| No reviviscencia | `L3` | [LEY-31307 · art. 82](/md/normas/ley-31307.md#articulo-82) | `PeLaw.TC.no_revival_when_repealer_expelled` |
| Precedente vinculante del TC | `L3` | [LEY-31307 · art. TP-VI](/md/normas/ley-31307.md#articulo-tp-vi) | `PrecRule + PrecGraph.bindingAt` |
| Control difuso de constitucionalidad | `L3` | [CON-1993 · art. 138](/md/normas/con-1993.md#articulo-138) | `ProcKind.pa (fuera de PIRuling)` |
| Control concentrado (proceso de inconstitucionalidad) | `L3` | [LEY-28301 · art. 5](/md/normas/ley-28301.md#articulo-5) | `PIRuling + PeLaw.TC.expel_requires_quorum` |
| Inconstitucionalidad por conexidad | `L3` | [LEY-31307 · art. 77](/md/normas/ley-31307.md#articulo-77) | `Count.conexidad + PIRuling.wf` |
| Prohibición de iniciativa de gasto parlamentaria | `L1` | [CON-1993 · art. 79](/md/normas/con-1993.md#articulo-79) | `Linter check 6 (Riesgo legislativo)` |
| Libertad contractual y santidad de contratos | `L1` | [CON-1993 · art. 62](/md/normas/con-1993.md#articulo-62) | `Linter check 6 (Riesgo legislativo)` |

## Definiciones y citas verificadas

### Unidad Impositiva Tributaria (UIT)

Valor de referencia en soles fijado anualmente por decreto supremo para determinar impuestos, infracciones, multas y umbrales legales.

- **Base en el corpus:** [DS-133-2013-EF · art. TP-XV](/md/normas/ds-133-2013-ef.md#articulo-tp-xv) (cita verificada: «La Unidad Impositiva Tributaria (UIT) es un valor de referencia»)
- **Nivel / Ontología:** `L2` · `PeLaw.Logic (cantidades tipadas)`

### Texto Único Ordenado (TUO)

Compilación oficial aprobada por decreto supremo que integra y renumera una ley con sus modificatorias vigentes sin crear normas nuevas.

- **Base en el corpus:** [DS-006-2026-JUS · art. 1](/md/normas/ds-006-2026-jus.md#articulo-1) (cita verificada: «Son actos administrativos»)
- **Nota:** Ejemplo vivo en el corpus: D.S. N.° 006-2026-JUS (TUO de la Ley N.° 27444), que derogó al D.S. N.° 004-2019-JUS y restauró la numeración hasta el art. 244.
- **Nivel / Ontología:** `L1` · `Law (consolidación normativa)`

### Ley orgánica

Ley aprobada por mayoría absoluta del Congreso que regula la estructura y el funcionamiento de las entidades del Estado; comparte rango de ley con la ley ordinaria.

- **Base en el corpus:** [CON-1993 · art. 106](/md/normas/con-1993.md#articulo-106) (cita verificada: «Mediante leyes orgánicas se regulan la estructura y el funcionamiento»)
- **Nivel / Ontología:** `L2` · `Tier.rangoLey`

### Decreto legislativo

Norma con rango y fuerza de ley dictada por el Poder Ejecutivo previa delegación expresa del Congreso sobre materia y plazo determinados.

- **Base en el corpus:** [CON-1993 · art. 104](/md/normas/con-1993.md#articulo-104) (cita verificada: «puede delegar en el Poder Ejecutivo la facultad de legislar, mediante decretos legislativos»)
- **Nivel / Ontología:** `L2` · `Tier.rangoLey`

### Decreto de urgencia

Medida extraordinaria con fuerza de ley dictada por el Presidente de la República en materia económica y financiera cuando lo requiere el interés nacional.

- **Base en el corpus:** [CON-1993 · art. 118](/md/normas/con-1993.md#articulo-118) (cita verificada: «mediante decretos de urgencia con fuerza de ley, en materia económica y financiera»)
- **Nivel / Ontología:** `L2` · `Tier.rangoLey`

### Decreto supremo

Norma reglamentaria de carácter general dictada por el Poder Ejecutivo; desarrolla la ley sin transgredirla ni desnaturalizarla.

- **Base en el corpus:** [CON-1993 · art. 118](/md/normas/con-1993.md#articulo-118) (cita verificada: «reglamentar las leyes sin transgredirlas ni desnaturalizarlas»)
- **Nivel / Ontología:** `L2` · `Tier.decretoSupremo`

### Resolución ministerial

Disposición sectorial dictada por un ministro de Estado dentro de las competencias de su cartera; está subordinada a la ley y al decreto supremo.

- **Base en el corpus:** [LEY-29158 · art. 25](/md/normas/ley-29158.md#articulo-25) (cita verificada: «El Ministro de Estado, con arreglo a la Constitución Política del Perú»)
- **Nivel / Ontología:** `L2` · `Tier.resolucionMinisterial`

### Ordenanza regional

Norma con rango de ley en su circunscripción emitida por el Consejo Regional; su relación con decretos nacionales es de competencia, no de jerarquía.

- **Base en el corpus:** [LEY-27867 · art. 38](/md/normas/ley-27867.md#articulo-38) (cita verificada: «Las Ordenanzas Regionales norman asuntos de carácter general»)
- **Nivel / Ontología:** `L2` · `Scope.regional + Tier.rangoLey`

### Silencio administrativo positivo

Regla por la cual la solicitud del administrado se entiende aprobada si la entidad no resuelve dentro del plazo legal en procedimientos de evaluación previa.

- **Base en el corpus:** [DS-006-2026-JUS · art. 33](/md/normas/ds-006-2026-jus.md#articulo-33) (cita verificada: «están sujetos a silencio positivo»)
- **Nivel / Ontología:** `L2` · `Procedimiento administrativo (TUO LPAG)`

### Silencio administrativo negativo

Regla excepcional en materias sensibles (salud, ambiente, recursos naturales, defensa) que permite al administrado impugnar ante la falta de respuesta oportuna.

- **Base en el corpus:** [DS-006-2026-JUS · art. 34](/md/normas/ds-006-2026-jus.md#articulo-34) (cita verificada: «el silencio negativo es aplicable en aquellos casos»)
- **Nivel / Ontología:** `L2` · `Procedimiento administrativo (TUO LPAG)`

### Principio de tipicidad sancionadora

Solo son sancionables las conductas previstas expresamente como infracciones en norma con rango de ley, sin interpretación extensiva ni analogía.

- **Base en el corpus:** [DS-006-2026-JUS · art. 230](/md/normas/ds-006-2026-jus.md#articulo-230) (cita verificada: «Tipicidad.- Solo constituyen conductas sancionables administrativamente»)
- **Nivel / Ontología:** `L2` · `Potestad sancionadora + STC 00020-2015-PI/TC`

### Dictamen de comisión

Pronunciamiento técnico y político previo de una comisión dictaminadora sobre un proyecto de ley; requisito constitucional antes de pasar a votación en cámara.

- **Base en el corpus:** [CON-1993 · art. 105](/md/normas/con-1993.md#articulo-105) (cita verificada: «previamente aprobado por las respectivas comisiones dictaminadoras»)
- **Nivel / Ontología:** `L0` · `Ciclo bicameral SPLey (stage_rank 2)`

### Texto sustitutorio

Fórmula legal consolidada presentada en comisión o durante el debate del Pleno que reemplaza al texto original del proyecto de ley sometido a votación.

- **Nota:** Definido operativamente en el Reglamento del Congreso y detectado en SPLey mediante FORMULA_MARKER_RE en py/congreso_ci.py (stage_rank 4).
- **Nivel / Ontología:** `L0` · `Ciclo bicameral SPLey (stage_rank 4)`

### Autógrafa de ley

Texto final aprobado por el Parlamento y enviado al Presidente de la República para su promulgación u observación dentro de un plazo de quince días útiles.

- **Base en el corpus:** [CON-1993 · art. 108](/md/normas/con-1993.md#articulo-108) (cita verificada: «para su promulgación dentro de un plazo de quince días»)
- **Nivel / Ontología:** `L0` · `Ciclo bicameral SPLey (EC_AUTOGRAFA)`

### Observación presidencial

Facultad del Presidente de la República para devolver total o parcialmente una autógrafa al Congreso antes de promulgarla, reabriendo el debate parlamentario.

- **Base en el corpus:** [CON-1993 · art. 108](/md/normas/con-1993.md#articulo-108) (cita verificada: «tiene observaciones que hacer sobre el todo o una parte de la ley aprobada»)
- **Nivel / Ontología:** `L0` · `Ciclo bicameral SPLey (retorno a activo)`

### Vigencia diferida (vacatio legis / sententiae)

Postergación expresa de la entrada en vigor de una ley o de los efectos de una sentencia del TC hasta una fecha o condición posterior a su publicación.

- **Base en el corpus:** [CON-1993 · art. 109](/md/normas/con-1993.md#articulo-109) (cita verificada: «disposición contraria de la misma ley que posterga su vigencia»)
- **Nivel / Ontología:** `L2` · `PIRuling.effectiveFrom`

### Derogación

Pérdida de vigencia de una norma dispuesta por otra norma posterior de igual o mayor rango; es distinta de la expulsión judicial por inconstitucionalidad.

- **Base en el corpus:** [CON-1993 · art. 103](/md/normas/con-1993.md#articulo-103) (cita verificada: «La ley se deroga sólo por otra ley»)
- **Nivel / Ontología:** `L3` · `Repeal + Status.repealed`

### No reviviscencia

Regla constitucional y civil según la cual derogar o declarar inconstitucional una ley derogatoria no devuelve vigencia a las normas que esta había derogado antes.

- **Base en el corpus:** [LEY-31307 · art. 82](/md/normas/ley-31307.md#articulo-82) (cita verificada: «no recobran vigencia las disposiciones legales que ella hubiera derogado»)
- **Base complementaria:** [DL-295 · art. TP-I](/md/normas/dl-295.md#articulo-tp-i) (cita verificada: «Por la derogación de una ley no recobran vigencia las que ella hubiere derogado»)
- **Nivel / Ontología:** `L3` · `PeLaw.TC.no_revival_when_repealer_expelled`

### Precedente vinculante del TC

Regla normativa expresa fijada en una sentencia del Tribunal Constitucional con efecto obligatorio general; desde julio de 2021 exige cinco votos conformes del Pleno.

- **Base en el corpus:** [LEY-31307 · art. TP-VI](/md/normas/ley-31307.md#articulo-tp-vi) (cita verificada: «Precedente vinculante»)
- **Nivel / Ontología:** `L3` · `PrecRule + PrecGraph.bindingAt`

### Control difuso de constitucionalidad

Deber de los jueces de preferir la Constitución sobre una ley incompatible al resolver un caso concreto; inaplica la norma solo entre las partes y no la expulsa del ordenamiento.

- **Base en el corpus:** [CON-1993 · art. 138](/md/normas/con-1993.md#articulo-138) (cita verificada: «los jueces prefieren la primera»)
- **Nivel / Ontología:** `L3` · `ProcKind.pa (fuera de PIRuling)`

### Control concentrado (proceso de inconstitucionalidad)

Facultad exclusiva del Tribunal Constitucional para expulsar total o parcialmente una norma con rango de ley con cinco votos conformes; rige al día siguiente de El Peruano.

- **Base en el corpus:** [LEY-28301 · art. 5](/md/normas/ley-28301.md#articulo-5) (cita verificada: «casos en los que se exigen cinco votos conformes»)
- **Base complementaria:** [CON-1993 · art. 204](/md/normas/con-1993.md#articulo-204) (cita verificada: «Al día siguiente de la publicación, dicha norma queda sin efecto»)
- **Nivel / Ontología:** `L3` · `PIRuling + PeLaw.TC.expel_requires_quorum`

### Inconstitucionalidad por conexidad

Extensión expresa de una declaración de inconstitucionalidad a otros preceptos vinculados por conexión o consecuencia; siempre exige una declaración principal válida.

- **Base en el corpus:** [LEY-31307 · art. 77](/md/normas/ley-31307.md#articulo-77) (cita verificada: «debe extenderse por conexión o consecuencia»)
- **Nivel / Ontología:** `L3` · `Count.conexidad + PIRuling.wf`

### Prohibición de iniciativa de gasto parlamentaria

Límite constitucional que impide a los parlamentarios crear o aumentar gastos públicos, salvo en lo relativo al presupuesto propio del Congreso.

- **Base en el corpus:** [CON-1993 · art. 79](/md/normas/con-1993.md#articulo-79) (cita verificada: «no tienen iniciativa para crear ni aumentar gastos públicos»)
- **Nivel / Ontología:** `L1` · `Linter check 6 (Riesgo legislativo)`

### Libertad contractual y santidad de contratos

Garantía constitucional según la cual los términos contractuales válidamente pactados no pueden ser modificados por leyes ni otras disposiciones posteriores.

- **Base en el corpus:** [CON-1993 · art. 62](/md/normas/con-1993.md#articulo-62) (cita verificada: «Los términos contractuales no pueden ser modificados por leyes»)
- **Nivel / Ontología:** `L1` · `Linter check 6 (Riesgo legislativo)`
