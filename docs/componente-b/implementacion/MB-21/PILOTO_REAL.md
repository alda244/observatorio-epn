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

## Continuidad · 21 de diciembre de 2026

El trabajo recibido (cuatro commits locales `b569478`, `09608fc`, `8bac26f`, `abc70e8`) se preservó sin cambios de comportamiento. El punto de partida fue 602 identidades verificadas, 597 perfiles parciales, cuatro completos y uno sin campos. Este corte amplía descubrimiento, enriquecimiento y calidad. Todas las cifras proceden de la base `observatorio_local` y de ejecuciones del DAG `observatorio_company_profiles`.

### 1. Auditoría de cobertura

`etl historico evaluar-perfiles` ahora agrupa la ausencia por causa y por división CIIU (letra y dos dígitos, 41 divisiones). La línea base antes de esta ampliación está en [COBERTURA_ANTES_20261221.json](evidencias/COBERTURA_ANTES_20261221.json).

| Causa (antes) | Empresas | Recuperabilidad con datos existentes |
|---|---:|---|
| Sin fuente documentada | 12.133 | Requiere una fuente nueva |
| Bloqueado por `robots.txt` | 508 | No recuperable: se respeta la política del sitio |
| Identidad parcial (tokens del nombre) | 419 | Recuperable con páginas interiores |
| Sitio sin coincidencia de identidad | 145 | Recuperable con páginas interiores |
| Dominio compartido o múltiple | 71 | Requiere revisión de grupo |
| Redirección entre sitios (HTTP 301/302) | 71 | Recuperable con redirección controlada |
| Dominio declarado sin verificar | 47 | Recuperable con páginas interiores |
| Error de acceso | 43 | Reintentable |
| URL histórica sin permiso actual | 24 | Requiere condiciones de acceso |
| Otras (vínculo no corroborado, sin contenido, términos restrictivos, RUC contradictorio) | 17 | Revisión |

Las oportunidades de recuperación con los datos existentes sumaban unas 730 empresas. Las 12.133 sin fuente solo se resuelven con mecanismos nuevos. La verificación por división CIIU iba de 0,28 % (K64, actividades financieras) a 8,9 % (C20, fabricación de sustancias químicas).

### 2. Descubrimiento masivo: fuentes revisadas

| Fuente | Qué se comprobó | Resultado |
|---|---|---|
| SCVS directorio (231.495 filas) | Columnas, teléfono, representante | Sin sitio web ni correo. Solo aporta teléfono registral |
| SRI RUC (24 ZIP provinciales) y dos CSV de mercados en línea y agregadores | Diccionario y columnas | Sin URL ni correo. El nombre fantasía ya se usa como señal de identidad |
| SERCOP, paquetes tabulares CSV | `suppliers_*.csv` | Sin URL del proveedor |
| SERCOP, API por proceso | Límite `X-RateLimit-Limit: 60` y concordancia con la descarga masiva | De 269 consultas, 268 coinciden con la descarga masiva (la diferencia es una URL con `htpp://`). Las 769 búsquedas pendientes y los 11 errores de solicitud dejan de ser necesarios: con los 12 paquetes JSON presentes el recolector omite la API y lo registra |
| SERCOP, descarga masiva JSON 2015–2026 | `contactPoint.url` por proveedor y RUC (CC BY 3.0 Ecuador) | 1,5 GB en `crudo/sercop/json/`. 1.853 de 2.396 empresas con adjudicaciones declaran sitio |
| Catálogo nacional de datos abiertos | 1.596 paquetes y 10.247 recursos. Cabecera de un CSV por paquete (1.207 legibles) y de 375 hojas de cálculo | Solo el Catastro Turístico combina RUC y sitio web, y ya se usaba. Los demás conjuntos con una columna "web" o "sitio" son enlaces a documentos, sitios geográficos o federaciones deportivas, sin RUC de empresas |
| ProEcuador, Directorio de Exportadores (DIREX) | Formulario público de 21 sectores, `robots.txt` 404, solo HTTP, sin licencia declarada | 2.384 filas y 2.133 RUC. 656 pertenecen a la cohorte. 580 fuentes nuevas de dominio |
| Cámaras y gremios (CCQ, CIG, Fedexpor, CIP) | Robots y enlaces a directorios de socios | Sondeo acotado de `robots.txt` y de los enlaces de la portada. No se encontró un listado con RUC y sitio recorrible con condiciones verificables. Queda como bloqueo |

El DIREX se descarga con 21 consultas (una por sector) a intervalos de 3 s, tarda unos 7 minutos por la lentitud del servidor y se conserva con SHA-256 en `crudo/proecuador/`. Se reutiliza durante siete días. Solo se publica por HTTP y no declara licencia: su listado no se redistribuye, solo propone un dominio que luego debe verificarse en el sitio HTTPS de la empresa. La exención de la regla "fuente HTTPS" está limitada a ese directorio. Una primera corrida descartó por error sus candidatos por esa regla. Se detectó por la aparición de la causa `sin_candidatos` en 447 empresas y se corrigió.

### 3. Enriquecimiento con páginas interiores

El rastreo parte de los enlaces `<a href>` reales de la portada, nunca de rutas adivinadas.

- Una página por categoría: nosotros, historia, misión/visión/valores, productos, servicios y contacto.
- Profundidad máxima 2 (el segundo nivel solo sale de las páginas "nosotros" o "misión/visión") y hasta 8 páginas por dominio.
- Mismo sitio y HTTPS. Se excluyen consultas, archivos, rutas de más de tres segmentos, tiendas, carritos, cuentas, blog, noticias, promociones, empleo y búsquedas. Productos y servicios solo admiten rutas de hasta dos segmentos.
- Se respeta `robots.txt`, `Crawl-delay`, tres dominios concurrentes, 3 s por dominio, reintentos y redirección solo al mismo host. Si la portada no ofrece enlaces útiles se usa el sitemap con las mismas palabras clave.
- Las rutas con acentos se codifican y los enlaces malformados se ignoran. Un error inesperado en una empresa se registra como causa reintentable (`error:inesperado:…`) y no detiene la cohorte.
- Cada página guarda URL, fecha, SHA-256, categoría, profundidad y origen. `paginas_usadas` registra qué campos salieron de cada página.
- Para cada campo se prefiere la página dedicada a su categoría. Se descarta texto de pie de página, avisos legales y selectores de idioma, y ese texto no se conserva como evidencia previa.
- Los campos nuevos `historia` y `valores` se agregan con la migración aditiva 0034. La API pasa a 1.13.0 y el portal los muestra.
- Las capturas se reutilizan por dominio durante 24 horas solo si se hicieron con la misma estrategia de rastreo (`enlaces-v1`).

### 4. Calidad e identidad

Se agregó recuperación de identidad: si la portada no basta, se consultan hasta tres páginas del mismo sitio (contacto, legal, nosotros) y una redirección entre sitios se sigue una vez. El destino debe superar la misma verificación. Un RUC distinto en una página interior deja la empresa ambigua. Si dos empresas verifican el mismo dominio, ambas pasan a ambiguas (`dominio_compartido_tras_verificar`).

Del descubrimiento final, 105 verificadas se aceptaron en una página interior (RUC 29, razón social 37, nombre comercial 39) y 34 por redirección a un nuevo host.

**Corroboración de identidad** (todas las verificadas, sobre las páginas capturadas): 17 muestran su RUC, 270 más su razón social completa (275 con razón social en total) y 548 ninguno de los dos. Ninguna muestra un RUC distinto. De esas 548, 510 se aceptaron solo por el nombre comercial del SRI (486), el nombre comercial (20) o una marca documentada (4). Las otras 38 tuvieron el RUC o la razón social en una página de contacto o legal que el rastreo no conserva. Esto es una señal adicional y no mide precisión.

**Precisión independiente.** `evaluar-perfiles --muestra 150 --semilla observatorio-epn-2026` genera una muestra reproducible estratificada por categoría y mecanismo (32 estratos) en `muestra_identidad.csv`, con RUC propio y razón social visibles, otros RUC, empresas que comparten el dominio y si la marca difiere de la razón social. Las columnas `revisor`, `veredicto` (`correcto`, `incorrecto`, `marca_o_grupo`, `no_determinable`) y `observacion` quedan vacías. `--anotaciones` calcula la precisión solo con casos de revisor humano identificado y veredicto cerrado. Sin anotaciones: **precisión independiente no determinada** y 150 casos sin resolver. No hay una referencia válida que permita certificar marcas, grupos o personas jurídicas distintas.

