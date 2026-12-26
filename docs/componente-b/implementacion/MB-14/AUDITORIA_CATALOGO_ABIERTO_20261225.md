# Auditoría del requisito «seis o más conjuntos con licencia abierta y metadatos» (25-12-2026)

Requisito tomado de la propuesta general (Larco, p. 3), según el texto que el estudiante proporcionó el 25-12-2026. El documento original no está en el repositorio.

Estados por producto:
- **Elegible:** licencia abierta comprobada en la fuente oficial y sin datos de fuentes cerradas.
- **Preparado:** CSV, metadatos y validación generados en local.
- **Publicado:** accesible en una URL pública definitiva. Hoy **ninguno**: no hay portal en servidores EPN ni CKAN desplegado.

Que el API público local responda un dato no autoriza su redistribución: la elegibilidad depende solo de la licencia de origen.

## 1. Licencias comprobadas en fuentes oficiales (25-12-2026)

| Fuente | Página | Licencia declarada | Observación |
|---|---|---|---|
| INEC, REEM | ecuadorencifras.gob.ec/directoriodeempresas/ (HTTP 200) | CC BY 4.0 Internacional | Declaración genérica en el pie de página («Esta obra…»); no enumera los archivos descargables |
| INEC, ENESEM y módulo TIC | ecuadorencifras.gob.ec/encuesta-estructural-empresarial/ (HTTP 200) | CC BY 4.0 Internacional | Igual: pie genérico; la página ofrece las bases Tomo I y el módulo TIC 2024. La URL `…/encuesta-estructural-empresarial-enesem/` responde 404 |
| SERCOP, OCDS | Política de publicación OCDS (PDF, §6) y catálogo nacional | CC BY 3.0 Ecuador (PDF); «Creative Commons Attribution» sin versión en el catálogo nacional | Datos de contratación pública |
| SRI, catastro | datosabiertos.gob.ec/dataset/inscripciones-catastro-2023 | «Creative Commons Attribution», sin versión | Actualizado el 7-5-2024 |
| SCVS | Portal del ranking y catálogo nacional | No declarada | Cerrado |
| BCE | bce.fin.ec | Derechos reservados | Cerrado |

Riesgo residual: la licencia del INEC es una declaración genérica de página. Interpretarla como aplicable a las bases descargables es razonable, pero conviene confirmarlo con el INEC si el tribunal lo exige. No se encontró una página de política de difusión: la URL probada respondió 404.

## 2. Productos y estado

Se cuentan solo conjuntos sustantivamente distintos; los formatos, filtros y vistas no suman.

| # | Conjunto | Fuente y licencia | Elegible | Preparado | Publicado | Filas | Relación con otros |
|---|---|---|---|---|---|---|---|
| 1 | Estadísticas agregadas del REEM 2006–2025 | INEC, CC BY 4.0 | Sí | Sí | No | 33.256 | Agregados propios desde microdatos |
| 2 | Tabulados oficiales del REEM | INEC, CC BY 4.0 | Sí | Sí | No | 3.112 (93 cuadros) | Misma fuente que el 1, contenido distinto |
| 3 | ENESEM 2024, Tomo I (C1-A por sección CIIU) | INEC, CC BY 4.0 | Sí | Sí | No | 144 | Variables económicas |
| 4 | ENESEM 2024, módulo TIC: 20 cuadros oficiales | INEC, CC BY 4.0 | Sí | Sí | No | 1.060 | Comparte con el 5 solo 2024 de 13 conceptos |
| 5 | Serie TIC armonizada 2016–2024 | INEC, CC BY 4.0 (derivado de microdatos) | Sí | Sí | No | 1.053 | Serie temporal de 7 ediciones |
| 6 | Adjudicaciones SERCOP de la cohorte | SERCOP, CC BY 3.0 EC | **Condicionado** | No | No | — | La selección proviene de la cohorte SCVS (sin licencia) |
| 7 | Establecimientos SRI de la cohorte | SRI, CC BY sin versión | **Condicionado** | No | No | — | Igual, más versión de licencia sin especificar |
| — | Proyección TIC exploratoria | Derivado del 5 | No se cuenta | — | — | — | Producto analítico, no conjunto independiente |
| — | 17 conjuntos Gold con SCVS o BCE | SCVS sin licencia / BCE derechos reservados | No | — | — | — | Privados |

**Resultado (25-12): 5 elegibles y preparados, 0 publicados. Déficit frente al requisito: al menos 1.** *Actualizado el 26-12: ver la sección 7.*

Con criterio estricto, que cuenta una sola vez cada operación estadística, quedan 3 (REEM, ENESEM Tomo I y ENESEM TIC) y el déficit es de 3. La decisión sobre el criterio corresponde al estudiante y al tutor.

Los conjuntos 6 y 7 llegarían a 7 si se decide que publicar el subconjunto de RUC no reproduce un dato SCVS (por ejemplo, publicando todas las adjudicaciones o todos los RUC de la fuente, sin filtrar por la cohorte). Esa decisión no se tomó aquí.

## 3. Preparación local y validación

