# Matriz de trazabilidad del Componente B: objetivos, productos, historias y evidencia (25-12-2026; actualizada el 26-12-2026, segunda revisión)

Sustituye la evaluación aislada de 12 objetivos operativos (versión anterior de este archivo, en el historial de git). Esos objetivos se conservan en la sección 4 y se vinculan a los objetivos específicos.

## 1. Procedencia de cada requisito

| Fuente | Contenido | Cómo se obtuvo | Verificación |
|---|---|---|---|
| **Plan individual, sección III** | OE1–OE7 (sección 2) | Texto literal que el estudiante proporcionó el 25-12-2026 | El documento no está en el repositorio ni en el equipo: no se pudo cotejar la página ni la versión |
| **Propuesta general (Larco, p. 3)** | Seis o más conjuntos con licencia abierta y metadatos; portal en servidores EPN; API documentada; ETL; modelos de proyección tecnológica; integración con la plataforma y el asistente de A | Texto que el estudiante proporcionó el 25-12-2026 | Igual: documento no disponible |
| **Plan maestro, §34** | 50 historias MB con estado | `PLAN_MAESTRO_OBSERVATORIO_EPN.md` | En el repositorio |
| **Objetivos operativos** | 12 objetivos usados en la evaluación anterior | Elaborados por B a partir del plan maestro | No son objetivos formales |

No se encontró una versión formal posterior de ninguno de los dos documentos. Diferencias entre ellos, sin decidir cuál prevalece:
- la propuesta exige un **umbral cuantitativo** (≥ 6 conjuntos) y **servidores EPN**; el plan individual habla de «conjuntos de datos en formatos abiertos» sin número ni lugar de despliegue;
- la propuesta pide «proyección **tecnológica**»; OE6 pide «análisis de tendencias y proyección **de indicadores**», un alcance más amplio;
- la integración con A figura en la propuesta, pero no en OE1–OE7.

CKAN aparece en OE1 como **alternativa por analizar**, no como requisito de todos los objetivos.

## 2. Matriz por objetivo específico

Los estados de historias son los de §34. Donde no hubo evidencia nueva, se conservan sin cambios. «Usuario» es el estudiante; «A y B», revisión conjunta; «EPN», la institución.

### OE1. Analizar estándares y tecnologías para datos abiertos (CKAN, desarrollo propio o híbrido)

| Campo | Contenido |
|---|---|
| Historias | MB-02 (bloqueada), MB-03 (funcional con reservas), MB-13 (bloqueada), MB-14 (cerrada), MB-15 (bloqueada), MB-16 (bloqueada) |
| Criterio | Comparación documentada de alternativas con criterios y decisión trazable |
| Evidencia en código y documentos | `PROPUESTA_CKAN_ADR0009.md`: propuesta híbrida, CKAN como catálogo y FastAPI como fuente de datos vivos. Borrador histórico de ADR0009 (commit `7851ab4`): CKAN independiente frente a frontend propio. `MB-02/ANALISIS_ALTERNATIVAS_CATALOGO.md`: matriz de criterios. `etl/publicacion/ckan.py`: metadatos, `license_id` y sincronizador |
| Prueba ejecutada | `etl/tests/test_ckan.py` (6) y `validar-catalogo`: 19 de 19 paquetes válidos |
| Resultado | Análisis técnico hecho y componentes independientes del despliegue implementados. Decisión no aprobada |
| Falta | Redactar y aprobar ADR0009 |
| Responsable | A y B |

### OE2. Diseñar el modelo de datos, catálogo, metadatos e indicadores del portal