### 5. Almacenamiento

Auditoría al 21-12-2026 (disco de 270 GiB, 9,6 GiB libres al inicio):

| Concepto | Tamaño | Decisión |
|---|---:|---|
| REEM microdatos extraídos (4 CSV) | 10,7 GB | Derivan del ZIP original (`originales/DATOS_ABIERTOS_REEM_2025.zip`, 679 MB, ZIP anidado). El ETL lee los CSV. No se eliminan: requiere autorización y verificar la reextracción |
| Historial Git | 2,6 GiB | Contiene los mismos CSV de REEM en commits antiguos. `git gc` recuperó 0,2 GB. No se reescribe el historial |
| Imágenes Docker | 12,6 GB (5,9 GB recuperables) | Candidatas: `observatorio-etl:workspace-trial`, `observatorio-local-etl` y `observatorio-mb12-runtime`, además de una imagen sin etiqueta de otro proyecto. No se eliminaron |
| Caché de `uv` | 3,5 GB | Otro proceso de `uv` la mantenía bloqueada y no se podó |
| Capturas de perfiles | 0,37 GB antes; 197 MB sin referencia en el manifiesto | Son evidencia por hash y no se comprimen ni eliminan |
| Paquetes JSON de SERCOP | 1,5 GB | Originales descargados. Se leen en flujo y no se extraen |

Durante la corrida el espacio libre bajó a 3,7 GiB por el crecimiento de `~/.android/avd/Medium_Phone.avd/userdata-qemu.img.qcow2` (15 GB) del emulador Android del usuario, ajeno al proyecto. La captura nueva añadió unas decenas de MB. Se vigiló el espacio con un umbral de 1,5 GiB. No se eliminaron originales, evidencias, datos ni volúmenes.

### 6. Ejecución y validación real

| Run | Alcance | Resultado |
|---|---|---|
| `manual__20261221_acotado_enlaces` | 200 empresas (40 por categoría) | 7/7 éxito. Verificadas 25 → 29; misión 4 → 13, historia 0 → 9, valores 0 → 10. Cero cambios fuera del lote |
| `manual__20261221_cohorte_enlaces` | Cohorte completa | `discover_domains` falló por un enlace con acento (`UnicodeEncodeError`). Corregido |
| `manual__20261221_cohorte_enlaces_2` | Cohorte completa | `discover_domains` falló por un `href` con host malformado de WordPress (`ValueError`). Corregido |
| `manual__20261221_cohorte_enlaces_3` | Cohorte completa | 7/7 éxito: 720 verificadas, 36 completos. Aún sin candidatos de ProEcuador por la regla HTTPS |
| `manual__20261221_cohorte_enlaces_4` | Cohorte completa | 7/7 éxito: **835 verificadas, 39 completos, 796 parciales**. 14.080 filas, expedientes y RUC distintos |
| `manual__20261221_cohorte_enlaces_5_idempotencia` | Repetición idéntica de la cohorte completa | 7/7 éxito: 835 verificadas, 39 completos, 796 parciales. Frente a `_4` cambió una de 14.080 filas |

**Idempotencia.** La repetición no duplicó perfiles: la tabla mantuvo 14.080 filas, 14.080 expedientes y 14.080 RUC distintos, con las mismas 835 verificadas y los mismos 835 perfiles. La única fila distinta es el RUC 0992387920001 (expediente 117938): `bloqueado_por_robots` pasó a `token_parcial_en_pagina:TRANSLATIN`, porque el sitio respondió distinto a la consulta de `robots.txt`. La causa queda en `evidencia_descubrimiento`; no se puede acreditar por qué cambió la respuesta. El descubrimiento volvió a consultar los sitios (72 min) porque la huella de cada lote incluye la evidencia previa de las verificadas, que cambia entre corridas. La captura tardó 5 min frente a unos 50 min en la primera corrida, porque reutiliza por dominio las capturas de menos de 24 h hechas con la misma estrategia. La extracción y la carga tardaron 24 s y 10 s. La corrida final dejó 2.738 páginas HTTP 200 en 835 dominios (3,3 por dominio).

**Comparativa antes → después** (empresas verificadas con el campo; antes de esta ampliación → después):

| Categoría | Universo | Verificadas | Logo | Descripción | Misión | Visión | Historia | Valores | Productos | Servicios | Correo | Teléfono | Ubicación |
|---|---:|---:|---|---|---|---|---|---|---|---|---|---|---|
| TEC | 5.925 | 158 → 176 | 96 → 105 | 112 → 134 | 12 → 51 | 15 → 52 | 0 → 12 | 0 → 25 | 33 → 49 | 61 → 74 | 71 → 94 | 50 → 63 | 13 → 16 |
| G | 5.226 | 263 → 367 | 174 → 251 | 193 → 285 | 21 → 141 | 17 → 144 | 0 → 62 | 0 → 76 | 95 → 141 | 54 → 84 | 113 → 193 | 94 → 145 | 14 → 21 |
| C | 1.755 | 114 → 206 | 72 → 137 | 82 → 161 | 14 → 83 | 15 → 80 | 0 → 62 | 0 → 49 | 44 → 92 | 26 → 41 | 49 → 109 | 41 → 69 | 13 → 22 |
| M | 652 | 58 → 70 | 31 → 39 | 40 → 56 | 1 → 19 | 1 → 20 | 0 → 11 | 0 → 14 | 9 → 16 | 26 → 39 | 23 → 38 | 15 → 23 | 4 → 5 |
| K | 522 | 9 → 16 | 5 → 9 | 8 → 13 | 1 → 9 | 1 → 9 | 0 → 4 | 0 → 5 | 2 → 3 | 3 → 6 | 2 → 9 | 2 → 6 | 0 → 0 |
| **Total** | **14.080** | **602 → 835** | **378 → 541** | **435 → 649** | **49 → 303** | **49 → 305** | **0 → 151** | **0 → 169** | **183 → 301** | **170 → 244** | **258 → 443** | **202 → 306** | **44 → 64** |

Las categorías son `categoria_referencia` (TEC, G, C, M, K). El detalle por división CIIU está en `evaluacion_calidad.json` (`por_division_ciiu`). Perfiles: 4 → 39 completos y 597 → 796 parciales. La cobertura de empresas verificadas pasa de 4,28 % a 5,93 %.

Origen de las 835 verificadas: 623 con sitio declarado solo en SERCOP, 164 solo en ProEcuador, 3 en ambos, 11 con la semilla (Turismo, SRI y fuentes documentadas; 2 también en ProEcuador) y 34 por redirección a un host nuevo. Estado final: 11.883 no encontradas, 645 ambiguas, 590 restringidas y 127 pendientes. El aumento de ambiguas y restringidas se debe a los nuevos candidatos de ProEcuador.

**Procedencia.** La ficha del expediente 26266 (Banaplast) devuelve 200 en `/v1/empresas/26266/perfil-corporativo` con `historia`, `valores`, `mision`, `vision` y `productos`, siete fuentes por campo (`heading_section`, `meta`, `contact_link`) y evidencia de descubrimiento `razon_social_en_pagina_interior:nosotros|<fuente SERCOP>`. Su `paginas_usadas` conserva URL, SHA-256, fecha de captura y los campos que salieron de cada página. `GET /v1/privado/empresas/26266/ficha` responde 200 con Bearer y 401 sin credencial, con `estado_web` y `evidencia_web`. Un expediente no verificado devuelve 404. `/openapi.json` publica la versión 1.13.0 y `/portal` y `/docs` responden 200. El portal muestra historia y valores.

**Conservación.** Después de las corridas: 33 tablas B en `public`, 60 en `airflow`, `rol_asistente`, la versión Alembic `0034_profile_history_values` (migración aditiva, sin tablas nuevas), 14.080 fichas y el release Gold activo `cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3` sin cambios. `etl historico verificar-consumo` pasó contra la API (401 anónimo, 14.080 empresas en el directorio). Las 3 pruebas Gold de dbt se ejecutaron con el contrato y PostgreSQL en solo lectura (`gold_dbt_tests_passed`). `dbt parse` simple falla por diseño, con código 2, porque `gold_dataset` exige ese contrato: no es una prueba aprobada. No se materializó ni desplegó Gold.

**Evidencias.** [COBERTURA_ANTES_20261221.json](evidencias/COBERTURA_ANTES_20261221.json), [EVALUACION_CALIDAD_20261221.json](evidencias/EVALUACION_CALIDAD_20261221.json), [MUESTRA_IDENTIDAD_20261221.csv](evidencias/MUESTRA_IDENTIDAD_20261221.csv) y [CIERRE_ENRIQUECIMIENTO_20261221.json](evidencias/CIERRE_ENRIQUECIMIENTO_20261221.json).

