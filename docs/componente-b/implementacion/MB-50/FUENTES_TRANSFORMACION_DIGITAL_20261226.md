# Fuentes de transformación digital integradas (26-12-2026)

Evidencia de las fuentes oficiales incorporadas el 26-12-2026 para medir la transformación digital más allá de las empresas. Todo se ejecutó en local, sin publicar nada en servicios externos y sin tocar el Gold activo (`cff67994…`, release 1).

## 1. Qué mide cada fuente y sobre qué unidad

| Fuente | Unidad | Institución y licencia | Cobertura | Comando | Endpoint | Conjunto abierto |
|---|---|---|---|---|---|---|
| ENEMDU, módulo TIC | Hogares y personas | INEC, CC BY 4.0 | 2022–2025 desde microdatos; 2014–2020 publicados (sin 2021) | `enemdu-tic` | `/v1/contexto/tic/hogares-personas` | `inec-enemdu-tic-hogares-personas` |
| Madurez de ciudades inteligentes (NMCIS) | GAD municipales (221 cantones) | MINTEL, CC BY 4.0 | 2020, 2022–2025 | `mintel-nmcis` | `/v1/contexto/tic/ciudades-inteligentes` | `mintel-ciudades-inteligentes` |
| Catastros de economía digital | Prestadores y sociedades registrados | SRI, CC BY 4.0 (fichas PM-16, PM-11 y PM-10) | Corte de diciembre de 2026 | `sri-economia-digital` | `/v1/contexto/economia-digital` | `sri-catastros-economia-digital` |
| Solicitudes de propiedad industrial | Solicitudes presentadas | SENADI, CC BY 4.0 (ficha PM) | 2011–2021 (2021 hasta septiembre) | `senadi-patentes` | `/v1/contexto/innovacion/patentes` | `senadi-solicitudes-propiedad-industrial` |
| Registro de habilidades digitales (ya integrado) | Respuestas voluntarias | MINTEL, CC BY 4.0 | Agosto–octubre de 2021 | `mintel-enhd` | `/v1/contexto/tic/habilidades-digitales` | `mintel-habilidades-digitales-2021` |

El portal (vista TIC) rotula cada panel con su unidad: empresas (ENESEM), hogares y personas (ENEMDU), gobiernos locales (NMCIS), registros administrativos (SRI y SENADI) y registro voluntario (MINTEL 2021). Ningún panel atribuye datos de hogares o municipios a empresas.

Todos los comandos registran su Bronce en `crudo/MANIFEST.csv`, escriben Plata de forma atómica y son idempotentes. La misma huella se obtuvo en local y por Airflow (`observatorio_bce_context`, scopes `digital_services` e `innovation`, e `observatorio_inec_context`, scope `tabulations`).

## 2. ENEMDU TIC: hogares y personas

**Método.** Reproduce la sintaxis oficial del INEC «Indicadores de TICs y uso de internet», que es idéntica en 2022–2025. Usa un estimador de razón ponderado con `fexp`. El error estándar se calcula por linealización de Taylor, con estratos (`estrato`), conglomerados (`upm`) y reemplazo. Los indicadores de hogar se calculan sobre el jefe de hogar (`p04 = 1`), unido a vivienda.

**Validación.** Se hicieron 120 comparaciones contra la hoja «2. Porcentaje» del tabulado oficial, con una diferencia máxima de 4,98·10⁻⁷.

**Muestras.**

| Año | Personas | Hogares |
|---|---:|---:|
| 2022 | 30.210 | 8.937 |
| 2023 | 28.245 | 8.616 |
| 2024 | 28.696 | 8.931 |
| 2025 | 27.509 | 8.607 |

| Indicador (nacional · urbana · rural) | 2022 | 2025 |
|---|---|---|
| Hogares con acceso a internet | 60,4 · 70,1 · 38,0 % | 71,3 · 76,6 · 58,7 % |
| Personas que usan internet (5 años o más) | 69,7 · 78,5 · 50,5 % | 80,1 · 85,3 · 68,5 % |
| Personas con teléfono inteligente | 52,2 · 60,2 · 34,8 % | 59,3 · 64,3 · 48,3 % |
| Personas con celular activado | 58,8 · 65,1 · 45,2 % | 61,9 · 66,3 · 52,3 % |
| Hogares con computadora | 40,4 · 49,6 · 19,3 % | 32,7 · 39,6 · 16,2 % |
| Analfabetismo digital (15 a 49 años) | 8,2 · 3,6 · 19,0 % | 2,1 · 0,8 · 5,6 % |