| Campo | Contenido |
|---|---|
| Historias | MB-03, MB-06, MB-08, MB-14, MB-17, MB-18, MB-19, MB-20, MB-21 |
| Criterio | Modelo versionado, catálogo con metadatos por recurso e indicadores con fórmula documentada |
| Evidencia en código | Alembic 0001–0037; `analytics/models/gold`; `DICCIONARIO_DATOS.md` §1–8; `etl/publicacion/open_data.py` (metadatos DCAT); fórmulas `master-v3-approved` |
| Prueba ejecutada | Alembic con una cabeza (0037); dbt 3 de 3; `test_contract`; `test_coverage` (definiciones de cobertura) |
| Resultado | Cumplido. La conciliación del 25-12 corrigió una etiqueta: 5.090 es el panel común (alguna cifra en los 14 ejercicios), no la historia completa de ventas (4.634) |
| Falta | Licencia de SCVS para abrir el modelo financiero |
| Responsable | Emisor (SCVS) |

### OE3. Implementar procesos ETL para la limpieza, normalización y control de calidad

| Campo | Contenido |
|---|---|
| Historias | MB-07, MB-12, MB-18, MB-19, MB-20, MB-22–MB-24, MB-28, MB-32–MB-39, MB-47 |
| Criterio | Procesos reproducibles, idempotentes, con control de calidad y trazabilidad |
| Evidencia en código | `etl/src/etl` (fuentes, procesamiento, publicación); `vigilar-fuentes` con estructura y propuesta; `publicar-calidad` (8 secciones, incluida `fuentes_contexto`); `conciliar-cobertura`; DAGs con `scope`. Desde el 26-12: ENEMDU TIC 2022–2025 reproducida desde microdatos, ciudades inteligentes (MINTEL), catastros de economía digital (SRI) y solicitudes de propiedad industrial (SENADI), todas con Bronce en MANIFEST y escritura atómica (`MB-50/FUENTES_TRANSFORMACION_DIGITAL_20261226.md`) |
| Prueba ejecutada | Suite ETL; lote INEC por Airflow (artefactos idénticos byte a byte); idempotencia de perfiles; detección del cambio de cuestionario TIC; ENEMDU validada contra el tabulado oficial (120 comparaciones, diferencia máxima 5·10⁻⁷); `dags test` de `digital_services`, `innovation` y `tabulations` con huellas sin cambios |
| Resultado | Cumplido, con reservas operativas. 26-12 (tarde): la contratación tecnológica clasifica 2,83 M de procesos OCDS por CPC de ítem, con evidencia por proceso, control de falsos positivos y muestra para validación humana (sin etiquetar); dos defectos detectados por las pruebas de Airflow corregidos con prueba de regresión |
| Falta | Activar la vigilancia diaria; MB-34 (comparabilidad REEM 2006–2015) |
| Responsable | Usuario (activación); B (MB-34) |

### OE4. Desarrollar el portal para publicar y consultar conjuntos de datos en formatos abiertos

| Campo | Contenido |
|---|---|
| Historias | MB-11, MB-16, MB-46, MB-29, MB-50 |
| Criterio | Portal accesible que publica conjuntos en formatos abiertos con licencia visible |
| Evidencia en código | `portal-datos/index.html` (7 vistas; la vista TIC separa empresas, hogares y personas, gobiernos locales, registros administrativos e innovación, con mapas esquemáticos, series, filtros, procedencia y descargas); `preparar-datos-abiertos` (12 conjuntos con CSV, diccionario y metadatos); `verificar-publicacion` |
| Prueba ejecutada | `test_portal` (2); verificación manual en Chrome, en escritorio y a 390 px |
| Resultado | Implementado en local. Publicación real: **0 conjuntos**; no hay despliegue en servidores EPN. 13 conjuntos y 27 recursos preparados; 8 vistas (nueva «Ecosistema TIC») comprobadas en escritorio y a 390 px sin errores de accesibilidad automáticos |
| Falta | Despliegue EPN; decidir el criterio de conteo de conjuntos; sesiones de usabilidad |
| Responsable | Usuario y EPN; usuarios reales |

### OE5. Diseñar e implementar una API pública documentada para consultar datos e indicadores

