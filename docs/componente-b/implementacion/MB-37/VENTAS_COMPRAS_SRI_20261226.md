# Ventas y compras del formulario 104 (SRI) como contexto económico · 26-12-2026

Estado: **implementado y ejecutado en local**, con datos oficiales. No está publicado. La definición de «ventas locales» sigue **provisional**. *Actualización de la tarde del 26-12: conciliación con el piloto y con la CCQ en la sección 11.*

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

- **ZIP de referencia** (`Ventas_SRI_2024_2026.zip` con `resultados/manifest.csv`): no estaba en el equipo en la primera corrida. *Superado: el usuario entregó las referencias el 26-12 (sección 11).*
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

- El tablero (`https://ccq.ec/ccq-analytics/`) y su lista de boletines (`/informes?GUI=11`) se cargan con JavaScript. En el HTML no hay cifras, definición ni enlaces a PDF, y no se usaron interfaces privadas de Power BI. *Superado: el boletín de septiembre de 2025 se leyó desde su enlace directo (sección 11).*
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
- Contraste con la CCQ: obtenido (sección 11.4); la diferencia restante y el cambio de definición entre visor y boletín siguen abiertos (borrador de consulta).
- Licencia de la ficha de 2021.
- Significado de los códigos `9`, `V`, `W`, `X` y `ND`.
- Separación por tipo de contribuyente (no existe en esta fuente).
- Publicación: nada está publicado; la serie se sirve solo en local.


## 11. Continuación del 26-12-2026: piloto de referencia, documentos primarios y CCQ

### 11.1 Contraste con el piloto (`Referencias_MB37_SRI_CCQ`)

- `revisar.py` se revisó antes de ejecutarlo (solo lectura, sin red). Se ejecutó desde una copia fuera del repositorio y su resultado fue: «Coinciden 4 huellas de origen, 33 meses y 4 cálculos de contraste».
- **Bronce:** los cuatro archivos del piloto coinciden por SHA-256 con Bronce (2024, 2025, 2026 y el diccionario), con las mismas URL. 2017–2023 no tienen referencia del piloto y su validación no se extrapola.
- **Plata y API:** `etl historico contrastar-ventas-sri --referencia <carpeta>` compara por mes los campos de `mensual.csv`. En Plata compara filas, filas sin sector, total, exportaciones, resta, gravada más cero, suma de tarifas y conteos de diferencias; en el API compara los importes servidos. Resultado: **462 comparaciones en 33 meses, 0 diferencias**. Evidencia: `CONTRASTE_PILOTO_33_MESES_20261226.json`.
- No hubo revisión de los archivos. Si el SRI publica otra versión, `registrar-ventas-sri --revision` la guarda en `revisiones/` con su hash, sin reemplazar la vigente; está probado.

### 11.2 Documentos primarios

| Documento | Qué acredita | Qué no acredita |
|---|---|---|
| Guía para el llenado del formulario del IVA (SRI, actualizada el 15-06-2026, 27 páginas; índice oficial de formularios) | Casilleros 401/411, ventas con tarifa distinta de cero; 410/420, tarifa variable (turismo, casilla 203); 425/435, tarifa 5 % para materiales de construcción, «desde el mes de abril del 2024»; 403–406, tarifa 0 %; 407 y 408, exportaciones de bienes y de servicios; 409 y 419, total de ventas bruto y neto; 563, factor de proporcionalidad (411 + 412 + 420 + 415 + 416 + 417 + 418) / 419 | Qué casillero produce cada columna del CSV. El diccionario del dataset no cita casilleros |
| Índice de formularios e instructivos | Una sola guía vigente (15-06-2026) y el formulario IVA del 03-02-2025 | No lista versiones anteriores de la guía para otros ejercicios |
| Boletín CCQ de septiembre de 2025 | Su definición: «Incluye ventas locales gravadas al 12% y 0%, sin incluir exportaciones» y «A partir de abril 2024, ventas locales gravadas al 15%»; separa empresas y personas naturales; tablas enero–septiembre 2021–2025 por sector y por seis cantones; serie anual 2021–2024 | La fuente de la separación por tipo de contribuyente, que no existe en el CSV público |

No se encontraron versiones anteriores de la guía. Queda sin confirmar qué casilleros producen TOTAL_VENTAS y EXPORTACIONES; ver el borrador de consulta.

### 11.3 Diagnóstico de los residuos

Se reproducen los controles del piloto. Prueba opt-in: `SRI_SALES_REAL=1 pytest etl/tests/test_sri_ventas.py`. Detalle en `sri/ventas/calidad.json` → `diagnostico_residuos`.

