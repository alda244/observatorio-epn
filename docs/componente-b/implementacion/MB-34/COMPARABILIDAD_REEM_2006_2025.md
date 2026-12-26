# Comparabilidad de las ediciones del REEM, 2006–2025

**Fecha:** 26-12-2026 · **Historia:** MB-34 · **Estado:** cerrada; las reservas están en el §4.

## 1. Fuentes

Todas están registradas en `crudo/inec/reem/` y llevan licencia CC BY 4.0 (INEC).

- `originales/Evolucion_historica_REEM.pdf`: 32 páginas, cambios edición por edición.
- `metodologia/Metodologia_REEM_2025.pdf`: 92 páginas.
- Microdatos abiertos `originales/DATOS_ABIERTOS_REEM_2025.zip`. El INEC los entrega en tres periodos, cada uno con su diccionario: `EMPRESAS_periodo_2006_2011`, `EMPRESAS_periodo_2012_2024` y `EMPRESAS_periodo_2025`.

El contraste del §3 se calculó leyendo en memoria, en flujo, los CSV de 2006–2011 y 2012–2024, sin descomprimirlos a disco. Para cada año y sección CIIU se contaron:
- empresas;
- empresas con ventas positivas;
- la suma de `ventas_totales` y de `plazas`.

La lectura tardó 6 minutos. El Gold del Observatorio contiene el REEM 2012–2025.

## 2. Qué declara el INEC

- **Primera publicación (referencia 2011).** Solo incluyó sociedades y personas naturales obligadas a llevar contabilidad.
- **Edición 2012.** Amplió la cobertura a quienes declararon ventas al SRI o tuvieron afiliados al IESS, y añadió el RISE.
- **Edición 2013.** Incorporó series reconstruidas de ventas (desde 2009) y de personal afiliado (desde 2006) para estratificar con una metodología homogénea.
- **Periodo comparable.** Las ediciones de 2023 a 2026 declaran comparables 2012–2020, luego 2012–2022, 2012–2023 y 2012–2024. La Metodología 2025 declara comparable 2012–2025.
  - Ninguna edición declara comparable el periodo 2006–2011.
  - Las ediciones de 2021 y 2022 tuvieron una subcobertura de ventas que se corrigió después.
- **Edición 2022.** El SRI reemplazó el RISE y el RIMPE por el RIMPE, y el INEC lo incorporó «como parte de la población objetivo del REEM» con nuevos criterios de empresa activa.
- **Edición 2024 definitiva.** Corrigió una subcobertura del RIMPE con variables del formulario 102.

## 3. Contraste empírico

Unidades del REEM (empresas activas) a nivel nacional:

| Año | Periodo del archivo | Empresas | Con ventas | Ventas (mil M USD) | Plazas de empleo |
|---|---|---:|---:|---:|---:|
| 2006 | 2006–2011 | 87.098 | 0 | 0,0 | 1.363.843 |
| 2007 | 2006–2011 | 103.781 | 0 | 0,0 | 1.475.536 |
| 2008 | 2006–2011 | 127.990 | 0 | 0,0 | 1.680.032 |
| 2009 | 2006–2011 | 342.311 | 76.432 | 99,2 | 1.831.618 |
| 2010 | 2006–2011 | 503.841 | 81.189 | 112,7 | 2.055.493 |
| 2011 | 2006–2011 | 641.365 | 93.422 | 133,9 | 2.416.298 |
| 2012 | 2012–2024 | 791.790 | 106.112 | 148,3 | 2.537.045 |
| 2013 | 2012–2024 | 877.485 | 113.527 | 162,1 | 2.757.078 |
| 2014 | 2012–2024 | 900.799 | 120.166 | 174,0 | 2.905.444 |
| 2015 | 2012–2024 | 889.247 | 123.268 | 161,8 | 2.910.234 |

Las cifras de 2012–2015 coinciden con las del Gold (`v_gold_reem_estadistica`, nivel nacional). Lo que muestra la tabla:

- **2006–2008: no hay ventas.** El universo son los empleadores afiliados al IESS, así que ningún indicador de ventas es posible.
- **2009: aparecen las ventas reconstruidas.** Las unidades se multiplican por 2,7 (de 128 mil a 342 mil) por cobertura, no por creación de empresas.
- **2009–2013: la cobertura sigue ampliándose.** El número de empresas crece +47 %, +27 %, +23 % y +11 % anual. Desde 2014 se estabiliza (+3 % y −1 %). Las ventas, en cambio, crecen al ritmo de la economía: +10,7 % en 2011–2012, frente a cerca de +11 % del PIB nominal (BCE).
- **Por sección se repite el patrón.** Información y comunicación (J) pasa de 1.169 a 7.903 unidades entre 2006 y 2015. Comercio (G) sube de 34 mil a 141 mil al entrar las ventas en 2009.
- **2021–2022: el número de empresas sube 42,2 %** (871.862 → 1.239.822), justo cuando el RIMPE entra a la población objetivo. Las ventas suben 15,3 % y las plazas casi no cambian.

## 4. Reglas que aplica el Observatorio

1. **Denominadores nacionales desde 2012.** El Gold y la API solo usan el REEM 2012–2025, el periodo que el INEC declara comparable. 2006–2011 no se integra al Gold: mezclarlo crearía un crecimiento artificial de entre 2 y 7 veces en el número de empresas.
2. **Número de empresas.** Su variación entre 2012 y 2013 y entre 2021 y 2022 refleja sobre todo cambios de cobertura y de población (ampliación inicial y RIMPE), no demografía empresarial. Para comparar años, ventas y empleo son más estables que el conteo de unidades.
3. **Corrección de una afirmación previa.** Antes se escribió que la serie de empresas del REEM «no es comparable antes y después de 2022». El INEC la declara comparable. La formulación correcta, ya aplicada en el ETL, el portal y `MB-45`, es que el salto de 2022 coincide con la incorporación del RIMPE y no debe leerse como crecimiento.
4. **Si alguna vez se necesita 2006–2011.** Solo se justificaría como serie aparte y rotulada no comparable, con plazas desde 2006 y ventas desde 2009. No se integra: ningún indicador del Observatorio lo requiere.

**Por qué MB-34 queda cerrada.**
- El backfill comparable (2012–2015) está integrado.
- Los establecimientos 2025 están procesados.
- La comparabilidad de las ediciones antiguas está documentada con la declaración oficial y con un contraste empírico reproducible.
- Excluir 2006–2011 es una decisión técnica sustentada, no un pendiente.