| Campo | Contenido |
|---|---|
| Historias | MB-10, MB-45, MB-49 |
| Criterio | API con contrato OpenAPI versionado, validación, límites y separación entre lo público y lo privado |
| Evidencia en código | `api/`; `api/contracts/openapi-v1.30.0.json` (aditivo sobre 1.26: ventas SRI, datos abiertos, hogares y personas, ciudades inteligentes, economía digital, propiedad industrial); `/docs`; `least_privilege_proposal.sql` |
| Prueba ejecutada | 77 pruebas del API (26-12); `test_contract`; prueba opt-in de mínimo privilegio (14 endpoints, conexión única, rollback verificado); contrato consumido por A (sin red y en vivo, P21–P24); `check_deployment.py` 14 de 15 |
| Resultado | Cumplido en local. 26-12 (tarde): API 1.32; la propuesta para operar sin superusuario se validó en transacción revertida; comprobación de despliegue 23 de 24 (falta HTTPS, propio del servidor) |
| Falta | Aplicar mínimo privilegio con credenciales nuevas; rotar secretos; desplegar |
| Responsable | Usuario |

### OE6. Implementar funcionalidades de análisis de tendencias y proyección de indicadores

| Campo | Contenido |
|---|---|
| Historias | MB-45 (tendencias: variación interanual, CAGR, percentil, CR4, HHI) y MB-35 (serie TIC). **La proyección no tenía historia MB asignada** |
| Criterio | Métodos documentados, evaluados sin fuga temporal, con estimaciones separadas de los observados |
| Evidencia en código | `api/repositories/analytics.py`; `etl/procesamiento/tic_projection.py`; `/v1/contexto/tic/proyeccion`; vista TIC |
| Prueba ejecutada | `test_tic_projection.py` (7: cortes, años faltantes, serie constante, ruptura, saturación, datos insuficientes, determinismo); recorrido por el DAG INEC idéntico al local |
| Resultado | Implementado y **exploratorio**: 9 de 13 series proyectables, 5 evaluaciones a un año y 4 a dos. No existe serie oficial de IA ni de ciencia de datos; el registro MINTEL 2021 aporta conocimiento declarado de IA: 193 «sí» de 1.283 respuestas válidas (15,04 %; 1.291 respuestas, sin ponderadores), una sola observación. Tendencias nuevas sin proyección: hogares y personas (ENEMDU 2014–2025 con 2021 ausente), madurez declarada de los GAD (2020, 2022–2025) y solicitudes de propiedad industrial (2011–2021) |
| Falta | Asignar historia; decidir si basta el alcance exploratorio. 26-12 (tarde): evaluación con validación temporal, MAE, RMSE, MASE y MAPE de 18 series frente a modelos base; intervalos empíricos solo donde son defendibles (serie mensual del SRI); 9 series no proyectadas con motivo |
| Responsable | Usuario y tutor |

### OE7. Validar el componente con pruebas y elaborar su documentación técnica y de uso

| Campo | Contenido |
|---|---|
| Historias | MB-04, MB-26, MB-47, MB-50 |
| Criterio | Pruebas automatizadas reproducibles, evaluación con usuarios, precisión medida y documentación |
| Evidencia en código | `etl/tests`, `api/tests`, `infra/airflow/tests`; `GUIA_OPERATIVA_B.md`; `MANUAL_USUARIO.md`; `DICCIONARIO_DATOS.md`; `VALIDACION_FINAL_20261225.md` |
| Prueba ejecutada | Suite local (26-12: 564 aprobadas, 27 opt-in omitidas), dbt 3 de 3, `verify_dags`, opt-in de mínimo privilegio y contrato de A, medición de rendimiento (8 lectores: 187,7 sol./s, p99 117 ms) y prueba de exposición de datos personales |
| Resultado | Validación técnica en local hecha |
| Falta | **Validación humana:** anotar la muestra de identidad (MB-26) y sesiones de usabilidad (MB-50). CI remota (requiere push) |
| Responsable | Usuario |

## 3. Matriz de los productos de la propuesta (Larco, p. 3)

