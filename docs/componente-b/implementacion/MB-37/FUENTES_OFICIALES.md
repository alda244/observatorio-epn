# Recursos ecuatorianos · comprobación del 16 de diciembre de 2026

| Fuente | Acceso y cobertura comprobada | Pendiente antes de conectar |
|---|---|---|
| [SRI](https://www.sri.gob.ec/datasets) | Catastro por provincia. El ZIP de Azuay respondió 200 con firma ZIP. El XLSX del diccionario respondió 200, hoja Diccionario, DD-05-2021-V01, con referencia a inscripciones y cierres. | Confirmar que describe el archivo provincial, granularidad por RUC y establecimiento, cortes históricos, licencia y exclusión de datos personales. |
| [SERCOP](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/documentos/politica-publicacion-SERCOP-OCDS.pdf) | PDF 200, política OCDS desde 2015, XLSX mensual/anual, API por OCID y entrega. Declara Creative Commons 3.0 Ecuador. | Validar API con una entrega, variante y atribución de licencia, diccionario de extensiones y esquema del identificador de proveedor. OCID identifica el proceso. |
| [ARCOTEL](https://www.arcotel.gob.ec/informacion-estadisticas-y-tecnica-del-sector/) | El portal declara servicio gratuito e incluye Empresas Telecomunicaciones. En 2025 reportó 188 archivos estadísticos por servicio; hay series mensuales y productos de operadores. | No se verificó un recurso empresarial único con diccionario/licencia e identificador RUC; mantener como contexto sectorial, no como conector por empresa. |
| [SEPS](https://estadisticas.seps.gob.ec/index.php/estadisticas-eps/) | Bases mensuales de organizaciones EPS desde 2015, almacenadas por año de referencia. El diccionario vigente define 14 variables, incluido RUC como identificador, razón social, estado jurídico, actividad y ubicación. | Población distinta (organizaciones EPS); formatos descargables y licencia de cada base deben revisarse en los recursos del portal antes de integrar. Es valor potencial para entidades que coincidan por RUC, sin mezclar con panel SCVS. |
| [Superintendencia de Bancos](https://www.superbancos.gob.ec/estadisticas/portalestudios/captaciones-y-colocaciones-capcol/) | Informes públicos de cartera y depósitos con periodicidad mensual bajo estructuras B12/R04, clasificados por institución y geografía. La fuente indica que se debe atribuir y prohíbe comercializar esos reportes. | Datos agregados, no enlazables al universo por RUC; no importar ni derivar datos por empresa desde esos totales. Mantener solo para contexto sectorial. |

## Catastros SRI descargados y comprobados

CKAN oficial lista el CSV de cada provincia y los dos diccionarios XLSX `SRI_RUC_DD` y `SRI_RUC_PM`. Se comprobaron por HTTPS los 24 enlaces directos y se descargaron los ZIP a `.local/datos/crudo/sri/`: 618.676.140 bytes comprimidos; CRC y miembro CSV con nombre exacto válidos. Cada CSV tiene 21 columnas y conserva la estructura esperada por el ETL. Los enlaces y nombres exactos quedan en la tabla como referencia de procedencia; no hace falta descarga manual. El volumen combinado no agotó los 26 GiB libres.

| Provincia | Archivo esperado | Enlace oficial directo |
|---|---|---|
| Azuay | `SRI_RUC_Azuay.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Azuay.zip) |
| Bolívar | `SRI_RUC_Bolivar.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Bolivar.zip) |
| Cañar | `SRI_RUC_Cañar.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Ca%C3%B1ar.zip) |
| Carchi | `SRI_RUC_Carchi.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Carchi.zip) |
| Chimborazo | `SRI_RUC_Chimborazo.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Chimborazo.zip) |
| Cotopaxi | `SRI_RUC_Cotopaxi.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Cotopaxi.zip) |
| El Oro | `SRI_RUC_El_Oro.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_El_Oro.zip) |
| Esmeraldas | `SRI_RUC_Esmeraldas.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Esmeraldas.zip) |
| Galápagos | `SRI_RUC_Galapagos.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Galapagos.zip) |
| Guayas | `SRI_RUC_Guayas.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Guayas.zip) |
| Imbabura | `SRI_RUC_Imbabura.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Imbabura.zip) |
| Loja | `SRI_RUC_Loja.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Loja.zip) |
| Los Ríos | `SRI_RUC_Los_Rios.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Los_Rios.zip) |
| Manabí | `SRI_RUC_Manabi.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Manabi.zip) |
| Morona Santiago | `SRI_RUC_Morona_Santiago.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Morona_Santiago.zip) |
| Napo | `SRI_RUC_Napo.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Napo.zip) |
| Orellana | `SRI_RUC_Orellana.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Orellana.zip) |
| Pastaza | `SRI_RUC_Pastaza.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Pastaza.zip) |
| Pichincha | `SRI_RUC_Pichincha.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Pichincha.zip) |
| Santa Elena | `SRI_RUC_Santa_Elena.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Santa_Elena.zip) |
| Santo Domingo | `SRI_RUC_Santo_Domingo.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Santo_Domingo.zip) |
| Sucumbíos | `SRI_RUC_Sucumbios.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Sucumbios.zip) |
| Tungurahua | `SRI_RUC_Tungurahua.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Tungurahua.zip) |
| Zamora Chinchipe | `SRI_RUC_Zamora_Chinchipe.zip` | [descargar](https://descargas.sri.gob.ec/download/datosAbiertos/SRI_RUC_Zamora_Chinchipe.zip) |

Las fichas incluyen los recursos únicos `SRI_RUC_DD.xlsx` (diccionario) y `SRI_RUC_PM.xlsx` (metadato del catastro); el enlace de descarga SRI agotó 90 segundos dos veces y no se guardaron los archivos vacíos. La licencia de los catastros figura como Creative Commons Attribution sin versión en CKAN. El ETL selecciona solo RUC de cohorte y persiste razón social, nombre comercial, CIIU/descripción de actividad, estado tributario y de establecimiento, clase, cantón/parroquia, fechas de inicio/actualización, obligación contable, agente de retención y contribuyente especial. Omite direcciones de calle, teléfonos, correos y campos ajenos a la cohorte. La tabla y los resultados al pie reflejan el estado actualizado.

## SERCOP OCDS por paquetes masivos

El [portal oficial](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos) generó y entregó los 12 ZIP CSV anuales 2015–2026 mediante `GET /PLATAFORMA/download?type=csv&year=<año>&month=0&method=all`; juntos ocupan 451.881.872 bytes (431 MiB). Cada paquete contiene `metadata`, `releases`, `planning`, `tender`, `awards`, `suppliers` y `contracts`. Se comprobó versión OCDS 1.1, licencia CC BY 3.0 Ecuador y encabezados consistentes entre años. El ETL consume los ZIP sin extraerlos, filtra proveedores por RUC antes de materializar, enlaza buyer/award/contract, conserva estados, y selecciona la versión más reciente por fecha de publicación OCDS e identificador de release; los montos se etiquetan como USD solo con moneda USD. Los JSON seleccionados previos siguen siendo compatibles y se deduplican por OCID/adjudicación. La [API de búsqueda](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/api) no se usa para consultar proveedores uno por uno.

## Comprobación incremental · 15 de diciembre de 2026

El catálogo CKAN oficial respondió a `package_search` con 24 catastros provinciales SRI y licencia `Creative Commons Attribution` sin versión especificada. `package_show` confirmó para Pichincha el recurso CSV `SRI_RUC_Pichincha` y los diccionarios XLSX `SRI_RUC_DD` y `SRI_RUC_PM`. Los 14.080 RUC de la cohorte cubren 24 prefijos provinciales, por lo que el ámbito nacional requiere seleccionar esas 24 provincias, no descargar provincias ajenas. La API de metadatos respondió, pero el host de descarga rechazó las solicitudes HEAD y Range con `Network is unreachable`; por ello no se conoce aún el tamaño total ni se adquirieron ZIP adicionales. El único recurso persistido continúa siendo Napo (4.162.806 bytes; 19 establecimientos/13 empresas). La estructura del conector conserva establecimientos y atributos ya comprobados, pero no se ampliaron afirmaciones sobre atributos no contrastados con el diccionario provincial.

La API SERCOP documenta búsqueda por proveedor/año, pero las consultas individuales previas devolvieron HTTP 429. El portal masivo oficial fue verificado y ahora es el canal utilizado; véase la actualización operativa del 16 de diciembre.

## Ingesta nacional comprobada · 16 de diciembre de 2026

- SRI: 24/24 ZIP descargados y CRC válidos; los miembros internos y los 21 encabezados coinciden. PostgreSQL: 64.565 establecimientos, 14.078 empresas de 14.080, 24 archivos/hash y alcance `catastro_nacional_cohorte`. Razón social, actividad económica y estado tributario están presentes en las 64.565 filas; nombre comercial en 49.384. El literal territorial `ELECTRONICO` aparece en 34 filas y no se cuenta como provincia. No se sustituyeron valores ausentes. Dos empresas de la cohorte no tienen filas vinculadas en la salida SRI; su motivo no se determinó.
- SERCOP: 12/12 ZIP CSV anuales, años 2015–2026, más los cinco JSON previamente guardados. PostgreSQL: 1.497.325 adjudicaciones/versiones consolidadas de 2.396 empresas y 1.493.113 procesos; fechas observadas entre 2015-01-05 y 2026-12-15. 1.497.317 filas tienen monto de adjudicación; 96.254 tienen fecha de firma y 89.505 monto contractual USD. Los campos de contrato permanecen nulos cuando el paquete no los publica. Las claves OCDS se deduplican sin sumar versiones ni repartir montos de múltiples proveedores.
- PostgreSQL almacena los dos conjuntos en `public.registro_empresa_fuente`, con clave natural, expediente, RUC, payload, archivo, SHA-256, versión de transformación, alcance y licencia. La tabla ocupa 4,16 GiB; quedaron 22 GiB libres al completar la segunda corrida. La base sigue siendo `observatorio_local`.
- El DAG `observatorio_scvs_silver`, rama aprobada `registry_only`, completó la tarea `integrate_official_registries` en el run `manual__20261216_registros_recovery`. Estados financieros y Silver/Gold se marcaron `skipped`. El primer intento se canceló durante una reconciliación sin índice; su transacción SERCOP revirtió, sin afectar el SRI persistido. El retry añadió índice temporal/estadísticas, reutilizó los Parquet existentes y terminó `success` sin reescribirlos.
- La API FastAPI respondió 401 sin token y 200 con token para SRI y SERCOP. El endpoint privado devuelve cobertura temporal y hasta 1.000 filas por empresa; informa `truncado=true` cuando aplica. La consulta probada devolvió 7 filas SRI y 1.000 de 826.383 SERCOP para un proveedor.
- Los diccionarios SRI siguen pendientes: ambos enlaces oficiales XLSX agotaron 90 s y el proxy CKAN terminó redirigiendo al mismo host. Los catastros y la transformación sí quedaron ejecutados. URLs para descarga opcional: [SRI_RUC_DD.xlsx](https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/b7b22e05-84cc-4de0-8ec7-6b0537b0a1e2/SRI_RUC_DD.xlsx) y [SRI_RUC_PM.xlsx](https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/9b2b15a9-467c-4eba-a3c0-939fba419edd/SRI_RUC_PM.xlsx); guardarlos bajo `.local/datos/crudo/sri/diccionarios/`.

No se descargaron catastros completos, enviaron solicitudes a terceros ni habilitaron conectores. El acceso público a un portal por sí solo no acredita derechos de redistribución.

## Reconciliación por RUC de la cohorte · 16 de diciembre de 2026

Se compararon los 14.080 RUC de `.local/datos/seleccion/cohorte/empresas.parquet` contra las columnas `NUMERO_RUC` de los 24 CSV dentro de los ZIP provinciales descargados. Hay 64.565 establecimientos vinculados a 14.078 RUC únicos; los dos faltantes quedaron explicados sin coincidencia por nombre:

| Expediente | RUC | Resultado exacto en los 24 catastros |
|---:|---|---|
| 729487 | `0703040113001` | Existe una fila en Pichincha como `PERSONA NATURAL`, no como sociedad, y el nombre del registro no coincide con la sociedad seleccionada. Se excluye por la regla existente `TIPO_CONTRIBUYENTE = SOCIEDAD`; no se fuerza el enlace. |
| 762658 | `1793190389001` | Cero filas con ese RUC en los 24 CSV. El catastro no permite inferir si es un RUC fuera del corte, una referencia histórica o un dato de cohorte incorrecto. |

La primera diferencia es una inconsistencia entre el RUC vinculado en la cohorte y los atributos públicos del SRI; la segunda es ausencia en los archivos descargados. Ninguna se reemplaza con similitud textual. Cobertura por RUC exacto: 14.078/14.080 (99,986%). El literal `ELECTRONICO` que aparece en la dirección postal no se cuenta como provincia.

Para Company Profiles, el discovery consulta ahora por RUC los nombres comerciales, actividad, estado del contribuyente y número de establecimientos ya persistidos por SRI. El nombre comercial más frecuente se usa únicamente para corroborar una página de un dominio con fuente documentada; no genera dominios. Los campos oficiales se conservan en el CSV de discovery con su procedencia implícita en el registro SRI. Esta versión de discovery aún no se ha ejecutado contra el piloto ni amplía el lote; la precisión previa sigue en 13/24 identidades corroboradas independientemente.

## Otras fuentes oficiales revisadas el 16-12-2026

- SEPS publica `ORGANIZACIONES-2026` y un diccionario oficial de organizaciones EPS con RUC, razón social, estado jurídico, actividad y ubicación. La ficha y el archivo no entregaron aquí un enlace directo verificable ni licencia de reutilización, por lo que se mantiene como fuente candidata de identidad para una población EPS distinta y no se importa aún. Fuentes: [catálogo de bases no financieras](https://estadisticas.seps.gob.ec/index.php/sdm_categories/bases-no-financiero/), [recurso ORGANIZACIONES-2026](https://estadisticas.seps.gob.ec/index.php/sdm_downloads/entidades-base-2026/), [diccionario de organizaciones EPS](https://estadisticas.seps.gob.ec/wp-content/uploads/2025/08/01.-Diccionario-de-variables_-Base-Organizaciones-EPS.pdf).
- ARCOTEL declara gratuito el acceso a estadísticas e incluye un rubro de empresas telecomunicaciones, pero los archivos publicados son estadísticas sectoriales/por servicio, no un registro empresarial estable por RUC. No se conecta al detalle de empresas sin diccionario e identificador. Fuentes: [servicio estadístico](https://www.arcotel.gob.ec/informacion-estadisticas-y-tecnica-del-sector/), [estadísticas](https://www.arcotel.gob.ec/estadisticas3/).
- El catastro interactivo de la Superintendencia de Bancos permite elegir categoría y exportar Excel/PDF, pero no se verificó licencia reutilizable ni identificador RUC en la salida automatizada. No se almacenan nombres de personas, accionistas ni información crediticia. Fuente: [consulta oficial de catastro](https://appweb.superbancos.gob.ec/gen/publico/reportes/catst.jsf).

## Matriz de disponibilidad · 25 de diciembre de 2026

Estado real en el repositorio de datos (`crudo/` y `plata/`). La granularidad indica si el dato puede asociarse a una empresa de la cohorte o solo a agregados.

| Fuente | Años en el Observatorio | Variables principales | Cobertura | Granularidad | Licencia | Estado |
|---|---|---|---|---|---|---|
| SCVS ranking empresarial | 2012–2025 (+ histórico anterior a 2012 conservado) | Ventas, activo, patrimonio, utilidad, empleados | Cohorte de 14.080; 4.676 (2012) a 14.065 (2025) con ventas | Empresa-año | No declarada | Integrado en Gold |
| SCVS estados financieros | 2012–2025 | Balance y resultados detallados por cuenta | Misma cohorte | Empresa-año | No declarada | Integrado en Gold |
| SCVS directorio de compañías | Corte 2026-12-16 | Dirección, teléfono registral | 13.939 | Empresa | No declarada | Integrado (canal privado) |
| SRI catastro de RUC | Corte vigente (24 provincias) | Actividad, estado, establecimientos | 14.078 | Establecimiento | CC BY | Integrado |
| SRI ventas y compras (formulario 104) | 2017–2026 (2026 hasta septiembre; sin CSV antes de 2017 en el índice) | Total declarado, exportaciones, ventas por tarifa, compras, importaciones | Nacional, 24 provincias más ND, cantones | Mes, provincia, cantón y sector CIIU N1 (agregado, sin contribuyente) | CC BY; la ficha de 2021 no declara licencia | **Integrado el 26-12-2026** como contexto económico (`VENTAS_COMPRAS_SRI_20261226.md`); definición de ventas locales provisional |
| SERCOP OCDS | 2015–2026 (12 paquetes JSON) | Adjudicaciones, montos, URL declarada | 2.396 empresas | Adjudicación | CC BY 3.0 Ecuador | Integrado |
| SERCOP OCDS, agregado nacional | 2015–2026 (12 paquetes) | Procesos, adjudicaciones, contratos, montos USD, proveedores distintos | 2.834.538 procesos | Año, método y categoría (nacional, sin cohorte) | CC BY 3.0 Ecuador | **Integrado el 26-12-2026** (contratos atípicos separados) |
| MINTEL, Encuesta (registro) Nacional de Habilidades Digitales | 2021 (el recurso «2023» repite 2021 con datos personales) | Conocimientos digitales, ventas por internet, web, firma electrónica, conocimiento de IoT, datos masivos e IA | 1.291 respuestas voluntarias, sin ponderadores | Tipo de encuestado (grupos < 20 suprimidos) | CC BY 4.0 | **Integrado el 26-12-2026** en la vista TIC (solo agregados) |
| ProEcuador DIREX | Corte 2026-12 | Sitio web declarado por RUC | 656 | Empresa | No declarada (solo propone dominios) | Integrado como fuente de descubrimiento |
| INEC REEM | 2006–2025 | Ventas, empleo y plazas por actividad, tamaño y territorio | Universo nacional | Microdatos anonimizados; publicación agregada | CC BY 4.0 | Integrado (33.256 estadísticas agregadas) |
| INEC ENESEM Tomo I | 2024 | Producción, consumo intermedio, empleo, remuneraciones | Empresas medianas y grandes | Agregado por sección CIIU y tamaño | CC BY 4.0 | Integrado (cuadro 1-A reproducido); 2016–2023 publicados, no descargados |
| INEC ENESEM módulo TIC | **2016–2024** (7 ediciones) | Inversión TIC, internet, banda ancha, nube, web, comercio electrónico, firma digital y otros | Empresas medianas y grandes | Agregado por sector y tamaño | CC BY 4.0 | **Integrado el 25-12-2026**: cuadros 2024 y serie armonizada de 13 conceptos |
| BCE cuentas nacionales | 2012–2025 (PIB anual) | PIB nominal | Nacional | Nacional | Derechos reservados en el sitio | Integrado como contexto citado |
| ARCOTEL | 2010–2026 | Cuentas de internet fijo y móvil | Nacional | Nacional | No declarada | Bloqueado: columnas ambiguas en el archivo |
| SEPS | 2026 | Organizaciones de economía popular | 20.719 organizaciones, 0 de la cohorte | Organización | No declarada | Contexto agregado |
| Superintendencia de Bancos | Catastro | Entidades financieras | Sin RUC | Entidad | No declarada | Contexto agregado |

### ENESEM TIC: cambios metodológicos y equivalencias

- **Dos cuestionarios.** El de 2016–2021 y el de 2022–2024 reutilizan códigos con otro significado: `tic2_6` es uso de internet en el primero y página web en el segundo; `tic2_8` pasa de página web a red de área local; `tic2_7a` pasa de interacción con el gobierno a intranet. La serie se arma por **concepto** con un mapa explícito (`HARMONIZED` en `etl/src/etl/fuentes/enesem_tic.py`). Solo entran las 13 preguntas equivalentes en ambos.
- **Desagregación.** La clasificación es por sector económico de la encuesta (Manufactura, Minería, Comercio, Construcción, Servicios) y por tamaño (Mediana A, Mediana B, Grande). No es la categoría TEC/G/C/M/K de la cohorte del Observatorio, y no se cruzan.
- **Población objetivo.** Empresas medianas y grandes del marco de cada año. El marco cambia entre ediciones, así que una variación de la serie puede deberse a la composición de la población.
- **Método y denominador.** La proporción se expande con `f_exp` sobre el total de empresas del año, como en los cuadros oficiales. Cada edición se valida contra su cuadro 1-A oficial: 49 comparaciones, diferencia máxima 0,00049, el redondeo de la fuente.
- **Ruptura de comparabilidad.** El portal distingue visualmente los años de cada cuestionario. 2020 coincide con la pandemia.
- **Unidades.** Proporción de empresas, nunca una empresa concreta: los microdatos están anonimizados y no se vinculan con la cohorte.