### 7. Pruebas

La suite completa terminó con 454 pruebas aprobadas y 20 omitidas (432 y 20 al inicio de este corte), con Ruff sin hallazgos en `etl`, `api`, `infra` y `analytics`. Se ejecutaron los grupos opt-in que operan solo en tablas temporales o con rollback exterior: `PROFILE_SQL_TESTS` (2), `PUBLIC_LAYOUT_TESTS` (2) y `TEST_DATABASE_URL` (8). Todos pasaron. Quedan 7 omitidas por diseño: 3 de la disposición de metadatos de Airflow (no se tocan las 60 tablas vivas), 3 de Gold (ejecución, proyección y activación) y 1 de transición de modelo. No se ejecutaron porque Gold requiere autorización específica.

### 8. Límites y bloqueos

- Las 11.694 empresas sin fuente documentada no tienen mecanismo masivo autorizado. SCVS y SRI no publican sitio web. El catálogo nacional solo ofrece Turismo y ProEcuador. No se usó ningún buscador comercial.
- Precisión de identidad sin medir. Hay 150 casos preparados y ninguna anotación humana.
- 587 sitios bloquean por `robots.txt` y no se capturan.
- 427 empresas con identidad parcial y 184 sin coincidencia siguen sin resolverse con las páginas que ofrece el sitio.
- Faltan licencias de SEPS y Superbancos, un archivo corregido de ARCOTEL y ADR0009.
- Sin autorización no se materializó ni desplegó Gold, no se retiraron sintéticos y no se cambiaron contratos compartidos. No se hizo push.

## Cierre técnico · 21 de diciembre de 2026 (segunda parte)

### Almacenamiento

Espacio libre inicial 3,68 GiB (97 % usado). Final 19,43 GiB.

| Acción | Antes de actuar | Resultado |
|---|---|---|
| CSV derivados de REEM (4 archivos, 10,02 GiB) | Huella SHA-256 de cada CSV igual a la del mismo archivo leído desde el ZIP original (tres niveles de ZIP) e igual a la huella de origen de su checkpoint. Cada recurso se reprocesó desde el ZIP a un directorio aparte y coincide con la Plata vigente: datos, resultado y huella (1,8 M, 12,4 M, 1,2 M y 1,5 M filas) | Eliminados. El ZIP original (0,68 GiB) se conserva y `etl historico reem` sigue funcionando |
| Imágenes Docker sin contenedores ni uso en Compose (5) | `observatorio-etl:workspace-trial`, `observatorio-api:workspace-trial`, `observatorio-local-api`, `observatorio-local-etl` y `observatorio-mb12-runtime:local` (reproducible desde `.local/mb12/wheelhouse`) | Eliminadas una por una. Se conservaron `observatorio-api`, `observatorio-airflow`, `observatorio-etl:latest`, `pgvector` y la imagen sin etiqueta de otro proyecto |
| Caché de construcción Docker de más de 7 días | Regenerable | 1,53 GB recuperados |
| `git gc` | Reorganiza paquetes sin tocar objetos | 0,2 GB |
| Caché de `uv` (3,5 GB) | Otro proceso de `uv` la mantiene bloqueada | No se podó |

En conjunto se recuperaron 15,75 GiB (10,02 de CSV, unos 4,7 de imágenes y 1,5 de caché de construcción). Quedan sin tocar el historial Git (2,6 GiB, contiene los mismos CSV de commits antiguos), PostgreSQL, los volúmenes, las evidencias, `~/.android` y los archivos de otros proyectos.

**REEM sin CSV permanentes.** `reem.py` extrae cada ZIP de período a un temporal, lo convierte con `pyarrow` a Parquet de texto (UTF-16 y BOM resueltos, vacío como nulo y `""` entrecomillado como texto) y lo borra al terminar. Mantiene como huella de origen la del CSV, de modo que los checkpoints existentes siguen siendo válidos. El pico de espacio es el de un ZIP interno (0,65 GB) más su Parquet de preparación. Una prueba con ZIP sintético de tres niveles (UTF-8 y UTF-16) comprueba igualdad con la ruta por CSV y que no queda ningún CSV ni Parquet temporal.

### Configuración y arquitectura

- **Discrepancia del token:** no existía. `.env` guarda los secretos entre comillas simples, y mi lectura con `grep|cut` las incluía en la huella. Con el analizador de dotenv, el valor coincide con el de los contenedores API y Airflow.
- **Única fuente local:** el `.env` raíz, generado por `infra/scripts/prepare_environment.py`. `.local/airflow/auth-passwords.json` se genera desde `AIRFLOW_WEB_PASSWORD`. Compose ya no tiene valores por defecto inseguros para `API_PRIVATE_TOKEN`, `API_CURSOR_SECRET` ni `AIRFLOW_JWT_SECRET`: sin `.env` falla con un mensaje.
- **`prepare_environment.py --verify`** compara `.env` con los contenedores (por igualdad, sin imprimir secretos) y prueba la autenticación real: HTTP 200 con el token y 401 sin él.
- **Hallazgo de seguridad:** `.env.example` (versionado y ya en el remoto desde el 8-12-2026) contenía los mismos valores que usaba el stack. El ejemplo quedó sin secretos y `prepare_environment.py` regenera los que coincidan con valores publicados, salvo la clave Fernet de Airflow, que cifra datos existentes. El historial Git conserva los valores antiguos y no se reescribió.
- **Puerto de Airflow configurable** con `AIRFLOW_PORT` (8080 por defecto). Tras el reinicio otro servicio del usuario ocupó el 8080.

### Calidad financiera histórica

Auditoría de solo lectura del Gold activo (`auditar-semantica-gold` y `v_gold_medida_conciliada`). Evidencia: [CALIDAD_FINANCIERA_HISTORICA_20261221.json](evidencias/CALIDAD_FINANCIERA_HISTORICA_20261221.json).

- Conciliación: 3.647.423 medidas reportadas, 1.590.590 faltantes o inelegibles y **648 discrepancias entre fuentes**. Indicadores: 1.899.134 calculados y 569.646 no calculables.
- **3.860 balances descuadrados, de los cuales 2.607 (67 %) están en la edición 2015.** Las discrepancias entre fuentes se concentran en 2018 (128) y 2025 (251). Los faltantes bajan desde 2022.
- Principales causas de indicador no calculable: costo de ventas o producción ambiguo (33.834), gasto de personal ambiguo (123.302), activo (26.113), ventas y utilidad neta (26.010 cada uno) y empleados (13.722).

Son alertas conservadas del Gold activo, no errores corregidos. Aprobar conteos y estados no prueba la exactitud independiente de cada importe.

### Dashboard sectorial

`GET /v1/empresas/resumen-sectorial` (API 1.14.0, público) agrega por sector y división CIIU las empresas, las ventas del ejercicio vigente, los perfiles web verificados, completos y parciales, y los que tienen logo o misión. No expone datos individuales. El portal muestra una barra por sector con perfiles completos y parciales. Ventas del ejercicio 2025 por sector: comercio 70,0, manufactura 31,0, finanzas 4,8, tecnología 3,9 y profesionales 2,5 miles de millones de USD.

### Alternativas para las 11.694 empresas sin fuente

| Alternativa | Disponibilidad y condiciones comprobadas el 21-12-2026 | Evaluación |
|---|---|---|
| Google Custom Search JSON API | Cerrada a clientes nuevos y descontinuada el 1-1-2027. 100 consultas gratis por día y 5 USD por 1.000 para clientes existentes | No disponible |
| API de Búsqueda de Bing | Retirada el 11-8-2025. El reemplazo (Grounding with Bing) no entrega contenido bruto ni sirve para construir un rastreador | No viable |
| Brave Search API | Los términos de febrero de 2026 prohíben almacenar o cachear resultados. Se requiere un plan de pago con derechos de almacenamiento. Según fuentes no oficiales el crédito gratuito mensual cubre unas 1.000 consultas | No autorizado. Cubrir 11.694 empresas llevaría unos 12 meses de crédito gratuito o exigiría un plan de pago. No se contrató ni se consumió |
| ProEcuador, catálogos adicionales (exportadores, servicios, laboratorios, Mipyme al Mundo) | Públicos, sin RUC en los resultados (0 filas con RUC en 42 consultas por sector) | Sin vínculo por RUC |
| Cámaras (CCQ y otras) | CCQ permite rastrear, pero no publica un listado de socios con RUC y sitio. CIG y CCG no respondieron o redirigen | Sin listado utilizable |
| Registro de dominios .ec | Sin búsqueda inversa por razón social o RUC | No aplica a descubrimiento |

