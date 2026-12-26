# Ventas y compras del formulario 104 (SRI) como contexto económico · 26-12-2026

Estado: **implementado y ejecutado en local**, con datos oficiales. No está publicado. La definición de «ventas locales» sigue **provisional**.

## 1. Qué existía y qué se reutilizó

No había ningún flujo de ventas agregadas: la búsqueda de `formulario 104`, `SRI_Ventas`, `TOTAL_VENTAS` y `diccionario de ventas` en ETL, analytics, Airflow, API, catálogo y portal no encontró nada. El catastro RUC (`registro_empresarial.py`) cumple otra función, que es vincular empresas por RUC.

Se reutilizó:
- el registro de Bronce en `MANIFEST.csv`;
- `python_calamine`, ya usado para el BCE;
- el patrón de artefactos del API con caché por fecha de modificación y la vigilancia de fuentes con su propuesta por DAG;
- el DAG de contexto económico, al que se agregó `scope` y la tarea `sri_sales`, sin crear un DAG nuevo;
- los componentes del portal (barra de filtros, `lineChart`, `table`, `csv`) dentro de la vista **Territorio**, sin pestaña nueva.

No hay migración: la serie vive en artefactos de Plata, como el contexto TIC y REEM.

## 2. Insumos y versión

- **ZIP de referencia** (`Ventas_SRI_2024_2026.zip` con `resultados/manifest.csv`): **no estaba en el equipo**. No se pudo verificar contra `manifest.csv` ni reproducir `resultados/mensual.csv` y `contraste.csv`.
- **Fuente primaria:** página oficial `https://www.sri.gob.ec/datasets` («Ventas - Compras»). Desde la terminal, el servidor acepta TLS pero no responde a clientes que no sean un navegador, así que no se evadió ese filtro. Los archivos se leyeron con `fetch` del mismo origen en Chrome y se calculó su SHA-256 en el navegador. Llegaron a disco en un único TAR guardado por el usuario, y cada archivo se verificó contra esos hashes; 2024–2026 se leyeron dos veces con el mismo resultado.
- **Versión exacta:** el SHA-256 y la fecha de adquisición (2026-12-26) de cada archivo, en `MANIFEST.csv`. La fecha de las fichas del catálogo no refleja el contenido: la ficha de 2026 dice 2026-06-05, pero el archivo llega a septiembre.

| Archivo | Bytes | SHA-256 (inicio) | Filas | Meses | Formato |
|---|---|---|---|---|---|
| sri_ventas_2024.csv | 5.726.281 | 1862234a712d62c3 | 49.852 | 1–12 | `\|`, Latin-1, 14 columnas |
| sri_ventas_2025.csv | 5.173.713 | bc4cf153ffe2372e | 47.784 | 1–12 | `,` con comillas, UTF-8 con BOM, CRLF, 16 columnas |
| sri_ventas_2026.csv | 4.949.178 | e7211577b73f35f1 | 37.953 | 1–9 | `\|`, Latin-1, 16 columnas en otro orden |
| SRI_Diccionario_Ventas.xlsx | 31.873 | 957bf32ef03a610e | — | — | Hojas «Hasta 2024» (DD-04-2021-V01) y «Desde 2025» (DD-17-2025-V01) |
| sri_ventas_2017…2023.csv | 5,49–5,67 MB cada uno | en MANIFEST | 47.996–50.366 | 1–12 | `\|`, Latin-1, 14 columnas (como 2024) |

Las filas coinciden con la copia de referencia descrita por el usuario: 49.852, 47.784 y 37.953.

## 3. Licencia y redistribución

Se consultaron las fichas `ventas_compras-AAAA` del catálogo nacional (API CKAN, solo lectura). La URL del CSV en cada ficha es **idéntica** a la de la página del SRI en los diez años. La licencia es «Creative Commons Attribution» (`cc-by`, sin versión), **salvo en 2021, cuya ficha no declara licencia**.

En el portal, el CSV con atribución se habilita para 2017–2020 y 2022–2026; **2021 queda excluido**. No se copió nada de la CCQ (imágenes, diseño, boletines ni bases): solo hay un enlace a su tablero.

## 4. Lectura en Plata

