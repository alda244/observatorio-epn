# Propuesta de Pull Request · `feat/componente-b`

**Título:** feat(componente-b): perfiles de la cohorte completa, ficha consolidada, analítica empresarial y sectorial, observatorio de IA, inteligencia empresarial con control de sesgos, portal por vistas con hallazgos, catálogo verificable, calidad, vigilancia automatizada y mínimo privilegio

## Resumen

Lleva el Componente B desde la ficha básica hasta una plataforma consultable para las 14.080 empresas del ranking SCVS 2025, con su historia financiera 2012–2025, registros SRI y SERCOP, contexto sectorial y TIC del INEC, y sitios web verificados con nivel de identidad. Todas las cifras se pueden reproducir con comandos del ETL y tienen evidencia en `docs/componente-b/implementacion/`.

## Cambios funcionales

- **Perfiles corporativos.**
  - Descubrimiento de la cohorte completa con SERCOP masivo y ProEcuador.
  - Robots según RFC 9309, variantes `www`, varios dominios declarados y rastreo de páginas interiores sin rutas adivinadas.
  - Precedencia de evidencias, contradicción por RUC de otra empresa de la cohorte, nivel de identidad (migración 0035) y niveles de completitud.
  - Resultado: **1.271 sitios verificados** (380 con identidad confirmada).
- **Calidad e idempotencia.**
  - Revisión sin red tras la captura.
  - La extracción usa el descubrimiento vigente.
  - Huella de lotes con el código.
  - `verificar-idempotencia-perfiles` repite la cadena en una transacción revertida.
  - Herramienta HTML de revisión de identidad (150 casos estratificados).
- **Ficha empresarial pública** (`/v1/empresas/{exp}/ficha-ampliada`): SRI, cifras, indicadores oficiales, contratación pública, comparación por sector y división CIIU, procedencia por fuente e indicadores analíticos complementarios (margen bruto alternativo, patrimonio derivado, empleo atípico y diferencias entre resumen y estado financiero), cada valor con su estado, fórmula y motivo.
- **Agregados y analítica:** resumen sectorial y territorial; contexto TIC (ENESEM 2024) y serie armonizada 2016–2024 (7 ediciones validadas contra el cuadro 1-A); evolución por empresa (variación interanual, CAGR, percentil), rankings dinámicos y evolución sectorial (HHI, CR4, medianas, contratación); tablero de calidad `/v1/calidad`; estado de frescura.
- **Portal:** siete vistas (empresas, rankings, sectores, territorio, TIC, calidad, fuentes y metodología).
  - Ficha con pestañas, incluida la evolución histórica.
  - Comparación entre empresas y comparación sectorial.
  - Exportación CSV solo de datos públicos.
  - Verificado en escritorio y a 390 px.
- **ETL y calidad financiera.** REEM se lee en flujo desde el ZIP original, sin CSV derivados. Comandos nuevos:
  - `auditar-calidad-financiera`, `calcular-variantes-financieras`, `auditar-fuentes-empresa`;
  - `enesem-tic`, con validación contra los microdatos;
  - `vigilar-fuentes`.
- **Airflow y automatización:**
  - `revalidate_identity` en el DAG de perfiles;
  - `observatorio_source_watch` diario, creado en pausa, con detección de cambios de estructura y propuesta de procesamiento por DAG;
  - parámetro `scope` para reprocesamiento selectivo en SCVS e INEC;
  - procesamiento TIC en el DAG de contexto INEC;
  - `publish_catalog` opcional tras activar Gold.