Conclusión: ningún mecanismo ecuatoriano abierto, masivo y con RUC queda por explotar. Las 11.694 requieren una decisión de la tesis: aceptar un servicio de búsqueda comercial con derechos de almacenamiento (con costo y fuente no ecuatoriana) o dejarlas como cobertura no determinada.

### Auditoría de los commits locales

La rama tiene 24 commits sobre `origin/feat/componente-b` (30 con los de este cierre). Se revisó:

- **Alcance:** solo tocan Componente B (`etl`, `api`, `infra`, `docs/componente-b`, `portal-datos`, `docker-compose.yml`, `api/contracts`). Ningún archivo de `rag/`, `widget/`, `contracts/` ni `docs/adr/`.
- **Migraciones:** solo se añadieron 0033 y 0034. Ninguna revisión aplicada se modificó.
- **Archivos grandes y generados:** ninguno supera 1 MB entre los añadidos. Los CSV y JSONL versionados son evidencia de historias bajo `docs/componente-b/`. `.env` y `.local` están ignorados.
- **Secretos:** el hallazgo del `.env.example` descrito arriba. No hay tokens ni contraseñas nuevos en el diff.
- **Código muerto:** ninguna función de los módulos de perfiles, SERCOP, ProEcuador ni REEM queda sin uso. Ruff sin hallazgos.
- **Deuda técnica registrada:** `normalize_declared_url` (SERCOP) y la normalización de hosts de `declared_domains` (Turismo) duplican lógica y se consolidarán en un módulo común cuando se toque `declared_domains`.

### Corrida de recuperación de accesos · 21-12-2026 (run `manual__20261221_recuperacion_acceso`)

Cohorte completa (14.080). DAG en éxito en 1 h 26 min.

| Estado de descubrimiento | Antes | Después |
|---|---|---|
| verificado | 835 | **1.096** (+261, ninguna dejó de estarlo) |
| ambiguo | 645 | 427 |
| restringido | 590 | 259 |
| pendiente_revision | 127 | 400 |
| no_encontrado | 11.883 | 11.898 |

Origen de las 261 nuevas: 121 por «nombre distintivo en el título», 33 por «todos los tokens», 10 por un dominio entre varios declarados, 8 por variante con/sin `www`, el resto combinaciones con redirección o página interior. Las dos evidencias intermedias aportan unas 170 y **no son confirmación de identidad**: quedan etiquetadas y se evalúan por estrato en la muestra.

Sin resolver: identidad parcial 307, bloqueado por robots (Disallow explícito o crawl-delay > 60 s) 255, sitio sin coincidencia 199, dominio que no resuelve 118, robots.txt no accesible 117 (reintentable), dominio compartido o múltiple 102.

Captura: 1.096 dominios, 3.079 páginas, 3.039 con 200 y **40 con error** (28 de red, 12 otros) en 19 dominios; ninguno sin al menos una página 200. Detalle en `capturas/errores_de_captura.jsonl`. Perfiles cargados: 41 completos y 1.054 parciales.

Muestra de identidad para revisión humana (152 casos, estratos mecanismo × nivel de evidencia, con probabilidad de selección y peso): [MUESTRA_IDENTIDAD_20261221_RECUPERACION.csv](evidencias/MUESTRA_IDENTIDAD_20261221_RECUPERACION.csv). **Sin anotar**: la precisión de identidad sigue sin determinar hasta que un revisor humano complete `revisor` y `veredicto`.

### Indicadores financieros: verificación de lógica y presentación · 21-12-2026

Se contrastó la pestaña Finanzas con `v_gold_medida_conciliada`, `v_gold_indicador` y el código de `gold_indicators.py`, usando Corporación El Rosado (expediente 2913) como caso.

- **«No calculable» por falta de año previo:** correcto. Crecimiento, variación, ROA, ROE y rotación de activos usan el año anterior, así que el primer ejercicio (2012) no puede calcularlos. Los 33.144 casos del Gold activo con esta razón corresponden a esa regla.
- **Razones del Gold activo (no calculables):** dato ausente o ambiguo 249.685, denominador cero o negativo 137.937, dato faltante 109.612, año previo ausente 33.144, base de crecimiento no positiva 16.816, promedio no positivo 14.744 y datos bloqueados por calidad 7.686.
- **Margen bruto 2012–2017 sin calcular:** el estado financiero sí trae el costo de ventas (696,96 millones de USD en 2012), pero la fórmula aprobada (`master-v3-approved`) exige el costo del **resumen**, vacío antes de 2018. Es una regla del Gold aprobado y no se modificó; podría ofrecerse una variante basada en el estado financiero si se aprueba como fórmula nueva.
- **Empleados atípicos:** El Rosado reporta entre 3 y 9 personas cada año salvo 7.262 en 2017, de modo que ventas por empleado sale en 122 millones de USD (2012), 146 mil (2017) y 273 millones (2025). El cálculo es fiel al dato fuente; el dato fuente es dudoso. El portal advierte cuando el conteo de un año difiere más de 20 veces de la mediana de la empresa. No se corrigió el valor.
- **Presentación:** nombres, razones y estados en español, razones como porcentaje o «veces» y no como coeficientes, y una descripción de cada indicador al pasar el cursor.
- **Tabla pegada en la consulta del usuario:** sus valores (margen neto 7 %, autonomía 0,71, ventas por empleado 217.199) no coinciden con El Rosado, así que corresponde a otra empresa y no se pudo contrastar sin su expediente.

### Niveles de perfil y rastreo más profundo

Umbrales fijados antes de medir. **Completo:** los seis campos exigidos (nombre comercial, descripción, misión, visión, productos y servicios). **Rico:** tres o más de siete elementos (descripción, misión, visión, productos, servicios, logo y un medio de contacto). **Básico:** uno o dos. Antes del nuevo rastreo: 41 completos, 700 ricos y 302 básicos entre 1.096 verificados (67,6 % ricos o completos). El 60 % de las 14.080 empresas es inalcanzable porque solo 1.096 tienen sitio verificado.

El rastreo sigue hasta dos enlaces por categoría, busca lo que falta en cualquier página interior y completa con el sitemap, con un máximo de 12 páginas por dominio. Nunca se adivinan rutas.

### Resultado del rastreo profundo · run `manual__20261221_rastreo_profundo` (22-12-2026)

DAG en éxito (descubrimiento, captura sin reutilizar, extracción y carga). Comparado con las cifras medidas antes del rastreo (la foto por empresa se perdió con un reinicio del equipo, así que la comparación es agregada y no por empresa):

| Métrica | Antes | Después |
|---|---|---|
| Sitios verificados | 1.096 | 1.272 |
| Páginas 200 por dominio (promedio) | 2,8 | 3,34 |
| Dominios con solo la portada | 372 | 341 |
| Perfiles completos | 41 | 50 |
| Perfiles ricos | 700 | 809 |
| Perfiles básicos | 302 | 359 |
| Rico o completo sobre verificados | 67,6 % | 67,5 % |

Campos con evidencia: descripción 842 → 979, logo 704 → 822, misión 339 → 409, visión 340 → 408, productos 390 → 460, servicios 299 → 352, correo 542 → 639, teléfono 372 → 425, historia 180 → 216, valores 187 → 220.

El rastreo aportó pocas páginas nuevas: 40 de profundidad 2 y 78 del sitemap. La mayor parte del aumento viene de las 176 verificadas nuevas del descubrimiento, porque sitios que antes fallaban esta vez respondieron. El porcentaje sobre verificados se mantiene, porque las nuevas tienen la misma distribución de niveles.

**Defecto detectado y corregido:** la evidencia intermedia se evaluaba antes que el nombre comercial del SRI, así que muchas verificadas por el SRI quedaron etiquetadas con la evidencia débil («nombre distintivo» 414, «nombre comercial SRI» 363). Las verificadas no cambian, pero sí su etiqueta. Se corrigió la precedencia (commit `0f57d74`) y se relanzó la corrida `manual__20261224_etiquetas_identidad` reutilizando las capturas.

## Continuidad integral · 24 de diciembre de 2026

### Fase 1. Cierre técnico de Company Profiles

