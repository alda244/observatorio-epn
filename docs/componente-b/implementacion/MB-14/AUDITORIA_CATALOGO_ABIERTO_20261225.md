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

**Resultado: 5 elegibles y preparados, 0 publicados. Déficit frente al requisito: al menos 1.**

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