| Producto | Implementado | Ejecutado | Publicado | Validación humana | Evidencia |
|---|---|---|---|---|---|
| ≥ 6 conjuntos con licencia abierta y metadatos | 12 elegibles: 12 productos, 24 recursos, 9 operaciones estadísticas o registros y 5 instituciones (INEC, SRI, SERCOP, MINTEL, SENADI), con CSV, diccionario y metadatos DCAT; descarga local en `/v1/datos-abiertos` | `preparar-datos-abiertos`: 12 de 12 válidos, idempotente; `verificar-publicacion`: 12 conjuntos y 24 recursos con SHA-256 correcto contra el API local | **0** con URL externa | Aprobar el criterio de conteo; despliegue en la EPN (luego `verificar-publicacion --base-url https://…`) y ADR0009 para CKAN | `MB-14/AUDITORIA_CATALOGO_ABIERTO_20261225.md` §8 |
| Portal en servidores EPN | Sí, en local | Chrome en escritorio y 390 px; `check_deployment.py` 14 de 15 | **No desplegado** | Usabilidad (SUS) | `MB-47/RENDIMIENTO_20261225.md` |
| API documentada | Sí (OpenAPI 1.30) | 77 pruebas, contrato, mínimo privilegio | Solo en local | — | `api/contracts/` |
| ETL | Sí | Suite, DAGs, lotes idempotentes | No aplica | — | `VALIDACION_FINAL_20261225.md` |
| Modelos de proyección tecnológica | Sí, exploratorios | Backtest y DAG | Solo en local | Decidir si basta el alcance | `MB-35/PROYECCION_TIC_20261225.json` |
| Integración con la plataforma y el asistente de A | Contrato verificado desde B | Prueba de contrato y en vivo opt-in | — | **Integración en vivo no ejecutable**: A no tiene cliente HTTP; el contrato compartido no está redactado | `MB-49/MINIMO_PRIVILEGIO_20261225.md` §7 |

## 4. Objetivos operativos anteriores y su vínculo

| # | Objetivo operativo (versión anterior) | OE | Producto de la propuesta | Estado actual |
|---|---|---|---|---|
| 1 | Integrar fuentes oficiales en un backend reproducible | OE3, OE2 | ETL | Cumplido |
| 2 | Base financiera histórica de la cohorte | OE2, OE3 | ETL | Cumplido; etiqueta de cobertura corregida |
| 3 | Indicadores sin alterar fórmulas aprobadas | OE2 | API | Cumplido |
| 4 | Perfiles corporativos verificados | OE3, OE4 | — (sin producto directo) | Cumplido con reservas |
| 4b | Precisión de identidad | OE7 | — | Sin determinar (anotación humana) |
| 5 | Analítica empresarial y sectorial | OE6 | Proyección (parcial) | Cumplido |
| 6 | Portal de consulta | OE4 | Portal | Implementado en local; no desplegado |
| 7 | Automatización | OE3 | ETL | Cumplido con reservas |
| 8 | Calidad transparente | OE3, OE7 | ETL | Cumplido |
| 9 | Rendimiento | OE5, OE7 | API, Portal | Cumplido en local |
| 10 | Seguridad y mínimo privilegio | OE5 | API | Propuesta validada; no aplicada |
| 11 | Catálogo de datos abiertos | OE1, OE4 | Conjuntos abiertos | 12 preparados y verificados en local, 0 publicados |
| 12 | Reproducibilidad | OE7 | ETL | Cumplido |

## 5. Elementos sin correspondencia

- **Historias sin objetivo específico directo:** MB-30 (evaluación opcional de IA sobre perfiles), MB-31 (alcance para empresas sin dominio), MB-40–MB-44 (reguladores y fuentes bloqueadas o parciales), MB-48 (copias, restringidas en desarrollo) y MB-25 (derechos de logos). Aportan a OE3 o OE4 de forma indirecta.
- **Requisito sin historia:** la proyección de OE6 y de la propuesta no tenía historia MB.
- **Requisito de la propuesta sin objetivo específico:** la integración con A.

## 6. Qué puede mostrarse al tribunal y qué no