**DAG `manual__20261224_etiquetas_identidad`: fallido por diseño.** En modo reutilización solo se aceptan capturas de menos de 24 horas y las del rastreo profundo tenían tres días (`Falta captura local válida para 2151`). Además, ese modo solo revisaba RUC en las portadas y no aplicaba la precedencia nueva. Repetir el descubrimiento completo (más de dos horas de red) para cambiar etiquetas no se justificaba, así que la corrección se aplicó **sin red** sobre las portadas ya capturadas, con `descubrir-dominios-perfiles --revalidar-capturas`.

**Precedencia (commit `0f57d74`) y reetiquetado.** `preferred_identity_evidence` reproduce la precedencia sobre la portada guardada: si muestra el nombre comercial del SRI, esa es la evidencia. Solo cambia la etiqueta y nunca verifica una empresa nueva. Resultado: **215 etiquetas corregidas** (174 desde «nombre distintivo», 41 desde «todos los tokens»), **verificadas idénticas** (1.272 → 1.272) y una segunda ejecución con **0 cambios y el mismo SHA-256**. Quedan 314 verificadas con evidencia intermedia real, que son el estrato que más necesita revisión humana. Evidencia: [REETIQUETADO_IDENTIDAD_20261224.json](evidencias/REETIQUETADO_IDENTIDAD_20261224.json).

**Comparativas sin `/tmp`.** Cada corrida ya conserva su CSV de descubrimiento en `historial/universo_con_dominios.csv/<sha256>`, con `run_id` en `eventos.jsonl`. Faltaba compararlos: el nuevo `etl historico comparar-descubrimiento --a <csv> --b <csv>` informa por expediente, RUC y dominio los cambios de estado, de dominio y de mecanismo. Así se reconstruyó la comparación por empresa entre la corrida de recuperación y el rastreo profundo, que se creía perdida: +181 verificadas, −5 perdidas (cuatro por robots o DNS que no respondieron y una por varios dominios), y 183 etiquetas degradadas por el defecto de precedencia. Evidencia: [DESCUBRIMIENTO_RASTREO_PROFUNDO_20261222.json](evidencias/DESCUBRIMIENTO_RASTREO_PROFUNDO_20261222.json).

**Defecto de reproducibilidad: lotes con reglas viejas.** Los lotes de descubrimiento (`lotes/<offset>.json`) se reutilizaban durante 24 horas si coincidían las entradas, pero su huella no incluía el código. La corrida de recuperación empezó menos de 24 horas después de la anterior y mezcló lotes calculados con las reglas antiguas: por eso 201 empresas figuraron como «bloqueado por robots» y 121 como «token parcial» con un código que ya distinguía ambos casos. Ahora la huella incluye el SHA-256 de los módulos que deciden el descubrimiento (`discovery_code_fingerprint`). Las cifras de la corrida de recuperación (1.096) deben leerse con esa reserva; las del rastreo profundo y posteriores son coherentes.

**Contradicción en páginas capturadas.** `tatoo.ws`, declarado en SERCOP por PERFORMANCE-SPORTS (54371), publica datos de pago de Tagear S.A. (RUC 1792288312001, expediente 64653, también en la cohorte). La regla documentada dejaba ambigua una empresa con otro RUC en una página interior, pero solo se aplicaba a la portada y a las páginas de identidad. `contradicting_cohort_ruc` la aplica a todas las páginas capturadas, contando solo RUC de otras empresas de la cohorte (los de proveedores o pasarelas no cuentan) y siempre que el propio no aparezca. No se infiere relación societaria ni se transfiere el dominio a Tagear. El DAG incorpora la tarea `revalidate_identity` entre captura y extracción, para que la regla se aplique siempre.

**Defecto: la carga resucitaba identidades.** La extracción tomaba el estado del manifiesto de capturas, copiado antes de la revisión. Al recargar, 54371 volvió a figurar como verificada y las 215 etiquetas se revirtieron en PostgreSQL. Ahora la extracción usa el descubrimiento vigente y descarta capturas cuyo dominio ya no coincide. La revisión sin red publica todo el descubrimiento, y la operación solo escribe filas que difieren, de modo que realinea la base aunque otro paso la haya desfasado.

**Conciliación final.** 1.271 verificadas = 49 completos + 802 ricos + 366 básicos + 54 sin elementos. Los 54 son 53 perfiles con solo nombre comercial (tres con historia y dos con valores, que no cuentan entre los siete elementos) y GASDYNCA, sin evidencia. El API los clasificaba como «sin evidencia»; ahora usa `solo_nombre` y publica `perfiles_sin_elementos` (API 1.17). CSV, PostgreSQL y API: **0 diferencias** de RUC, estado, dominio o evidencia en 14.080 filas, y en una muestra de 40 verificadas y 40 no verificadas el API devolvió 200 y 404 sin excepción.

**Idempotencia con entradas congeladas.** La revisión sin red y la comparación son idempotentes sobre las mismas capturas (verificado). La repetición completa con respuestas web grabadas (`web_cache_mode=record/replay`) queda disponible, pero no se ejecutó sobre la cohorte porque el DAG escribe en la base viva; requiere una base de prueba o autorización.

### Fase 2. Precisión y calidad de identidad

**Muestra regenerada.** 150 casos, 18 estratos (mecanismo × nivel de evidencia), semilla `observatorio-epn-2026`, población 1.271. El archivo guarda ahora tamaño del estrato, casos, probabilidad, peso, población y semilla, y los pesos suman exactamente la población. Regenerada con la misma semilla, sale idéntica byte a byte. Se puntúa desde el propio CSV anotado y no desde una muestra recalculada con los datos del momento. Evidencia: [MUESTRA_IDENTIDAD_20261224.csv](evidencias/MUESTRA_IDENTIDAD_20261224.csv).

**Matriz para revisión humana.** Cada caso trae enlace al sitio y a la fuente, páginas capturadas, RUC y razón social visibles, otros RUC, empresas que comparten el dominio, quién declaró el dominio (SERCOP con su RUC 104, ProEcuador 41, semilla 4, redirección 1) y una **clasificación automática separada del veredicto humano**:

| Clasificación automática (población 1.271) | Empresas |
|---|---:|
| Marca comercial (nombre registrado en el SRI visible) | 583 |
| Evidencia insuficiente (solo palabras del nombre) | 350 |
| Identidad jurídica confirmada (RUC o razón social visible) | 338 |
| Identidad contradictoria | 0 tras descartar 54371 |
| Dominio compartido | 0 (se descartan en el descubrimiento) |

«Grupo empresarial» no se asigna automáticamente, porque exige conocer la relación societaria. Los veredictos humanos admitidos son `correcto`, `marca_comercial`, `grupo_empresarial`, `dominio_compartido`, `incorrecto` y `no_determinable`. La **precisión estricta** cuenta solo `correcto`; la **amplia** suma `marca_comercial`. Ambas usan un estimador estratificado con corrección por población finita e intervalo normal al 95 %; `no_determinable` y los casos sin anotar no se imputan. **Sin anotaciones: precisión no determinada.**

**Contraste con fuentes ecuatorianas.** La fuente más fuerte disponible por RUC es la propia declaración de la empresa en contratación pública (SERCOP, CC BY 3.0 Ecuador), que respalda el 69 % de la muestra. SCVS, SRI, el catálogo nacional, SEPS y Superbancos no publican sitio web por RUC (verificado el 20 y el 21-12), así que no ofrecen una referencia independiente para certificar la asociación dominio-RUC. Esa certificación requiere revisión humana.

**Calidad semántica.** Se midieron los textos publicados y se corrigió en origen lo que era defecto: textos de plantilla («This is the homepage of the website», «You are currently here!»), menús tomados como descripción y 29 descripciones de menos de cuatro palabras que eran nombres de empresa. `rejected_text` los descarta tanto en la extracción como al conservar valores previos. Señales residuales que mide ahora cada evaluación (`calidad_semantica`): 2 descripciones con publicidad, 1 texto repetido en dos empresas, 3 campos con restos de HTML y 1 misión igual a visión. Los 29 logos sin extensión de imagen son endpoints de Odoo y Next.js y no son defectos.

### Fase 3. Aprovechamiento de las fuentes

`etl historico auditar-fuentes-empresa` ([FUENTES_POR_EMPRESA_20261224.json](evidencias/FUENTES_POR_EMPRESA_20261224.json)):