**Hallazgos sobre la fuente**, comprobados y conservados tal como se publican:
- **2023, unión de archivos.** El INEC publicó el `id_hogar` de vivienda en notación científica, con pérdida de precisión. La unión se hace por la clave compuesta ciudad, conglomerado, panel, vivienda y hogar, y la validación coincide.
- **2025, población publicada.** La hoja «1. Población» de 2025 repite valores de 2024 en equipamiento por área y sexo: hay 4 celdas con diferencias de −4,2 % a +8,6 % frente a los microdatos.
- **Equipamiento 2022–2023.** El equipamiento baja de 40,4 % a 33,1 % sin explicación en los documentos revisados.
- **Precisión provincial.** 189 estimaciones provinciales tienen un coeficiente de variación mayor que 15 %. Se marcan con precisión baja y el mapa las muestra con borde discontinuo.

**Límites.**
- No hay edición 2021.
- La serie 2014–2020 son valores publicados que aquí no se reproducen.
- No se proyecta.

## 3. Ciudades inteligentes (MINTEL): gobiernos locales

**Método.**
- **Encuesta.** Cada GAD responde sí o no a preguntas del modelo UIT-T Y.4904. El código de cada pregunta indica la dimensión: E estrategia, I infraestructura TIC, D datos, S servicios y aplicaciones, V evaluación. El dígito tras la letra es el nivel, de 1 a 5.
- **Asignación de columnas.** Se asignan por posición con el diccionario de la misma edición, cuyo orden coincide con el archivo. Esto es necesario porque 2023–2024 publican la pregunta en el encabezado en lugar del código.
- **Respuestas faltantes.** Las vacías, N/D y #N/A se cuentan aparte, no como «no».

| Edición | GAD que responden (de 221) | Preguntas | Tasa de respuesta | «Sí» nivel 1 | «Sí» nivel 5 |
|---|---:|---:|---:|---:|---:|
| 2020 | 74 | 39 | 33,5 % | 29,9 % | 32,9 % |
| 2022 | 60 | 39 | 27,2 % | 30,5 % | 31,1 % |
| 2023 | 36 | 46 | 16,3 % | 19,7 % | 22,5 % |
| 2024 | 40 | 46 | 18,1 % | 33,8 % | 29,0 % |
| 2025 | 73 | 46 | 33,0 % | 27,8 % | 27,1 % |

**Porcentaje cantonal de hogares con internet** (indicador Y.4903 EC: ICT: ICT: 1C). Está informado para los 221 cantones en cada edición, pero el diccionario no documenta su fuente.
- **2020: excluido.** 43 de 218 cantones cambian más de 30 puntos frente a 2022, con valores no plausibles: Guayaquil 5,3 %, Quito 17,1 %, Girón 61,4 %. Desde 2022 la mediana del cambio interanual es de 2,5 a 4,0 puntos.
- **Contraste con la ENEMDU.** La mediana cantonal queda 25 a 35 puntos por debajo de la ENEMDU provincial, con correlaciones entre provincias de 0,24, 0,42, 0,36 y 0,24 en 2022–2025. En las capitales provinciales los valores son parecidos: Quito 91,4 % frente a 84,7 % de Pichincha en 2025.
- **Hipótesis no verificada:** el indicador podría medir conexiones fijas. No sustituye a la ENEMDU.

**Límites.**
- Son respuestas declaradas sin verificación publicada.
- Las proporciones describen a quienes responden, no a todos los cantones.
- El cuestionario pasa de 39 a 46 preguntas en 2023.
- MINTEL no publica un nivel alcanzado por cantón y aquí no se calcula.

## 4. Catastros de economía digital (SRI)

- **Prestadores de servicios digitales del exterior.**
  - 1.464 entradas, agrupadas en 1.071 nombres tras normalizar grafías («NETFLIX», «Netflix», «NEtflix»).
  - 5 están registrados en el SRI y 22 son domiciliados o tienen establecimiento permanente.
  - **Categorías:** clasificación propia por palabras clave al inicio de palabra. Las reglas están publicadas en el artefacto. Una revisión manual de 60 entradas al azar dio 3 errores claros y 2 casos ambiguos.
  - Mayores grupos: software, nube y seguridad (364 nombres), audiovisual y música (150) y transporte, viajes y movilidad (90).
- **Mercados en línea:** 24 sociedades calificadas entre 2022 y 2026. Dos RUC figuran con dos razones sociales distintas (por ejemplo, KATUK y DELIVERY HERO); se conservan tal como se publican.
- **Agregadores de pago:** 12 sociedades entre 2022 y 2025.
- **Personas naturales:** el comando rechaza cualquier RUC de persona natural (tercer dígito menor que 6). No se encontró ninguno.
- **Límite:** son registros de retención del IVA. No miden ventas, usuarios ni comercio electrónico.

## 5. Propiedad industrial (SENADI)