**Puede mostrarse, ejecutado en local con evidencia:**
- el recorrido desde la fuente INEC hasta el gráfico;
- la conciliación de cobertura;
- la proyección exploratoria con su backtest;
- las 7 vistas del portal;
- el OpenAPI 1.30;
- la ENEMDU TIC reproducida desde microdatos y validada contra el tabulado oficial;
- la verificación de que los datos personales del recurso MINTEL no llegan a ninguna superficie pública;
- la prueba de mínimo privilegio con rollback;
- la vigilancia que detecta el cambio de cuestionario;
- las pruebas automatizadas.

**No puede presentarse como hecho:**
- conjuntos publicados (0);
- despliegue en servidores EPN;
- integración en vivo con A;
- precisión de identidad;
- resultados de usabilidad;
- CI remota;
- aplicación de mínimo privilegio;
- rotación de secretos.

El total de historias cerradas o de pruebas aprobadas no equivale al cierre de la tesis.


## 7. Reevaluación del 26-12-2026 (tarde)

| Objetivo | Estado | Evidencia nueva | Qué falta de verdad |
|---|---|---|---|
| OE1 Estándares y alternativas | Análisis hecho; decisión pendiente | Catálogo DCAT verificable (`verificar-publicacion --dcat`) | ADR0009 (A y B) |
| OE2 Modelo, catálogo e indicadores | Cumplido | Indicadores nuevos con definición explícita: especialistas TIC (CIUO-08), contratación TIC (CPC), ecosistema con denominadores REEM | Licencia SCVS para abrir el modelo financiero |
| OE3 ETL y calidad | Cumplido con reservas | 2,83 M procesos con ítems; controles cruzados SERCOP CSV/JSON y REEM/SRI; empleo atípico; causa documentada del salto del REEM (RIMPE) | Activar la vigilancia; validar la muestra de 358 procesos |
| OE4 Portal y formatos abiertos | Implementado en local | 8 vistas; 13 conjuntos | Despliegue EPN; sesiones de usabilidad |
| OE5 API documentada | Cumplido en local | 1.32; mínimo privilegio y operación sin superusuario validados en transacción | Aplicar las propuestas con credenciales nuevas; HTTPS |
| OE6 Tendencias y proyección | Implementado y exploratorio | 18 series evaluadas con validación temporal; series no proyectadas con su motivo | Decidir el alcance con el tutor |
| OE7 Validación y documentación | Validación técnica hecha | 599 pruebas con las opt-in seguras; Airflow, dbt, rendimiento, 390 px | Validación humana (identidad, usabilidad, muestra de contratación) y CI remota |

**Productos de la propuesta (Larco, p. 3).** Sin cambios de fondo: todo está implementado y ejecutado en local. **No hay conjuntos publicados ni despliegue en la EPN.** La integración con A sigue sin probarse en vivo.

**Qué aporta valor científico y qué es accesorio:**
- **Aporte metodológico verificable:**
  1. reproducción de tabulados oficiales desde microdatos con error estándar (ENESEM y ENEMDU);
  2. especialistas TIC desde la ocupación (no se encontró una publicación oficial equivalente);
  3. clasificación de la contratación pública tecnológica por CPC de ítem con muestra de validación;
  4. identificación de una regularidad numérica en los contratos atípicos del SERCOP (645 de 783 son iguales a la adjudicación por la cantidad), pendiente de confirmación documental;
  5. evaluación de pronósticos con validación temporal frente a modelos base;
  6. trazabilidad de Bronce a portal con huellas.
- **Accesorio:** los catastros del SRI (presencia, no volumen), la madurez declarada de los GAD (baja respuesta) y las solicitudes al SENADI (sin datos posteriores a 2021).

## 8. Contraste con plataformas ecuatorianas (verificado el 26-12-2026)