| Fuente | Granularidad | Empresas de la cohorte |
|---|---|---:|
| SCVS, cifras reportadas | empresa-año | 14.080 (5.090 con serie completa 2012–2025) |
| Indicadores calculados | empresa-año | 14.080 |
| SCVS, directorio (contacto registral) | empresa | 13.939 |
| SRI, catastro | establecimiento | 14.078 (13.881 con establecimientos abiertos) |
| SERCOP, adjudicaciones | adjudicación | 2.396 |
| ProEcuador DIREX | empresa | 656 |
| Sitio web verificado | empresa | 1.271 |
| SEPS (20.719 organizaciones) | organización | 0 |
| Superintendencia de Bancos | entidad | 0 |
| INEC REEM y ENESEM, BCE, ARCOTEL | agregada | contexto sectorial o nacional; no se asigna a empresas |

**12.807 empresas sin sitio web tienen SRI y cifras**, de modo que la ficha es útil sin sitio. La ficha pública (`/ficha-ampliada`, API 1.18) ya reúne actividad y sucursales del SRI, estados financieros, indicadores, contratación pública, **comparación con su sector y su división CIIU** (cuartiles de siete indicadores) y la **procedencia por fuente** (registros, archivos, licencia y significado de la fecha: en el SRI es el inicio de actividades, no un corte). El contacto registral SCVS sigue solo en la ficha privada porque su licencia no está verificada. No se identificó otra fuente viable y autorizada de descubrimiento; no se repitieron rastreos masivos.

### Fase 4. Calidad financiera histórica

`etl historico auditar-calidad-financiera` ([CALIDAD_FINANCIERA_20261224.json](evidencias/CALIDAD_FINANCIERA_20261224.json)), en solo lectura sobre el Gold activo:

| Problema | Medición | Causa raíz | Acción |
|---|---|---|---|
| Cobertura anual | 4.676 empresas con ventas en 2012 → 14.065 en 2025 | La cohorte es el ranking 2025: muchas empresas no existían o no reportaban antes | Ninguna; no se imputan ceros |
| Años intermedios ausentes | 222 empresas, 369 años | Ejercicios no publicados en la fuente | Se conservan como ausencia |
| Claves duplicadas | 0 | — | — |
| Empleados atípicos | 1.148 empresa-año en 753 empresas (más de 20 veces la mediana propia, o menos de 1/20) | Conteos reportados inconsistentes (p. ej. El Rosado: 3 a 9 personas, 7.262 en 2017) | Advertencia en el portal; valor original intacto |
| Resumen frente a estado financiero | Difieren 113 costos de ventas (de 52.399) y 163 utilidades netas (de 62.739) | Diferencias entre formularios de la fuente | Se conserva cada uno con su alcance |
| Margen bruto no calculable | 10.360 empresas-año con costo solo en el estado financiero (4.633 en 2012 y 4.946 en 2013) | La fórmula aprobada exige el costo del resumen | **Decisión humana**: fórmula alternativa |
| Balances descuadrados | 3.860 medidas; en 2015, 237 empresas | En 2015, 229 de 237 tienen patrimonio 0 con pasivo mayor que activo: la edición 2015 publica el patrimonio negativo como 0 (solo 10 negativos publicados frente a 181–1.139 en otros años). Coinciden balance bruto, BI y ranking | Alerta conservada; **decisión humana** si derivar patrimonio |

No se encontró un defecto del procesamiento propio en esta fase: las anomalías son de la fuente o de la regla aprobada. No se modificaron valores ni fórmulas Gold.

### Fase 5. Portal

Comprobado en Chrome con datos reales, sin errores de consola: indicadores clave, panorama por sector con niveles de perfil, filtros por sector, provincia (nuevo), tamaño y orden, ficha a ancho completo con pestañas Resumen (incluye fuentes de la ficha), Finanzas (en español, porcentajes y veces, advertencia de empleados atípicos), Sucursales, Contratación pública y **Comparación sectorial** (rango típico del sector con la posición de la empresa), y **comparación entre empresas** (hasta cuatro, indicadores del último ejercicio). Rendimiento con tres lectores concurrentes: ficha ampliada mediana 359 ms (p95 419 ms), resumen sectorial 36 ms y listado filtrado 16 ms, sin errores.

### Verificación

479 pruebas aprobadas y 20 omitidas en la suite; opt-in de perfiles, disposición pública y esquema: 94 aprobadas; 3 pruebas Gold de dbt aprobadas en solo lectura (`gold_dbt_tests_passed`); `verify_dags.py` aprobado con la nueva tarea. Ruff sin hallazgos en B (los hallazgos de `rag/` son de A y no se tocaron). No se materializó ni desplegó Gold, no se retiraron sintéticos, no se tocaron A ni contratos compartidos y no se hizo push.

## Consolidación · 24 de diciembre de 2026 (segunda parte)

### Calidad e identidad

- **Conciliación 14.080 = 1.271 verificadas + 12.807 con SRI y cifras sin sitio + 2.** Las dos restantes: G2 Automatización Inteligente S.A.S. (729487), cuyo RUC publicado por la SCVS (0703040113001) corresponde en el catastro del SRI a una persona natural, y TIPTI NEWCO, LLC (762658), compañía extranjera ausente del catastro. No se vincularon por diseño.
- **Nivel de identidad persistido** (migración aditiva 0035, columna `nivel_identidad`). Lo calcula la revisión sin red y la carga no lo altera; se comprobó tras una nueva extracción y carga. API 1.19 y portal lo separan de la completitud: «Identidad confirmada», «Identidad por nombre comercial» o «Identidad no confirmada» (en rojo, con la explicación).
- **Defecto corregido:** 42 empresas aceptadas por RUC o razón social en páginas de contacto o legales no conservadas figuraban como «evidencia insuficiente». Distribución final: **380 confirmadas, 583 por nombre comercial, 308 no confirmadas.** Por fuente: SERCOP declaró el dominio en 936, ProEcuador en 320 y otras fuentes en 15.
- **Niveles de completitud mutuamente excluyentes por construcción** (una sola función devuelve un nivel). Suman 1.271: 49 completos, 802 ricos, 366 básicos y 54 solo nombre.
- **Revisión humana:** [REVISION_IDENTIDAD_20261224.html](evidencias/REVISION_IDENTIDAD_20261224.html) muestra los 150 casos con enlaces al sitio, a cada página capturada y a la fuente, la evidencia y la clasificación automática, y enlaces a las consultas de RUC del SRI y de compañías de la SCVS para contrastar. Los veredictos se registran en [MUESTRA_IDENTIDAD_20261224.csv](evidencias/MUESTRA_IDENTIDAD_20261224.csv). No se generó ninguna anotación.
- **Metodología:** 18 estratos (mecanismo × nivel de evidencia); censo de estratos de hasta 12 casos; los pesos suman la población (1.271); estimador estratificado con corrección por población finita; precisión estricta y amplia. Se corrigió la varianza: un estrato con todos los casos correctos aportaba varianza cero y producía intervalos engañosamente estrechos; ahora se usa la proporción con corrección de Laplace (prueba: 5 de 5 correctos da intervalo con límite inferior menor de 0,9).

### Idempotencia y reproducibilidad

`etl historico verificar-idempotencia-perfiles` repite dos veces la extracción, la publicación del descubrimiento y la carga con las capturas congeladas, **dentro de una única transacción sobre `observatorio_local` que siempre se revierte**, y luego vuelve a leer la tabla desde otra conexión. Resultado ([IDEMPOTENCIA_PERFILES_20261224.json](evidencias/IDEMPOTENCIA_PERFILES_20261224.json)): extracción idéntica (SHA-256 `9e5b3c44…`); misma huella de tabla en ambas repeticiones e **igual al estado persistido**; 14.080 filas y 14.080 RUC distintos, sin duplicados; base revertida sin cambios. Para hacerlo posible se separaron `extract_profiles` y `load_profiles` como funciones con conexión explícita, que también usan los comandos del DAG.

### Calidad financiera: variantes analíticas

`etl historico calcular-variantes-financieras` lee el Gold activo en solo lectura y escribe aparte (`plata/variantes_financieras/`) un CSV por variante y un resumen con fórmula, versión (`variantes-v1`) y motivo por fila. Las fórmulas oficiales y los valores originales no cambian. Evidencias: [VARIANTES_FINANCIERAS_20261224.json](evidencias/VARIANTES_FINANCIERAS_20261224.json), [PATRIMONIO_DERIVADO_20261224.csv](evidencias/PATRIMONIO_DERIVADO_20261224.csv) y [EMPLEO_ATIPICO_20261224.csv](evidencias/EMPLEO_ATIPICO_20261224.csv).