- **Volumen y unidad.** 7.154 solicitudes en 2011–2021 (2021 hasta el 30 de septiembre), una fila por solicitud, sin solicitantes. 1.597 son de titulares de Ecuador.
- **Sector tecnológico.** Las variantes de escritura se unifican (por ejemplo, «FARMACEÚTICO» y «FARMACEUTICA»). El sector falta en 2017 y 2018, y en los diseños industriales.
- **Anomalía, conservada.** En 2018 las solicitudes de residentes casi triplican las de los demás años (324 frente a 102–169) por los diseños industriales (246), sin explicación en la ficha.
- **Ficha duplicada.** La ficha de junio de 2022 repite el mismo archivo sin licencia declarada y no se usa.
- **Límite:** cuenta solicitudes, no concesiones ni innovación efectiva.

## 6. Conocimiento declarado de inteligencia artificial (MINTEL, 2021)

| Elemento | Valor |
|---|---|
| Pregunta | «¿Conoce las oportunidades que el IA (Inteligencia artificial) puede aportar en su trabajo y empresa?» |
| Numerador | 193 respuestas «Si» |
| Denominador | 1.283 respuestas válidas («Si» o «No»), de 1.291 respuestas (8 en blanco) |
| Resultado | **15,04 %** |
| Población | Quienes respondieron un registro voluntario en línea entre el 13-08-2021 y el 14-10-2021: microempresarios, ciudadanos, artesanos, pymes, EPS, gobierno y grandes empresas. Sin marco muestral ni ponderadores |
| Por tipo | Microempresarios 16,58 % (95 de 573); ciudadanos 12,15 % (52 de 428); pymes 21,92 % (16 de 73); artesanos 13,23 % (25 de 189) |
| Suprimidos | Grandes empresas (4), gobierno (8) y EPS (16), por tener menos de 20 respuestas. Juntos suman 28 respuestas con 5 «sí»; el total no permite deducir ningún grupo por separado |
| Limitaciones | Una sola recolección. Mide conocimiento declarado, no adopción. No representa a empresas ni hogares del país. No se compara entre años ni se proyecta |

Fuente: `plata/historico/mintel/enhd/2021.json`, calculado desde el CSV de 2021 sin columnas personales.

## 7. Datos personales detectados y su protección

- **Archivo.** El recurso «MINTEL_ENHD_2023 - DA.xlsx» del catálogo nacional repite las 1.291 respuestas de 2021 con cédula, nombre, correo, teléfono y RUC; sus metadatos declaran «Anonimización: No».
- **Tratamiento en el observatorio.**
  - Se conserva en Bronce (`crudo/mintel/enhd/`, fuera del repositorio).
  - Está registrado en MANIFEST con la advertencia.
  - No se procesa: `mintel-enhd` rechaza cualquier archivo con columnas personales.
- **Verificación automática** (`etl/tests/test_personal_data_exposure.py`).
  - Los correos, documentos, teléfonos y nombres del archivo se leen solo en memoria, sin imprimirlos.
  - Se buscan en 67 archivos públicos (1 HTML, 31 CSV y 35 JSON): el portal, todos los CSV y metadatos de datos abiertos, los artefactos JSON que sirve el API, el tablero de calidad y la vigilancia.
  - **Resultado: 0 coincidencias.** Tres coincidencias iniciales de teléfono eran fragmentos de decimales y la expresión se corrigió.
  - Una segunda prueba confirma que ningún endpoint, lector, DAG ni modelo dbt nombra el archivo.
- **Pendiente.** Decidir si se borra la copia local (decisión del estudiante) y si se envía el aviso a MINTEL (borrador en `MB-37/BORRADOR_CONSULTAS_20261226.md` §3; no enviado).

## 8. Fuentes evaluadas y no integradas

| Fuente | Resultado de la verificación (26-12-2026) | Decisión |
|---|---|---|
| ARCOTEL, 9 conjuntos del catálogo nacional (cuentas de internet, líneas activas, TV pagada…) | Licencia Creative Commons No Comercial en todos. El CSV de cuentas de internet usa coma decimal y coma como separador sin comillas (filas de 4 a 6 campos ambiguos) y termina en junio de 2022 | No se integra: licencia no abierta y datos ambiguos (`MB-40`) |
| gob.ec, trámites e instituciones (MINTEL, CC BY) | API JSON viva, paginada, con respuestas truncadas (45 objetos completos en la primera página) e instituciones sin respuesta en 60 s. Incluye correos y teléfonos de contacto. Tiene campos útiles (`tramite_enlinea_url`, `tramite_enlinea_completo`) | Viable con una extracción paginada controlada que descarte los contactos. Pendiente |
| INEC, «tics» (ENESEM TIC 2019) | Edición ya incluida en la serie ENESEM TIC 2016–2024 | Sin acción |
| SENADI, ficha de junio de 2022 | Mismo archivo que la ficha CC BY, sin licencia declarada | Se usa solo la ficha con licencia |
| SENESCYT, becas y docentes | CC No Comercial y sin relación directa con TIC | No se integra |
| Inteligencia artificial, ciencia de datos, ciberseguridad, profesionales TIC, conectividad por cantón (ARCOTEL abierto) | Las búsquedas del catálogo nacional del 26-12-2026 no devuelven conjuntos oficiales | Se documenta que no se encontraron (no prueba que no existan). ACTI (SENESCYT/INEC) tampoco aparece |