| Plataforma | Qué ofrece (según su fuente) | Qué no ofrece | Evidencia |
|---|---|---|---|
| Ranking de la SCVS (Portal de Información) | Ingresos, activos y patrimonio por compañía; 149.165 compañías con estados financieros 2025 (corte preliminar) | Indicadores de transformación digital, contratación, hogares; series armonizadas con procedencia | Prensa sobre el ranking 2025 (El Comercio, Vistazo) |
| CCQ Analytics (Cámara de Comercio de Quito) | Visor de ventas locales por cantón y sector; boletín mensual (contraste en `MB-37` §11–12) | Metodología publicada completa; separación empresa/persona reproducible con datos abiertos; descarga abierta | Visor consultado el 25-12; boletín de septiembre de 2025 |
| INEC, Ecuador en cifras | Tabulados oficiales (REEM, ENESEM TIC, ENEMDU TIC) y microdatos | Integración entre operaciones, contratación pública, empleo TIC desde la ocupación, API | Páginas oficiales de cada operación |
| SERCOP, datos abiertos OCDS | Paquetes por año y búsqueda de procesos | Clasificación tecnológica, control de montos atípicos | Portal de datos abiertos del SERCOP |
| PNUD, Evaluación del Panorama de IA (AILA, 2025) | Diagnóstico cualitativo de la preparación del gobierno para la IA, entregado a MINTEL | Series de datos ni indicadores de adopción empresarial | Página del PNUD Ecuador e informe en PDF |
| MINTEL | Agenda de Transformación Digital 2022–2025 con un pilar de monitoreo | No se encontró un tablero público de indicadores | Búsqueda del 26-12; documento de la agenda |

**Diferenciadores que pueden defenderse con evidencia:**
1. Une 9 operaciones y registros de 5 instituciones con licencia y procedencia por dato.
2. Clasifica por CPC la contratación pública tecnológica, con verificación de los montos atípicos.
3. Estima especialistas TIC desde microdatos, con error estándar.
4. Hace visibles los problemas de calidad de las fuentes, incluidos errores de publicación del INEC, SERCOP y MINTEL.
5. Publica pronósticos validados que declaran cuándo no superan al modelo base.
6. Tiene catálogo DCAT y verificación por huella.

Ninguna de las plataformas revisadas ofrece estos puntos de forma conjunta según su documentación pública. La comparación se limita a lo que esas plataformas documentan públicamente; no se evaluaron funciones privadas o de pago.


## 9. Revisión crítica de afirmaciones (26-12-2026, tercera revisión)

| Afirmación anterior | Problema | Formulación corregida |
|---|---|---|
| «645 de 783 contratos atípicos: registro erróneo verificado» | Una igualdad numérica no demuestra un error de origen | Igualdad numérica consistente con un error de registro; requiere el contrato firmado o la respuesta del SERCOP. Los montos se siguen excluyendo como atípicos |
| «No existen datos abiertos oficiales de IA, ciberseguridad ni titulados TIC» | Una búsqueda infructuosa no prueba la inexistencia | No se encontraron en las búsquedas del 26-12-2026 (catálogo nacional, buscadores, sitios institucionales); pueden existir por solicitud o fuera de esos canales |
| «Indicador que el INEC no publica» (especialistas TIC) | No se revisó todo lo publicado por el INEC | No se encontró una publicación oficial equivalente |
| «El REEM sube 42 % porque incorpora el RIMPE» y «su serie de empresas no es comparable» | La metodología documenta la incorporación, pero el INEC declara la serie comparable en 2012–2025; la proporción exacta que explica el RIMPE no está cuantificada | El salto de 2022 coincide con la incorporación del RIMPE a la población objetivo; la variación del número de empresas 2021–2022 no debe leerse como crecimiento (`MB-34/COMPARABILIDAD_REEM_2006_2025.md`) |
| «Ninguna encuesta pregunta por IA» | Se verificó para la ENESEM TIC y, ahora, en los diccionarios de la ENEMDU TIC 2022–2025 (ninguna variable menciona IA) | Se mantiene, acotado a esas ediciones |
| «Las mujeres especialistas TIC ganan 8 % más» (agrupado) | La diferencia no es significativa (z = 1,19) | Sin diferencia significativa; la brecha por año no es publicable |
| «Una mediana de ROA igual a 0 es un dato real» | La fuente publica utilidad neta 0 para el 96 % de la cohorte en 2014, y en 2015–2019 para empresas con resultado del ejercicio negativo | Corregida en el portal. La ficha marca cada ejercicio afectado |
| «71–83 % de permanencia» en cualquier periodo | Los rankings 2012–2017 casi no tienen salidas | Se mide solo desde 2018 y se declara |

