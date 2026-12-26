# Matriz de trazabilidad del Componente B: objetivos, productos, historias y evidencia (25-12-2026)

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
| Evidencia en código | `etl/src/etl` (fuentes, procesamiento, publicación); `vigilar-fuentes` con estructura y propuesta; `publicar-calidad`; `conciliar-cobertura`; DAGs con `scope` |
| Prueba ejecutada | Suite ETL; lote INEC por Airflow (artefactos idénticos byte a byte); idempotencia de perfiles; detección del cambio de cuestionario TIC |
| Resultado | Cumplido, con reservas operativas |
| Falta | Activar la vigilancia diaria; MB-34 (comparabilidad REEM 2006–2015) |
| Responsable | Usuario (activación); B (MB-34) |

### OE4. Desarrollar el portal para publicar y consultar conjuntos de datos en formatos abiertos

| Campo | Contenido |
|---|---|
| Historias | MB-11, MB-16, MB-46, MB-29, MB-50 |
| Criterio | Portal accesible que publica conjuntos en formatos abiertos con licencia visible |
| Evidencia en código | `portal-datos/index.html` (7 vistas, CSV de datos públicos); `preparar-datos-abiertos` (5 conjuntos CSV con metadatos, preparados en local) |
| Prueba ejecutada | `test_portal` (2); verificación manual en Chrome, en escritorio y a 390 px |
| Resultado | Implementado en local. Publicación real: **0 conjuntos**; no hay despliegue en servidores EPN |
| Falta | Despliegue EPN; decidir el criterio de conteo de conjuntos; sesiones de usabilidad |
| Responsable | Usuario y EPN; usuarios reales |

### OE5. Diseñar e implementar una API pública documentada para consultar datos e indicadores

| Campo | Contenido |
|---|---|
| Historias | MB-10, MB-45, MB-49 |
| Criterio | API con contrato OpenAPI versionado, validación, límites y separación entre lo público y lo privado |
| Evidencia en código | `api/`; `api/contracts/openapi-v1.26.0.json`; `/docs`; `least_privilege_proposal.sql` |
| Prueba ejecutada | 66 pruebas del API; `test_contract`; prueba opt-in de mínimo privilegio (14 endpoints, conexión única, rollback verificado); contrato consumido por A (sin red y en vivo, P21–P24); `check_deployment.py` 14 de 15 |
| Resultado | Cumplido en local |
| Falta | Aplicar mínimo privilegio con credenciales nuevas; rotar secretos; desplegar |
| Responsable | Usuario |

### OE6. Implementar funcionalidades de análisis de tendencias y proyección de indicadores

| Campo | Contenido |
|---|---|
| Historias | MB-45 (tendencias: variación interanual, CAGR, percentil, CR4, HHI) y MB-35 (serie TIC). **La proyección no tenía historia MB asignada** |
| Criterio | Métodos documentados, evaluados sin fuga temporal, con estimaciones separadas de los observados |
| Evidencia en código | `api/repositories/analytics.py`; `etl/procesamiento/tic_projection.py`; `/v1/contexto/tic/proyeccion`; vista TIC |
| Prueba ejecutada | `test_tic_projection.py` (7: cortes, años faltantes, serie constante, ruptura, saturación, datos insuficientes, determinismo); recorrido por el DAG INEC idéntico al local |
| Resultado | Implementado y **exploratorio**: 9 de 13 series proyectables, 5 evaluaciones a un año y 4 a dos. No existe serie oficial de IA ni de ciencia de datos; el registro MINTEL 2021 aporta conocimiento declarado de IA (15 % de 1.291 respuestas voluntarias), una sola observación |
| Falta | Asignar historia; decidir si basta el alcance exploratorio |
| Responsable | Usuario y tutor |

### OE7. Validar el componente con pruebas y elaborar su documentación técnica y de uso

| Campo | Contenido |
|---|---|
| Historias | MB-04, MB-26, MB-47, MB-50 |
| Criterio | Pruebas automatizadas reproducibles, evaluación con usuarios, precisión medida y documentación |
| Evidencia en código | `etl/tests`, `api/tests`, `infra/airflow/tests`; `GUIA_OPERATIVA_B.md`; `MANUAL_USUARIO.md`; `DICCIONARIO_DATOS.md`; `VALIDACION_FINAL_20261225.md` |
| Prueba ejecutada | Suite local, dbt, `verify_dags` y medición de rendimiento |
| Resultado | Validación técnica en local hecha |
| Falta | **Validación humana:** anotar la muestra de identidad (MB-26) y sesiones de usabilidad (MB-50). CI remota (requiere push) |
| Responsable | Usuario |

## 3. Matriz de los productos de la propuesta (Larco, p. 3)

| Producto | Implementado | Ejecutado | Publicado | Validación humana | Evidencia |
|---|---|---|---|---|---|
| ≥ 6 conjuntos con licencia abierta y metadatos | 8 elegibles (6 operaciones estadísticas distintas: REEM, ENESEM Tomo I, ENESEM TIC, SRI ventas, SERCOP nacional, MINTEL) con CSV, diccionario y metadatos; descarga local en `/v1/datos-abiertos` | `preparar-datos-abiertos`: 8 de 8 válidos, idempotente | **0** con URL externa | Aprobar el criterio de conteo; despliegue en la EPN y ADR0009 para publicar | `MB-14/AUDITORIA_CATALOGO_ABIERTO_20261225.md` §7 |
| Portal en servidores EPN | Sí, en local | Chrome en escritorio y 390 px; `check_deployment.py` 14 de 15 | **No desplegado** | Usabilidad (SUS) | `MB-47/RENDIMIENTO_20261225.md` |
| API documentada | Sí (OpenAPI 1.26) | 66 pruebas, contrato, mínimo privilegio | Solo en local | — | `api/contracts/` |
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
| 11 | Catálogo de datos abiertos | OE1, OE4 | Conjuntos abiertos | 5 preparados, 0 publicados |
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
- el OpenAPI 1.26;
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
