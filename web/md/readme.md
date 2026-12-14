---
type: "readme"
snapshot: "2026-12-10"
version: "v0.5.0"
tags: ["inicio"]
---

# leyes-pe: bóveda Obsidian v0.5.0

Texto consolidado del Estado peruano, tomado del SPIJ (MINJUSDH) y congelado en el snapshot 2026-12-10. Cada norma es una nota; cada artículo es un encabezado.

## Cifras exactas
- Normas: 85 (82 vigentes, 3 derogadas)
- Artículos: 11,032 (10,391 vigentes, 641 derogados)
- Remisiones probadas en Lean 4: 2,817
- Hallazgos publicados: 93
- Señales retenidas y excluidas: 43
- Choques verificados del Congreso: 17
- Proyectos con lectura profunda: 16
- Ramas: 15
- Archivos del vault (incluido este README y el manifiesto): 247

## Cómo navegar
- [00 Inicio](/md/index.md) es el mapa de mapas: ramas, choques del Congreso y proyectos.
- `Ramas/` agrupa las normas y los hallazgos de cada rama del derecho.
- `Normas/` tiene una nota por norma; cada artículo es un encabezado `Artículo N`.
- `Hallazgos/` contiene solo los hallazgos publicados.
- `Congreso/Choques/` y `Congreso/Proyectos/` cubren el monitor legislativo 2026-2031.

## Reglas de emisión
- El texto legal se copia tal cual del SPIJ; la bóveda no lo edita ni lo resume.
- Un enlace `Remite a:` solo existe si la remisión se probó en Lean 4. Las remisiones no probadas nunca se escriben como enlace.
- Los artículos repetidos en el SPIJ llevan sufijo `(2)`, `(3)`, y así hasta quedar con encabezados únicos dentro de cada nota.
- Los artículos derogados se marcan con la línea *Derogado en el SPIJ.* y conservan su texto.

## Licencia y condiciones
- Los textos oficiales son de dominio público: Decreto Legislativo N.° 822, artículo 9. Se distribuyen sin fines de lucro, citando la fuente oficial SPIJ (MINJUSDH).
- El código de esta bóveda y del proyecto se publica con licencia MIT.

## Aviso
Información técnica y de investigación. No constituye dictamen, asesoría legal ni interpretación oficial. Ante cualquier uso jurídico, verifique el texto en el SPIJ.

## Señales retenidas
El corpus produce 43 señales que no se publican como hallazgo: el documento SPIJ del Código Penal (D.L. N.° 635, H682692) es parcial y su numeración se interrumpe, de modo que la ausencia de un artículo en ese documento no prueba que el artículo no exista. Esas 43 señales quedan fuera de esta bóveda, igual que en el sitio.

## Reproducibilidad
`vault-manifest.json` guarda el SHA-256 de cada archivo interno del vault. Dos corridas sobre los mismos datos producen el mismo manifiesto y el mismo zip, con entradas ordenadas y marcas de tiempo fijas (2026-12-10 00:00:00).

## Enlaces
- Sitio: https://leyes-pe.crafter.ing
- Repositorio: https://github.com/crafter-research/leyes-pe
- Release: https://github.com/crafter-research/leyes-pe/releases/tag/v0.5.0
