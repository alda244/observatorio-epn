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