- **2024**, total − exportaciones − tarifa 12 − tarifa 0:
  - suma con signo 2.242.170.822,38 USD; suma absoluta 2.243.166.972,76 USD;
  - 11.408 filas positivas, 6 negativas y 38.438 dentro de 1 centavo; magnitud máxima 45.741.645,52 USD;
  - 0,9227 % del total de ventas y 1,0749 % de la resta de exportaciones;
  - enero −39.031,56; marzo 14.996.867,61; abril 202.647.789,06; abril–diciembre 2.226.872.392,62 (99,32 %);
  - secciones C 38,01 % y G 36,28 % (juntas 74,29 %); Guayaquil 32,98 % y Quito 24,39 %.
- **Patrón empírico, no documentado:** el residuo de 2024 tiene el mismo perfil sectorial que la tarifa 5 % que el SRI publica desde 2025 (C 38,0 frente a 37,3 %; G 36,3 frente a 39,0 %; B 9,0 frente a 8,6 %; J 8,8 frente a 8,6 %; F 2,2 frente a 2,5 %). Empieza en abril de 2024, igual que la tarifa 5 % según la guía, y su nivel mensual (200–286 millones) es del orden de la tarifa 5 % de 2025 (213–357 millones). Es compatible con que el CSV de 2024 incluya esas ventas en TOTAL_VENTAS sin una columna propia. No hay prueba documental: es una hipótesis.
- **Identidades por fila, excepciones mayores a 1 centavo:**
  - 2025: 3 con gravada + 0, de las cuales la mayor es Machala, sector M, julio: −1.068,46. Con todas las tarifas, 10.295 filas y −3.498.903.847,85 USD, que es −(variable + 5 %).
  - 2026: 8.173 con gravada + 0, por 3.067.842.610,78 USD, que es +(variable + 5 %). Con todas las tarifas, 5 filas y −708,20 USD; la mayor, Guayaquil, sector H, marzo: −700.
  - Que la tarifa variable y la 5 % estén dentro de la gravada en 2025 y aparte en 2026 es un patrón empírico; no hay documento que lo explique.
- Los vacíos de 2017–2018 siguen siendo faltantes y los códigos especiales siguen sin significado asignado.

### 11.4 Contraste con la CCQ (millones de USD, sin ajustar ninguna fórmula)

| Periodo | Referencia | CCQ | Total − exportaciones | Diferencia | Gravadas 12/15 % y 0 % | Diferencia |
|---|---|---|---|---|---|---|
| ene–dic 2024 | visor, 25-12-2026 | 208.433 | 208.590 | +0,08 % | 206.348 | −1,00 % |
| ene–dic 2025 | visor, 25-12-2026 | 227.208 | 228.493 | +0,57 % | 224.995 | −0,97 % |
| ene–dic 2024 | boletín, sep-2025 | 208.153 | 208.590 | +0,21 % | 206.348 | −0,87 % |
| ene–sep 2021 | boletín | 120.381 | 120.254 | −0,11 % | 120.255 | −0,10 % |
| ene–sep 2022 | boletín | 139.012 | 138.849 | −0,12 % | 138.835 | −0,13 % |
| ene–sep 2023 | boletín | 146.413 | 146.340 | −0,05 % | 146.314 | −0,07 % |
| ene–sep 2024 | boletín | 146.022 | 146.894 | +0,60 % | 145.482 | −0,37 % |
| ene–sep 2025 | boletín | 156.951 | 160.115 | +2,02 % | 157.615 | +0,42 % |

«Gravadas 12/15 % y 0 %» resta de la gravada de 2025 la tarifa variable y la 5 %, porque ese año vienen incluidas en ella.

Lectura:
- Ninguna diferencia cabe en el redondeo (±0,5 millones).
- En 2021–2023, cuando las definiciones casi coinciden, la CCQ está entre 0,05 % y 0,13 % por encima: probable diferencia de corte.
- La definición del boletín acerca 2025 de +2,02 % a +0,42 %. Por cantón, la diferencia de 2025 queda entre −0,2 % (Machala) y +0,6 % (Guayaquil), con Quito en +0,2 %, frente a +0,8 % a +2,6 % con la resta. Los sectores B y J pasan de +6 % a 0 %.
- Persisten diferencias sectoriales de hasta 3,5 % en 2024 (N +3,5 %, L −3,2 %).
- **Los dos cortes de la CCQ no siguen la misma definición, o el visor incluye la tarifa 5 %.** No hay conciliación exacta. Hay borrador de consulta a la CCQ.
- El portal no mezcla ventas nacionales declaradas (SRI), ventas de empresas (CCQ, con una fuente que no tenemos) ni ingresos de la cohorte (SCVS).

### 11.5 Producto abierto y exclusión de 2021

- La ficha nacional del SRI (`sri-ventas-compras-formulario-104`) se prepara con un CSV por año admisible, el diccionario, metadatos con licencia y SHA-256 de origen por recurso, corte por año, metodología y atribución. Son 9 recursos y 433.388 filas; 2021 queda excluido.
- La exclusión de 2021 se verificó en:
  - el CSV directo del portal, que está bloqueado;
  - el CSV de 2022, cuyas columnas de año anterior y variación quedan vacías (antes llevaban datos de 2021: se corrigió);
  - la descarga agrupada del catálogo, sin recurso 2021 (`/v1/datos-abiertos/.../sri_ventas_2021.csv` responde 404);
  - el caché, que no guarda CSV.