## 10. Evaluación final del 26-12-2026 (cierre): objetivos, dimensiones y comunicación

### Objetivos específicos

| Objetivo | Estado | Evidencia nueva | Qué falta de verdad |
|---|---|---|---|
| OE1 Estándares y alternativas | Análisis hecho; decisión pendiente | DCAT-AP, mapeo y validación CKAN de 16 paquetes; especificación HTTP para A | ADR0009 y revisión del contrato con A |
| OE2 Modelo, catálogo e indicadores | Cumplido | Indicadores con definición internacional explícita: alto crecimiento Eurostat–OCDE, tamaño COPCI, índices OCDE/JRC, CIUO-08 y Manual de Oslo (ACTI) | Licencia SCVS para abrir el modelo financiero |
| OE3 ETL y calidad | Cumplido con reservas | Tres problemas de fuente detectados y tratados: utilidad neta en 0, rankings 2012–2017 sin salidas y comparabilidad del REEM. Vigilancia remota de ediciones nuevas | Activar la vigilancia; anotar las muestras |
| OE4 Portal y formatos abiertos | Implementado en local | 9 vistas, hallazgos, boletín y reintento por sección; 16 conjuntos verificados por huella | Despliegue EPN; sesiones de usabilidad |
| OE5 API documentada | Cumplido en local | 1.38; 31 de las 42 rutas públicas (las que no tienen parámetros de ruta abiertos) recorridas contra la base real en una prueba opt-in; contrato de A verificado desde B | HTTPS; aplicar el mínimo privilegio |
| OE6 Tendencias y proyección | Implementado y exploratorio | Diagnóstico de residuos; proyección TIC unificada; inteligencia empresarial descriptiva con control de sesgos | Decidir el alcance con el tutor |
| OE7 Validación y documentación | Validación técnica hecha | 625 pruebas con las opt-in seguras; DAG verificados; 9 vistas sin desplazamiento horizontal; copia lógica medida | Validación humana y CI remota |

### Cuatro dimensiones, evaluadas por separado

- **Inteligencia artificial. Débil como medición y fuerte como honestidad metodológica.**
  - Ninguna encuesta oficial mide la adopción de IA en empresas. Se verificó en la ENESEM TIC y en la ENEMDU TIC 2022–2025.
  - El Observatorio mide lo que sí existe, sin combinarlo: conocimiento declarado, investigación (OpenAlex con dos definiciones) e inversión pública tipificada.
  - En la defensa no debe afirmarse un nivel de adopción de IA.
- **Ciencia de datos. Es la dimensión más sólida.** Incluye:
  - estimadores de diseño con intervalos y regla de publicación;
  - validación temporal frente a modelos base, con diagnóstico de residuos;
  - índices con análisis de sensibilidad;
  - control explícito de la supervivencia y la selección;
  - detección de artefactos de la fuente.
  - El límite es que todo es descriptivo o predictivo: no hay identificación causal, y así se declara.
- **Transformación digital. Cobertura amplia y poco profunda en el tiempo.**
  - Abarca empresas (ENESEM 2016–2024 y ACTI 2012–2014), hogares (ENEMDU 2022–2025), gobiernos locales, gobierno digital (una sola instantánea), economía digital y talento.
  - Faltan series largas comparables de adopción empresarial y la evolución de los trámites.