- **CKAN (preparación):** licencias por recurso con `license_id`, contrato de metadatos (`validar-catalogo`: 19 de 19 válidos), regla de público solo sin recursos privados, sincronizador idempotente y `publicar-catalogo` con simulación por defecto. No se despliega CKAN.
- **Proyección TIC exploratoria** (`/v1/contexto/tic/proyeccion`): ingenuo frente a tendencia lineal con backtest cronológico; 9 de 13 series.
- **Conciliación de cobertura** (`conciliar-cobertura`): 5.090 es el panel común; 4.634 con ventas en los 14 ejercicios.
- **Ventas del formulario 104 (SRI):** serie mensual 2017–2026 por provincia, cantón y sector (`/v1/contexto/ventas-sri`, panel en Territorio); definición de ventas locales provisional.
- **Contexto independiente de la cohorte:** contratación pública nacional SERCOP 2015–2026 y registro MINTEL de habilidades digitales 2021; catálogo con descarga local (`/v1/datos-abiertos`), 8 conjuntos preparados y 0 publicados.
- **Datos abiertos:** `preparar-datos-abiertos` prepara 5 conjuntos INEC con licencia abierta y metadatos (0 publicados).
- **Seguridad:** propuesta de mínimo privilegio validada en transacción revertida (no aplicada), plan de rotación sin valores (`prepare_environment.py --plan`), cabeceras defensivas y CSP en el portal.

### Transformación digital y catálogo abierto (26-12-2026)

- **ENEMDU TIC 2022–2025** (hogares y personas): reproducida desde microdatos con la sintaxis del INEC y validada (120 comparaciones, diferencia máxima 5·10⁻⁷). Detecta dos errores de publicación del INEC: `id_hogar` de 2023 en notación científica y la población de 2025 copiada de 2024.
- **Ciudades inteligentes (MINTEL)**: 221 GAD municipales, 2020 y 2022–2025. Las respuestas faltantes se cuentan aparte. El porcentaje cantonal de internet de 2020 se excluye por no ser plausible.
- **Catastros del SRI**: prestadores de servicios digitales, mercados en línea y agregadores de pago.
- **SENADI**: solicitudes de propiedad industrial 2011–2021.
- **Catálogo abierto**: 12 conjuntos (24 recursos, 9 operaciones, 5 instituciones). El conteo por criterio y `verificar-publicacion` (SHA-256, DCAT) lo hacen verificable. Publicados: 0.
- **SERCOP**: diagnóstico de 782 contratos atípicos sin corregir montos.
- **Privacidad**: prueba de que los datos personales del recurso MINTEL «2023» no llegan a superficies públicas.
- **Arquitectura**: comandos de contexto y de datos abiertos en `commands/`; `cli.py` baja de 1.109 a 296 líneas; resúmenes de cohorte guardados 60 s; sección `fuentes_contexto` del tablero de calidad.

### Analítica tecnológica y preparación para producción (26-12-2026, tarde)

- **Contratación pública tecnológica:** 2,83 M de procesos OCDS JSON clasificados por CPC de ítem, con evidencia por proceso, control de falsos positivos y una muestra de 358 procesos para validación humana. Se verificó que 645 de 783 contratos atípicos equivalen a la adjudicación por la cantidad del ítem.
- **Ecosistema de empresas tecnológicas:** serie 2012–2025, empleo depurado, concentración, denominadores REEM y participación en la contratación TIC.
- **Especialistas TIC:** estimados desde la ocupación ENEMDU, con error estándar.
- **Modelos predictivos:** validación temporal de 18 series frente a modelos base; intervalos solo donde son defendibles.
- **Gobierno digital:** instantánea de gob.ec con 9.397 trámites.
- **Controles cruzados entre fuentes:** SERCOP CSV/JSON y REEM/SRI.
- **Sin superusuario:** propuesta validada en transacción revertida.
- **Despliegue:** la comprobación de humo cubre la API 1.32.
- **Portal:** vista «Ecosistema TIC», paneles nuevos e índice interno corregido.
- **Catálogo:** 14 productos.

### IA, inteligencia empresarial, innovación y comunicación (26-12-2026, cierre)