**A. Margen bruto.** Donde existen ambos costos (52.399 empresas-año), la unidad es la misma (USD nominales), el signo coincide salvo en un caso y el 99,8 % es idéntico. De las 113 diferencias, en 71 el resumen publica costo 0 mientras el estado financiero registra decenas de millones, de modo que el margen oficial sale del 100 %; 36 de ellas tienen el margen oficial calculado. La réplica de la fórmula oficial coincide con el Gold con diferencia máxima de 2×10⁻²² en 72.348 casos. La variante usa el costo del estado financiero cuando el resumen falta o es 0 con estado positivo: **recupera 9.430 de los 10.360** empresas-año sin margen oficial (los demás no tienen costo elegible o las ventas no son positivas). Margen bruto no calculable: 51.028 → 41.598; en 2012, de 5.092 a 875.

**B. Patrimonio derivado.** De los 237 balances descuadrados de 2015: 226 con patrimonio publicado 0 y pasivo mayor que activo se derivan (166 corroborados por patrimonio negativo publicado en años adyacentes, 60 solo con la igualdad contable y marcados así); 3 con patrimonio 0 y activo 0 no se derivan; 3 publican el patrimonio **sin signo** (la brecha es exactamente el doble del patrimonio); 4 tienen activo publicado 0; 1 difiere 50 USD. La regla de signo perdido suma 37 casos, 34 de ellos fuera de 2015 (2014–2021). En total se derivan 276 patrimonios; balances descuadrados: 348 → 72 (2015: 237 → 8).

**C. Empleo.** Con la mediana propia sin el año evaluado, 1.317 empresa-año son atípicos. En todos, las familias de fuente activas (ranking, BI, balance) publican el mismo valor, así que el error es de origen y no de selección del pipeline: **no hay defecto demostrable que corregir**. 580 son cambios de nivel sostenidos (posible crecimiento real) y 737 saltos aislados que mantienen la alerta en el portal.

| Problema | Antes | Después | Comprobación |
|---|---:|---:|---|
| Margen bruto no calculable | 51.028 | 41.598 | Réplica del oficial exacta; 99,8 % de equivalencia entre costos |
| Balance descuadrado | 348 | 72 | Evidencia graduada por años adyacentes |
| Empleo atípico con alerta | 1.317 | 737 | Fuentes coinciden; cambios de nivel excluidos |

El resumen incluye la matriz por problema, año y categoría.

### Auditoría del repositorio

53 commits sobre `origin/feat/componente-b` al empezar la auditoría (57 al cerrar esta parte). Solo tocan Componente B; ningún archivo añadido supera 500 KB; lockfile coherente (`uv lock --check`); una cabeza de Alembic; todas las tablas y vistas de `public` están referenciadas por código. Se retiraron dos funciones sin uso (`sha256_texto`, `leer_jsonl`). Se actualizaron los README del API y del portal y se marcó como histórica la auditoría de noviembre. Los snapshots OpenAPI 1.14 a 1.18, intermedios de esta tanda, se conservan porque los informes los citan. Deuda registrada: tres DAGs huérfanos en los metadatos de Airflow (sin archivo, pausados y sin ejecuciones; un corte anterior decidió conservarlos), la normalización de hosts duplicada entre SERCOP y Turismo, y `AGENTS.md`, que aún menciona el piloto de 500 (archivo de ambos componentes).

### CKAN

`prepare_catalog` regeneró y validó contra el API los 19 paquetes privados: misma huella de versión y mismo total de filas por recurso, uno por producto Gold (15 SCVS, 2 INEC, 1 BCE y 1 de referencias). La propuesta definitiva está en [PROPUESTA_CKAN_ADR0009.md](../../PROPUESTA_CKAN_ADR0009.md): CKAN solo como catálogo de metadatos y enlaces, esquema `ckan` en la misma base, publicación idempotente desde el DAG de despliegue Gold, recursos públicos solo con licencia verificada y unos 2,5 GB de imágenes nuevas. El despliegue queda para la revisión conjunta.

### Verificación

484 pruebas aprobadas y 20 omitidas (opt-in); Ruff y formato sin hallazgos en B; `verify_dags.py` aprobado. Sin materialización ni activación de Gold, sin retirar sintéticos, sin tocar A ni contratos compartidos, sin reescribir historial y sin push.

## Cierre técnico · 25 de diciembre de 2026

### Conciliaciones

- **54 «sin elementos» = 53 solo nombre + 1 sin evidencia (expediente 143453).** El agregado `perfiles_sin_elementos` del resumen sectorial suma ambos; `nivel_perfil` los distingue por empresa (`solo_nombre` y `sin_evidencia`).
- **Reclasificadas por evidencia en páginas no conservadas.** 70 verificadas están confirmadas por RUC o razón social hallados en una página interior durante el descubrimiento (legal 50, nosotros 14, contacto 6). La categoría de la página y la fuente quedan en `evidencia_descubrimiento`. De ellas, 42 no muestran el RUC ni la razón social en las páginas capturadas: son las reclasificadas el 24-12.
- **Balances.** El Gold marca **350 balances empresa-año** con `balance_descuadrado` y aplica la alerta a unas 11 medidas de cada uno (activo, pasivo, patrimonio, sus subtotales, capital, efectivo, otros ingresos, impuesto causado): **3.860 medidas**. De los 350, 348 tienen los tres componentes reportados; 2 (48059 en 2016 y 716601 en 2018) tienen activo y patrimonio en `source_discrepancy` y no entran en la variante. La variante explica **276** con patrimonio derivado y quedan **72**: 348 − 72 = 276. El informe anterior decía 268 por un error de suma; la regla de signo perdido suma 37 casos, 34 fuera de 2015.
- **Pruebas omitidas.** De las 20, se ejecutaron 97 pruebas de los grupos seguros (perfiles y proyección en `pg_temp`, disposición pública y esquema con rollback) y la sonda de cancelación Gold, sin escrituras. Siguen omitidas: 3 de disposición de metadatos de Airflow (moverían metadatos vivos), 1 de activación Gold (la restricción prohíbe activar, incluso con rollback) y 2 de transición de modelo, que exigen una base anterior a 0022 y una `TEST_DATABASE_URL` aislada. Las ejecuta la CI en un PostgreSQL efímero (`integracion`).

### Indicadores analíticos en API y portal

API 1.20: la ficha ampliada incluye `indicadores_analiticos`, leídos en caché de los artefactos de `calcular-variantes-financieras` (sin tablas nuevas y sin dependencia del API hacia el ETL). Cada valor declara su estado (oficial, calculado, derivado, inconsistente o no disponible), su fórmula, su versión (`variantes-v1`) y su motivo; las diferencias entre resumen y estado financiero se calculan de las cifras de la propia ficha. El portal los muestra en Finanzas con etiquetas de estado; la alerta de empleo dejó de calcularse en el navegador. Comprobado en Chrome con 30893 (2015): patrimonio publicado 0, derivado −15.828,9, «solo igualdad contable».

### Herramienta de revisión de identidad

`REVISION_IDENTIDAD_20261224.html` es ahora una herramienta interactiva en un solo archivo, sin servidor ni base de datos. Permite buscar por empresa, RUC, expediente o dominio, filtrar pendientes y revisados, abrir el sitio, las páginas, la fuente y las consultas del SRI y la SCVS, y registrar veredicto y observación. Guarda el progreso en el navegador y exporta e importa en el formato del CSV de la muestra, que `evaluar-perfiles --anotaciones` puntúa. La clasificación automática aparece solo después del veredicto. Se comprobó en Chrome que el progreso persiste tras recargar y que la vista previa de la precisión coincide exactamente con el ETL sobre un mismo patrón de prueba (estricta 61,2 %, IC 46,1–76,2; amplia 79,9 %, IC 66,5–93,3). El patrón se aplicó solo en memoria y se borró; no hay anotaciones.

### Licencias y CKAN

Condiciones comprobadas en fuentes oficiales el 25-12-2026: INEC declara CC BY 4.0; el catálogo nacional publica SRI, SERCOP y Turismo con CC BY; la SCVS no declara licencia ni en su portal ni en su paquete del catálogo; el sitio del BCE declara todos los derechos reservados. `prepare_catalog` aplica a cada paquete licencia, `publicable`, atribución y URL de evidencia, con la condición más restrictiva por producto. Hoy solo los 2 paquetes REEM son publicables en abierto. `sync_packages` deja lista la publicación idempotente para cuando se despliegue CKAN.

### Preparación para GitHub

