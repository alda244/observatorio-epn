# Analítica tecnológica: contratación pública TIC, ecosistema empresarial y modelos (26-12-2026)

Evidencia de los análisis derivados que el Observatorio añadió el 26-12-2026 (API 1.31–1.32). Todo se ejecutó en local sobre datos reales. No se modificaron el Gold activo, las fórmulas oficiales ni los montos de origen.

## 1. Contratación pública tecnológica (SERCOP)

**Fuente.** Paquetes OCDS JSON anuales del SERCOP, 2015–2026, con 2.835.758 procesos (CC BY 3.0 Ecuador; 1,5 GB registrados en MANIFEST). Los CSV tabulares no traen los ítems; el JSON sí, con el código CPC que la entidad asignó a cada ítem.

**Clasificación reproducible** (`etl/src/etl/fuentes/sercop_technology.py`):
- **CPC como evidencia principal.** Se usan 34 prefijos de 5 dígitos, revisados contra las descripciones del propio SERCOP. Hardware: 452xx, 45240, 73124 y 87130. Redes: 45280, 47211, 47220 y 47403. Software: 51290, que exige palabras de software en el ítem, y 73310. Servicios de TI: 83141–83160. Telecomunicaciones: 841xx–842xx. Datos: 84300 y 85960.
- **Tecnológico principal frente a componente.** Un proceso es tecnológico *principal* si al menos la mitad de sus ítems son tecnológicos. Si no, es un *componente* tecnológico, por ejemplo una obra con algunos equipos, y se informa aparte.
- **Subcategorías** (inteligencia artificial, analítica y datos, ciberseguridad, nube, gobierno digital): palabras clave, solo dentro de procesos tecnológicos. Son indicativas. El texto sin CPC tecnológico queda como candidato para revisión y no se cuenta.
- **Revisión.** Se marcan los procesos principales cuyo objeto menciona combustible, obra, alimentos o vehículos.
- **Validación humana.** Muestra estratificada de 358 procesos con semilla fija: `MB-39/MUESTRA_VALIDACION_CONTRATACION_TIC_20261226.csv`. Las columnas de etiqueta están vacías y **no se han validado**.

| Año | Procesos | Tecnológicos | % | Adjudicado (M USD) | Contratado sin atípicos (M USD) | 10 mayores | Menciones de IA |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2015 | 280.643 | 6.143 | 2,2 % | 304,7 | 275,4 | 26,6 % | 1 |
| 2018 | 357.687 | 4.305 | 1,2 % | 254,1 | 223,5 | 18,2 % | 1 |
| 2020 | 160.676 | 1.790 | 1,1 % | 241,6 | 210,3 | 23,7 % | 2 |
| 2022 | 212.324 | 5.066 | 2,4 % | 402,9 | 343,3 | 21,9 % | 6 |
| 2024 | 219.185 | 6.445 | 2,9 % | 390,4 | 333,8 | 15,6 % | 11 |
| 2025 | 191.963 | 5.656 | 2,9 % | 368,7 | 321,3 | 22,0 % | 12 |
| 2026 (parcial) | 139.343 | 3.615 | 2,6 % | 604,9 | 488,7 | 56,1 % | 23 |

En 2026 un solo servicio del Ministerio de Salud (240,3 M USD) explica el 40 % del monto. Las menciones de IA crecen de 1–2 por año (2015–2021) a 23 en 2026. Entre los ejemplos están la suscripción de SENAE a la plataforma Palantir Foundry (17,2 M USD) y asistentes virtuales de universidades.

**Montos.**
- **Adjudicado:** valor corregido o monto de la adjudicación.
- **Contratado:** se excluyen los contratos atípicos.
- **Gasto ejecutado:** no existe, porque ningún proceso publica `contracts.implementation`.

**Atípicos: coincidencia numérica en el JSON oficial.**
- En el JSON oficial, 783 contratos superan 10 veces su adjudicación.
- **645 (82 %) equivalen exactamente a la adjudicación multiplicada por la cantidad del ítem.** Ejemplos de 2024:
  - 100.737 USD × 350.000 = 35.257.950.000 USD;
  - 325.941,26 USD × 132.000 = 43.024 M USD (diésel);
  - 219.041,10 USD × 146.027,4 = 31.986 M USD.
