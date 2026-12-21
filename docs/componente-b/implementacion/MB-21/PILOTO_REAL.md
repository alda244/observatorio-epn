# Perfiles corporativos · informe consolidado

## Corte histórico · 15 de diciembre de 2026

El DAG manual `observatorio_company_profiles` completó en `airflow dags test` las seis tareas del run `manual__2026-12-15T10:33:14.922804+00:00`. Se mantuvo pausado para el scheduler. Se seleccionaron 50 expedientes de la versión activa, diez por categoría. La ejecución usa `seleccion/perfiles_corporativos` y conserva los CSV anteriores en `seleccion/perfiles`.

Se cruzan fuentes por RUC desde `etl/seed/dominios.csv`. Solo entran URLs HTTPS documentadas y habilitadas para captura. Se verificó el [aviso corporativo](https://pronacatqpets.gcp.pronaca.com/aviso-proteccion-datos-clientes), el host canónico, robots y los enlaces de privacidad de [Pronaca](https://pronaca.com/). No se infirió permiso de redistribución de imágenes. El CSV de descubrimiento conserva intentos y muestra las URL históricas por expediente como pistas. Hay 15 cruces con el archivo histórico, sin convertirlos automáticamente en autorizaciones. Falta ampliar la cobertura de fuentes documentadas. La revisión de identidad se reserva para coincidencias ambiguas.

La corrida `manual__2026-12-15T23:59:45.603853+00:00` se ejecutó mediante scheduler y terminó `success`; el DAG quedó pausado nuevamente al cierre. Se actualizaron los insumos existentes: 24/50 dominios verificados (48 %), 24 capturas HTTP 200 y 26 rechazos trazados: 17 sin fuente, 4 por términos, 3 por robots.txt, 1 HTTP 500 y 1 redirección fallida. Las 24 fichas se persistieron por upsert en `public.perfil_empresa` y son accesibles por el endpoint corporativo vigente. La extracción encontró nombre comercial 24/24, logo 16/24, descripción 15/24, misión 2/24, visión 1/24, productos 4/24, servicios 6/24 y ubicación 2/24. Todas las fichas son parciales. Ninguna página publica el RUC. La precisión independiente sigue sin medirse y no se extrapola a 14.080.

El recolector sigue redirecciones solo a HTTPS entre el host documentado y su variante exacta con/sin `www`; host ajeno y downgrade se rechazan. Reintenta tres veces 429/5xx y errores de conexión, respetando `Retry-After` hasta 30 segundos. Se probaron 301, downgrade a HTTP, host ajeno y 503 temporal. El extractor resuelve `og:image` relativo al sitio y recoge secciones multilínea sin completar campos ausentes. La muestra no habilita expansión por lotes: quedan 26 casos sin dominio y falta validar la identidad de los 24 positivos con una muestra independiente.

Pendientes ampliar fuentes documentadas y autorizadas, validar precisión mediante evidencia independiente, resolver 26 rechazos, derechos de logos y expansión a 14.080. La corrida funcional acredita solo el DAG de perfiles; no acredita transformaciones históricas SCVS/INEC/BCE ni publicación Gold.

## Continuidad · 20 de diciembre de 2026

Este corte sustituye los límites de piloto del apartado anterior. Se partió de Git
limpio, rama `feat/componente-b`, commit `5d76376`. Se contrastaron el plan maestro,
los informes previos, Compose, migración 0032, código ETL, vistas dbt, consumidores
de la API y portal. La conexión Linear disponible no devolvió historias para la
búsqueda `MB-`; no se atribuyen estados externos ni se actualizaron tickets.

### Implementado y comprobado

- Los artefactos canónicos se escriben mediante reemplazo atómico y conservan
  revisiones por contenido en `historial/<archivo>/<sha256>`, con fecha y `run_id`
  cuando la operación procede de Airflow. Son evidencia del pipeline, no copias
  de la base de datos. El contenido HTML sigue identificado por su propio SHA-256.
- El descubrimiento publica también identidades verificadas sin campos extraídos.
  Se evita que una empresa siga como `no_encontrado` porque su portada carezca de
  título o descripción. La identidad y la completitud son estados separados.
- La carga conserva campos anteriores cuando coinciden RUC y dominio. Mantiene
  sus páginas como evidencia y rechaza RUC contradictorios. No transfiere campos
  entre dominios diferentes. Las regresiones SQL usan `pg_temp` y rollback.
- Se detectan propietarios distintos de variantes con/sin `www`. Un segundo
  dominio declarado exactamente la mitad de veces que el principal ya no queda
  oculto por un error de desigualdad: la empresa pasa a revisión.
- Logos `data-src`/`data-lazy-src`, imágenes identificadas como logo, correo y
  teléfono explícitos, secciones institucionales y procedencia por página/campo.
  Un perfil con solo logo, ubicación o contacto es parcial publicable. Un menú
  no se publica como descripción y `Ecommerce`/`Inicio` no son nombres comerciales.
- Migración aditiva 0033 aplicada: correo, teléfono y sus fuentes; ninguna tabla
  adicional. API 1.12.0 y portal desplegados. Los contratos compartidos y A no
  se modificaron. Se conservan 33 tablas B, 60 de Airflow y `rol_asistente`.
- Se aprovechó el directorio SCVS local: 13.939 coincidencias exactas por
  expediente/RUC; 13.927 tienen teléfono registrado. Importación v2 idempotente
  sobre `registro_empresa_fuente`. Teléfono y dirección registrales se consultan
  en `contacto_registrado_scvs` de la ficha privada, con origen, corte, hash y
  licencia. No se confunden con contacto web ni con teléfonos comprobados por llamada.
- Descarga automática de ZIP JSON SERCOP faltantes, con reutilización de archivos
  existentes, presupuesto de espacio, validación ZIP y publicación atómica.
  La descarga nueva se comprobó con fixtures; en esta campaña ya existían los
  doce paquetes y se reutilizaron. No se afirma una descarga masiva nueva.

La revisión de la portada real de 732775 identificó un logo publicado con carga
diferida y un `src` vacío de presentación. El fallo combinaba la omisión de ese
atributo y una regla que descartaba perfiles con solo logo. No se inventaron
nombre, descripción, misión ni visión para completar su ficha.

### Ejecución de la cohorte

Corrida autorizada `manual__20261220_continuidad_completa`, iniciada a las
13:02 de Ecuador. Sus transiciones reales están en
[CONTINUIDAD_20261220.jsonl](evidencias/CONTINUIDAD_20261220.jsonl).
La corrida completa terminó a las 15:42 de Ecuador con las siete tareas en éxito.
Su validación previa a la revisión adicional está conservada en
[CIERRE_CORRIDA_COMPLETA_20261220.json](evidencias/CIERRE_CORRIDA_COMPLETA_20261220.json).

SERCOP leyó los doce paquetes 2015–2026: 1.852 empresas con URL masiva y 1.853
con URL en el caché total; 120 solicitudes adicionales, 11 errores y 769 búsquedas
pendientes al llegar al límite. Se generaron 1.876 filas de fuentes, no 1.876
dominios verificados. El año 2026 identifica la fuente de descubrimiento actual;
no amplía el panel financiero, que sigue en 2012–2025.

Descubrimiento: 603 verificadas, 12.283 no encontradas, 512 restringidas, 501
ambiguas y 181 pendientes. La comparación con el CSV anterior conserva 34 cambios:
nueve verificadas pasan a otro estado y cuatro ganan verificación, saldo −5.
Las causas observadas incluyen robots, 5xx, timeout y dos casos de varios dominios.
Los nueve perfiles conservan contenido en PostgreSQL. Un estado restringido no
demuestra una prohibición nueva: también puede originarse en la imposibilidad
temporal de leer robots. La política sigue cerrada ante esa incertidumbre.
Véase [comparación por expediente y RUC](evidencias/DESCUBRIMIENTO_20261220.json).
Ese CSV anterior es el corte de la campaña completa del 16-12, no una reconstrucción
de las pequeñas corridas posteriores ni del estado intermedio perdido entonces.

La comprobación posterior examinó las 603 portadas verificadas y encontró un RUC
explícito contradictorio: `interlive.ec`, atribuido a RAGAPO S.A.S. (729527,
0993267325001), declara en su pie Inter&Inter S.A., RUC 0993060577001. Se reclasifica
como ambiguo; no se infiere una relación societaria ni una fecha de cambio de titular.
Una marca SRI no puede superar esa contradicción. El perfil anterior se conserva
en SQL y deja de servirse como verificado (HTTP 404).

La corrida `manual__20261220_revision_identidad` reutilizó fuentes y capturas,
sin solicitudes nuevas. Su primer intento detectó una respuesta HTTP 200 sin HTML
ni `path` en el manifiesto. Se corrigió el lector de caché, con regresión, y se
reanudaron solo captura, extracción y carga mediante la API de Airflow. Terminó
en éxito a las 15:50. La evidencia conserva también el fallo y su reanudación.
La [causa del fallo](evidencias/FALLO_REANUDACION_20261220.json) y la regresión
`test_reuse_handles_http_200_without_an_html_path` identifican el caso reproducible.
`reuse_captures=true` selecciona este modo; con evidencia ausente, alterada o
caducada se detiene en vez de iniciar una captura nueva.

Se corrigió además GASDYNCA (156403): el campo histórico `Home` queda nulo y la
identidad verificada conserva una ficha `sin_evidencia`, con su página registrada.
La extracción ya no descarta estas identidades. Resultado final: **602 verificadas,
12.283 no encontradas, 512 restringidas, 502 ambiguas y 181 pendientes**. Las 602
fichas verificadas son 597 parciales, cuatro completas según los seis campos
institucionales vigentes y una sin evidencia de campos. No hay discrepancias de
RUC o estado entre CSV y PostgreSQL, ni dominios verificados repetidos por `www`.

### Cobertura y completitud finales

Cada conteo de campo usa como denominador los perfiles verificados de la columna;
la cobertura del universo se muestra por separado. El teléfono SCVS es registral,
distinto del teléfono capturado de la web.

| Categoría | Cohorte | Web verificada | Teléfono SCVS publicado |
|---|---:|---:|---:|
| C | 1.755 | 114 | 1.751 |
| G | 5.226 | 263 | 5.218 |
| K | 522 | 9 | 521 |
| M | 652 | 58 | 651 |
| TEC | 5.925 | 158 | 5.786 |
| **Total** | **14.080** | **602 (4,28 %)** | **13.927** |

| Campo web | C / 114 | G / 263 | K / 9 | M / 58 | TEC / 158 | Total / 602 |
|---|---:|---:|---:|---:|---:|---:|
| Nombre comercial | 113 | 260 | 9 | 54 | 155 | 591 |
| Logo | 72 | 174 | 5 | 31 | 96 | 378 |
| Descripción | 82 | 193 | 8 | 40 | 112 | 435 |
| Misión | 14 | 21 | 1 | 1 | 12 | 49 |
| Visión | 15 | 17 | 1 | 1 | 15 | 49 |
| Productos | 44 | 95 | 2 | 9 | 33 | 183 |
| Servicios | 26 | 54 | 3 | 26 | 61 | 170 |
| Ubicación | 13 | 14 | 0 | 4 | 13 | 44 |
| Correo | 49 | 113 | 2 | 23 | 71 | 258 |
| Teléfono | 41 | 94 | 2 | 15 | 50 | 202 |

Estado, métricas por categoría/campo, hashes de los doce ZIP SERCOP, salidas,
resultados de tareas y controles SQL/HTTP están en
[CIERRE_PERFILES_20261220.json](evidencias/CIERRE_PERFILES_20261220.json).
Chrome comprobó la presentación del logo de 732775, sin textos inventados;
la API devuelve 200 para esa ficha y para GASDYNCA con campos nulos, y 404 para
729527 y el control no verificado 89655. La ficha privada devuelve 200 con Bearer
y 401 anónima, incluido el contacto SCVS con procedencia.

### Verificación y límites

434 pruebas de ETL/API aprobadas, 18 omitidas; cinco pruebas de adaptadores de
Airflow aprobadas. Se ejecutaron las dos pruebas SQL de perfiles con rollback.
Ruff de B y los ocho grafos en el runtime real de Airflow pasan. El host no instala
Airflow, por lo que `verify_dags.py` debe ejecutarse en su contenedor.

Las tres pruebas Gold de dbt pasaron sin reconstruir vistas ni materializar datos.
El nuevo modo reproducible es:

```bash
uv run --no-sync etl historico construir-vistas-gold --solo-pruebas
```

El comando pasa el contrato de contenido vigente, ejecuta únicamente `dbt test`
y fuerza las sesiones PostgreSQL de ese subproceso a solo lectura. También
reconoce las dos vistas SRI/SERCOP ya existentes. No altera `PGOPTIONS` global.
Evidencia: [DBT_GOLD_20261220.json](evidencias/DBT_GOLD_20261220.json) y
[PRUEBAS_20261220.xml](evidencias/PRUEBAS_20261220.xml).

La cobertura y completitud tienen denominadores de cohorte y de perfiles por
TEC/G/C/M/K y por campo. La precisión independiente sigue pendiente: una marca
SRI presente en una portada y un dominio declarado en contratación no sustituyen
una referencia externa anotada. No se extrapola la revisión de 13 positivos del
15-12 a las 602 verificadas actuales ni se presenta cobertura como precisión.
Los teléfonos SCVS son valores publicados, no contactos corroborados.
El hallazgo de un RUC contradictorio entre 603 portadas tampoco demuestra que
las otras 602 sean correctas: no se presenta `602/603` como precisión.

### Fuentes masivas y siguientes criterios

Se inspeccionaron los encabezados descargados. El directorio SCVS contiene RUC,
expediente, dirección y teléfono, pero no web ni correo. El catastro SRI contiene
nombre comercial, actividad y CIIU, pero no web, correo ni teléfono. No corresponde
inventar un endpoint masivo que esos recursos no ofrecen. El catálogo oficial
[SRI](https://www.sri.gob.ec/datasets) y el
[directorio SCVS](https://mercadodevalores.supercias.gob.ec/reportes/directorioCompanias.jsf)
sirven como referencias de identidad y atributos. Los registros JSON de
[SERCOP](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/)
aportan URLs declaradas que todavía requieren verificación de página y dominio.

Se descargaron e inspeccionaron adicionalmente los CSV SRI de mercados en línea
(24 registros, 11 de la cohorte) y agregadores de pago (12, nueve de la cohorte),
con sus diccionarios oficiales. Solo incluyen RUC, razón social, calificación
SI/NO y fecha: no traen URL. No se genera un dominio desde el nombre comercial.
Los cuatro originales pequeños quedan en Bronce; URLs, hashes, codificación,
encabezados y alcance están en
[FUENTES_SRI_20261220.json](evidencias/FUENTES_SRI_20261220.json).

La expansión de páginas interiores, la evaluación independiente por campo,
derechos/retención de binarios y la calibración de coincidencias de marcas/grupos
permanecen pendientes. Los campos históricos preservados no se sirven como una
verificación nueva: cuando el último descubrimiento es restringido, ambiguo o
pendiente, la API mantiene el 404 corporativo y los datos anteriores siguen en SQL.
