# Calidad de la integración OCDS SERCOP · 16 de diciembre de 2026

La clave de consolidación es `(OCID, award.id)`: el registro persistido representa una adjudicación por proveedor de la cohorte y retiene su release OCDS disponible, no cada cambio de release como una adjudicación adicional. La migración 0030 garantiza una fila por clave natural y la transformación 4 guarda `versiones_ocds`, `contract.id` y el conjunto de contratos enlazados a cada award.

## Verificación de COGECOMSA

El expediente 45451 está enlazado por RUC `1790732657001`; su razón social de cohorte coincide con el nombre publicado como proveedor en SERCOP. Se leyó el `suppliers.csv` de los doce paquetes anuales: 826.383 filas de proveedor-release-award, todas con un solo proveedor; ningún award conjunto de ese RUC fue atribuido o contado. Se verificó su join a `releases` por `(OCID, release_id)` y a `awards` por `(OCID, release_id, award.id)`.

| Unidad | Conteo | Interpretación |
|---|---:|---|
| Registros finales | 826.383 | Una fila por par OCID + award.id |
| Procesos OCID únicos | 826.383 | Unidad proceso; no equivale a contratos |
| Adjudicaciones únicas | 826.383 | Una por par OCID + award.id |
| Releases/versions OCDS | 826.383 | Se inspeccionaron los paquetes anuales para este RUC; no hubo repetición histórica del mismo award en los cortes descargados |
| Contratos únicos | 826.382 | Distintos pares OCID + contract.id; una adjudicación no publicó contrato |
| Adjudicaciones con monto USD | 826.382 | Una no publicó monto |
| Monto de adjudicación USD | 85.972.150,63 | Suma única por adjudicación con monto publicado |
| RUC de entidades compradoras | 3.620 | Tomados de `releases.buyer_id`; no se confundieron con el proveedor |

El export CSV modela `buyer_id`/`buyer_name` en `releases` y relaciona los `suppliers.csv` a `awards.suppliers`; el archivo tabular no contiene una tabla separada `parties.roles`. La interpretación buyer/proveedor se limita a esos campos OCDS publicados. El monto SERCOP se suma por adjudicación única, nunca por release; los contratos se cuentan por su ID OCDS único, no por número de filas con fecha de firma.

## Cobertura persistida y exposición

- El total de la cohorte sigue siendo 1.497.325 adjudicaciones, 2.396 empresas, 1.493.113 OCID, con fechas observadas 2015–2026. No hay colisión de clave en `public.registro_empresa_fuente`.
- `versiones_ocds` y la lista `contratos` se regeneraron desde los ZIP locales. El proceso de transformación escribió primero el Parquet versionado; la persistencia reutilizó ese artefacto (`reutilizado=true`) después de que el primer proceso no pudiera conectarse a PostgreSQL. La persistencia completada conserva la unicidad de claves.
- Los resúmenes dbt quedan en `public.v_sri_empresa_resumen` y `public.v_sercop_adjudicacion_anual_entidad`. La segunda vista separa procesos, adjudicaciones, versiones, contratos únicos, montos por adjudicación y montos por contrato; el año usa exclusivamente `fecha_adjudicacion`.
- FastAPI expone el detalle paginado en `/v1/privado/empresas/{expediente}/registros/sercop` y el resumen empresarial en `/v1/privado/empresas/{expediente}/resumen-fuentes`. Ambos requieren autenticación privada.

Las filas antiguas del plan maestro que solo tienen una clave OCID/adjudicación y no informan la cantidad de versiones ni `contract.id` son evidencia histórica anterior a la transformación 4.

## Actualización del 26-12-2026: contratos atípicos del agregado nacional

`etl historico sercop-nacional` (independiente de la cohorte) describe cada paquete anual con `diagnostico_atipicos`. Un contrato es atípico cuando su monto supera 10 veces el de su adjudicación. Los montos publicados no se corrigen; el CSV abierto `sercop_contratacion_nacional.csv` conserva su huella.

