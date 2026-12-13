---
type: "hallazgo"
id: "F_ba3e613ffa"
estado: "certificado"
familia: "numeracion"
familia_etiqueta: "Numeración y redacción"
kind: "skippedArt"
origen: "auto"
norma: "DS-156-2004-EF"
articulo: "79"
rama: "tributario"
teoremas: ["PeLaw.Faults.F00.fault_F_ba3e613ffa_ok", "PeLaw.Faults.F00.fault_F_ba3e613ffa_holds"]
snapshot: "2026-12-10"
url: "https://leyes-pe.crafter.ing/#h-F_ba3e613ffa"
tags: ["hallazgo", "rama/tributario", "familia/numeracion"]
---

# Falta el art. 80 en la numeración

> [!info] Certificado automático · Numeración y redacción

- **Norma:** [D.S. 156-2004-EF](/md/normas/ds-156-2004-ef.md)
- **Artículo:** [art. 79](/md/normas/ds-156-2004-ef.md#articulo-79)
- **Rama:** [Tributario](/md/ramas/tributario.md)
- **Rúbrica:** El rendimiento del Impuesto al Rodaje se destinará al Fondo de Compensación Municipal

## Observación
El texto consolidado del TUO Ley de Tributación Municipal (D.S. N.° 156-2004-EF) pasa del art. 79 al art. 81 sin que figure el art. 80.

## Evidencia Lean
- [PeLaw.Faults.F00.fault_F_ba3e613ffa_ok](https://github.com/crafter-research/leyes-pe/blob/v0.4.0/lean/PeLaw/Faults/F00.lean#L50)
- [PeLaw.Faults.F00.fault_F_ba3e613ffa_holds](https://github.com/crafter-research/leyes-pe/blob/v0.4.0/lean/PeLaw/Faults/F00.lean#L51)

## Fuentes oficiales
- SPIJ: https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/H878702
- Ficha: https://leyes-pe.crafter.ing/#h-F_ba3e613ffa

## Procedencia
Verificación estructural automática con prueba formal en Lean 4 (decide +kernel) sobre el snapshot del SPIJ.