- La igualdad numérica es consistente con haber registrado el valor del contrato como total multiplicado por la cantidad, pero **no demuestra el error**: confirmarlo exige el contrato firmado (documentos del proceso en el portal del SERCOP) o la respuesta del SERCOP (borrador §6). Hasta entonces sus montos contratados se excluyen como atípicos.

## 2. Ecosistema de empresas tecnológicas (cohorte)

**Población.** 5.925 empresas del ranking SCVS 2025 con CIIU J61, J62, J63 o J582 (todas las de la categoría). La fuente es el Gold activo en solo lectura (`etl historico ecosistema-tecnologico`).

| Año | Empresas con ventas | Ventas (M USD) | CR4 | HHI | Margen neto (mediana) | Empleo declarado → depurado | Cobertura de ventas REEM J |
|---|---:|---:|---:|---:|---:|---|---:|
| 2012 | 716 | 3.088 | 74,3 % | 0,281 | 2,9 % | 15.836 → 15.223 | 63,4 % |
| 2016 | 1.368 | 3.368 | 70,4 % | 0,223 | 1,6 % | 22.912 → 22.912 | 63,3 % |
| 2020 | 2.711 | 3.051 | 61,6 % | 0,155 | 0,0 % | 48.313 → 31.734 | 67,6 % |
| 2021 | 3.300 | 3.278 | 56,9 % | 0,127 | 0,5 % | 56.826 → 35.328 | 68,9 % |
| 2024 | 5.035 | 3.748 | 52,3 % | 0,104 | 2,4 % | 44.581 → 44.581 | 69,8 % |
| 2025 | 5.920 | 3.932 | 49,9 % | 0,095 | 2,3 % | 46.012 → 46.012 | 71,3 % |

**Hallazgos.**
- La concentración cae de forma sostenida: el CR4 baja de 74 % a 50 %.
- Las telecomunicaciones concentran 2.798 de los 3.932 M USD de 2025.
- Pichincha y Guayas reúnen 4.417 de las 5.925 empresas.
- Las empresas TEC ganan entre el 7,6 % (2026, parcial) y el 21,6 % del monto de la contratación pública tecnológica. La cohorte completa gana entre el 23 % y el 56 %, sobre todo empresas de comercio (G).
- **Empleo atípico.** 7 empresa-año declaran empleo implausible, por ejemplo SBJ DELIVERY con 10.792 personas y DIGIFUTBOL S.A.S. con 8.187. Inflaban 2020–2021 en unos 16.600 y 21.500 empleos. La regla es: 500 o más empleados con menos de 500 USD de ventas por empleado, o más de 10 veces la mediana propia.

**Control del sesgo de selección.**
- **Supervivencia.** La cohorte solo incluye sociedades activas en 2025, así que el crecimiento histórico del número de empresas está sobreestimado.
- **Denominador nacional.** Es el REEM del INEC, sección J sumada por provincia. Incluye edición, cine y radiodifusión, por lo que la cobertura es una cota inferior.
- **Cambio de población del REEM en 2022.** Sus unidades suben 42 % en todas las actividades el año en que incorpora a las empresas del régimen RIMPE: «con el propósito de ampliar la cobertura del número de empresas» (Metodología REEM 2025, INEC). Sus ventas suben 15 % y su empleo 4 %. *Corrección del 26-12-2026:* el INEC declara la serie comparable en 2012–2025; lo que se sostiene es que la variación del número de empresas entre 2021 y 2022 refleja sobre todo el cambio de población, no que toda la serie deje de ser comparable (`MB-34/COMPARABILIDAD_REEM_2006_2025.md`).

## 3. Especialistas TIC en el empleo (personas, ENEMDU)

Indicador propio desde microdatos (no se encontró una publicación del INEC con este indicador): ocupación CIUO-08 (p41) de las personas ocupadas, según la definición de especialistas TIC de Eurostat y la OCDE.