`etl historico ventas-sri` (`etl/src/etl/fuentes/sri_ventas.py`):
- **Columnas por nombre**, validadas contra la edición del diccionario que corresponde al año. Un esquema distinto se rechaza indicando las columnas que faltan y las que sobran.
- **Codificación y separador** se detectan por archivo.
- **Importes** a enteros exactos en diezmilésimas, conservando el texto original. En Plata quedan como `Decimal(24,4)`.
- **Celdas vacías** (exportaciones e importaciones de 2017 y 2018: 7.512 y 5.362) quedan como faltantes, no como cero.
- **Clave única** por año, mes, provincia, cantón y sector: 0 duplicados en los diez años.
- **Correspondencia entre ediciones:** `VENTAS_NETAS_TARIFA_12` equivale a `VENTAS_NETAS_TARIFA_GRAVADA` porque el diccionario les da la **misma definición** («tarifa diferente de cero»), no por el sufijo.
- **Categorías:** las 96 filas de 2025 sin sector suman 264.476,68 USD y se mantienen en el total nacional. Los códigos `9`, `V`, `W` y `X` no son secciones CIIU y quedan como «pendientes de documentar». `ND` aparece en provincia o cantón en 2021–2024 y 2026. La sección J no se asigna a la categoría TEC.
- **Rechazo sin pérdida:** se escribe en una carpeta temporal y solo se reemplaza la salida si todos los años validan; si no, se conserva la última lectura válida y se deja `diagnostico.json` (`test_invalid_file_keeps_last_valid_output_and_writes_diagnostic`).
- **No se reparte entre los 14.080 expedientes** ni se compara con los ingresos de la SCVS. Los datos no tienen identificador de contribuyente ni separan personas naturales de sociedades. Esa separación queda pendiente de una fuente oficial compatible.

## 5. Definición: qué se puede afirmar

Se reprodujo de forma independiente dos veces: con JavaScript (BigInt) sobre los bytes en el navegador y con Python sobre los archivos en disco. Las cifras coinciden al centavo.

| Año | `TOTAL_VENTAS` | `EXPORTACIONES` | Total − exportaciones | Gravada + tarifa 0 | Filas con total = gravada + 0 + exportaciones | Filas con total = gravada + 0 + variable + 5 % + exportaciones |
|---|---|---|---|---|---|---|
| 2024 | 242.988.468.932,57 | 34.398.094.368,45 | 208.590.374.564,12 | 206.348.203.741,74 | 38.438 / 49.852 (residuo 2.242.170.822,38) | no publicado |
| 2025 | 265.976.992.905,41 | 37.483.835.393,86 | **228.493.157.511,55** | 228.493.158.280,02 | 47.781 / 47.784 | 37.489 / 47.784 |
| 2026 (ene–sep) | 211.463.965.471,33 | 30.815.018.946,64 | 180.648.946.524,69 | 177.581.103.913,91 | 29.780 / 37.953 | 37.948 / 37.953 |

Hallazgos:
- **La aditividad cambia entre 2025 y 2026.** En 2025, tarifa variable y tarifa 5 % están **dentro** de la gravada: el residuo de la identidad de cinco componentes es −(variable + 5 %). En 2026 están **aparte**: el residuo de la de tres componentes es +(variable + 5 %). Ambos años usan la misma edición del diccionario, que no lo menciona.
- **En 2024**, `TOTAL_VENTAS` excede a gravada + tarifa 0 + exportaciones en 2.242 millones (0,92 %) y la identidad falla en 11.414 filas. Ninguna columna publicada explica ese residuo. De 2017 a 2022 el residuo es casi nulo y en 2023 llega a 44 millones. No se atribuye una causa.
- **El diccionario** define `TOTAL_VENTAS` como «todas las operaciones gravadas» sin aclarar si incluye exportaciones. No se encontró documentación oficial de los casilleros del formulario 104 ni de sus revisiones que lo resuelva.

Decisión: el portal y el API muestran **por separado los campos documentados**: total declarado, exportaciones, componentes por tarifa, compras e importaciones. El cálculo «total − exportaciones» queda como **provisional** en el informe de calidad (`sri/ventas/calidad.json`, sección `ventas_sri` de `/v1/calidad`). La tarifa gravada no es comparable entre 2025 y 2026; el total declarado sí.

## 6. Contraste con CCQ Analytics

- El tablero (`https://ccq.ec/ccq-analytics/`) y su lista de boletines (`/informes?GUI=11`) se cargan con JavaScript. En el HTML no hay cifras, definición ni enlaces a PDF, y no se usaron interfaces privadas de Power BI. **No se obtuvo el boletín de septiembre de 2025.**
- Única referencia disponible: el total de **2025 que el usuario leyó en el visor, 227.208 millones de USD** (redondeado a millones). Frente a total − exportaciones (228.493.157.511,55) la diferencia es **+1.285.157.511,55 USD (+0,566 %)**. Ninguna de las tres definiciones candidatas coincide: gravada + tarifa 0 da 228.493 millones y la suma de las ventas netas, 231.992 millones. **La causa sigue abierta.** No se ajustó ninguna cifra ni se da por validada.
- **Pendientes:** el total de 2024 del visor y el acumulado enero–septiembre del boletín del mismo corte. Hay que obtenerlos de forma manual o pedirlos a la CCQ (economiaobs@lacamaradequito.com).