- La comparación de 2022 con 2021 se sigue **mostrando en pantalla**. El criterio aprobado restringe la redistribución descargable; no se cambió sin evidencia.
- Nada está publicado con URL externa.

### 11.6 Reproducción

```bash
python3 -I revisar.py originales            # en la copia de las referencias, fuera del repositorio
uv run --no-sync etl historico contrastar-ventas-sri --referencia <copia>
uv run --no-sync etl historico ventas-sri   # idempotente: huella 82e4c9b7…
SRI_SALES_REAL=1 uv run --no-sync pytest -q etl/tests/test_sri_ventas.py api/tests/test_sri_sales.py
```

## 12. Estado de las diferencias y cambios metodológicos (26-12-2026, tarde)

### 12.1 Diferencias con la CCQ: qué está probado y qué no

| Explicación candidata | A favor | En contra o sin evidencia | Prueba que la resolvería | Estado |
|---|---|---|---|---|
| Definición: el boletín usa «gravadas 12/15 % y 0 %, sin exportaciones» | Acerca enero–septiembre de 2025 de +2,02 % a +0,42 % y los cantones a −0,2 %…+0,6 % | 2024 pasa a −0,37 % (con la resta era +0,60 %) | Respuesta de la CCQ (borrador §2) | Parcial: explica la mayor parte en 2025, no en 2024 |
| El visor sigue otra definición o incluye la tarifa 5 % | Queda a +0,08 % (2024) y +0,57 % (2025) de TOTAL − EXPORTACIONES | La CCQ no documenta el visor | Respuesta de la CCQ | Hipótesis |
| Corte o revisiones del SRI (declaraciones sustitutivas) | En 2021–2023, con definiciones casi idénticas, la diferencia es pequeña y estable (−0,05 % a −0,13 %) | No hay dos cortes del SRI para medir revisiones: el piloto usó los mismos archivos (0 diferencias en 33 meses) | Volver a descargar en 2027 y registrar con `registrar-ventas-sri --revision`; comparar por mes | Hipótesis, sin datos |
| Separación entre empresas y personas naturales | El boletín presenta ambas | Los CSV públicos del SRI no traen tipo de contribuyente | Fuente de la CCQ (consulta) | No verificable con datos abiertos |
| Residuo de 2024 = tarifa 5 % sin columna propia | Empieza en abril de 2024 y tiene el perfil sectorial de la tarifa 5 % de 2025 | Ningún documento lo confirma | Respuesta del SRI (borrador §1.2) | Patrón empírico |

Ninguna fórmula se ajustó para forzar coincidencia: los valores originales se conservan y las diferencias se muestran tal como resultan.

### 12.2 Cambios metodológicos por año

| Año | Cambio | Efecto en la serie | Tratamiento |
|---|---|---|---|
| ≤ 2024 | Diccionario DD-04-2021-V01; una sola columna gravada (TARIFA_12) | Sin columnas de tarifa variable ni 5 % | Vacíos, no ceros |
| Abril de 2024 | IVA general del 12 % al 15 %; aparece la tarifa 5 % | Residuo de 2.242 millones USD en TOTAL − (gravada + 0 + exportaciones) | Se informa aparte (§11.3) |
| 2025 | Diccionario DD-17-2025-V01; columnas de tarifa variable y 5 % | La gravada **incluye** variable y 5 % (identidad en 47.781 de 47.784 filas) | La definición CCQ las resta |
| 2026 | Mismo diccionario | Variable y 5 % **aparte** de la gravada (37.948 de 37.953 filas) | Se suman a la gravada para comparar con 2025 |
| 2021 | Ficha sin licencia declarada | Sin redistribución descargable | Excluida del conjunto abierto; visible en pantalla |
| 2017–2018 | Meses o sectores faltantes en origen | Huecos | Se conservan como faltantes |

Las fuentes nuevas tienen sus propios cambios metodológicos, documentados con sus artefactos:
- ENEMDU 2023: unión por clave compuesta.
- MINTEL NMCIS 2023: 39 → 46 preguntas, y el porcentaje de hogares con internet de 2020 excluido.
- SENADI 2017–2018: sin sector.

Ver `MB-50/FUENTES_TRANSFORMACION_DIGITAL_20261226.md`.

### 12.3 Catastros de economía digital del SRI

Se integraron tres catastros CC BY 4.0:
- prestadores de servicios digitales del exterior (1.071 nombres);
- mercados en línea (24 sociedades);
- agregadores de pago (12 sociedades).

Comando: `etl historico sri-economia-digital`; endpoint: `/v1/contexto/economia-digital`. Son registros de retención del IVA y no se suman ni se comparan con las ventas del formulario 104.