| Año | Contratos atípicos | Monto atípico (millones USD) | Parte del monto contratado publicado | Razón entera exacta | Razón cercana a 10ⁿ (±0,5 %) | Adjudicado (millones USD) | Contratado sin atípicos (millones USD) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2015 | 121 | 1.160.640 | 99,7 % | 107 | 16 | 5.998 | 3.528 |
| 2016 | 106 | 148.978 | 98,3 % | 92 | 17 | 4.697 | 2.612 |
| 2017 | 95 | 843.367 | 99,7 % | 83 | 6 | 5.255 | 2.506 |
| 2018 | 64 | 35.941 | 92,5 % | 52 | 8 | 6.314 | 2.933 |
| 2019 | 48 | 30.100 | 91,3 % | 33 | 5 | 5.164 | 2.857 |
| 2020 | 49 | 9.024.932 | 100,0 % | 41 | 8 | 3.858 | 2.092 |
| 2021 | 60 | 6.423.010 | 100,0 % | 48 | 7 | 4.677 | 2.576 |
| 2022 | 67 | 4.230.523 | 99,9 % | 61 | 4 | 7.119 | 5.455 |
| 2023 | 64 | 107.587 | 96,3 % | 54 | 8 | 6.038 | 4.172 |
| 2024 | 57 | 121.554 | 96,2 % | 45 | 3 | 6.896 | 4.793 |
| 2025 | 38 | 103.502 | 96,0 % | 33 | 1 | 6.225 | 4.332 |
| 2026 | 13 | 57.344 | 96,2 % | 12 | 0 | 5.217 | 2.269 |

**Hechos comprobados.**
- 782 contratos (de 2,83 millones de procesos) concentran entre el 91 % y el 100 % del monto contratado publicado cada año. Suman 22,3 billones de USD, una cifra incompatible con la economía del país: el monto contratado publicado no sirve como agregado sin separarlos.
- 733 de esos contratos superan también 10 veces el valor referencial del proceso. No es un reajuste de la adjudicación hacia el presupuesto.
- Los cinco mayores de 2024 se listan por `ocid` en el artefacto. Por ejemplo, `…EP-HGMACH-2024-01-2763` tiene una adjudicación de 325.941,26 USD y un contrato de 43.024.246.320,00 USD, exactamente 132.000 veces la adjudicación.

**Hipótesis no comprobadas** (no se usan para corregir datos):
- **(a) Razón entera.** 661 contratos (85 %) son su adjudicación multiplicada por un entero exacto. Es compatible con haber multiplicado el monto por una cantidad o un plazo al registrarlo.
- **(b) Separador decimal.** 83 contratos (11 %) tienen una razón cercana a una potencia de diez. Es compatible con un separador decimal perdido.
- Confirmarlas exige consultar al SERCOP.

**Uso recomendado:**
- Monto adjudicado: medida principal.
- Monto contratado: solo restando las columnas de atípicos.


## Actualización del 26-12-2026 (tarde): mecanismo de los atípicos verificado y contratación tecnológica

**Coincidencia numérica en el JSON oficial.** Los paquetes OCDS JSON incluyen los ítems de cada proceso. Con ellos se comprueba una igualdad numérica en la mayoría de los casos:
- **645 de 783 contratos atípicos (82 %)** equivalen exactamente a la adjudicación multiplicada por la cantidad de un ítem o por la suma de cantidades (±0,1 %).
- Ejemplos de 2024:
  - `RE-CEP-GMCM-2024-003-2689`: 100.737 USD × 350.000 unidades = 35.257.950.000 USD;
  - `RE-CEP-HGMACH-2024-01-2763`: 325.941,26 USD × 132.000 galones de diésel;
  - `RE-CEP-HBO-2024-012-40576`: 219.041,10 USD × 146.027,4.
- La igualdad es consistente con haber registrado como valor del contrato el total multiplicado por la cantidad, pero una coincidencia matemática no demuestra por sí sola el error de origen: hace falta el contrato firmado o la respuesta del SERCOP.
- Los 138 restantes siguen sin explicación.
- Ningún proceso publica ejecución (`contracts.implementation`), así que no hay gasto ejecutado.

**Conciliación CSV–JSON.** Coinciden proceso a proceso en 2015–2024. En 2025 (+87) y 2026 (+1.133) difieren por el corte de descarga.

**Contratación pública tecnológica.** Hay una clasificación reproducible por CPC de ítem, con evidencia por proceso y una muestra de 358 procesos para validación humana, sin etiquetar (`MUESTRA_VALIDACION_CONTRATACION_TIC_20261226.csv`). Resultados en `MB-45/ANALITICA_TECNOLOGICA_20261226.md` §1.