| Año | Núcleo (133, 251, 252, 351, 352) | IC 95 % | Personas | Amplia | Mujeres entre especialistas |
|---|---:|---|---:|---:|---:|
| 2022 | 0,57 % | 0,36–0,78 % | 46.673 | 1,35 % | 23,0 % |
| 2023 | 0,51 % | 0,35–0,67 % | 41.471 | 1,15 % | 22,5 % |
| 2024 | 0,56 % | 0,39–0,74 % | 47.168 | 1,13 % | 13,1 % |
| 2025 | 0,79 % | 0,48–1,09 % | 65.248 | 1,47 % | 14,9 % |

Cada muestra tiene unos 100 especialistas y el coeficiente de variación va de 16 % a 30 %: la precisión es baja, sin desagregación provincial, y no se proyecta.

## 4. Modelos predictivos

`etl historico modelos-predictivos` (`etl/src/etl/procesamiento/forecasting.py`).
- **Validación.** De origen móvil, sin fuga.
- **Métricas.** MAE, RMSE, MASE y, en series mensuales, MAPE.
- **Recomendación.** Otro modelo se recomienda solo si mejora el MAE a un paso del modelo base en al menos 5 %.
- **Intervalos.** Empíricos al 80 %, solo con 8 o más errores de validación.

| Serie | Modelo recomendado | Evaluaciones a 1 paso | MASE | MAE del base → recomendado |
|---|---|---:|---:|---|
| Ventas del formulario 104 (mensual) | Holt-Winters (log) | 36 | 0,43 | 1.657 → 780 M USD (MAPE 7,3 % → 3,5 %) |
| Personas con teléfono inteligente | Deriva amortiguada | 6 | 0,25 | 3,6 → 1,3 puntos |
| Hogares con internet | Deriva | 6 | 0,85 | 4,5 → 3,0 puntos |
| Empresas que venden por internet (ENESEM) | Lineal | 5 | 0,82 | 8,4 → 5,6 puntos |
| Empresas con firma digital | Logística | 5 | 0,61 | 7,6 → 5,1 puntos |
| Inversión en TIC, nube, página web, compras por internet | Ingenuo (ningún modelo mejora 5 %) | 5 | 0,74–1,22 | — |
| Procesos de contratación tecnológica | Ingenuo | 7 | 0,93 | — |
| Solicitudes al SENADI | Lineal (total) e ingenuo (residentes) | 6 | 1,04 y 1,30 | MASE mayor que 1: poco informativo |

**Intervalos y series excluidas.**
- Solo la serie mensual del SRI publica intervalos, con 25 a 36 errores por horizonte. Por ejemplo, 24,75 mil M USD en octubre de 2026, con intervalo de 23,25 a 26,28.
- **No se proyectan, con su motivo:**
  - conocimiento declarado de IA (una observación; conocimiento no es adopción);
  - madurez de los GAD (respuesta de 16 % a 33 %);
  - ventas de la cohorte TEC (supervivencia);
  - monto de la contratación TIC (dominado por pocos contratos);
  - equipamiento del hogar (posible ruptura);
  - cuatro conceptos ENESEM (ruptura de cuestionario o saturación).

## 5. Reproducción

```bash
uv run --no-sync etl historico sercop-tecnologia     # 6 procesos en paralelo, ~1 min
uv run --no-sync etl historico ecosistema-tecnologico
uv run --no-sync etl historico enemdu-tic             # incluye especialistas TIC
uv run --no-sync etl historico modelos-predictivos
# Airflow: observatorio_bce_context con scope sercop_technology (contratación + ecosistema)
```

Pruebas: `test_sercop_technology.py` (5), `test_technology_ecosystem.py` (3), `test_forecasting.py` (3) y `test_enemdu_tic.py` (3). API: `/v1/contexto/contratacion-tecnologica`, `/v1/empresas/ecosistema-tecnologico` y `/v1/contexto/proyecciones`. Portal: vista «Ecosistema TIC» y panel «Modelos predictivos».
