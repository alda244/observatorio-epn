# Evaluación consolidada del Componente B frente a sus objetivos (25-12-2026)

**Salvedad.** Los objetivos formales del documento de titulación aprobado no están transcritos en el repositorio (hallazgo D16 de `AUDITORIA_ALINEACION_Y_PROGRESO.md`). La tabla evalúa los **objetivos operativos** del Componente B según el plan maestro y el alcance de trabajo vigente. Antes de la defensa, el estudiante debe confirmar a qué objetivo formal corresponde cada fila.

Estados: **Cumplido** (con evidencia reproducible), **Cumplido con reservas** (opera, pero queda una condición), **Sin determinar** (falta un resultado humano).

| # | Objetivo operativo | Indicador | Resultado | Estado | Evidencia | Pendiente |
|---|---|---|---|---|---|---|
| 1 | Integrar fuentes oficiales ecuatorianas en un único backend reproducible | Fuentes integradas, licencias y procedencia por registro | SCVS 2012–2025, SRI, SERCOP 2015–2026, INEC REEM 2006–2025, ENESEM y TIC 2016–2024, BCE; procedencia con SHA-256 y licencia; una base y un `docker-compose.yml` | Cumplido | `MB-37/FUENTES_OFICIALES.md` (matriz de disponibilidad), `MANIFEST.csv` | Licencias de SCVS y BCE (terceros) |
| 2 | Construir la base financiera histórica de la cohorte | Empresas-año, cobertura y coherencia contable | 14.080 empresas; con ventas: 4.676 (2012) a 14.065 (2025); 0 claves duplicadas; 350 balances descuadrados conciliados (72 sin explicar) | Cumplido | `CALIDAD_FINANCIERA_20261224.json`, `/v1/calidad` | — |
| 3 | Calcular indicadores sin alterar las fórmulas aprobadas | Indicadores oficiales y motivo de cada no calculable | 20 indicadores `master-v3-approved`; un no calculable lleva su motivo y nunca se imputa como cero; variantes solo complementarias | Cumplido | Diccionario §3–4, Gold activo `cff67994…` | — |
| 4 | Perfiles corporativos verificados de la cohorte | Sitios verificados, identidad y completitud | 1.271 sitios (9,03 %); 380 con identidad confirmada, 583 por marca, 308 sin confirmar; 49 completos y 802 ricos | Cumplido con reservas | `EVALUACION_CALIDAD_20261224.json` | — |
| 4b | Precisión de la identificación de sitios | Precisión estricta y amplia con IC 95 % | **Sin determinar**: falta la anotación humana de la muestra de 150 casos | Sin determinar | `MUESTRA_IDENTIDAD_20261224.csv`, herramienta HTML | Anotar la muestra (MB-26) |
| 5 | Analítica empresarial y sectorial | Métricas documentadas y servidas por el API | Variación interanual, CAGR, percentil sectorial, participación, CR4, HHI del Gold, medianas, contratación por sector, serie TIC armonizada | Cumplido | Diccionario §7, API 1.25 | — |
| 6 | Portal de consulta pública | Vistas, accesibilidad y uso real | 7 vistas, ficha con 6 pestañas, comparador, CSV de datos públicos; escritorio y 390 px sin desplazamiento horizontal; carga de vistas < 400 ms en caliente | Cumplido con reservas | `MB-47/RENDIMIENTO_20261225.md`, capturas de la sesión | Sesiones con usuarios (SUS) |
| 7 | Automatización del flujo de datos | Detección de cambios, propuesta, reprocesamiento selectivo, aprobación | Vigilancia diaria (en pausa) con estructura y propuesta por DAG; `scope` selectivo; lote real idempotente; Gold sin activación automática | Cumplido con reservas | `VIGILANCIA_*`, `LOTE_INEC_SCOPE_20261225.json` | Autorizar la activación de la vigilancia |
| 8 | Calidad de datos transparente | Tablero con denominadores y procedencia | `/v1/calidad` y vista en el portal: cobertura por año y fuente, huecos, duplicados, empleo atípico, balances, no calculables, perfiles, frescura; la cobertura no se presenta como precisión | Cumplido | `ejecuciones/calidad/tablero.json` | — |
| 9 | Rendimiento suficiente para la consulta | Latencia y caudal bajo concurrencia | 176,5 solicitudes/s, p99 157 ms con 8 lectores, 0 errores; evolución sectorial: 2,6 s en frío y 4 ms en caliente | Cumplido | `RENDIMIENTO_API_20261225_B.json` | — |
| 10 | Seguridad y mínimo privilegio | Roles, secretos y controles del API | Validación de parámetros, Bearer privado, cabeceras y CSP; propuesta de mínimo privilegio probada en rollback; 5 secretos publicados identificados | Cumplido con reservas | `MB-49/MINIMO_PRIVILEGIO_20261225.md` | Aplicar la propuesta y rotar antes de desplegar |
| 11 | Catálogo de datos abiertos | Metadatos, licencias y sincronización | 19 paquetes válidos; regla de público y privado; sincronizador idempotente en simulación | Cumplido con reservas | `PROPUESTA_CKAN_ADR0009.md` §7 | ADR0009 y despliegue de CKAN (A y B) |
| 12 | Reproducibilidad | Mismas entradas, mismas salidas | Idempotencia de perfiles en transacción revertida; tabulados INEC idénticos byte a byte; muestra regenerada idéntica | Cumplido | `IDEMPOTENCIA_PERFILES_20261224.json` | — |

## Síntesis

- **Cumplidos:** 7 objetivos operativos (1, 2, 3, 5, 8, 9 y 12).
- **Cumplidos con reservas:** 5 (4, 6, 7, 10 y 11). Cada reserva es una autorización, una revisión conjunta o una evaluación con usuarios.
- **Sin determinar:** 1 (4b, precisión de identidad).

El único resultado central sin determinar es la precisión de identidad, y depende de la anotación humana. No se simuló ningún resultado humano.