```bash
uv run --no-sync etl historico preparar-datos-abiertos   # .local/datos/publicacion/abiertos/ (6,3 MB)
```

Por cada conjunto elegible se genera `datos.csv` (UTF-8) y `metadatos.json` con correspondencia DCAT: título, descripción, editor, licencia y URL de la licencia, evidencia, atribución, cobertura temporal y espacial, granularidad, procedencia (versión Gold o SHA-256 del archivo de origen), esquema, distribución con bytes, SHA-256 y filas, y estado. `catalogo.json` resume los tres estados.

La validación comprueba:
- licencia abierta con evidencia HTTPS;
- esquema sin duplicados y sin columnas de fuentes cerradas (`expediente`, razón social);
- filas regulares;
- relectura del CSV idéntica a las filas;
- conteo igual al de la fuente.

Los 5 conjuntos cumplen. Pruebas: `etl/tests/test_open_data.py`.

## 4. Lo que ya se sirve en abierto en local

| Recurso | Acceso anónimo | Formato | Licencia en la respuesta | Coincidencia con el artefacto |
|---|---|---|---|---|
| `/v1/contexto/tic` (conjunto 4) | 200 en 127.0.0.1 | JSON | CC-BY-4.0 | 1.060 = 1.060 registros, idénticos |
| `/v1/contexto/tic/serie` (conjunto 5) | 200 en 127.0.0.1 | JSON | CC-BY-4.0 | 1.053 = 1.053, idénticos |
| Gold REEM (conjuntos 1 y 2) | 401 sin token (canal privado) | JSON | — | — |

No cuentan como publicación: es un servidor local, no un servidor EPN.

## 5. Qué resuelve el portal y qué depende de ADR0009

- **Resuelve el portal o API de B (sin CKAN):** servir los CSV y metadatos preparados con URL estable y licencia visible. Requiere desplegar en servidores EPN (decisión del usuario y de la EPN) y decidir el criterio de conteo.
- **Depende de ADR0009 (revisión conjunta A y B):** publicarlos además en CKAN (catálogo DCAT, `publicar-catalogo --aplicar`) y la interfaz con el asistente de A.

## 6. Fuentes complementarias propuestas (por verificar, no integradas)

- **INEC, Tecnologías de la Información y Comunicación en Empresas 2015.** Página oficial con CC BY 4.0 en el pie; operación anterior a la ENESEM con CSV de datos abiertos. Sería un conjunto distinto (año y cuestionario propios). Pendiente: descarga autorizada y comparabilidad.
- **INEC, otras operaciones empresariales del mismo portal** (por ejemplo, tomos adicionales de la ENESEM), bajo la misma licencia genérica. Pendiente: inventario.
- **SERCOP sin filtrar por la cohorte** (adjudicaciones nacionales agregadas por año y tipo de proceso), CC BY 3.0 EC. Pendiente: decidir el agregado.


## 7. Actualización del 26-12-2026: conjuntos independientes de la cohorte

| # | Conjunto | Fuente y licencia (verificada) | Elegible | Preparado | Descarga local | Publicado con URL externa |
|---|---|---|---|---|---|---|
| 1–5 | REEM (2), ENESEM Tomo I, ENESEM TIC cuadros, serie TIC | INEC, CC BY 4.0 | Sí | Sí | Sí | No |
| 6 | Ventas y compras del formulario 104: una ficha con 9 recursos anuales (2017–2020 y 2022–2026), 433.388 filas | SRI, CC BY por ficha anual; 2021 sin licencia, excluido | Sí | Sí | Sí | No |
| 7 | Contratación pública nacional por año, método y categoría (2015–2026), 158 filas, 2,83 M de procesos | SERCOP, CC BY 3.0 Ecuador (metadatos de cada paquete y política OCDS) | Sí | Sí | Sí | No |
| 8 | Habilidades digitales 2021: proporciones por tipo de encuestado, 40 filas | MINTEL, CC BY 4.0 (ficha y metadatos) | Sí, solo agregados sin datos personales | Sí | Sí | No |
| — | Adjudicaciones SERCOP y establecimientos SRI de la cohorte | Selección por la cohorte SCVS | Condicionados | No | No | No |

**Resultado: 8 elegibles y preparados, 8 con descarga local en `/v1/datos-abiertos` (portal → Fuentes y metodología) y 0 publicados.**

Ninguno de los tres nuevos usa la cohorte SCVS ni datos de la CCQ.

Contando una vez cada operación estadística (REEM, ENESEM Tomo I, ENESEM TIC, SRI ventas, SERCOP nacional y MINTEL), son 6 operaciones distintas.

**El requisito de la propuesta exige publicación.** Sigue sin cumplirse mientras no haya despliegue en servidores EPN ni catálogo (ADR0009).

Hallazgos de confidencialidad y comparabilidad:
- El recurso «MINTEL_ENHD_2023 - DA.xlsx» repite las 1.291 respuestas de 2021 (envíos del 13-08 al 14-10-2021) con cédula, nombre, correo y teléfono. No se procesa ni se redistribuye, y hay borrador de aviso a MINTEL.
- Es una sola observación sin ponderadores: no se comparan años ni se proyecta.
- SERCOP: diez contratos de 2024 suman el 95,7 % del monto contratado publicado (por ejemplo, 43.024 millones frente a una adjudicación de 325.941 USD). Se informan aparte como atípicos (más de 10 veces su adjudicación), sin modificar el origen.
- Cada paquete OCDS anual trae una sola versión por proceso, así que no hubo versiones históricas que descartar.