- **Comunicación. Era la dimensión más débil y ahora es aceptable.**
  - Antes, el portal mostraba datos, pero no decía qué significan.
  - Ahora presenta diez hallazgos calculados desde los datos. Cada uno lleva su advertencia, su fuente y un enlace a la vista, y hay un boletín descargable.
  - Las notas metodológicas se reescribieron en lenguaje llano cuando una cifra podía malinterpretarse (utilidad neta, REEM, permanencia).
  - Falta comprobar con usuarios reales que los hallazgos se entienden (MB-50). Hasta entonces, la comunicación está implementada, pero no evaluada.

### Diferenciadores añadidos en esta fase

Se suman a los seis del §8, con la misma salvedad: la comparación solo considera lo que las otras plataformas documentan públicamente.

1. Cuantifica el sesgo de selección de su propia cohorte frente a la población anual del ranking SCVS. Las plataformas revisadas no lo hacen.
2. Advierte, por empresa y por año, cuándo un indicador oficial se calcula sobre un valor de la fuente que no describe la realidad.
3. Publica sus hallazgos con advertencias que se generan junto con la cifra.

## 11. Fase de datos del 27-12-2026: aporte de cada fuente nueva y estado de los objetivos

### Aporte de cada fuente a la tesis

| Fuente nueva o ampliada | Volumen real | Objetivos a los que aporta | Qué permite que antes no era posible |
|---|---|---|---|
| Common Crawl (grafo de dominios .ec) | 19.316 dominios; 1.443 empresas con candidato | OE3 | +424 sitios verificados (de 1.271 a 1.699) sin bajar la exigencia de identidad |
| Sitios verificados: extracción profunda | 1.700 empresas con capturas | OE2, OE4 | Redes oficiales, certificaciones, fundación y cobertura con procedencia por campo |
| PDF públicos de los sitios (MB-25) | Ver §38 del plan maestro | OE2, OE3, OE4 | Hechos documentales con página y huella, sin almacenar documentos |
| Presencia tecnológica (experimental) | 1.699 sitios verificados como base | OE6 y dimensión de IA | Primer indicador por empresa de quién ofrece, declara usar o menciona IA, datos, nube o ciberseguridad (no es adopción comprobada) |
| SENAE, régimen general y simplificado | 21,2 M líneas, 6,7 GB leídos en flujo | OE3, OE5, OE6 | Comercio exterior de bienes TIC desde 2013 y crecimiento del comercio transfronterizo por courier |
| SENESCYT, oferta académica | 20.045 carreras; 583 TIC vigentes | Dimensión de talento | Formación TIC por nivel, modalidad, provincia y subárea (licencia no comercial) |
| Catálogo: Parquet, JSON y vista previa | 103 archivos verificados por huella | OE1, OE4 | Formatos analíticos y comprobación independiente con `curl` y `sha256sum` |

### Estado de los objetivos tras esta fase

- **OE1.** Sin cambios de fondo: CKAN y DCAT incluyen todos los formatos y la decisión del ADR0009 sigue siendo conjunta.
- **OE2.** Cumplido y ampliado: el modelo admite documentos (`documento_web`) y atributos con procedencia mediante una migración aditiva.
- **OE3.** Cumplido con reservas.
  - Se procesaron en flujo más de 21 M de registros aduaneros sin guardarlos.
  - Se detectó y corrigió una sobrestimación por regímenes no comparables.
  - El inventario cuantifica Bronce, Plata y PostgreSQL.
- **OE4.** Implementado en local: 17 productos, 38 recursos CSV y 65 formatos derivados. Sigue sin publicación externa porque no hay servidor.
- **OE5.** Cumplido en local: API 1.40 con filtros nuevos, cobertura, presencia tecnológica, comercio exterior y oferta académica, con contrato compatible hacia atrás.
- **OE6.** Ampliado con series de comercio exterior y presencia tecnológica, ambas descriptivas.
- **OE7.** 633 pruebas con las opt-in seguras; 103 archivos verificados con un cliente independiente; rendimiento sin degradación relevante (p99 global de 115 ms con 8 lectores).

**Límite para la defensa.** La presencia tecnológica y los hechos extraídos de PDF no tienen todavía validación humana: se presentan como evidencia automática con su fragmento, no como medición validada.