## 9. Reproducción

```bash
uv run --no-sync etl historico enemdu-tic
uv run --no-sync etl historico mintel-nmcis
uv run --no-sync etl historico sri-economia-digital
uv run --no-sync etl historico senadi-patentes
uv run --no-sync etl historico preparar-datos-abiertos
uv run --no-sync etl historico publicar-calidad
uv run --no-sync pytest etl/tests/test_enemdu_tic.py etl/tests/test_mintel_nmcis.py \
  etl/tests/test_sri_digital_registries.py etl/tests/test_senadi_patents.py \
  etl/tests/test_personal_data_exposure.py api/tests/test_context_sources.py
```

Por Airflow (aprobación explícita): `observatorio_bce_context` con `scope=digital_services` o `scope=innovation`, y `observatorio_inec_context` con `scope=tabulations`.

## 10. Actualización del 26-12-2026 (tarde): fuentes fuera del catálogo y gobierno digital

**Trámites de gob.ec (MINTEL, CC BY), integrados.**
- **Descarga.** Instantánea controlada de la API pública (`registrar-gobec`): 9.397 trámites y 557 instituciones en 40 páginas, con 28 minutos de descarga y pausa de 2 s. `robots.txt` no restringe `/api/`.
- **Minimización.** Se descartan los contactos y el HTML largo, del que solo se conservan los conteos de requisitos y pasos.
- **Comparación.** Cada instantánea fechada se compara con la anterior (altas, bajas, modificaciones). La API no publica fecha de creación.

**Resultado.**
- 46,2 % de los trámites enlazan a un servicio en línea y 16,1 % se marcan como completos en línea.
- Por tipo de institución: Ejecutiva 73,6 %, Municipal 25,8 % y Provincial 13,1 % con enlace.
- 213 de 223 instituciones municipales quedan asociadas a su cantón (115 cantones con trámites).
- Comando `gobierno-digital`; endpoint `/v1/contexto/gobierno-digital`; conjunto `gobec-tramites-digitales`.

**Especialistas TIC en el empleo (INEC, ENEMDU), integrados.** Ocupación CIUO-08 de las personas ocupadas, en la definición de Eurostat y la OCDE: 0,79 % del empleo en 2025 (65.248 personas, IC 95 % de 0,48 a 1,09 %) y 14,9 % de mujeres. La precisión es baja (`MB-45/ANALITICA_TECNOLOGICA_20261226.md` §3).

**Contratación pública tecnológica (SERCOP, OCDS JSON), integrada.** Incluye las subcategorías de IA, analítica, ciberseguridad y nube (`MB-45` §1).

**Búsqueda fuera del catálogo nacional (26-12-2026).**

| Institución o tema | Resultado | Decisión |
|---|---|---|
| SENESCYT: matrícula, titulados y oferta académica por campo TIC | La oferta académica de IES está en el catálogo con licencia CC No Comercial. Los visualizadores del SIAU no documentan descarga abierta. Hay un trámite de solicitud de información estadística | No se integra: licencia no abierta. Solicitarla es una decisión del estudiante |
| CACES, universidades | No se encontraron conjuntos abiertos de investigación o carreras TIC con licencia | Sin acción |
| EcuCERT y ARCOTEL (ciberseguridad) | Sin informe estadístico anual ni datos descargables; solo boletines y cifras citadas en prensa | Se documenta la ausencia |
| Inteligencia artificial | PNUD, Evaluación del Panorama de IA (AILA, mayo de 2025): diagnóstico cualitativo de la preparación del gobierno, sin serie de datos. El ILIA 2025 (índice regional de terceros) no es una fuente oficial ecuatoriana | Referencias de contexto; no hay dato oficial integrable. Los indicadores de IA del observatorio son la contratación con mención de IA (SERCOP) y el conocimiento declarado (MINTEL 2021) |
| INEC, ACTI | No figura en el catálogo ni en las páginas revisadas | Sin acción |
| Investigación científica | INIAP, INABIO y otros institutos publican sus propias publicaciones (CC BY), sin relación con TIC ni un registro nacional | No se integra |