- **Observatorio de IA:** separa conocimiento, investigación (OpenAlex), inversión pública tipificada y adopción, que no tiene medición oficial.
- **Talento TIC:** ingreso, educación e informalidad con intervalos de confianza del diseño y regla de publicación.
- **Inteligencia empresarial:** se mide con los rankings SCVS completos e incluye:
  - permanencia desde 2018 y brecha cohorte–población;
  - panel balanceado y alto crecimiento Eurostat–OCDE;
  - exposición a compras públicas y pares por división y tamaño en la ficha.
- **Calidad:** la utilidad neta publicada como 0 queda marcada por ejercicio (96 % de la cohorte en 2014). La comparabilidad del REEM 2006–2025 está documentada y se corrigió la afirmación sobre el RIMPE.
- **Encuesta ACTI 2012–2014:** integrada desde el sitio del INEC. El catálogo llega a 16 productos y 32 recursos, todos verificados; ninguno está publicado.
- **Índices compuestos exploratorios** (OCDE/JRC), **diagnóstico de residuos** y **proyección TIC unificada.** `/v1/contexto/tic/proyeccion` queda obsoleta.
- **Automatización:** vigilancia remota de ediciones nuevas y corrección de una tarea duplicada en el DAG de vigilancia.
- **Portal y comunicación:**
  - hallazgos verificados y boletín descargable;
  - reintento y estado de carga por sección;
  - navegación móvil de una fila y enlace para saltar al contenido.
- **Integración con A:** especificación HTTP con implementación de referencia probada (`MB-10/INTEGRACION_HTTP_COMPONENTE_A_20261226.md`), sin modificar `rag/` ni `contracts/`.
- **Operación:** copia lógica medida en flujo (1,57 GB, 109 s).

### Más datos reales y scraping ampliado (27-12-2026)

- **Descubrimiento de dominios.**
  - Candidatos `.ec` desde el grafo de dominios de Common Crawl, aceptados solo con identidad fuerte en el sitio.
  - Sitios verificados: de 1.271 a 1.699, sin perder ninguno. Dominio identificado: de 1.500 a 2.231 empresas.
- **Extracción profunda sin red.** Redes oficiales (1.261), certificaciones declaradas (145), fundación (316), cobertura provincial (229) y evidencia tecnológica (601), con procedencia por campo.
- **PDF públicos (MB-25).** 489 documentos de 227 empresas y 6.347 páginas. El archivo no se guarda; cada hecho queda con su página, su fragmento y el SHA-256 del documento. Los 62 PDF sin capa de texto requieren OCR, que no está instalado.
- **SENAE.** Importaciones del régimen general (2013–2026) y simplificado, procesadas en flujo: 21,2 M líneas y 6,7 GB sin guardar los CSV. Las series usan solo la importación a consumo autorizada.
- **SENESCYT.** Oferta académica TIC, con licencia no comercial: se usa en la API y el portal, fuera del catálogo abierto.
- **Catálogo.** Parquet y JSON con huellas y vista previa; 103 archivos verificados con `curl` y `sha256sum`.
- **Inventario y automatización.**
  - Inventario de datos en el tablero de calidad.
  - Tareas de Airflow `enrich` y `foreign_trade`; imagen de Airflow con pypdf.
  - Migración aditiva 0038.
- **Portal.** Presencia digital en la ficha, filtros nuevos, cobertura web, presencia tecnológica, formación TIC y comercio exterior.

## Migraciones (todas aditivas)

| Revisión | Cambio |
|---|---|
| 0033 | Contacto web (correo, teléfono y sus fuentes) en `perfil_empresa` |
| 0034 | Historia y valores con su fuente |
| 0035 | `nivel_identidad` con restricción de valores |
| 0036 | Índice de `registro_empresa_fuente.actualizado_en` |
| 0037 | Índice parcial cubriente de `gold_medida_conciliada` por concepto |
| 0038 | Fuente `documento_web` en `registro_empresa_fuente` y `perfil_empresa.atributos` |

