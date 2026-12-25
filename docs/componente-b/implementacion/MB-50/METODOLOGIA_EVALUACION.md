# Metodología de evaluación del Componente B

Cada dimensión tiene una definición, un procedimiento reproducible con su comando y el último valor medido. Los valores se actualizan ejecutando los comandos; no se escriben a mano.

| Dimensión | Definición | Procedimiento | Último valor (24–25-12-2026) | Evidencia |
|---|---|---|---|---|
| Cobertura de fuentes | Empresas de la cohorte con información aprovechable de cada fuente | `etl historico auditar-fuentes-empresa` | SCVS 14.080; SRI 14.078; directorio SCVS 13.939; SERCOP 2.396; ProEcuador 656; sitio verificado 1.271 (9,03 %) | `FUENTES_POR_EMPRESA_20261224.json` |
| Cobertura financiera | Empresas con ventas reportadas por año; huecos intermedios | `etl historico auditar-calidad-financiera` | 4.676 (2012) a 14.065 (2025); 222 empresas con 369 años ausentes | `CALIDAD_FINANCIERA_20261224.json` |
| Precisión de identidad | Proporción de sitios verificados que pertenecen a la persona jurídica (estricta) o a ella o su marca (amplia) | Muestra estratificada de 150 casos (semilla `observatorio-epn-2026`, 18 estratos, pesos que suman la población), revisión humana con la herramienta HTML y `etl historico evaluar-perfiles --anotaciones <csv>`; estimador estratificado con corrección por población finita e intervalo normal al 95 % con varianza de Laplace | **Sin determinar: falta la anotación humana** | `MUESTRA_IDENTIDAD_20261224.csv`, `REVISION_IDENTIDAD_20261224.html` |
| Completitud | Proporción de perfiles verificados por nivel y por campo | `etl historico evaluar-perfiles` | 49 completos, 802 ricos, 366 básicos, 54 solo nombre o sin evidencia; misión 407, visión 407 | `EVALUACION_CALIDAD_20261224.json` |
| Calidad semántica | Textos no corporativos publicados (publicidad, HTML, plantillas, misión igual a visión) | `evaluar-perfiles`, sección `calidad_semantica` | 2 publicidad, 3 HTML, 1 texto repetido, 1 misión igual a visión | `EVALUACION_CALIDAD_20261224.json` |
| Consistencia | Igualdad entre CSV de descubrimiento, PostgreSQL y API; coherencia contable | Comparación por expediente y muestra HTTP 40 + 40; `auditar-calidad-financiera` | 0 diferencias en 14.080 filas; 350 balances descuadrados (3.860 medidas), 72 sin explicar tras la variante | `REETIQUETADO_IDENTIDAD_20261224.json`, `VARIANTES_FINANCIERAS_20261224.json` |
| Rendimiento | Latencia y rendimiento bajo concurrencia controlada | Carga mixta de 200 solicitudes con 4 y 8 lectores | 8 lectores: 83,6 solicitudes/s, ficha ampliada mediana 391 ms (p95 442), listado 42 ms, 0 errores | `RENDIMIENTO_API_20261225.json` |
| Reproducibilidad | Mismo resultado con las mismas entradas | `etl historico verificar-idempotencia-perfiles` (transacción revertida); muestra regenerada con la misma semilla; lotes con huella del código | Extracción y tabla idénticas, igual al estado persistido, sin duplicados; muestra idéntica byte a byte | `IDEMPOTENCIA_PERFILES_20261224.json` |
| Usabilidad | Eficacia, eficiencia y satisfacción de usuarios reales | [EVALUACION_USABILIDAD.md](EVALUACION_USABILIDAD.md): 8 escenarios y SUS | **Sin ejecutar** | `RESULTADOS_USABILIDAD_PLANTILLA.csv` |

Las evidencias están en [../MB-21/evidencias/](../MB-21/evidencias/). Reglas comunes: la ausencia no se imputa como cero; la cobertura no se presenta como precisión; ninguna variante analítica reemplaza a un indicador oficial; los resultados humanos no se simulan.