- Sin secretos de `.env` en el árbol; los valores antiguos siguen en el historial ya publicado (rotar antes de desplegar). Únicos binarios versionados: dos fixtures en `etl/seed/`.
- CI: los pasos de los trabajos `api` y `calidad` pasan en local (Ruff, formato, 59 pruebas de API, 5 de Airflow, 488 en total, cobertura del ETL 67 %, CLI); `integracion` y `airflow-fresh-install` requieren el PostgreSQL efímero de GitHub y se ejecutarán al hacer push.
- Instalación: `uv sync --locked --dry-run` sin cambios, Compose válido, una cabeza de Alembic (0035), DAGs verificados. `GUIA_OPERATIVA_B.md` actualizada.
- Normalización de dominios consolidada en `normalize_declared_url` (67 pares RUC-dominio antes y después).
- DAGs huérfanos `observatorio_enterprise`, `observatorio_historical` y `observatorio_identity_verify`: archivos inexistentes, pausados y sin ejecuciones. Retiro preparado (`airflow dags delete <id> -y`) a la espera de autorización.
- Rendimiento ([RENDIMIENTO_API_20261225.json](evidencias/RENDIMIENTO_API_20261225.json)): con 8 lectores, 83,6 solicitudes/s y 0 errores; ficha ampliada mediana 391 ms (p95 442), detalle 9 ms, perfil 4 ms, resumen sectorial 44 ms y listado filtrado 42 ms.

### Nuevas funciones

API 1.21: `/v1/empresas/resumen-territorial` (25 provincias) y `/v1/estado-datos` (corte del directorio, último ejercicio, última carga de perfiles, registros, versión Gold y de los indicadores analíticos). El portal muestra el panorama por provincia y la frescura en el pie.

## Cierre técnico · 25 de diciembre de 2026 (segunda parte)

### Panel TIC con ENESEM 2024

El Tomo I de ENESEM no contiene variables TIC: ninguna de sus 647 columnas trata de internet, comercio electrónico, software o inversión tecnológica. El INEC publica aparte el **módulo TIC**; con tu autorización se descargó `2024_ENESEM_Modulo_de_TIC.zip` (9,5 MB, CC BY 4.0, SHA-256 `a22a4c30…`, registrado en `MANIFEST.csv`).

`etl historico enesem-tic` pasa a formato largo los 20 cuadros oficiales (10 por sector económico y 10 por tamaño), con encabezados de dos o tres niveles: 1.060 registros. Valida la lectura reproduciendo el cuadro 1-A desde los 4.630 registros de microdatos con su factor de expansión, con una diferencia relativa máxima de 9×10⁻¹⁶. El resultado se guarda como artefacto de Plata con fuente, licencia y huella, sin tabla nueva.

API 1.22 publica `GET /v1/contexto/tic` (filtros `cuadro` y `dimension`). El portal muestra el panel «Adopción de TIC en empresas» con indicadores de inversión, acceso y uso de internet, redes, comercio electrónico, software de código abierto, procesos apoyados en TIC, medios de comunicación, personal que usa internet y computadores, e innovación, por sector o por tamaño. Indica que la población son empresas medianas y grandes y que la estadística nunca describe a una empresa. Comprobado en Chrome: el 38 % de las empresas vende por internet (Manufactura 43,2 %, Minería 28,6 %). No hay evolución temporal porque solo se autorizó la edición 2024.

### Vigilancia de fuentes

`etl historico vigilar-fuentes` hace cuatro comprobaciones:
- **Cambios:** detecta archivos nuevos, modificados o eliminados en `crudo/`, y recalcula el SHA-256 solo de los que cambian. La primera ejecución procesó 564 archivos en 9 s.
- **Integridad:** verifica `MANIFEST.csv` y respeta los retiros documentados en su nota.
- **Frescura:** compara cada fuente con su frecuencia real (SCVS, SRI, SERCOP y ProEcuador mensual; BCE y reguladores trimestral; INEC anual), con un margen del 20 %.
- **Calidad:** alerta caídas de más del 5 % en cohorte, sitios o perfiles, y cualquier diferencia entre el CSV y la base.

Escribe `ultimo.json` y una línea por ejecución en `registro.jsonl`, y sale con error si hay alertas críticas. El DAG `observatorio_source_watch` corre a diario a las 06:00, se **creó en pausa** y tiene 2 reintentos. Se probó con `airflow dags test` (éxito). El estado se publica en `/v1/estado-datos` y en el pie del portal. Los DAGs que escriben datos siguen siendo manuales con aprobación: la vigilancia indica qué fuente cambió (`accion_sugerida`) y una persona autoriza el reprocesamiento.

La primera ejecución marcó como faltantes los 4 CSV de REEM eliminados con autorización el 21-12; se anotó su retiro en `MANIFEST.csv`. También marcó la edición SCVS del 11-11-2026, cuyo retiro sí estaba documentado en el manifiesto desde el 09-12. Con la regla que respeta esas notas: 0 alertas.

### Pruebas, seguridad y rendimiento

- **Pruebas omitidas:** se ejecutaron las 3 de disposición de Airflow (esquemas aleatorios en transacción revertida; Airflow siguió con 60 tablas y sin esquemas residuales). Quedan 3 omitidas: la sonda de activación Gold (prohibida) y 2 de transición de modelo, que necesitan una base anterior a 0022 y se ejecutan en la CI.
- **Historial de Git (sin mostrar valores):** los valores en uso de `API_PRIVATE_TOKEN`, `API_CURSOR_SECRET`, `AIRFLOW_JWT_SECRET`, `AIRFLOW_WEB_PASSWORD` y `POSTGRES_PASSWORD` están en commits del remoto; la clave Fernet no. Plan de rotación y consumidores en `GUIA_OPERATIVA_B.md` §14. Ningún archivo del Componente A los usa.
- **Permisos:** solo `postgres` y `rol_asistente` pueden iniciar sesión. `rol_asistente` no lee `perfil_empresa`. Los servicios usan el superusuario, como admite AGENTS.md para el entorno académico local. Endpoints privados: 401 sin token o con token incorrecto y 200 con token.
- **Recursos:** API 85 MiB, Airflow 758 MiB y base 293 MiB de RAM; base de 18 GB (las tablas Gold más grandes son `gold_medida_observada` 5,2 GB y `registro_empresa_fuente` 4,7 GB); datos 12 GB; 15 GiB libres.
- **Consultas lentas:** `/v1/estado-datos` recorría 1,5 millones de registros para un máximo (1,4 s). Se añadió el índice de la migración 0036, y ahora tarda 0,09 s. La comparación sectorial calculaba la ficha completa de cada empresa del sector (0,4–0,7 s). Probar con la vista Gold más simple fue más lento (0,53 s), así que se guarda en caché por versión Gold, ejercicio, sector y división, y las siguientes fichas del grupo tardan entre 20 y 40 ms.

| Lectores | Solicitudes/s | Mediana | p95 | p99 | Errores |
|---|---:|---:|---:|---:|---:|
| 4 | 118,3 | 23 ms | 102 ms | 116 ms | 0 |
| 8 | 168,6 | 40 ms | 117 ms | 133 ms | 0 |
| 16 | 170,5 | 85 ms | 192 ms | 208 ms | 0 |

Antes de las dos correcciones, con 8 lectores: 31,8 solicitudes/s y p99 de 2.264 ms. Detalle por endpoint en [RENDIMIENTO_API_20261225.json](evidencias/RENDIMIENTO_API_20261225.json).

- **DAGs huérfanos:** `observatorio_enterprise`, `observatorio_historical` y `observatorio_identity_verify` no tienen ejecuciones, instancias de tarea ni XCom. Solo dejan metadatos (`dag`, `dag_code`, `dag_tag`, `dag_version`, `serialized_dag`) y 3 entradas de auditoría cada uno. Retiro preparado con `airflow dags delete <id> -y`, a la espera de autorización.

### CKAN

Se añadieron el comando `etl historico publicar-catalogo` (simulación por defecto; en un CKAN vacío crearía los 19 paquetes) y la tarea opcional `publish_catalog` al final de `observatorio_gold_deployment`, inactiva salvo `publish_catalog=true` con `CKAN_API_URL` y `CKAN_API_KEY`. Las decisiones que requieren al Componente A están en `PROPUESTA_CKAN_ADR0009.md` §8.

### Publicación

Propuesta de pull request en [PULL_REQUEST_COMPONENTE_B.md](../../PULL_REQUEST_COMPONENTE_B.md): 70 commits al redactarla (74 con este cierre), solo de Componente B, 4 migraciones aditivas (0033–0036), API 1.13 → 1.22 con cambios aditivos y contratos compartidos intactos. Suite: 501 aprobadas.