Siguen siendo 33 tablas de B y 60 de Airflow, y `rol_asistente` no cambia.

## Contrato del API

API 1.13 → **1.40**, con un snapshot versionado por cada versión en `api/contracts/`. Todos los cambios son aditivos: endpoints o campos nuevos. Ningún campo existente se elimina ni cambia de tipo. En la 1.37, `/v1/contexto/tic/proyeccion` se marcó `deprecated`; su respuesta no cambia. Los contratos compartidos de `contracts/` no se modifican.

## Pruebas

- Suite local: **616 aprobadas** (ETL 531, API 79, Airflow 6), con las opt-in omitidas por diseño. Con las opt-in seguras: **633 aprobadas** (27-12-2026, medidas antes de añadir la prueba unitaria del filtro de formato). Ruff y formato sin hallazgos en `etl`, `api`, `infra` y `analytics`.
- Opt-in ejecutados en local con rollback o `pg_temp`: perfiles, disposición pública, esquema, proyección Gold, cancelación Gold y disposición de Airflow. Quedan omitidas la sonda de activación Gold y la transición de modelo, que necesita una base anterior a 0022 y se ejecuta en el trabajo `integracion` de la CI.
- dbt: 3 pruebas Gold aprobadas en solo lectura. `verify_dags.py`: aprobado.
- Rendimiento con 8 lectores: 187,7 solicitudes/s, p95 96 ms, p99 117 ms, 0 errores (`MB-47/RENDIMIENTO_20261226.json`; antes 176,5 solicitudes/s y p99 157 ms).
- Airflow (`dags test`, aprobación explícita): `observatorio_bce_context` con `digital_services` e `innovation`, y `observatorio_inec_context` con `tabulations`, en success con huellas sin cambios.
- Validación integral y camino reproducible de la fuente oficial al portal: `implementacion/MB-50/VALIDACION_FINAL_20261225.md`.
- Idempotencia: extracción y tabla idénticas entre repeticiones e iguales al estado persistido (`IDEMPOTENCIA_PERFILES_20261224.json`).

## Riesgos

- **Secretos:** valores en uso de cinco secretos están en commits ya publicados. Rotarlos antes de desplegar (`GUIA_OPERATIVA_B.md` §14).
- **Precisión de identidad:** sin determinar hasta que se anote la muestra. Las 308 identidades no confirmadas se muestran con advertencia.
- **Variantes financieras:** son analíticas; no reemplazan las fórmulas oficiales y lo indican en cada valor.
- **Licencias:** SCVS no declara licencia y el BCE declara derechos reservados; sus productos siguen privados.
- **Rendimiento:** la primera ficha de cada sector y división tarda unos 0,4 s hasta que entra en caché; la evolución sectorial se precalienta al arrancar.
- **Disco:** el equipo local está al 95 % (15 GB libres el 26-12).
- **Utilidad neta de la fuente:** el margen neto, el ROA y el ROE oficiales de 2014–2019 están sesgados por ceros publicados. Se advierte en la ficha y en el diccionario; el Gold no se modifica.
- **Lint de `rag/`:** `ruff check .` en la raíz reporta 8 hallazgos en el prototipo del Componente A. Este PR no lo modifica.
- **Datos personales en Bronce:** la copia local del recurso MINTEL «2023» (con datos personales) se conserva sin procesar hasta que el estudiante decida borrarla.

## Pendientes fuera de este PR

Anotación humana de la muestra, sesiones de usabilidad, ADR0009 y despliegue de CKAN, licencias de SCVS y BCE, retiro autorizado de tres DAGs huérfanos en los metadatos de Airflow y ejecución remota de la CI.

## Cómo verificar

```bash
uv sync --locked --all-packages --group analytics
uv run ruff check etl api infra analytics && uv run pytest -q
docker compose up -d && uv run --package etl alembic -c etl/alembic.ini upgrade head
open http://127.0.0.1:8001/portal
```