## 7. API y portal

`GET /v1/contexto/ventas-sri` (API 1.27) acepta `anio`, `provincia`, `canton` (exige provincia, porque hay nombres repetidos), `sector` (letra, código o `SIN_SECTOR`) y `desglose` (`provincia`, `canton` o `sector`). Devuelve:
- la serie mensual del filtro;
- los meses disponibles por año;
- el acumulado del año frente a los **mismos meses** del año anterior. Si faltan meses o la base es cero o negativa, la variación es `null` con su motivo, y se marca la suma incompleta si la fuente tiene celdas vacías;
- el desglose;
- fuente, fichas, licencia por año, versión (huella y SHA-256), unidad y límites.

Las sumas son exactas y los importes se devuelven como texto decimal. La carga en frío tarda 0,75 s y las consultas en caché, menos de 30 ms.

En el portal, el panel está en Territorio y su CSV lleva columnas de atribución y licencia.

Comprobado en Chrome, en escritorio y a 390 px, sin desplazamiento horizontal de página:

| Caso | Total ventas | Comparación |
|---|---|---|
| Nacional, ene–sep 2026 | 211,5 mil M | +12,6 % frente a ene–sep 2025 |
| Pichincha 2025 | 96,9 mil M | +4,0 % |
| Quito 2025 | 88,5 mil M | +3,9 % |
| Quito, sector J, 2025 | 2.270,5 M | +1,9 % |

- Pichincha y Quito salen por separado, sin sumar la provincia a su cantón.
- El CSV de 2021 queda bloqueado. Con cantón y sector elegidos no hay desglose y el CSV se desactiva.
- 2017 muestra «sin año anterior en la serie» y avisa que la suma de exportaciones está incompleta.

## 8. Histórico 2017–2023

El índice oficial lista las ediciones 2017–2026. Los años 2017–2023 tienen el mismo encabezado de 14 columnas que 2024 (edición «Hasta 2024»), 12 meses cada uno y unos 5,5 MB por año. Se estimó el espacio (55 MB en total, con 14 GB libres) y se procesaron todos.

- Las ediciones anteriores escriben importes como `,0000` (sin parte entera) y tienen celdas vacías en 2017 y 2018.
- **No hay CSV antes de 2017 en el índice.** Que el tablero de la CCQ llegue a 2011 no prueba que existan CSV equivalentes.
- Los diez años son **una sola serie**, no conjuntos independientes.

## 9. Pruebas y reproducción

| Prueba | Resultado |
|---|---|
| `etl/tests/test_sri_ventas.py` (7): formatos, importes, equivalencias por definición, esquema incompatible, edición equivocada, duplicados, otro año, filas cortas, meses ausentes, sector vacío, celdas vacías, identidades, determinismo, rechazo que conserva la última lectura | Aprobadas |
| `api/tests/test_sri_sales.py` (4 + 1 opt-in): mismos meses, provincia frente a cantón, cantón sin provincia, filtros combinados, desglose, base cero, artefacto ausente | Aprobadas |
| `SRI_SALES_REAL=1 pytest api/tests/test_sri_sales.py`: lectura independiente de los CSV con polars contra el API (filas, claves, nacional, Pichincha, Quito, 96 filas sin sector, 228.493.157.511,55, meses de 2026) | Aprobada |
| Doble ejecución en salidas temporales | Misma huella `82e4c9b7…`, binarios idénticos, Plata con el mismo contenido |
| `airflow dags test observatorio_bce_context` con `scope=sri_sales` | Éxito en 25,8 s, misma huella |
| Suite completa | 533 aprobadas, 26 omitidas (opt-in) |

Recorrido de un CSV a un indicador visible:

```bash
uv run --no-sync etl historico registrar-ventas-sri --origen <carpeta con los CSV y manifiesto.json> \
  --diccionario <SRI_Diccionario_Ventas.xlsx>
uv run --no-sync etl historico ventas-sri
curl -s 'http://127.0.0.1:8001/v1/contexto/ventas-sri?anio=2025&provincia=PICHINCHA&canton=QUITO'
# acumulado.medidas.total_ventas.actual = 88548262941.61
```

Después, en el portal: Territorio → Ventas y compras declaradas → 2025, Pichincha, Quito.

## 10. Pendientes y decisiones

- Definición oficial de ventas locales y de los casilleros del formulario 104 (documentación del SRI); el residuo de 2024.
- Contraste con la CCQ: el total de 2024 del visor y el boletín de septiembre de 2025.
- Licencia de la ficha de 2021.
- Significado de los códigos `9`, `V`, `W`, `X` y `ND`.
- Separación por tipo de contribuyente (no existe en esta fuente).
- Publicación: nada está publicado; la serie se sirve solo en local.