Comandos: `etl historico sercop-nacional`, `mintel-enhd` y `preparar-datos-abiertos`. Los tres son idempotentes: los 19 CSV conservan la misma huella al repetirse, también por Airflow (`observatorio_bce_context`, scopes `sercop_national` y `digital_skills`).

## 8. Actualización del 26-12-2026: doce conjuntos, conteo por criterio y verificador de publicación

| # | Conjunto | Operación o registro | Institución | Recursos | Elegible | Preparado | Verificado en local | Publicado |
|---|---|---|---|---:|---|---|---|---|
| 1 | Estadísticas REEM | REEM | INEC | 1 | Sí | Sí | Sí | No |
| 2 | Tabulados REEM | REEM | INEC | 1 | Sí | Sí | Sí | No |
| 3 | ENESEM 2024, Tomo I | ENESEM | INEC | 1 | Sí | Sí | Sí | No |
| 4 | ENESEM TIC, cuadros 2024 | ENESEM | INEC | 1 | Sí | Sí | Sí | No |
| 5 | Serie TIC 2016–2024 | ENESEM | INEC | 1 | Sí | Sí | Sí | No |
| 6 | TIC en hogares y personas 2022–2025 | ENEMDU | INEC | 1 | Sí | Sí | Sí | No |
| 7 | Ventas y compras del formulario 104 | Formulario 104 | SRI | 9 | Sí | Sí | Sí | No |
| 8 | Catastros de economía digital | Catastros | SRI | 2 | Sí | Sí | Sí | No |
| 9 | Contratación pública nacional | OCDS | SERCOP | 1 | Sí | Sí | Sí | No |
| 10 | Habilidades digitales 2021 | Registro voluntario | MINTEL | 1 | Sí | Sí | Sí | No |
| 11 | Madurez de ciudades inteligentes | NMCIS | MINTEL | 3 | Sí | Sí | Sí | No |
| 12 | Solicitudes de propiedad industrial | Solicitudes | SENADI | 2 | Sí | Sí | Sí | No |
| — | Adjudicaciones SERCOP y establecimientos SRI de la cohorte | Selección por la cohorte SCVS | — | — | Condicionados | No | No | No |

**Conteo según el criterio.** `catalogo.json` → `conteo` lo calcula en cada preparación.

| Criterio | Cantidad | ¿Llega al mínimo de 6? |
|---|---:|---|
| Productos | 12 | Sí |
| Operaciones estadísticas o registros (el módulo TIC cuenta dentro de la ENESEM) | 9 | Sí |
| Instituciones | 5 | No |
| Recursos | 24 | No cuentan como conjuntos |

**Distinción de términos.**
- **Producto:** ficha con metadatos propios.
- **Recurso:** cada CSV de la ficha, por ejemplo un año.
- **Operación:** encuesta o registro de origen.
- **Institución:** editor.

**Licencias verificadas el 26-12.**
- MINTEL NMCIS: CC BY 4.0 en la ficha y en cada MD de 2020–2025.
- SRI: CC-BY-4.0 en las fichas PM-16, PM-11 y PM-10.
- SENADI: CC-BY-4.0 en la ficha PM; la ficha de junio de 2022 no declara licencia y no se usa.

**Verificación reproducible de la publicación.** `etl historico verificar-publicacion --base-url <URL>`:
1. Descarga cada recurso.
2. Compara su SHA-256 con los metadatos.
3. Cuenta como publicación solo una URL HTTPS no local.
4. Con `--dcat`, escribe `catalogo.dcat.jsonld` (DCAT con `downloadURL` absoluto y suma de control) para que un catálogo nacional pueda cosecharlo.

Contra `http://127.0.0.1:8001/v1/datos-abiertos` se verificaron 12 conjuntos y 24 recursos (0 fallos), con `publicados_verificables = 0` porque la URL es local.

**Requisito de la propuesta.** El contenido está listo bajo cualquiera de los dos primeros criterios. Sigue **sin cumplirse** porque exige publicación: falta el despliegue en servidores EPN, y CKAN depende de ADR0009. Tras desplegar basta un comando para acreditarlo (`verificar-publicacion --base-url https://…`).


## 9. Actualización del 26-12-2026 (tarde)

Se suman dos productos:
- `sercop-contratacion-tecnologica`: 3 recursos, entre ellos 55.004 procesos con evidencia CPC (CC BY 3.0 Ecuador). Es la misma operación OCDS que el agregado nacional, así que no suma operaciones.
- `gobec-tramites-digitales`: 2 recursos, con una operación nueva, el registro de trámites de gob.ec (MINTEL, CC BY).

**Conteo actual:** 14 productos, 29 recursos, 10 operaciones o registros y 5 instituciones. Publicados: 0, porque sigue faltando el despliegue en la EPN.
