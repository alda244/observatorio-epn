# Recursos ecuatorianos · comprobación del 15 de diciembre de 2026

| Fuente | Acceso y cobertura comprobada | Pendiente antes de conectar |
|---|---|---|
| [SRI](https://www.sri.gob.ec/datasets) | Catastro por provincia. El ZIP de Azuay respondió 200 con firma ZIP. El XLSX del diccionario respondió 200, hoja Diccionario, DD-05-2021-V01, con referencia a inscripciones y cierres. | Confirmar que describe el archivo provincial, granularidad por RUC y establecimiento, cortes históricos, licencia y exclusión de datos personales. |
| [SERCOP](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/documentos/politica-publicacion-SERCOP-OCDS.pdf) | PDF 200, política OCDS desde 2015, XLSX mensual/anual, API por OCID y entrega. Declara Creative Commons 3.0 Ecuador. | Validar API con una entrega, variante y atribución de licencia, diccionario de extensiones y esquema del identificador de proveedor. OCID identifica el proceso. |
| [ARCOTEL](https://www.arcotel.gob.ec/informacion-estadisticas-y-tecnica-del-sector/) | El portal declara servicio gratuito e incluye Empresas Telecomunicaciones. En 2025 reportó 188 archivos estadísticos por servicio; hay series mensuales y productos de operadores. | No se verificó un recurso empresarial único con diccionario/licencia e identificador RUC; mantener como contexto sectorial, no como conector por empresa. |
| [SEPS](https://estadisticas.seps.gob.ec/index.php/estadisticas-eps/) | Bases mensuales de organizaciones EPS desde 2015, almacenadas por año de referencia. El diccionario vigente define 14 variables, incluido RUC como identificador, razón social, estado jurídico, actividad y ubicación. | Población distinta (organizaciones EPS); formatos descargables y licencia de cada base deben revisarse en los recursos del portal antes de integrar. Es valor potencial para entidades que coincidan por RUC, sin mezclar con panel SCVS. |
| [Superintendencia de Bancos](https://www.superbancos.gob.ec/estadisticas/portalestudios/captaciones-y-colocaciones-capcol/) | Informes públicos de cartera y depósitos con periodicidad mensual bajo estructuras B12/R04, clasificados por institución y geografía. La fuente indica que se debe atribuir y prohíbe comercializar esos reportes. | Datos agregados, no enlazables al universo por RUC; no importar ni derivar datos por empresa desde esos totales. Mantener solo para contexto sectorial. |

## Catastros SRI para adquisición manual

El catálogo oficial lista el recurso CSV por provincia y dos diccionarios en XLSX: `SRI_RUC_DD` (descripción de campos) y `SRI_RUC_PM` (metadato del catastro). Para mantener el alcance de la cohorte, descargar solo las 24 provincias y guardar cada ZIP sin extraer en `.local/datos/crudo/sri/`. Los enlaces siguientes siguen la ruta oficial y el nombre del recurso provincial; el host no pudo resolver desde este entorno y, por tanto, los códigos HTTP individuales quedan pendientes de confirmación manual. El catálogo confirma los nombres provinciales, con diferencias de acentuación como `SRI_RUC_Cañar` y ASCII `SRI_RUC_Manabi`. Conserve cada nombre que entregue el portal y el miembro CSV interno del ZIP debe compartir su mismo nombre base.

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

Descargar una sola vez `SRI_RUC_DD.xlsx` (descripción de campos) y `SRI_RUC_PM.xlsx` (metadato del catastro) desde una de las fichas oficiales [RUC Napo](https://www.datosabiertos.gob.ec/dataset/registro-unico-de-contribuyentes-ruc-napo) o [RUC Pichincha](https://www.datosabiertos.gob.ec/dataset/registro-unico-de-contribuyentes-ruc-pichincha), y guardarlos en `.local/datos/crudo/sri/diccionarios/`. La licencia declarada es CC Attribution sin versión concreta. No incluir los XLSX en la glob de procesamiento. El ETL selecciona solo RUC de cohorte y persiste razón social, nombre comercial, CIIU/descripción de actividad, estado tributario y de establecimiento, clase, canton/parroquia, fechas de inicio/actualización, obligación contable, agente de retención y contribuyente especial. Omite direcciones de calle, teléfonos, correos y otros campos no necesarios. Después de copiar los ZIP, ejecutar `uv run --no-sync etl historico cruzar-ruc sri`; el resultado reporta provincias cubiertas, hashes por ZIP y reutiliza el Parquet cuando ni los archivos ni la cohorte han cambiado.

## SERCOP OCDS por paquetes masivos

El [portal oficial de datos abiertos](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos) ofrece descargas por año, mes y tipo de contratación en JSON/CSV/XLSX; la [política de publicación](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/documentos/politica-publicacion-SERCOP-OCDS.pdf) describe paquetes OCDS anuales/mensuales, actualización diaria y licencia Creative Commons 3.0 Ecuador. Para el conector existente elegir JSON, que conserva `releases`, proveedor `EC-RUC-*`, `awards` y el historial de entregas; los CSV/XLSX serializados en tablas no son entrada del parser actual. Guardar los paquetes JSON como `ocds-<periodo>-<tipo>.json` bajo `.local/datos/crudo/sercop/`. Evitar repetir combinaciones periodo/tipo ya descargadas. El deduplicador por OCID/adjudicación rechaza versiones incompatibles: si el portal repite una adjudicación revisada entre cortes, no se debe resolver por suma ni seleccionar una versión a ciegas; registrar esa colisión para un cambio consciente de regla temporal.

## Comprobación incremental · 15 de diciembre de 2026

El catálogo CKAN oficial respondió a `package_search` con 24 catastros provinciales SRI y licencia `Creative Commons Attribution` sin versión especificada. `package_show` confirmó para Pichincha el recurso CSV `SRI_RUC_Pichincha` y los diccionarios XLSX `SRI_RUC_DD` y `SRI_RUC_PM`. Los 14.080 RUC de la cohorte cubren 24 prefijos provinciales, por lo que el ámbito nacional requiere seleccionar esas 24 provincias, no descargar provincias ajenas. La API de metadatos respondió, pero el host de descarga rechazó las solicitudes HEAD y Range con `Network is unreachable`; por ello no se conoce aún el tamaño total ni se adquirieron ZIP adicionales. El único recurso persistido continúa siendo Napo (4.162.806 bytes; 19 establecimientos/13 empresas). La estructura del conector conserva establecimientos y atributos ya comprobados, pero no se ampliaron afirmaciones sobre atributos no contrastados con el diccionario provincial.

La API SERCOP documenta consulta por proveedor y año (2015–año actual), lista OCID y entrega OCDS. Tres búsquedas de prueba por razón social devolvieron cero resultados; tres solicitudes adicionales por RUC recibieron HTTP 429. Se detuvieron consultas para respetar el límite del servicio. El portal masivo oficial elimina la necesidad de miles de búsquedas individuales: permite bajar JSON por periodo y procedimiento, pero no se descargó ninguno de esos paquetes desde este entorno. Persisten los cinco paquetes de selección (cinco adjudicaciones/2 empresas). Los CSV/XLSX masivos no son compatibles con el parser; el camino implementado para amplitud es JSON OCDS local por lotes.

No se descargaron catastros completos, enviaron solicitudes a terceros ni habilitaron conectores. El acceso público a un portal por sí solo no acredita derechos de redistribución.
