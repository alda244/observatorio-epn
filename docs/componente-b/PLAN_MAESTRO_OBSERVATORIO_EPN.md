# Plan maestro del Observatorio EPN — Componente B

**Versión operativa 13 · 20-12-2026 · Véase [estado vigente de las 50 historias](#estado-vigente).** Las secciones 30 y 31 sustituyen los estados anteriores, las cifras de piloto y los límites de muestra para esta ejecución. Se conservan los cortes anteriores como evidencia histórica.

Este es el plan operativo vigente. Sustituye las instrucciones y dependencias
anteriores de este documento; no modifica ADR ni contratos compartidos, no crea
ni cambia tickets Linear y no convierte los resultados históricos de una historia
en validación de la cohorte actual. Los informes enlazados conservan la evidencia
anterior sin reproducir sus comandos obsoletos aquí.

## 1. Alcance, decisiones y siguiente aprobación

- Cohorte aprobada: **14.080 empresas**, BI Ranking del ejercicio 2025, edición
  2026-12-05. TEC J61/J62/J63/J582 y descendientes, sin umbral de ventas; G/C/M/K
  solo ventas **> USD 1.000.000**. Holdings incluidos. No se usa empleo para elegir.
- Distribución: TEC 5.925; Comercio G 5.226; Manufactura C 1.755; Profesionales M
  652; Financieras K 522. La recuperación cubre toda la cohorte, sin límite piloto.
- Historia empresarial **2012–2025**. 2026 no está autorizado como ejercicio
  adicional por una descarga fechada en 2026. Los originales anteriores a 2012
  se conservan como contexto, sin ampliar automáticamente el producto publicado.
- Cohorte previa de 14.029: membresía compacta conservada y referencia al CSV en
  Git `7851ab437f108a0197b61d90bc3ec296d3b6934d`; no duplicar sus medidas financieras.
  Se validaron 63 altas, 12 bajas y cuatro reclasificaciones: 72725 G→C,
  91019 G→C, 157626 TEC→G, 305335 G→TEC. Cambios de observación/fuente no son fechas
  efectivas de cambio de actividad. De las 79 diferencias, 39 cambian también
  frente a BI 2026-11-11 y 40 ya figuraban en ese BI.
- Almacenamiento local, Python 3.12/uv, Polars/Parquet y CLI Typer. PostgreSQL/Gold, dbt y FastAPI están autorizados según §15.
  Airflow dispone del DAG de consumo Gold; nuevas campañas de scraping y CKAN permanecen diferidas. Destino: una BD empresarial
  `observatorio_local`, un backend FastAPI, un proyecto dbt y un Compose principal.
- RAG/embeddings/widget son de A. No se modifican ni se cruzan contratos sin la
  revisión requerida. REEM/BCE son poblaciones independientes, no nuevas empresas
  de la cohorte. AWS/S3 y servicios adicionales no forman parte de esta fase.

**Aprobación recibida:** definiciones de medidas, 29 ratios oficiales, 21 indicadores,
conciliación y refactorización con Gold como autoridad. El usuario ejecutó Gold
completo y `verificar-gold`; se comprobó nuevamente su integridad y procedencia.
La línea base obligatoria es `cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3`.
La excepción explícita de capacidad y la integración SQL están aprobadas.
0016, COPY, comparación exacta, idempotencia y dbt están ejecutados/validados.
HTTP Gold 1.6 desplegado y smoke acreditado; PostgreSQL 0027 y DAG de consumo validados (§22). La refactorización autorizada queda cerrada; los alcances diferidos siguen en §9.
No repetir cargas ni regeneraciones. El retiro de registros sintéticos mantiene
su aprobación específica independiente.
Los importes ajustados a precios constantes siguen diferidos hasta verificar
el deflactor y el puente sectorial.

Estados usados: **implementado** = código presente; **ejecutado** = existe salida;
**validado** = controles identificados pasan; **pendiente** = falta criterio o
prueba; **bloqueado** = dependencia externa o decisión indispensable identificada.
Una prueba sintética, un Markdown o un servicio levantado no acreditan ejecución
productiva. Las cifras históricas de pruebas no describen la suite actual.

## 2. Auditoría real de la recuperación

Entradas: `etl/datos/seleccion/historico/resumen.json` y cohorte
`etl/datos/seleccion/cohorte/empresas.parquet`. Estado de entrada:
`extracted_sources_with_coverage_not_gold`. La extracción fue ejecutada por el
usuario; esta fase solo auditó sus salidas, catálogos y matrices.

**Resultado:** 45 archivos recuperados, 656.681 observaciones de fuente contando
ediciones/snapshots por separado. Hashes SHA256 de los 45 orígenes y 45 salidas
conciliados con el manifiesto; catálogos y referencias SCVS verificados. Conteos,
localizadores, membresía, categoría de referencia, años fiscales y número de
conflictos coinciden. Las matrices se contrastan por dimensiones, procedencia,
estados válidos, diccionario y conteos de presencia. El estado final es
`audited_with_supplements`, sin errores y con 14 omisiones resueltas mediante
complementos de auditoría que no cambian archivos recuperados. El manifiesto original no
incluye hashes de las matrices: no se atribuye una comparación SHA256 histórica
inexistente a esas matrices.

| Grupo de observaciones | Filas recuperadas |
|---|---:|
| Balances vigentes | 123.302 |
| BI Ranking vigente tipado | 119.343 |
| Rankings anuales aceptados | 119.072 |
| Cuarentenas recuperadas | 16 |
| Ediciones originales adicionales, incluidos snapshots | 280.868 |
| Directorio vigente, snapshot | 14.080 |
| **Total, sin interpretarlo como empresas-año únicas** | **656.681** |

No hay conflictos RUC registrados. Las cuarentenas se conservan con su motivo;
no son candidatas por defecto para conciliación. No se identifican nombres por
similitud ni se reemplaza un RUC histórico por el del directorio de referencia.
Los snapshots no generan observaciones anuales ficticias.

### Panel realmente observado

Hay **123.439 claves únicas (expediente, año)**, iguales al unir todas las
ediciones y al unir solamente las fuentes vigentes aceptadas. Ediciones anteriores
y cuarentenas no añaden claves únicas en este corte. Las 197.120 combinaciones
teóricas dejan **73.681 sin observación**. Ausencia no significa cero, empresa no
constituida, cierre ni no aplicabilidad. Hay 5.090 empresas con los 14 ejercicios.

| Ejercicio | Empresas-año observadas |
|---|---:|
| 2012 | 5.092 |
| 2013 | 5.423 |
| 2014 | 5.859 |
| 2015 | 6.339 |
| 2016 | 6.753 |
| 2017 | 7.258 |
| 2018 | 7.840 |
| 2019 | 8.489 |
| 2020 | 9.211 |
| 2021 | 10.219 |
| 2022 | 11.292 |
| 2023 | 12.332 |
| 2024 | 13.252 |
| 2025 | 14.080 |

| Categoría de referencia | Observadas | Teóricas |
|---|---:|---:|
| TEC | 37.417 | 82.950 |
| G | 53.164 | 73.164 |
| C | 20.622 | 24.570 |
| M | 7.435 | 9.128 |
| K | 4.801 | 7.308 |

La cohorte seleccionada en 2025 induce sesgo de supervivencia y composición.
Publicar series del panel desbalanceado con denominador anual y análisis de
sensibilidad de panel común; no presentar su crecimiento como crecimiento de
todas las empresas ecuatorianas. Año de primera observación no es constitución.

### Calidad y diferencias entre fuentes

Los balances de la cohorte conservan **350 descuadres**, 237 en 2015. Las 6.988
alertas originales, 4.939 en 2015, corresponden al universo completo de Plata,
no a esta cohorte. No corregir cifras mediante residuales contables.

| Comparación | Pares con ambos valores | Iguales exactos | Dentro de USD 0,01 |
|---|---:|---:|---:|
| Activo balance ↔ activos BI | 119.206 | 118.946 | 118.947 |
| Patrimonio balance ↔ BI | 119.206 | 118.948 | 118.948 |
| Ventas ranking ↔ BI | 119.072 | 119.056 | 119.057 |
| Ingreso total ranking ↔ BI | 119.072 | 119.054 | 119.055 |
| Utilidad antes de impuestos ranking ↔ BI | 119.072 | 119.055 | 119.056 |
| Utilidad neta ranking ↔ BI | 119.072 | 119.052 | 119.052 |

Son comparaciones numéricas, no una declaración automática de equivalencia de
ámbito contable. La tolerancia no cambia el valor elegido ni elimina originales.
Las diferencias pueden deberse a edición, alcance o fuente; no se atribuye una
causa sin evidencia individual. No promediar ni sumar versiones.

**Defecto comprobado de empleo:** las 119.343 filas de BI tipado tienen
`n_empleados` nulo por convertir directamente strings como `9.00` a Int64. En el
original recuperado, las 119.343 tienen un entero no negativo válido. Se corrigió
el parser futuro y se agregaron regresiones; **no se regeneró Plata**. Gold debe
parsear el original recuperado con validación exacta de entero, reteniendo el token
y la observación. No redondear fracciones ni estimar empleados desde nómina.
El cero reportado permanece cero; productividad por empleado queda nula si es 0.

**Omisión de cobertura resuelta sin reextracción:** `tamano_derivado` estaba en
los datos, pero fue excluido de las 14 matrices de rankings por confundir su
sufijo con flags booleanos. La auditoría genera
`datos/seleccion/auditoria/cobertura_complementaria/` desde los valores recuperados;
el análisis incorpora estos complementos y la regla futura solo excluye flags
booleanos. No se reescriben las matrices originales ni se repite la extracción.

Los ceros de CAPITAL 301 no sustituyen CAPITAL SUSCRITO Y/O ASIGNADO 601. La
inspección completa de Plata de 2015 identificó 71.855 filas con el primero en
cero y el segundo distinto de cero dentro de sus respectivos catálogos; no son
conteos de la cohorte. El significado viene del catálogo de año/ramo, no del número.

## 3. Todas las variables: inventario, utilidad y comparabilidad

Se perfilaron **2.638 nombres distintos**, **22.726 perfiles fuente-variable** y
**86.358 perfiles fuente/ramo-variable**, con conteos de todos los estados y cero
por separado, incluidos los complementos de tamaño. Identidad y calidad se
auditan aparte; los espejos `raw_*` no se cuentan como conceptos nuevos. Hay 3.024 pares distintos código/etiqueta en los catálogos
recuperados. Son cardinalidades diferentes: un nombre o código no identifica por
sí solo un concepto único. Los 17.633 perfiles que solo tienen ceros reportados
no se eliminan ni se tratan automáticamente como ausencia.

El análisis completo está en `etl/datos/seleccion/auditoria/variables.parquet` y
`etl/datos/seleccion/analisis/variables_por_ramo.parquet`: variable original,
etiqueta cuando aplica, ramo, cobertura, ceros, faltantes, ambigüedad, inválidos,
inaplicabilidad de catálogo y uso candidato. Los grupos funcionales de texto
sirven para localizar cuentas; **no son homologaciones ni autorizan indicadores**.
Las cuentas sin etiqueta en un ramo no tienen valores no nulos reportados en ese
ramo en la inspección realizada; la matriz distingue esa ausencia estructural.

| Familia | Utilidad propuesta | Restricción de comparabilidad |
|---|---|---|
| Identidad, ubicación, CIIU, régimen | Directorio y clasificación temporal | Fuente/edición/fecha; referencia 2025 separada de CIIU observado; no rellenar pasado con snapshot |
| Activos, pasivos, patrimonio, capital y cuentas detalladas | Estructura financiera, inversión y liquidez | Catálogo por año/ramo; stock al cierre; deuda financiera no equivale a todo el pasivo |
| Ventas, ingresos ordinarios, otros ingresos y totales | Evolución económica y márgenes | No intercambiarlos por nombre parecido; ingresos ordinarios ≠ ventas ≠ ingresos totales |
| Costos, gastos, depreciación y amortización | Estructura de costos y eficiencia | Totales/subtotales/hijos no se suman juntos; gastos ≠ total_gastos |
| Utilidades y tributos | Rentabilidad y resultados | Distinguir antes/después de impuestos, participación y operaciones continuadas/discontinuadas |
| Personal y beneficios sociales | Empleo y remuneraciones | Hermanos ambiguos siguen sin resolver; conteo reportado ≠ FTE ni empleo estimado |
| Ratios oficiales BI | Contraste y dato publicado | Preservar fórmula/unidad/fuente; no equiparar a ratios recalculados |
| Otras cuentas con etiqueta | Evidencia completa y nuevas variables | Retener en origen y catálogo; promoción a concepto requiere definición y ámbito explícitos |

Las cuentas homónimas exigen jerarquía y significado. Se mantienen `CONCEPT_LABELS`,
`CONCEPT_PARENT`, resolución por ramo y flags de derivación existentes; no reutilizar
el contrato antiguo que interpretaba códigos como globalmente estables. Los contratos
`financial/history.py` siguen siendo útiles para unidades y origen, pero su mapeo
legado `account.<codigo>` no reemplaza la taxonomía anual por ramo.

## 4. Conciliación aprobada

1. Identidad por expediente SCVS verificable; fila de origen por fuente, edición
   y localizador. RUC sirve como comprobación, no como unión aproximada. Mantener
   duplicados contradictorios en observaciones y declararlos ambiguos.
2. Particionar por empresa, ejercicio, concepto, ámbito y unidad. Solo candidatos
   equivalentes compiten. Moneda nominal USD, personas reportadas, coeficientes y
   días no se mezclan. Para cuentas, añadir ramo y versión de catálogo.
3. Usar la edición vigente de cada familia. No rescatar automáticamente un valor
   antiguo porque el vigente sea nulo. Valores históricos quedan disponibles para
   comparación, sin sumarse. Conservar la etiqueta de edición y usar fecha ISO verificada para prioridad;
   una fecha desconocida queda nula, sin inventarla desde el nombre del archivo.
4. Para stocks equivalentes: total publicado en balance; luego derivación existente
   con componentes completos/equivalentes; luego BI original vigente, BI tipado y
   ranking. Derivar solo con una identidad autorizada y flag explícito. Un total
   publicado prevalece sobre su suma parcial; si hay contradicción, se conserva.
5. Para ventas e ingresos/flujo de BI: original BI vigente parseado exactamente,
   BI tipado, ranking anual y balance **solo si se aprueba equivalencia de ámbito**.
   Una igualdad numérica no demuestra esa equivalencia. Ingresos ordinarios,
   ingresos totales, costo de ventas, gastos y utilidades mantienen ámbitos propios.
6. Cuarentena, ambigüedad y token inválido no son valores candidatos por defecto.
   Cero reportado sí es candidato. Reportado/derivado es un estado; inconsistencia
   es una alerta independiente. No inventar ceros ni completar ecuaciones por residuo.
7. Guardar valor elegido, todas las candidatas, regla/versionado, fuente, edición,
   registro, unidad, ámbito, flags y motivo si no hay valor. Si difieren más de
   USD 0,01, conservar selección propuesta y marcar discrepancia; ratios afectados
   quedan no elegibles por defecto. Personas: tolerancia cero; ratios: precisión
   declarada. No hay medias entre fuentes ni reconciliación que borre evidencia.
8. Preservar ratios oficiales como reportados. Los calculados usan operandos de
   definición compatible, fuentes trazables, denominador válido y calidad elegible.
   Las sumas sectoriales también informan cobertura y fuentes comparables.

El módulo `historical/consolidation.py` implementa parser exacto, resolución de
candidatas tipadas, bloqueo de ámbitos incompatibles, prioridad y discrepancias,
y primitivas de ratios/crecimiento. **Las 21 fórmulas están implementadas**
en `gold_indicators.py` y `gold_aggregates.py`, con pruebas sintéticas; no se
afirma ejecución completa sobre la cohorte real.

## 5. Variables e indicadores aprobados para Gold

Definiciones aprobadas, registradas también en `etl/datos/seleccion/propuesta_gold.json`:

- Todos los conceptos actuales de balance: activos/corriente/no corriente,
  efectivo, inventarios, pasivos/corriente/no corriente, patrimonio y capital;
  ingresos ordinarios/otros, costos/gastos y resultados por sus ámbitos; sueldos,
  beneficios y remuneraciones, separando administración/ventas donde se resuelva;
  participación e impuesto cuando exista cuenta no ambigua. Añadir **capital
  suscrito/asignado por etiqueta**, sin asumir código 601 global ni equivalencia
  con CAPITAL. Disponibilidad manda; las ambigüedades siguen nulas.
- Las 16 medidas monetarias BI: ingresos_ventas, activos, patrimonio,
  utilidad_an_imp, impuesto_renta, ingresos_totales, utilidad_ejercicio,
  utilidad_neta, gastos_financieros, gastos_admin_ventas, depreciaciones,
  amortizaciones, costos_ventas_prod, deuda_total, deuda_total_c_plazo y total_gastos.
  Empleo desde n_empleados original, contrastado con empleados del ranking.
- Ratios BI completos como valores oficiales separados de calculados. Preservar
  clasificación, ubicación, tamaño por ventas, denominadores y alertas; tamaño
  actual no se proyecta al pasado.
- **Todas las demás cuentas continúan consultables** por referencias y vistas
  lazy sobre la recuperación. Materializar solo conceptos aprobados; no duplicar
  físicamente decenas de millones de celdas cero en una nueva tabla larga.
  La elección de features no elimina información original.

| Indicadores propuestos | Fórmula y condiciones |
|---|---|
| Crecimiento ventas, activos y empleo | x_t/x_t−1−1, ejercicios consecutivos, misma definición, base>0; cero actual válido |
| Variación utilidad | utilidad_t−utilidad_t−1; no crecimiento porcentual con base negativa/cero |
| Márgenes neto y bruto | utilidad_neta/ventas y (ventas−costo_ventas)/ventas, ámbitos compatibles y ventas>0 |
| ROA y ROE sobre promedio | resultado/((saldo_t+saldo_t−1)/2); años consecutivos; ambos activos/patrimonios>0 según ratio |
| Liquidez y prueba ácida | AC/PC y (AC−inventarios)/PC; PC>0; inventario correcto, sin homónimo de deterioro |
| Capital de trabajo | AC−PC, USD nominal, operandos elegibles |
| Endeudamiento, autonomía y peso de corto plazo | pasivo/activo, pasivo/patrimonio, patrimonio/activo, PC/pasivo; denominadores válidos, autonomía admite patrimonio negativo |
| Rotación de activos promedio | ventas/activo promedio con ejercicios consecutivos |
| Ventas por empleado y remuneración media | ventas/empleados y gasto_personal/empleados; empleados>0, no FTE ni productividad VAB |
| Intensidad financiera y tasa impositiva | gastos_financieros/ventas e impuesto/UAI, unidades/ámbitos compatibles; UAI>0 |
| HHI de ventas dentro de cohorte | suma de cuotas al cuadrado; cobertura, categoría de referencia y composición explícitas |

No se aprobaron EBITDA, flujo de caja libre, valor agregado empresarial ni
crecimientos reales por reconstrucciones parciales: requieren cuentas/definiciones
verificadas. Se podrán proponer con evidencia sin restringirse a las antiguas 25.

Nominal/real: mantener todos los importes reportados como nominales. Una serie
real requiere índice/deflactor aprobado, período/base/unidad/edición y puente de
actividad documentados. No sumar componentes encadenados ni suponer que el deflactor
PIB mide precios de cada empresa. Si se usa como proxy común, etiquetarlo como
escenario metodológico. Falta de deflactor para 2025 deja el real nulo; no arrastrar
2024. La propuesta no genera valores reales antes de resolver esa elección.

La cobertura anual de insumos está en
`etl/datos/seleccion/cobertura_conceptos_anio.parquet` (2.408 perfiles anuales).
BI ofrece ventas y utilidad neta para sus 119.343 observaciones; gastos totales y
deuda no están reportados en 2012–2017, aparecen en 7.168 de 7.224 filas de 2018
y en todas las filas BI desde 2019. En 2015 solo 202 de 6.337 balances de cohorte
tienen el alias inventarios resuelto: la prueba ácida no tendrá cobertura total.
No buscar eliminar estos nulos mediante homologaciones especulativas.

El JSON propone **43 definiciones de medida por fuente**, con solapamientos,
**29 ratios oficiales conservados** y **21 indicadores calculados**. Los targets
y ámbitos separan ventas/ingresos ordinarios y utilidad neta BI/del balance.
No equivale a 43 variables conciliadas únicas ni a 21 fórmulas ya ejecutadas sobre todos los datos reales.

## 6. Estructura consolidada y relaciones

| Dataset lógico | Grano | Procedencia y relación |
|---|---|---|
| empresa | expediente | Identidad y pertenencia a cohorte; referencia 2025 y membresía anterior |
| empresa_anio | expediente/año | 123.439 claves observadas; CIIU/atributos por fuente, sin inventar años |
| cobertura_empresa_anio | expediente/año | Rejilla separada de 197.120 combinaciones; presencia y motivo desconocido de ausencia |
| observacion_fuente | source_id/edición/registro | FK a empresa/año cuando exista; ruta/hash a recuperación, calidad y cuarentena |
| medida_observada | observación/variable/ramo/ámbito | Conceptos aprobados tipados; resto de cuentas mediante vistas lazy; token o referencia al token, unidad y catálogo |
| medida_conciliada | empresa/año/concepto/ámbito/unidad | Selección y vínculo a todas las candidatas; discrepancias no borradas |
| indicador | empresa/año/indicador/versión | Fórmula y referencias a medidas insumo; motivos de no cálculo |
| agregado_cohorte | categoría/año/variable/ámbito | Totales, conteos, cobertura y sensibilidad de panel común |
| reem_estadistica | edición/año/territorio/actividad/variable/población | Estadística nacional sin expediente SCVS |
| bce_serie | edición/serie/período/base_precios/unidad | Contexto macro sin expediente; revisiones separadas |

La cohorte y los catálogos se referencian, no se replican por cada medida. Las
cuentas no se suman entre ramas ni padres/hijos. Clasificación de referencia y
clasificación histórica son dimensiones diferentes. Una tabla wide de features
puede derivarse de medida_conciliada para tesis/API, sin convertirse en fuente
primaria ni borrar medidas discrepantes.

Observaciones requieren source_id/edición/registro, expediente, ejercicio o
snapshot, ramo, hashes y flags. `observation_id` será determinista sobre
fuente/hash/edición/localizador. Las medidas añaden concepto, scope, unidad, valor,
tipo, token/localizador, estado y regla. Dinero conserva Decimal(38,6) cuando la
escala de fuente lo permite; no se trunca un token más preciso. Empleo es entero
no negativo. Ratios reportados conservan el token exacto y el redondeo de
calculados se versiona. Indicadores enlazan todas sus medidas insumo y versiones.

## 7. REEM y BCE: productos independientes

**REEM implementado en Plata:** 12.377.920 filas empresa 2012–2024, 1.241.279
empresa 2025 y 1.514.579 establecimientos 2025. El archivo 2006–2011 conserva
1.806.386 filas como contexto previo fuera del producto 2012–2025 y una clave
duplicada reportada; no se deduplica arbitrariamente. Hay 93 cuadros tabulados,
3.112 filas de valores y un índice independiente de 99 registros.

Gold REEM propuesto: número de empresas/unidades locales, plazas/empleo,
remuneraciones y ventas por actividad/territorio/tamaño/forma institucional donde
estén definidos. Elegir microdatos o tabulado oficial como producto distinguido;
no sumar ambos. Mantener diccionario/edición, cambios CIIU/DPA y población.
En 2025 ventas_totales tiene 258.836 nulos, no ausencia total de ventas. Importes
nulos y diferencias RIMPE conservan tratamiento separado. Anonimización impide
cruzar `id_empresa` con expediente/RUC o inferir identidad por rasgos.

**BCE implementado en Plata:** seis archivos, 100.802 filas. BAM PIB/TOU/MEI
2018–2024 provisional, retropolación desde 1965 y series trimestrales TOU/VAB
desde 2000. El producto usa la ventana disponible 2012–2025 y conserva origen
anterior. Una serie puede no cubrir todos esos años.

Gold BCE propuesto: PIB, VAB por industria, producción, consumo intermedio,
remuneraciones, empleo y componentes de demanda donde existan, separando
corrientes, volumen/encadenados, frecuencia, revisiones y población. Las unidades
(monedas, millones, personas, índices) y bases deben completarse desde metadatos
de cada hoja antes de comparar o derivar deflactores. CIIU/CIE/CPE no son códigos
intercambiables; J agregado no identifica TEC J61/J62/J63/J582. Un puente sectorial
explícito puede servir a contexto, nunca a asignar VAB macro a empresas.

No se ejecutaron agregaciones nacionales pesadas en esta fase. Los conteos REEM/BCE
proceden de metadatos Parquet y reportes existentes inspeccionados; no se afirma
una auditoría fila a fila equivalente a la realizada sobre los 45 recuperados SCVS.

## 8. Código reutilizado, comandos y controles

Se reutilizan los limpiadores históricos, resolución de catálogos por ramo,
`write_parquet`, SHA256, contratos de unidades/ratios y extracción existente.
`pipeline/consolidate.py` es el flujo legacy de tres tablas para la cohorte antigua;
no es el comando operativo de esta consolidación y no se ejecuta aquí. Los
reconciliadores SQL anteriores conservan referencias útiles, pero no se invocan
para cargar PostgreSQL ni reemplazan taxonomía, precisión o cohortes actuales.

Desde `etl/` (no desde la raíz), comandos de esta fase ya ejecutados:

```sh
uv run etl historico auditar-recuperacion \
  --recuperacion datos/seleccion/historico \
  --cohorte datos/seleccion/cohorte/empresas.parquet \
  --destino datos/seleccion/auditoria

uv run etl historico analizar-variables \
  --recuperacion datos/seleccion/historico \
  --auditoria datos/seleccion/auditoria \
  --destino datos/seleccion/analisis

uv run etl historico plan-consolidacion \
  --recuperacion datos/seleccion/historico \
  --auditoria datos/seleccion/auditoria \
  --analisis datos/seleccion/analisis \
  --destino datos/seleccion/propuesta_gold.json
```

Son reproducibles, no instrucciones para repetirlos sin motivo. Auditar lee
orígenes, salidas y matrices; analizar perfila todas las variables y contrasta
fuentes; plan-consolidacion escribe la propuesta JSON y una matriz de disponibilidad
anual de insumos, sin seleccionar ni calcular valores de Gold. La recuperación
original permanece bajo su manifiesto. No ejecutar `financieros`, `todo`,
`recuperar-cohorte`, `consolidar`, cargas SQL ni DAGs para preparar esta propuesta.
El materializador completo está implementado en `gold.py`, reutilizando el
reconciliador, parsers y catálogos anteriores. La generación completa real sigue
pendiente de ejecución humana. El contrato JSON conserva el estado histórico de
su propuesta; la aprobación actual está registrada aquí y en el manifiesto Gold.

Pruebas: parsers monetarios/empleo exactos, scopes/unidades incompatibles,
cuarentena, ambigüedad, cero frente a nulo, prioridad y conservación de
candidatas, versiones, crecimiento con años ausentes, denominadores y auditoría
end-to-end con fallo de hash inducido. Las tres pruebas legacy omitidas requieren
Gold anterior ausente y una ruta Bronze retirada; no se fabrican esos productos
para aprobarlas. Las pruebas con DB/runtime no forman parte de esta verificación.
Resultado de esta fase: **70 pruebas históricas aprobadas, 3 omitidas**, Ruff y
formato de todo ETL aprobados. No se ejecutó la suite completa con SQL.

## 9. Reevaluación de las 50 historias

Se mantienen los IDs. Esta tabla describe código y evidencia inspeccionados,
no actualiza Linear ni aprueba las actividades diferidas. Las estimaciones viejas
no se reutilizan: deben reestimarse tras aprobar y medir Gold. Las dependencias
son técnicas actuales, no la numeración ni el requisito anterior de instalar
Airflow/dbt antes de cualquier procesamiento local.

| ID | Estado real / evidencia | Próximo criterio y dependencia vigente |
|---|---|---|
| MB-01 | Inventario: cierre local histórico con reserva | Conservar 310/312 exactos y dos ediciones distintas; solicitudes externas independientes |
| MB-02 | Arquitectura: entrega documental histórica | Este plan actualiza B local; revisión compartida antes de tocar ADR/contratos |
| MB-03 | Contratos: código y fixtures presentes | Completar ámbitos/unidades históricos; fuente/edición y licencias antes de publicar |
| MB-04 | 518 pass/17 skip en pruebas aisladas; despliegue manual 0022–0027 y verificaciones finales registrados en §22; PR #4 tuvo CI verde en run #19 antes de este cambio | Verificación ampliada de DAGs incorporada al workflow; ejecución remota posterior a este cambio pendiente; skips no cuentan como éxitos |
| MB-05 | Compose/env/volumen único; public30/airflow60; reinicio controlado completado según cierre §22 | Prueba de instalación vacía integral pendiente; no recrear la base existente |
| MB-06 | Alembic 0027 head; 90 tablas, identidad estable y retiros aprobados ejecutados | Revisiones futuras/compatibilidad contractual A de cifras_anuales siguen sujeta a acuerdo; persistencia conservada |
| MB-07 | Plata financiera completa ejecutada y auditada; SQL 14-12-2026: 350 empresa-años con `balance_descuadrado` (de 123.439, 0,28%), 648 con `source_discrepancy`, ambos conservados como flag, no corregidos ni descartados | Conservar alertas y cuentas; parser futuro de empleo corregido sin regeneración |
| MB-08 | dbt build real: 21 modelos/3 pruebas aprobados; invocation `b49204ed-6f34-49f1-967b-03234a3b3662` (§22) | Próximos cambios analíticos requieren nuevas pruebas; sin reconstruir Gold |
| MB-09 | authored-fixtures-v1 aplicada: 51 archivados/315 distribuciones; 12 filas Serving preservadas en evidencia; cero activables/descargables | Retención histórica de metadata según política; publicaciones reales mantienen integridad física |
| MB-10 | FastAPI1.6 desplegada; smoke Gold HTTP:19 datasets/14.080 empresas, Decimal/linaje y anonimato401 (§22) | Pruebas de carga concurrente sostenida siguen pendientes |
| MB-11 | Frontend financiero: diferido | Depende de API/Gold disponibles; portal contiene documentación, no producto validado |
| MB-12 | Runtime 0027 y DAG `observatorio_gold_consumption` ejecutado con éxito en `consumo_gold_20261208T192614Z`; seis DAGs operativos adicionales implementados, todos manuales, con verificación de inventario/grafo incorporada a CI | DAGs nuevos implementados, no ejecutados; CI remoto posterior al cambio pendiente. Integraciones sin código/fuente aprobada permanecen pendientes (§23) |
| MB-13 | CKAN: pendiente de integración comprobada. Viabilidad local investigada 14-12-2026 (sin desplegar nada): técnicamente factible en Docker dentro del mismo `docker-compose.yml` -- la pila oficial agrega CKAN + Solr (índice) + Redis (caché/cola), ningún servicio nuevo necesita una BD propia distinta: CKAN puede usar un esquema propio en `observatorio_local` (mismo patrón que el esquema `airflow`, rol dedicado), no una base nueva | Compatibilidad y servicio solo después de datos/publicación autorizados. Bloqueo real no es técnico: ADR0009 (arquitectura híbrida CKAN + plataforma propia) sigue como borrador suspendido sin acuerdos aprobados -- no se decide ni se implementa unilateralmente sin esa revisión compartida |
| MB-14 | Metadata/licencias CKAN: diseño pendiente | Depende de contratos, licencias y 13; poblaciones/unidades por distribución |
| MB-15 | Outbox de releases existe; sincronización CKAN no acreditada | Depende de 09/14; no confundir evento SQL con publicación CKAN completa |
| MB-16 | Integración visual CKAN: diferida | Depende de catálogo/API; no bloquea Gold |
| MB-17 | Directorio permanente consume identidad Gold activa en public; catálogo completo A–U incorporado | Tecnología sigue J61/J62/J63/J582; agregado J es Información y comunicación; temporalidad conservada |
| MB-18 | Almacenamiento duplicado retirado por bloques aprobados; fórmulas Python canónicas y Gold conservados; no se regeneró Plata. SQL 14-12-2026: el defecto de empleo cuantificado — `gasto_personal`/`remuneraciones_otros_trabajadores`/`participacion_trabajadores` faltan en 123.302 observaciones cada una (de 5.238.661 en `gold_medida_conciliada`); confirmado como ausencia en el balance original, no error de cómputo | Defecto histórico de empleo en Plata requiere reparación en trabajo futuro con datos/versionado autorizados |
| MB-19 | Identidad estable, contrato ranking conservado; `cifras_anuales` física preservada por compatibilidad A | Retiro futuro únicamente tras revisión contractual compartida |
| MB-20 | Gold intacto:113 artefactos/30.144.987 filas lógicas y14.080 empresas; consolidated_model_verified tras cutover | No hay cargas pendientes; perfiles/CKAN/frontend y concurrencia quedan fuera de este cierre |
| MB-21 | Piloto nuevo implementado 14-12-2026 sobre `fuentes/company_profiles.py` + `procesamiento/company_profiles.py` + 3 comandos CLI (`seleccionar-piloto-perfiles`, `capturar-perfiles`, `extraer-perfiles`); universo real de 50 empresas (10/categoría) ya seleccionado por SQL contra Gold activo, sin tocar el pipeline antiguo | Capturar sobre dominios verificados por un humano (aún no suministrados); cobertura objetivo toda la cohorte queda para después del piloto |
| MB-22 | Identidad de dominio resuelta por política, no por código: `seleccionar-piloto-perfiles` deja `dominio_verificado` vacío a propósito; `capturar-perfiles` nunca busca ni adivina, solo captura lo que un humano ya llenó en ese CSV | Falta la verificación humana real de los 50 dominios antes de la primera captura |
| MB-23 | Recolector nuevo (`fuentes/company_profiles.py::capture_domain`/`capture_pilot`): robots.txt + `Crawl-delay`, páginas candidatas solo desde el sitemap declarado (filtradas por "nosotros"/"productos"/"servicios", nunca rutas adivinadas), 3s mínimo por dominio, máximo 3 dominios a la vez, reintento silencioso ausente (un fallo de red se registra, no se reintenta solo) | Probado con fixtures locales (7 pruebas); falta la primera corrida real contra dominios verificados |
| MB-24 | Extracción nueva (`procesamiento/company_profiles.py::extract_fields`): JSON-LD Organization primero, meta `og:*`/`description`/`<title>` después, secciones "Misión"/"Visión"/"Productos"/"Servicios" al final; cada campo recuerda su fuente, nunca se completa sin evidencia | Probado con fixtures locales (3 pruebas); falta extraer sobre HTML real de las 50 empresas |
| MB-25 | PDF/activos: capacidad legacy retirada; `extract_fields` toma la URL del logo (JSON-LD/`og:image`/favicon) pero no descarga ni almacena el archivo todavía | Diseñar de nuevo: MIME, límites y derechos; nuevos logos/documentos requieren fase de enriquecimiento |
| MB-26 | Muestra por categoría implementada: `select_pilot_universe()` toma las 10 empresas de mayor venta 2025 por cada `categoria_referencia` (TEC/G/C/M/K), verificado contra Gold real (50/50) | No restringe recuperación financiera; evaluación de qué dominios resultan verificables sigue pendiente de la revisión humana |
| MB-27 | Campos institucionales: `mision`/`vision` se extraen solo de secciones de texto con encabezado literal ("Misión"/"Visión"); sin esas palabras, el campo queda `null` -- nunca se infiere de otro texto | Depende de 21/24/25/26; falta medir cobertura real sobre las 50 empresas capturadas |
| MB-28 | Campaña de perfiles nueva no ejecutada contra dominios reales (solo fixtures) | Lotes/revisión y completitud por campo; depende de que se completen los 50 `dominio_verificado` |
| MB-29 | Backend nuevo: `consolidate_profile()` fusiona las páginas capturadas en un registro por empresa con `estado_verificacion` (`completo`/`parcial`/`sin_evidencia`) y hash de contenido para detectar cambios; sin API ni tabla Gold todavía | Diseñar la publicación (API/Postgres) tras validar el piloto con captura real |
| MB-30 | IA de extracción: evaluación opcional pendiente | No dependencia de Gold ni requisito obligatorio; aprobar solo si mejora corpus verificable |
| MB-31 | Expansión de perfiles: pendiente; el piloto de 50 (10/categoría) ya tiene universo real seleccionado, base para medir antes de escalar | Objetivo 14.080; medir lotes y límites después de revisar el piloto; no tratar 50 como límite de datos |
| MB-32 | REEM Plata/contratos y tests presentes | Conservar drift y duplicado previo; validar definiciones/población antes de agregado nacional |
| MB-33 | REEM estadístico Gold ejecutado, validado y persistido; vista Gold presente; SQL 14-12-2026: 33.256 filas, 2012-2025 completo | Exponer producto independiente con definiciones/unidades; no enlazar IDs anonimizados SCVS |
| MB-34 | Establecimientos 2025 y tabulados preservados | Validar grano, cobertura y cambios DPA; extensión 2006–2011 separada |
| MB-35 | ENESEM: investigación histórica, sin pipeline actual acreditado | Discovery/contrato y diseño muestral antes de integrar; no bloquea SCVS |
| MB-36 | Estimación ENESEM pendiente | Depende de 35, ponderadores y reproducción de tabla oficial; población separada |
| MB-37 | SRI: pendiente de pipeline vigente verificado. Discovery 14-12-2026: portal de datos abiertos propio desde nov-2025 (`sri.gob.ec/datasets`) con catastro RUC, facturación electrónica/física, vehículos y recaudación en CSV, acceso gratuito sin permisos especiales; no se confirmó una API REST documentada | Contrato/esquemas y agregados; fuente opcional no bloquea Gold actual. Falta verificar directamente el portal (estructura real de archivos, cobertura histórica, diccionario de campos) antes de diseñar un conector |
| MB-38 | PIB nominal BCE Gold ejecutado/validado/persistido y vista presente. 14-12-2026: `gold_context.py::materialize_context()` ahora también integra `retropolacion_1965_2024p.xlsx` (hoja "Retro PIB nominal", unidad verificada contra su propia hoja "Indice": "Producto Interno Bruto (millones de USD)") para 2012-2017 -- el hueco que dejaba `bam_pib_2018_2024p.xlsx`. Verificado: los valores 2018-2024 de ambas fuentes coinciden exactamente (107478.961/.../123802.374), confirmando que es la misma serie oficial, no una aproximación. `bam_pib` sigue siendo la fuente de 2018-2025; no se sustituye. Prueba nueva `test_context_materialization_fills_bce_gap_from_retropolacion` (6/6 en el módulo) y verificación directa contra los datos Plata reales: 481 filas, 2012-2025 sin huecos, mismo esquema que la tabla `gold.bce_serie` ya migrada (sin columna nueva; `hoja` ya distingue el origen). No se regeneró el release Gold activo -- el cambio vive en el código de materialización, pendiente de una nueva materialización autorizada para que el PIB 2012-2017 llegue a Postgres | Otras series/puentes/deflactor pendientes; mantener nominal. Próximo paso real: autorizar una materialización/activación Gold para publicar el PIB 2012-2017 |
| MB-39 | SERCOP: integración histórica por edición pendiente. Discovery 14-12-2026: SERCOP publica contratación pública en formato OCDS vía su Plataforma de Contrataciones Abiertas Ecuador (convenio con Open Contracting Partnership, actualización mensual); no se confirmó en 2026 la URL/autenticación exacta de la API | RUC y grano contrato/proveedor; acceso/fuentes comprobables antes de sumar montos. Falta visitar el portal directamente para confirmar endpoints, límites y cobertura histórica |
| MB-40 | ARCOTEL: discovery/conector pendiente. Discovery 14-12-2026: no se encontró portal de datos abiertos ni dataset descargable (CSV/API); solo boletines estadísticos mensuales/trimestrales en PDF, con equipo de datos abiertos bajo el Acuerdo Ministerial 035-2020 y solicitudes gratuitas vía gob.ec | Verificar recurso/periodicidad/actividad; dlt no es requisito del pipeline local. Sin fuente máquina-legible confirmada, no corresponde diseñar un conector todavía |
| MB-41 | SEPS: integración y catálogo pendiente. Discovery 14-12-2026: portal de estadísticas (`estadisticas.seps.gob.ec`) y tablero de datos (`data.seps.gob.ec`) con boletines financieros y bases de datos del sector financiero popular y solidario (cooperativas), régimen distinto de SCVS | Régimen/cuentas/periodos propios; no homologar por código con SCVS. Falta confirmar formato de descarga, cobertura histórica y diccionario de cuentas |
| MB-42 | Acceso SB: solicitud externa histórica. Discovery 14-12-2026: no se encontró API ni portal de datos abiertos oficial de la SB; ASOBANCA DataLab es una herramienta privada de la banca, no un servicio oficial de la SB -- confirma que la solicitud formal sigue siendo la vía correcta | Revisar respuesta cuando exista; no bloquea otras fuentes ni esta aprobación |
| MB-43 | SB: integración condicionada a acceso/contratos | Depende de 42; incorporar solo periodos realmente obtenidos |
| MB-44 | SENAE/SENADI/ACTI: discovery pendiente | Go/no-go por identificadores, licencia, grano y valor; sin ampliar alcance por defecto |
| MB-45 | Consumo privado de 19 productos y directorio público con membresía Gold, mismo contrato | Finanzas públicas Gold/multifuente requieren revisión contractual/licencias; sin cruce REEM–SCVS |
| MB-46 | Dashboard: pendiente y diferido | Después de 45 y superficies de catálogo/perfiles; no bloquea datos |
| MB-47 | 16 consultas/8 lectores por proyección y análisis ASGI: p95 33,55/95,58/105,56 ms (§21) | Medición local acotada; no acredita despliegue 1.6, carga sostenida ni un SLO productivo |
| MB-48 | Un único primitive streaming de respaldo/restauración; pruebas con fixtures | No se crearon backups reales ni se declara recuperación total de producción validada |
| MB-49 | Roles B NOLOGIN; sesiones B postgres; 39 propietarios/ACL de vistas y permisos físicos conservados | Excepción académica local; rol_asistente/credencial intactos; autenticación conservada |
| MB-50 | Transferencia y evaluación académica: pendientes | Protocolo, evidencia incremental y límites; requiere datos/servicios realmente validados |

La secuencia operativa actual es 18/19 auditados → 20 ejecución/revisión de Gold local →
modelo/carga y API → orquestación/dbt y publicación → enriquecimiento y superficies,
según autorizaciones. Contexto estadístico y discovery pueden prepararse sin
forzar un despliegue. Historias de infraestructura no son requisitos artificiales
para las transformaciones de archivos.

## 10. Evidencias históricas conservadas y reservas

| Corte | Evidencia y alcance, sin trasladar sus cifras a la cohorte actual |
|---|---|
| Noviembre 2026 | Cohorte anterior 14.029, piloto 500 y 118.803 cifras legacy; origen del diagnóstico, no cobertura actual |
| MB-01 | Cierre local con reserva histórica: 310/312 recursos exactos y dos ediciones diferentes; solicitudes Bancos/SERCOP independientes |
| MB-02/03/04 | Dirección documental, contratos y gate iniciales; permisos/alcance no equivalen a plataforma desplegada |
| MB-05/06/07/08/09/10 | Implementaciones locales de almacenamiento, control, financiero, releases y API; revalidación pendiente con nuevo modelo/cohorte |
| MB-12 | Runtime Airflow activo y tres DAGs legacy presentes; no flujo Gold integrado validado | No disparar DAGs en auditoría; futura orquestación debe consumir Gold Python/proyecciones |
| MB-17 | Identidad Gold accesible y reportes legacy desacoplados de IDs de historias | Migrar consumidor público/core sin perder temporalidad ni atribuir datos de captura al pasado |
| MB-18 | Contratos/semántica aprobados; reportes funcionales fuera de MB-NN | No repetir conciliación pesada; dividir adaptador grande con fixtures representativas |
| MB-19 | Backfill por fuentes con 237.990 filas Silver y 228.744 claves Gold por fuente; no 228.744 empresa-año únicas de esta cohorte |
| 05-12-2026 | Plata financiera v2: 1.398.926 filas, 14 ejercicios, sin rechazos ni duplicados por año reportados; alertas conservadas; cohorte BI adoptada tras 79 diferencias verificadas |
| 06-12-2026 | Recuperación humana auditada: 45 archivos y 123.439 empresa-año; defecto de parseo de empleo identificado sin alterar archivos |

Informes y evidencias originales permanecen en `implementacion/MB-NN/`:
[MB-01](implementacion/MB-01/INFORME_MB-01.md),
[MB-02](implementacion/MB-02/INFORME_MB-02.md),
[MB-03](implementacion/MB-03/INFORME_MB-03.md),
[MB-04](implementacion/MB-04/INFORME_MB-04.md),
[MB-05](implementacion/MB-05/INFORME_MB-05.md),
[MB-06](implementacion/MB-06/INFORME_MB-06.md),
[MB-07](implementacion/MB-07/INFORME_MB-07.md),
[MB-08](implementacion/MB-08/INFORME_MB-08.md),
[MB-09](implementacion/MB-09/INFORME_MB-09.md),
[MB-10](implementacion/MB-10/INFORME_MB-10.md),
[MB-12](implementacion/MB-12/INFORME_MB-12.md),
[MB-17](implementacion/MB-17/INFORME_MB-17.md),
[MB-18](implementacion/MB-18/INFORME_MB-18.md),
[MB-19](implementacion/MB-19/INFORME_MB-19.md).
La validación y selección anteriores se preservan en
[JSON de evidencia](implementacion/MB-20/evidencias/VALIDACION_PLATA_SELECCION_20261205.json)
y las [79 diferencias individuales](implementacion/MB-20/evidencias/CAMBIOS_COHORTE_BI_20261205.csv).
Los resultados actuales verificables están en `datos/seleccion/auditoria`,
`datos/seleccion/analisis` y `datos/seleccion/propuesta_gold.json` dentro de `etl/`.

ADR [0002](../adr/0002-postgresql-esquemas-roles.md),
[0003](../adr/0003-contrato-primero.md),
[0006](../adr/0006-bloque2-company-profile-en-b.md),
[0008](../adr/0008-infraestructura.md) y
[0009](../adr/0009-arquitectura-hibrida-componente-b.md) conservan su estado compartido.
El destino AWS contemplado históricamente no se configura aquí ni sustituye la
restricción actual de desarrollo local. Cambios compartidos requieren revisión.

Esta revisión no acredita restauración actual de SQL, ejecución nueva de DAGs,
publicación CKAN, campañas de scraping ni cobertura corporativa completa. La
aprobación de Gold no debe confundirse con su ejecución real ni el cierre de las 50 historias.


## 11. Gold local ejecutado y validado — línea base obligatoria

**Implementado:** comando `etl historico gold`, planificación `--plan`, consulta
lazy de cuentas adicionales y `etl historico verificar-gold`. No hay escritura
SQL ni llamadas a Airflow, dbt, scraping o CKAN. La generación completa fue
ejecutada por el usuario y validada con `verificar-gold`; los fixtures siguen
separados del release real.

### Publicación, idempotencia y controles

Cada ejecución verifica SHA256 de orígenes/salidas recuperados, cohorte, auditoría,
contrato, catálogos y código; incorpora hashes de los contextos y sus diccionarios.
La huella de entrada determina un release inmutable. Las ediciones se fijan a
nivel de dataset, no solo por empresa: una clave desaparecida de BI vigente no
resucita desde una edición anterior. Se conserva como candidata archivada.

Se procesan ejercicios por separado, con proyección de columnas y escrituras
Parquet por lotes. `observacion_fuente`, `medida_observada`, `medida_conciliada`,
`ratio_oficial`, `indicador`, `agregado_cohorte` e `indicador_categoria` se
particionan por año; los snapshots tienen una partición independiente con año
nulo. `empresa_anio` mantiene CIIU/categorías observados como colecciones y un
flag de discrepancia entre fuentes, sin inventar una clasificación única.

El empleo se parsea desde `n_empleados` original con precisión exacta y claves
empresa/año/edición; las candidatas de BI tipado, rankings y archivos antiguos
permanecen trazables. No se redondean fracciones para fabricar personas enteras.
Los ratios oficiales conservan token exacto, fuente y origen; la copia Float64
de Plata se identifica como tal. La columna numérica de ratios se redondea a
12 decimales con ROUND_HALF_EVEN, conservando el valor exacto y un flag.

Cada indicador no calculable conserva motivo e IDs de operandos. Remuneración
media solo usa un total publicado inequívoco GASTOS DE PERSONAL cuando exista;
no se fabrica un total sumando sueldos/beneficios incompletos. Capital suscrito
se localiza por etiqueta y ramo, no por el código 601 global. Las cuentas no
promovidas se consultan con `gold.lazy_accounts(destino, source_id, variables)`;
la función verifica el índice y el hash del archivo referenciado antes del scan.

Los agregados distinguen suma reportada de suma elegible, nulos frente a ceros,
miembros de cohorte, observados del panel y cantidad de valores disponibles.
Incluyen tres paneles: disponible, común observado y común por variable elegible
en todos los ejercicios. Publican denominadores y cobertura de cohorte/panel.
El HHI usa solo ventas elegibles no negativas, etiqueta explícitamente la
población como cohorte SCVS y no representa concentración del mercado nacional.
Sin valores, el agregado es nulo; cero solo si hay valores que suman cero.

Los controles previos a publicar verifican grano y candidatas elegibles,
pertenencia y claves empresa-año, conservación de las observaciones, 20 registros
de indicador por empresa-año más HHI por categoría/panel, procedencia de operandos,
intervalo del HHI y ausencia de ceros artificiales. El manifiesto informa estados
de conciliación/indicadores y empleo seleccionado desde originales.

La salida se construye bajo `.staging/`; el puntero `current.json` cambia mediante
reemplazo atómico solo después de cerrar y verificar todos los archivos. Un fallo
deja `failure.json` sin publicar ni sustituir el Gold anterior. Un lock impide dos
escritores. Un release idéntico se verifica y reutiliza sin recalcular. Si un
proceso muere abruptamente puede quedar lock/staging: inspeccionarlos antes de
retirar manualmente; no borrar datos o releases automáticamente. Los directorios
parciales no se consumen mediante glob, solo a través del puntero validado.

### Contextos estadísticos materializables

REEM produce conteos nacionales y por sección/provincia de empresas y unidades
locales, ventas/remuneraciones y empleo/plazas equivalentes solo con definición y
unidad verificadas en los diccionarios de cada edición. No hay cruce con SCVS.
Se verificaron de forma ligera los cuatro campos en los diccionarios reales de
2012–2024 y 2025. Monetarios permanecen Decimal; equivalentes de empleo Float64
se decimalizan a 18 posiciones con comprobación de round-trip, para suma
reproducible sin pérdida adicional ni redondeo a personas enteras. La precisión
heredada queda declarada. Se rechazan identidades vacías y duplicados anuales;
los nulos/invalidaciones y la cobertura se informan por estadístico.

Los 93 tabulados oficiales se preservan en producto separado, con token, título,
unidad verificada cuando sea identificable y elegibilidad estadística. No se
suman con microdatos ni se convierten porcentajes publicados en coeficientes.

BCE materializa las hojas nominales verificadas de PIB por gasto, producción e
ingreso de BAM 2018–2024(p): el encabezado original confirma millones de USD.
Se preservan serie/período/provisionalidad, hoja y registro; no se suman totales
y componentes. Otras hojas/series siguen referenciadas con motivo de diferimiento
si falta unidad/base de precios/puente verificado. No se genera ajuste inflacionario
empresarial ni se mezclan series encadenadas con importes nominales.

### Ejecución completa comprobada; no repetir generación

`etl/datos/seleccion/gold_verificacion.json` y el manifiesto sellado confirman:

| Resultado | Valor |
|---|---:|
| Estado | `validated_local_gold` |
| Empresas / empresa-año | 14.080 / 123.439 |
| Observaciones conservadas / archivos | 656.681 / 113 |
| Medidas candidatas / conciliadas | 10.866.263 / 5.238.661 |
| Empleo recuperado de BI original | 119.343 |
| Indicadores calculados / no calculables | 1.899.134 / 569.646 |
| Ratios oficiales, contando fuentes y ediciones | 10.382.174 |

Huella: `cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3`.
SHA256 del manifiesto: `4141cdebc38c7085f7b33cc6fd6fd1b3a52378a477969741d0cf56c7cdb710e3`.
El release contiene los 20 indicadores empresariales por cada clave observada
(2.468.780 registros) y 210 registros de HHI separados. Las cifras oficiales
cuentan observaciones por edición; no son empresa-año adicionales.

La auditoría posterior comprobó hashes de los 113 artefactos y 45 referencias
persistentes; valores, claves, conceptos, ámbitos, unidades y alertas de las
candidatas seleccionadas; conservación de cuarentenas/alertas desde la observación;
operandos calculados de la misma empresa y ejercicio actual/anterior; versiones,
motivos de no cálculo y cobertura por indicador/ejercicio. No recalculó fórmulas.
Se conservan 648 discrepancias entre fuentes y 3.860 medidas conciliadas con
`balance_descuadrado`: son medidas, no 3.860 balances distintos.

**Limitación comprobada:** remuneración media no tiene valores calculables:
123.439 registros conservan el motivo correspondiente. No hay un total de gasto
personal que cumpla la definición para promoverlo; no sumar componentes ni
inventar equivalencias. Prueba ácida tiene 55.701 valores; ventas por empleado,
119.085; crecimiento de ventas, 90.226. Los faltantes no bloquean la conservación.
Los 29 ratios oficiales mantienen definición, unidad, origen, edición y estado;
su cobertura por ejercicio/origen se audita independientemente de los calculados.

## 12. Preparación relacional histórica — estado de ejecución vigente en §15

### Autoridad y responsabilidades

Python conserva la autoridad de homologación, conciliación e indicadores del
Gold aprobado. La integración es una proyección de sus valores almacenados,
no una segunda implementación del ETL. Alembic administra tablas persistentes;
SQLAlchemy describe el contrato de inserción/consulta; dbt crea vistas SQL y
pruebas de integridad; FastAPI lee resultados sin calcularlos. No se modificaron
ADR compartidos, contratos A/B ni snapshots OpenAPI.

El contrato físico `etl/src/etl/contracts/definitions/gold_relational_v1.json`
describe los 19 datasets reales. `warehouse/gold_schema.py` construye su metadata:
19 tablas más `gold.release` y `gold.artifact`, dentro de `observatorio_local`.
Es una versión de estructura física, no una copia de las fórmulas aprobadas.
La nueva revisión `0016_local_gold` utiliza SQL congelado; revisiones 0001–0015
permanecen intactas. El downgrade rechaza bases que contienen releases.

- Claves siempre incluyen release; empresa/empresa-año y observaciones/candidatas
  se relacionan mediante claves verificables. Snapshots conservan año nulo.
- Cada fila conserva clave de release/artefacto y posición; la ruta/huella se
  recupera por FK. Cada artefacto conserva su hash y conteo una sola vez.
- NUMERIC(38,6)/(38,12), texto exacto, token original, arrays nativos, estados,
  alertas, selección, IDs de candidatas/operandos y ediciones permanecen disponibles.
- Contextos REEM/BCE no reciben FK a empresas SCVS. Catálogos y contextos cuyo
  grano original puede repetirse usan artefacto/fila; no se deduplican arbitrariamente.
- Las cuentas adicionales permanecen referenciadas; no se copian los Parquet anchos.
- No se otorgan permisos de API ni se promueve un release público por validar Gold.

`warehouse/gold_load.py` prepara COPY nativo por lotes, transacción única,
lock por release, comprobación de huella/hashes/conteos, reutilización idempotente
y transición `loading -> validated`. Triggers impiden modificar filas y releases
validados. No llama Alembic ni regenera datasets. La carga exige rol_datos,
base observatorio_local y declaración previa del espacio disponible.
**COPY, DDL estructural, guardas y FK se comprobaron con fixtures en pg_temp**
de la misma instancia/BD, siempre con rollback. No se aplicó la revisión 0016,
no existe el esquema gold y no se cargaron filas Gold productivas.

### dbt y API preparados, sin nuevas superficies públicas

En el único proyecto `analytics/`, `gold_enabled: true` habilita ocho vistas de
proyección y dos pruebas; deshabilita modelos/pruebas legacy para esa ejecución.
`gold_release_id` fija la huella; las vistas filtran estado SQL validado. Ninguna
recalcula ratios/agregados. Se comprobó `dbt parse` en ambos modos sin conexión SQL.
El modo legacy se conserva para compatibilidad y no valida la nueva cohorte.
Se corrigió el backfill para usar analytics/ y aislar su familia mediante variables;
el runner financiero también limita su grafo. No utilizarlos para integrar Gold.
El sellado/publicador dbt anterior tampoco se adopta como validador del nuevo flujo.

`api/repositories/gold.py` prepara un lector interno con release explícito y
valores Decimal, sin registrar rutas ni conceder permisos públicos. El OpenAPI
1.3.0 continúa idéntico. El consumo HTTP del nuevo producto y su promoción se
resolverán después de la carga validada y revisión de compatibilidad.

### Plan, capacidad y comandos de revisión

Los 113 archivos representan **30.144.987 filas** de 19 datasets, no 30 millones
de observaciones empresa-año. Las dos tablas de control agregan un release y
113 artefactos. La reserva inicial uniforme de 28,75 GiB era una estimación sin
muestreo. La sección 13 la sustituye por mediciones acotadas y extrapolaciones
explícitas del diseño normalizado; el bloqueo de capacidad permanece.

Comandos de solo lectura ya ejecutados desde `etl/` (los informes originales
Gold/recuperación permanecen intactos):

```sh
uv run etl historico auditar-semantica-gold \
  --destino datos/oro/historico \
  --huella cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3
uv run etl historico plan-integracion-gold \
  --destino datos/oro/historico \
  --huella cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3
```

**Preparados, NO ejecutar hasta aprobación:** confirmar primero revisión Alembic
actual 0015, rol/BD y capacidad. Las fixtures transaccionales ya fueron ejecutadas;
la aplicación productiva de 0016 y la carga completa siguen sin autorizar.
La migración crea estructura vacía; la carga consume exclusivamente el release
sellado y publica el estado SQL solo al terminar las verificaciones.
`GOLD_DB_FREE_BYTES` debe contener bytes libres comprobados del volumen destino.

```sh
# Desde etl/, solo en la fase aprobada y con ETL_BASE_DE_DATOS configurado.
uv run alembic upgrade 0016_local_gold
uv run etl historico cargar-gold \
  --destino datos/oro/historico \
  --huella cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3 \
  --espacio-disponible-bytes "$GOLD_DB_FREE_BYTES" \
  --medicion datos/seleccion/almacenamiento_gold.json
```

Aceptación SQL pendiente: transacción confirmada, conteos por tabla/artefacto
idénticos al plan, FK y estados válidos, exactitud Decimal/tokens/arrays, rollback
ante fallo, reejecución sin duplicación y pruebas dbt sobre el release fijado.
No ejecutar Airflow, scraping o CKAN. No se cierra una historia por preparar código.

### Verificación de esta preparación

Verificación anterior conservada: 121 pruebas ETL y siete API antes del diagnóstico
de almacenamiento. Verificación actual: **141 pruebas ETL aprobadas, seis omitidas**
(al ampliar la selección de pruebas se incluyen tres SQL legacy sin URL explícita,
además de las tres históricas). **24 pruebas API aprobadas, ocho omitidas** por
contexto privado de integración no configurado. Ruff/formato aprobados.

TestClient se bloquea dentro del sandbox en el portal AnyIO, antes del request/BD;
la misma prueba y la suite API pasan fuera del sandbox. No se cambió la aplicación
ni se sustituyó la prueba por un mock para declararla aprobada. La advertencia de
Starlette sobre httpx es independiente; no se actualizaron dependencias.

`dbt parse` comprobó el modo Gold y el histórico legacy aislado, sin dbt build/test.
Los permisos de publicación/API sobre el producto real siguen pendientes.

## 13. Auditoría de almacenamiento y optimización comprobada

### Mediciones reales del host y runtime

- Partición ext4 del host y volumen PostgreSQL: unos 269 GiB totales, **10,49 GiB
  disponibles** al cierre de la medición (96% ocupado). `/tmp` es tmpfs: liberar
  sus archivos no libera la partición raíz. No se modificaron particiones.
- Docker informa 13,12 GB de imágenes (3,874 GB recuperables), 12,94 GB de caché
  de construcción (5,097 GB recuperables), 4,296 GB de volúmenes (3,298 GB
  recuperables), y 103,2 MB de capas de contenedores. Son unidades decimales y
  cifras del daemon: no sumar categorías recuperables sin considerar capas
  compartidas. Hay recursos de otros proyectos, fuera del alcance de B.
- `observatorio_datos_postgres`: 157,7 MB informados por Docker; directorio PGDATA
  medido aproximadamente 150,6 MiB. `observatorio_almacenamiento`: 0 B informados,
  con tres consumidores; no es una copia adicional de Gold.
- `observatorio_local`: **38.902.807 bytes**; `airflow_metadata`: 11.009.047 bytes;
  `postgres`: 7.740.439 bytes. Airflow es metadata técnica, no otra BD empresarial.
- WAL residente medido: **80 MiB**; max_wal_size 1.024 MiB, min_wal_size 80 MiB,
  archive_mode off, wal_compression off, full_page_writes on, sin slots de
  replicación. max_wal_size es un objetivo blando, no un límite duro.
- ETL datos: aproximadamente 18 GiB; Bronze 15 GiB, Plata 1,8 GiB, recuperación
  251 MiB, Gold 1,3 GiB. Gold tiene un solo release y staging vacío (4 KiB de
  directorio). No hay una segunda copia SQL de este Gold.
- `.local/`: 2,7 GiB (incluye almacenamiento histórico de 1,5 GiB y caché/runtime
  anterior). `.git/objects`: 2,9 GiB, con historia que usa la referencia de cohorte;
  no se poda ni altera Git. Cachés personales del host suman unos 13 GiB y no se
  borran automáticamente ni se consideran espacio disponible.

Se verificaron montajes y consumidores con docker inspect/system df/ps y tamaños
con df/du. No se crearon contenedores, volúmenes, backups, esquemas persistentes
ni bases adicionales; no se eliminaron imágenes, capas, archivos o datasets.
Los recursos sin contenedor asociado son candidatos a investigación, no evidencia
suficiente para borrar datos. Cualquier liberación requiere autorización concreta.

El barrido adicional `du -x` midió 169,09 GiB en el home: Documents 62,50 GiB,
.local 15,68 GiB, .android 13,20 GiB, VirtualBox VMs 12,76 GiB, .config 9,64 GiB,
.gradle 9,17 GiB y Android 6,97 GiB. Son datos/herramientas de otros trabajos,
no objetivos de borrado. El barrido sin privilegios midió /usr 22,91 GiB y /var
13,48 GiB, pero registró 61 denegaciones de lectura: /var no es un inventario
completo. Docker se midió mediante el daemon. Las mediciones separadas de cachés
pueden contar hardlinks en distinto orden y no se suman al barrido del home.
No se declara auditado por completo cada archivo del host ni se confunden esos
límites con el espacio libre medido por df.

### Duplicidades y decisiones de conservación

Las candidatas (10.866.263) son evidencias por fuente/edición/concepto; las medidas
conciliadas (5.238.661) son decisiones por empresa/año/concepto/ámbito/unidad.
No son datasets intercambiables. El valor elegido se repite para consulta y
congelación de la decisión; el resto permite investigar discrepancias, ambiguos
y alternativas. Su igualdad con la candidata seleccionada fue auditada.

Los ratios oficiales tienen 7.438.616 valores reportados y 2.943.558 faltantes
canónicos. Entre BI original activo y copia tipada activa existen **3.460.947
pares**, todos con el mismo número almacenado o ambos nulos; solo **2.426.968**
coinciden también en texto exacto. No se eliminan por igualdad numérica: cambian
origen, token, edición/procedencia y representación heredada. No sumar esas filas
como empresas ni mezclar ratios oficiales con indicadores calculados.

La codificación dispersa de ratios faltantes o reconstrucción de copias se difiere:
requeriría un contrato explícito de reconstrucción completa y sus pruebas. Las
referencias repetidas de release/artefacto sí son redundancia física demostrada,
y se eliminaron del diseño sin alterar una sola fila lógica de Gold.

Se conservan los 19 productos por las responsabilidades siguientes. Las cifras
SQL de la tabla son **estimaciones extrapoladas**, no tablas Gold ya cargadas.
No se considera que todos los campos/promedios tengan valor.

| Dataset | Filas | Heap estimado MiB | PK estimada MiB | WAL acumulado estimado MiB | Responsabilidad |
|---|---:|---:|---:|---:|---|
| `agregado_cohorte` | 9,030 | 2.74 | 1.51 | 4.25–12.74 | Sumas, denominadores y cobertura de tres paneles |
| `bce_serie` | 475 | 0.14 | 0.03 | 0.16–0.49 | PIB nominal verificado; otras bases quedan diferidas |
| `catalogo_cuentas` | 45,139 | 13.74 | 2.66 | 16.40–49.19 | Etiquetas contables por fuente/ramo/edición |
| `catalogo_diccionario` | 22,712 | 3.89 | 1.34 | 5.23–15.69 | Metadatos de las variables recuperadas |
| `catalogo_homologacion` | 1,500 | 0.27 | 0.09 | 0.35–1.06 | Correspondencias verificadas; no inferir por código |
| `cobertura_empresa_anio` | 197,120 | 13.68 | 9.67 | 23.34–70.03 | Panel potencial; distingue ausencia de observación |
| `empresa` | 14,080 | 2.37 | 0.64 | 3.01–9.04 | Membresía e identidad de referencia aprobada |
| `empresa_anio` | 123,439 | 19.07 | 6.05 | 25.12–75.37 | Claves observadas y clasificaciones por fuente |
| `indicador` | 2,468,780 | 985.03 | 206.65 | 1191.68–3575.03 | Calculados y no calculables, motivos y operandos |
| `indicador_categoria` | 210 | 0.06 | 0.02 | 0.08–0.25 | HHI de cohorte, nunca mercado nacional |
| `medida_conciliada` | 5,238,661 | 2144.01 | 1023.18 | 3167.18–9501.54 | Decisión congelada y referencias a candidatas |
| `medida_observada` | 10,866,263 | 4345.34 | 1515.94 | 5861.28–17583.84 | Todas las candidatas, tokens, ámbitos y estados |
| `observacion_fuente` | 656,681 | 343.71 | 102.61 | 446.32–1338.96 | Identidad, edición, localizador y alertas de cada evidencia |
| `panel_comun_observado` | 5,090 | 0.32 | 0.23 | 0.56–1.67 | Membresía con evidencia en 14 ejercicios |
| `panel_comun_variables` | 77,220 | 10.75 | 10.46 | 21.21–63.63 | Membresía elegible por variable y ámbito |
| `ratio_oficial` | 10,382,174 | 3024.93 | 2027.77 | 5052.69–15158.08 | Ratios publicados por fuente/edición; incluye faltantes |
| `reem_estadistica` | 33,256 | 8.96 | 1.96 | 10.91–32.74 | Estadísticas de población independiente y unidades verificadas |
| `reem_tabulados_oficiales` | 3,112 | 0.99 | 0.18 | 1.18–3.53 | Tabulados originales; no sumar con microdatos |
| `referencias_fuentes` | 45 | 0.02 | 0.00 | 0.02–0.06 | Acceso lazy a cuentas adicionales sin duplicar Parquet ancho |

`gold.release` (una fila) guarda huella única, manifiesto, reglas y estado;
`gold.artifact` (113 filas) guarda ruta, hash, conteo y dataset. Son control de
integridad/linaje, no observaciones económicas. Su costo es pequeño frente a los
30 millones de filas; la reserva de incertidumbre incluye estos metadatos.

### Optimización física aplicada al borrador 0016

- `release_key BIGINT` interno sustituye la repetición de una huella TEXT de 64
  caracteres. La huella original permanece única en `gold.release`.
- `artifact_id BIGINT` sustituye rutas repetidas; FK compuesta impide cruzar
  artefactos/releases. Las vistas devuelven la misma ruta/huella mediante joins.
- Año usa SMALLINT con CHECK 2012–2025; los demás enteros conservan BIGINT para
  no estrechar identificadores sin evidencia. Se mantienen NUMERIC exactos,
  tokens, arrays y Double únicamente donde el producto original ya es Float64.
- PK compuestas comienzan por release y soportan claves empresariales/temporales.
  Las búsquedas de procedencia usan IDs de candidatas y sus PK. No se agregan
  GIN sobre arrays ni índices secundarios especulativos antes de medir consultas.
  Las FK no crean índices secundarios automáticamente.
- Se mantiene COPY de psycopg, reutilizado por fixtures y carga; no hay segundo
  cargador. Lectura Parquet por lotes, una transacción, rollback ante fallos,
  estado validado solo al final. Una reejecución validada no exige reservar espacio
  para otra copia. No se usa UNLOGGED ni se cambia durabilidad/WAL del servidor.

Las 19 relaciones mantienen conteos y contenido lógico; ninguna cuenta adicional
ancha se carga por duplicado. Se actualizaron metadata, SQL congelado del borrador
0016, adaptador y vistas dbt. Las revisiones 0001–0015 no cambiaron.

### Método y límites de la estimación

Se copiaron **2.040 filas muestreadas**, hasta ocho filas de grupos Parquet inicial,
medio y final por artefacto, en tablas TEMP de la misma BD. PostgreSQL midió
pg_column_size, tamaño de claves, heap, índices y total de cada muestra, tanto
para el diseño anterior como para el normalizado. Las muestras son acotadas y
sesgadas; no constituyen una medición completa de 30 millones de filas.

La extrapolación aplica 20% de margen a páginas/índices; para PK toma el mayor
entre costo observado sin raíz/metapágina y una aproximación por clave con
ocupación de 70%. Se añade 35% de incertidumbre poblacional, 2 GiB de WAL
residente estimado y 1 GiB de margen operativo. Los índices del control son
pequeños y quedan dentro de la reserva, no multiplicados como costo por fila.

- Diseño anterior: heap **13.54 GiB**, índices **8.13 GiB**, total estimado **21.67 GiB**.
- Diseño normalizado: heap **10.66 GiB**, índices **4.80 GiB**, total estimado **15.46 GiB**.
- Reserva adicional estimada requerida antes de cargar: **23.87 GiB**.

El WAL acumulado generado durante una carga se estima entre una y tres veces el
volumen SQL estimado; no equivale al WAL simultáneamente residente ni se suma
otra vez completo al espacio requerido. TEMP no registra el WAL de datos como
las tablas productivas: **no se midió el WAL de la carga masiva**. Los 2 GiB de
reserva WAL no son garantía ante slots futuros, archivado o checkpoints lentos.
El baseline conserva los valores para reintentar sin regenerar ETL.

La capacidad actual no alcanza: faltan aproximadamente **13,4 GiB adicionales**
respecto de esa reserva. No se interpreta «recuperable» como espacio liberado.
Se requiere revisar/autorizar candidatos concretos o ampliar capacidad local;
no se ejecuta aún migración 0016 ni carga. El preflight acepta una medición solo
si coinciden huella, conteos y firma del diseño físico; rechaza mediciones obsoletas.

### Pruebas ejecutadas y consumidores legacy

`probar-integracion-gold` ejecutó DDL estructural y guardas del borrador adaptadas
exclusivamente a pg_temp, COPY nativo, precisión/token/arrays, cero/nulo, PK/FK,
CHECK, overflow, permisos y denegación real de COPY al rol lector, inmutabilidad,
reutilización idempotente y rollback. Confirmó cabeza Alembic 0015, esquema gold
ausente y cantidad de releases persistentes sin cambios. No es aplicar 0016.

La BD contiene **51 releases sintéticos previos**, no releases Gold empresariales;
hay punteros públicos/privados a fixtures y los objetos de esos ensayos no están
en el volumen actual de serving. Los fixtures legacy de releases crean commits
y no revierten sus filas; usar tmp_path para archivos no aísla la BD. No ejecutar
esa familia contra la BD empresarial con ETL_BASE_DE_DATOS hasta refactorizarla.
No se borran los residuos: limpiar sus dependencias exige autorización separada.
La nueva prueba transaccional no crea productos, eventos ni releases permanentes.

El backfill histórico ya apunta a analytics/ y habilita solo su familia mediante
variables; el runner financiero hace lo mismo. Así el sello estricto sigue
validando todo el grafo habilitado sin relajar controles. El modo Gold deshabilita
ambas familias. No se ejecutaron DAGs ni builds para comprobarlo: se usó dbt parse.
Las expectativas 14.029/25 cuentas quedan en compatibilidad histórica, no se
cambian silenciosamente a 14.080 ni se usan para publicar Gold.

### Comandos definitivos

Desde `etl/`, los dos primeros comandos realizan pruebas/muestreo temporal y
rollback; el tercero solo lee y valida artefactos. ETL_BASE_DE_DATOS debe apuntar
como rol_datos a observatorio_local en la instancia existente. No usar otra BD.

```sh
uv run etl historico probar-integracion-gold \
  > datos/seleccion/prueba_integracion_gold.json
uv run etl historico medir-almacenamiento-gold \
  --destino datos/oro/historico \
  > datos/seleccion/almacenamiento_gold.json
uv run etl historico plan-integracion-gold \
  --destino datos/oro/historico \
  --huella cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3 \
  --medicion datos/seleccion/almacenamiento_gold.json
```

Después de resolver capacidad y recibir autorización de migración/carga, se usan
los comandos de la sección 12, incluyendo --medicion y bytes libres realmente
verificados del volumen PGDATA/WAL. No ejecutar todavía esos comandos.

Pruebas API desde `api/`: `PYTHONPATH=src uv run pytest -q`, fuera del sandbox que
bloquea el portal AnyIO. Pruebas ETL ligeras desde `etl/`:

```sh
uv run pytest -q tests/test_gold_integration.py tests/test_gold_storage.py \
  tests/test_historical*.py tests/test_orchestration.py tests/test_financial_history.py
```

Estado final: diagnóstico y optimización **implementados/ejecutados con muestras**;
Gold permanece **validado e intacto**; integración transaccional con fixtures
**validada**; migración productiva, carga completa, consumidores públicos y
liberación/ampliación de almacenamiento **pendientes**. No se cierra una historia
por inferir el resultado de una carga aún no ejecutada.

## 14. Liberación histórica — cerrada; no ejecutar más limpiezas

El usuario aprobó el modelo optimizado. No se rediseña por falta de disco y se
conservan las 30.144.987 filas. Esta fase solo inspeccionó recursos y preparó
comandos: **no ejecutó prune, rmi, rm, montajes, migraciones ni cargas**.

### Objetivo, presupuesto y límites

Espacio disponible medido en raíz: **10,49 GiB**. PGDATA está en esa misma
partición. Para alcanzar 30 GiB hay que recuperar aproximadamente **19,51 GiB**;
para 40 GiB, **29,51 GiB**. Todas las cifras siguientes son espacio asignado,
con revisión de enlaces físicos cuando aplica; no son bytes ya liberados.

La selección ampliada de B y cachés de herramientas del host suma unos
**20,43 GiB potencialmente recuperables**, aproximadamente **30,92 GiB libres**
al terminar, sin contar imágenes antiguas ni limpieza global uv. El margen sobre
30 GiB es pequeño: detener la limpieza y comprobar df al alcanzar el umbral.
GC Docker, archivos abiertos y actividad concurrente pueden cambiar el resultado;
no se acredita almacenamiento resuelto antes de medirlo después de la ejecución.
Las tres imágenes B sin consumidores añaden **0–2,72 GiB**, dependiendo de las
referencias de BuildKit: techo del escenario aproximadamente **33,64 GiB libres**.
No se suman sus tamaños completos ni capas compartidas con imágenes actuales.

**40 GiB todavía no están acreditados** con candidatos que pueda recomendar sin
ampliar el riesgo/alcance. No se incluye una limpieza global de Docker, volúmenes,
VMs, emuladores, SDK, originales, historial de IDE o datos de otros proyectos.

### Candidatos con dependencias y riesgos

| Candidato/ruta | Espacio recuperable potencial | Dependencias y condiciones |
|---|---:|---|
| Cinco registros BuildKit B, IDs en comandos | ≈4,60 GiB | Reclaimable=true, Shared=false, descripciones ETL/dbt /opt/runtimes. Próximo build puede descargar paquetes; imágenes/containers actuales permanecen |
| ~/.gradle/caches/8.14 | 6,662 GiB | Transformaciones y cachés Gradle; cerrar compilaciones/Android Studio y detener daemon. Wrapper y fuentes se conservan |
| ~/.gradle/caches/modules-2/files-2.1/org.jetbrains.kotlin | 0,643 GiB | Dependencias descargadas, no fuentes del proyecto. Requiere repositorio accesible para reconstruir |
| ~/.gradle/caches/modules-2/files-2.1/com.android.tools.build | 0,508 GiB | Mismo riesgo de descarga/offline; no borrar SDK ni el resto de modules-2 |
| ~/.gradle/caches/modules-2/files-2.1/io.flutter | 0,507 GiB | Artefactos descargados de Flutter; conservar SDK/proyectos/AVD |
| ~/.cache/spotify/Data | 3,867 GiB | Spotify está activo: cerrar primero; volverá a descargar audio. No se toca configuración, biblioteca ni Storage |
| ~/.cache/google-chrome | ≈1,61 GiB | Chrome activo: cerrar y guardar trabajo. Se conserva todo ~/.config/google-chrome, perfiles/historial/contraseñas |
| ~/.cache/JetBrains/PyCharm2026.3/caches e index | 0,599 GiB | Reindexación; IDE cerrado. LocalHistory (≈9 MiB), plugins y configuración quedan protegidos |
| ~/.cache/Google/AndroidStudio2026.2.1/index y 2026.2.2/index | 0,142 GiB | Solo índices; se conservan caches/gemini, LocalHistory, plugins y configuración |
| ~/.cache/vscode-cpptools/ipch | 0,365 GiB | Cabeceras precompiladas regenerables; cerrar VS Code/compilaciones |
| ~/.config/Code/CachedData y Cache | 0,151 GiB | Solo caché; conservar User/History, WebStorage, Local Storage y sesiones |
| ~/.config/Code/CachedExtensionVSIXs, solo 17 archivos con versión instalada idéntica | ≈0,698 GiB | Copias de instalación; conservar cinco archivos sin correspondencia comprobada. No tocar ~/.vscode/extensions |
| .local/mb12/wheelhouse | 0,072 GiB | Dos wheels públicos patchright/playwright; ya instalados en runtimes. Pierde semilla offline de runtime antiguo; logs quedan intactos |

Los directorios del host se proponen como **cachés compartidas**, no como archivos
de B. Exigen cierre de aplicaciones y aceptación del costo de reconstrucción.
No se borra ningún archivo bajo rag/, widget/, sus entornos ni sus recursos.
No se encontraron proyectos Gradle/pubspec ni enlaces de caché uv en esos dos
componentes. No se detienen automáticamente servicios o herramientas compartidas.

### Imágenes B sin consumidores — opcionales

| Imagen | ID auditado | Tamaño total / exclusivo entre imágenes | Riesgo |
|---|---|---:|---|
| observatorio-mb12-runtime:local | db6068458f36bd2030659bb27940423516bd4900dedb9d0f2aa31cda35c5b201 | 2,96 / 1,727 GB | Referenciada por Compose legacy; se perdería la reproducción offline de ese binario. Conservar evidencias/logs/locks; no se garantiza digest idéntico al reconstruir |
| observatorio-local-api:latest | 47a09518cd86 | 301 / 63,23 MB | Etiqueta anterior; API actual usa observatorio-api |
| observatorio-local-etl:latest | 89ea667eb2fa | 1,36 / 1,125 GB | Etiqueta anterior; ETL actual usa observatorio-etl |

Docker ps -a --filter ancestor=... no devolvió consumidores para las tres.
Las capas pueden seguir retenidas por BuildKit: **2,72 GiB es un techo, no una
promesa**. No usar --force ni retirar contenedores para forzar rmi. No se incluyen
imágenes de Lambda, MCP, postgres u otros proyectos aunque tengan cero consumidores.
Los contenedores actuales observatorio-db/api/etl/airflow y todos sus volúmenes
quedan protegidos, incluido el ETL completado del Compose principal.

### uv, temporales y legacy que no deben inflar el presupuesto

- ~/.cache/uv asigna aproximadamente 2,81 GiB en la medición du. Solo unos
  **1,58 GiB** de bloques serían exclusivos al limpiar las dos cachés uv
  seleccionadas, incluyendo directorios; **no** se liberan nominalmente 3,8 GB.
- .local/mb12/linux-cache aparenta 0,955 GiB; alrededor de 1,015 GB de sus archivos
  tienen enlaces fuera del árbol. Liberación exclusiva: solo **≈10,3 MiB**, no
  0,955 GiB. No se incluye en el presupuesto base ni se borra por aparentar grande.
- Hay tres procesos uv observados y posibles runtimes MCP compartidos. La caché
  global queda fuera del plan base; no se propone detenerlos ni usar --force.
  uv cache prune es la opción nativa para entradas sin uso, pero su recuperación
  no se cuantificó y no puede contarse como 1,58 GiB garantizados.
- No hay symlinks desde rag/, widget/, etl/.venv, api/.venv o analytics/.venv
  hacia las dos cachés auditadas. Los hardlinks externos conservan sus bloques;
  no se borran entornos ni ~/.local/share/uv/python.
- /tmp contiene ≈2,72 GiB en tmpfs. Limpiarlo recupera RAM, **0 GiB en raíz**.
  Se conservan también los informes temporales hasta consolidar sus evidencias.
- .local/mb05/storage (≈1,48 GiB) está referenciado por scripts/Compose legacy y
  evidencias; **no se recomienda borrar**. .local/mb12/state/config/logs/secrets,
  los Parquet de benchmark y .git se conservan. No son cachés intercambiables.
- Papelera (≈1,88 GiB), Downloads/Modelos, LocalHistory de IDE, VMs y snapshot
  default_boot del AVD (≈3,68 GiB) quedan excluidos: pueden contener información
  o estado único. No se presupone que «temporal/legacy» signifique descartable.

### Alcance aprobado y verificación actual

El usuario ejecutará manualmente la limpieza. Se conservarán wheels legacy,
uv (incluido el montaje exec.cachemount de BuildKit), todos los volúmenes,
Windows y todos los datos del Observatorio/A. Por eso se excluye el registro
`vzjdaivno7p0vx0k56z5mvnyx` del bloque autorizado: contiene caché uv.
Los cuatro restantes son `regular`, Reclaimable=true y Shared=false, con las
descripciones ETL/dbt del Componente B previamente auditadas: ≈3,33 GiB.

Esta conservación estricta reduce la previsión anterior: sin wheels ni ese
montaje uv se estiman **≈19,09 GiB recuperables** y **≈29,5 GiB libres** con el
espacio actual. Es una previsión, no espacio medido tras limpiar. Si df queda
por debajo de 30 GiB, detenerse y revisar otro candidato antes de 0016/COPY.

PostgreSQL usa `observatorio_datos_postgres`, montado en
`/var/lib/postgresql/data`; `pg_wal` resuelve dentro del mismo directorio/volumen.
Se midieron aproximadamente 11.221 millones de bytes disponibles (≈10,45 GiB).
Las rutas de caché existen y son directorios ordinarios del usuario miguel.
Chrome y Spotify siguen activos; no ejecutar sus bloques hasta cerrarlos.

**Imágenes todavía retenidas:** no hay contenedores consumidores de las tres
imágenes antiguas, pero se encontraron dependencias por ID en configuraciones:

- `.local/mb05/.env`: MB05_API_IMAGE fija `47a09518cd86…`; MB05_ETL_IMAGE fija
  `89ea667eb2fa…`, consumidos por `infra/compose/mb05.yml`.
- `.local/mb12/.env`: MB12_IMAGE fija `db6068458f36…`; MB12_API_IMAGE vuelve a
  fijar `47a09518cd86…`, consumidos por `infra/compose/mb12.yml`.
- El stack actual usa `observatorio-api` y `observatorio-etl`, pero retirar las
  referencias de reproducción legacy exige una decisión explícita. Cero
  contenedores no acredita ausencia de dependencias necesarias. No se incluyen
  comandos rmi por ahora.

### Comandos aprobados, agrupados; no ejecutados por el agente

Preparación: guardar trabajo y cerrar los navegadores, Spotify y los IDE.
No se detienen procesos automáticamente. Definir esta función en la terminal
para usar exactamente el mismo control después de cada bloque:

```sh
espacio() {
  df -B1 --output=avail,target /
  docker exec observatorio-db-1 df -B1 --output=avail,target \
    /var/lib/postgresql/data /var/lib/postgresql/data/pg_wal
}
espacio
```

**1. BuildKit B, cuatro registros verificados.** No añadir --all ni --force.
Cada prune está limitado por ID y solicita confirmación. El montaje uv queda
fuera; no se retiran imágenes, contenedores o volúmenes.

```sh
docker buildx prune --builder default --filter id=u9w7b3twqdywz4863rtpjdrpb
docker buildx prune --builder default --filter id=zo0z7fzabz7xm4uefpt0defo8
docker buildx prune --builder default --filter id=p2vr6h26axi8ubw5ieasa33d1
docker buildx prune --builder default --filter id=4puum0ntd5d9q95a5xe2tf7re
espacio
```

**2. Gradle.** Sin builds activos y con IDE cerrado; se conservan wrapper/SDK y
el resto de módulos. Las dependencias de los tres grupos se descargarán cuando
vuelvan a necesitarse.

```sh
/home/miguel/.gradle/wrapper/dists/gradle-8.14-bin/38aieal9i53h9rfe7vjup95b9/gradle-8.14/bin/gradle --stop
rm -rf -- /home/miguel/.gradle/caches/8.14
rm -rf -- \
  /home/miguel/.gradle/caches/modules-2/files-2.1/org.jetbrains.kotlin \
  /home/miguel/.gradle/caches/modules-2/files-2.1/com.android.tools.build \
  /home/miguel/.gradle/caches/modules-2/files-2.1/io.flutter
espacio
```

**3. Spotify.** El guard evita borrar mientras el proceso esté activo.

```sh
if pgrep -x spotify >/dev/null; then
  printf 'Cierra Spotify antes de limpiar su caché.\n'
else
  rm -rf -- /home/miguel/.cache/spotify/Data
fi
espacio
```

**4. Chrome.** Se conserva ~/.config/google-chrome (perfiles e historial).

```sh
if pgrep -x chrome >/dev/null; then
  printf 'Cierra Chrome antes de limpiar su caché.\n'
else
  rm -rf -- /home/miguel/.cache/google-chrome
fi
espacio
```

**5. PyCharm y Android Studio, cerrados.** No se borran LocalHistory, Gemini,
plugins, configuración ni proyectos.

```sh
rm -rf -- \
  /home/miguel/.cache/JetBrains/PyCharm2026.3/caches \
  /home/miguel/.cache/JetBrains/PyCharm2026.3/index \
  /home/miguel/.cache/Google/AndroidStudio2026.2.1/index \
  /home/miguel/.cache/Google/AndroidStudio2026.2.2/index
espacio
```

**6. VS Code cerrado.** Se conserva User/History, extensiones instaladas, sesiones
WebStorage y toda la configuración. Solo se retiran archivos VSIX con una carpeta
instalada del mismo nombre; no se elimina el directorio CachedExtensionVSIXs.

```sh
if pgrep -x 'code|code-insiders|codium' >/dev/null; then
  printf 'Cierra VS Code antes de limpiar sus cachés.\n'
else
  rm -rf -- \
    /home/miguel/.cache/vscode-cpptools/ipch \
    /home/miguel/.config/Code/CachedData \
    /home/miguel/.config/Code/Cache
  for archive in /home/miguel/.config/Code/CachedExtensionVSIXs/*; do
    if [ -f "$archive" ] && [ -d "/home/miguel/.vscode/extensions/${archive##*/}" ]; then
      rm -f -- "$archive"
    fi
  done
fi
espacio
```

**Criterio:** Avail debe ser al menos **32.212.254.720 bytes** (30 GiB) en el
filesystem de PostgreSQL y WAL. Objetivo preferido: 42.949.672.960 bytes (40 GiB).
Enviar la salida de espacio después de cada bloque. Alcanzar el umbral no ejecuta
ni autoriza automáticamente una migración/carga: la siguiente fase se preparará
con esos resultados reales. No ejecutar todavía 0016, COPY o regeneraciones.

### Discos y particiones

Solo se detectó **un NVMe físico KIOXIA de 512,11 GB**; no hay otro disco Linux
montado disponible. Linux usa nvme0n1p7 ext4 (294,80 GB de partición).

| Dispositivo | Tipo/etiqueta | Capacidad | Estado y decisión |
|---|---|---:|---|
| /dev/nvme0n1p3 | NTFS OS | 185.379.848.192 bytes (172,65 GiB) | No montado; UDisks confirmó capacidad, pero no espacio libre. ntfsinfo falló por permisos. No contar como libre |
| /dev/nvme0n1p4 | NTFS RECOVERY | 1.101.004.800 bytes | Recuperación; no usar/borrar |
| /dev/nvme0n1p5 | NTFS RESTORE | 30.064.771.072 bytes | Recuperación OEM; no son 28 GiB disponibles |
| p1/p2/p6 | EFI/MS reserved/MYASUS | Particiones técnicas | No tocar |
| tmpfs/zram | RAM/swap comprimida | No es almacenamiento persistente | No resuelve espacio de PGDATA |

No se montó ni alteró ninguna partición. Consulta administrativa de solo lectura
que puede ejecutar el usuario para conocer metadata NTFS, sin forzar montajes:

```sh
sudo ntfsinfo -m /dev/nvme0n1p3
```

La existencia de NTFS no autoriza mover PGDATA, Docker, originales o referencias
Gold a ese filesystem. Si se busca 40 GiB, primero medir capacidad real y revisar
una solución local de almacenamiento separada de la limpieza; no rediseñar datos.

Referencias de sintaxis nativa: [Docker buildx prune](https://docs.docker.com/reference/cli/docker/buildx/prune/)
y [caché uv](https://docs.astral.sh/uv/concepts/cache/). Las referencias describen
filtros/locks/limpieza; los tamaños y consumidores proceden del host inspeccionado.
La próxima fase sigue condicionada a espacio **realmente medido** y autorización
para 0016/COPY; no se ejecutaron migraciones ni cargas en este diagnóstico.


## 15. Evidencia histórica de preparación — comandos ya ejecutados; no repetir

Esta sección conserva el corte de preparación del 06-12. El estado vigente y los
comandos pendientes están en §16: no repetir COPY/dbt/validación ya ejecutados. El
usuario aprobó explícitamente continuar con **29,86 GiB**; el umbral preventivo de
30 GiB deja de bloquear esta ejecución. No se autorizan nuevas limpiezas. Se
conservan todas las **30.144.987 filas** y el fingerprint obligatorio de §11.

### Resultados comprobados

- Alembic aplicado con `rol_datos`, en `observatorio_local`: **0016_local_gold (head)**.
- Verificador SQL: **waiting_for_load**, 21 tablas físicas coincidentes con el
  modelo; cero filas de datos cargadas. No confundir migración con integración terminada.
- PGDATA y WAL residen en el mismo filesystem Linux que `/`. Después de migrar:
  **32.045.191.168 bytes libres**. WAL residente medido antes de migrar: 83.886.080
  bytes, sin slots; `archive_mode=off`. Son mediciones puntuales, no garantías.
- Estimación previa reutilizada, sin nuevo muestreo:
  `etl/datos/seleccion/almacenamiento_gold.json`. Reserva inicial técnica:
  **25.631.220.941 bytes** (23,87 GiB); sigue siendo obligatoria en el cargador.
- Guard activo: medición de espacio por lote y cada segundo; por debajo de
  **3 GiB** cancela exclusivamente su conexión COPY y fuerza rollback. Prueba
  real en esta misma BD: cancelación SQLSTATE 57014 y desaparición de la tabla
  temporal tras rollback. No se desactiva el guard. La reserva reduce el riesgo;
  otros procesos que consuman disco rápidamente siguen siendo un riesgo externo.
- Regresiones ETL: **148 aprobadas, 7 omitidas**; prueba opt-in real de cancelación:
  **1 aprobada**. API: **27 aprobadas, 8 omitidas**. Ruff limpio. De las 7 omisiones ETL, una es la prueba opt-in ejecutada aparte, tres
  requieren rutas de datos legacy ausentes y tres PostgreSQL aislado. Las ocho
  omisiones API requieren fixtures de releases aislados; no se habilitan contra
  datos originales. Estas pruebas no acreditan COPY, dbt ni HTTP Gold reales. Esas comprobaciones requieren la carga completa.
- FastAPI vigente en contenedor respondió HTTP 200 con la cohorte legacy 14.029;
  eso solo prueba conexión existente. La versión privada Gold **1.4.0** está
  implementada y probada con fixtures, pendiente de construir/desplegar y probar
  contra el release real. Snapshot API propio aditivo; contratos de A intactos.

### Ejecución manual, en orden

No repetir migración, extracción, generación Gold ni pipelines legacy. Cada paso
requiere salida exitosa del anterior. Usar dos terminales; desde `etl/`, iniciar
el monitor (Ctrl+C al finalizar la operación, sin afectar la conexión COPY):

```sh
uv run etl historico estado-postgres-gold --ruta-capacidad / --seguir --intervalo 5 \
  > datos/seleccion/gold_monitor.jsonl 2> datos/seleccion/gold_monitor.log
```

En otra terminal, también desde `etl/`, ejecutar la carga. La lectura de capacidad
es un control previo puntual, no una nueva auditoría ni limpieza:

```sh
GOLD_RELEASE=cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3
GOLD_DB_FREE_BYTES=$(docker exec observatorio-db-1 df -B1 --output=avail /var/lib/postgresql/data | tail -n 1)
uv run etl historico cargar-gold \
  --destino datos/oro/historico --huella "$GOLD_RELEASE" \
  --espacio-disponible-bytes "$GOLD_DB_FREE_BYTES" \
  --medicion datos/seleccion/almacenamiento_gold.json --ruta-capacidad / \
  > datos/seleccion/gold_carga.json 2> datos/seleccion/gold_carga.log
```

Entradas: Gold validado y medición física compatible; salidas: las 19 tablas de
contenido, release y 113 referencias de artefactos, en una transacción. Aceptar
solo commit con release validado, 30.144.987 filas y ausencia de errores. El log
informa filas enviadas **sin commit** mientras procesa: no son filas publicadas.
Si falla el guard o hay error, detener esta secuencia y revisar el log; no borrar
ni limpiar automáticamente. Interrumpir la carga con Ctrl+C también revierte su
transacción; no usar kill -9 ni detener PostgreSQL para cancelarla.

Validación exhaustiva e idempotencia, sin recalcular medidas:

```sh
uv run etl historico verificar-postgres-gold \
  --destino datos/oro/historico --huella "$GOLD_RELEASE" --completo \
  > datos/seleccion/gold_validacion_sql.json 2> datos/seleccion/gold_validacion_sql.log
uv run etl historico cargar-gold \
  --destino datos/oro/historico --huella "$GOLD_RELEASE" \
  --espacio-disponible-bytes "$GOLD_DB_FREE_BYTES" \
  --medicion datos/seleccion/almacenamiento_gold.json --ruta-capacidad / \
  > datos/seleccion/gold_idempotencia.json 2> datos/seleccion/gold_idempotencia.log
```

Aceptar `validated_relational_gold_exact`, 30.144.987 filas comparadas con
Parquet, hashes/113 artefactos coincidentes, claves y restricciones activas.
Incluye precisión Decimal, valores exactos/originales, nulos, ceros, arrays,
alertas, operandos y procedencia, no únicamente conteos. El segundo cargar-gold
debe devolver `reused: true`, sin nuevo COPY ni duplicados.

Continuar en la misma terminal:

```sh
uv run etl historico construir-vistas-gold --huella "$GOLD_RELEASE" \
  > datos/seleccion/gold_dbt.json 2> datos/seleccion/gold_dbt.log
uv run etl historico habilitar-lectura-gold --huella "$GOLD_RELEASE" \
  > datos/seleccion/gold_permisos_api.json 2> datos/seleccion/gold_permisos_api.log
```

El wrapper usa el único proyecto dbt y su entorno aislado `analytics/.venv`,
credencial existente `POSTGRES_CLAVE_DBT` de `.env` raíz (o
`DBT_ENV_SECRET_PASSWORD`) y la conexión empresarial configurada. Aceptar
`gold_dbt_build_passed`, 8 vistas y 2 pruebas exitosas, misma invocación/release;
artefactos persistentes en `.local/dbt/gold/<huella>/<ejecución>/`. No ejecutar
modelos legacy ni recalcular indicadores. Solo después se concede SELECT de
`analytics.gold_indicador` al rol privado; sin permisos públicos nuevos.

Volver a la raíz del repositorio en esa terminal:

```sh
cd ..
docker compose build api
docker compose up -d --no-deps api
docker compose exec -T api uv run --no-sync python -m api.gold_smoke \
  --huella "$GOLD_RELEASE" > etl/datos/seleccion/gold_api_smoke.json
```

`--no-deps` evita reejecutar el servicio ETL legacy. Aceptar
`gold_postgres_http_smoke_passed`: HTTP real privado autenticado, 20 indicadores
comparados con SQL (precisión, alertas y procedencia), y 401 sin autenticación.
No se cambia la API pública ni se presenta el smoke como prueba de todos los
endpoints. Conservar los logs para revisar y actualizar historias con evidencia.

El monitor informa contadores WAL **acumulados del clúster**, no tamaño residente.
Para una comprobación puntual durante COPY, sin nuevos permisos de monitor:

```sh
docker exec observatorio-db-1 psql -X -U postgres -d observatorio_local \
  -c "SELECT pg_size_pretty(sum(size)::bigint) AS wal_residente FROM pg_ls_waldir();"
```

**Pendiente:** COPY, comparación SQL completa, reutilización idempotente, dbt
build real, permisos y despliegue/smoke real de FastAPI. No declarar la etapa
validada antes de revisar esas salidas. Sin cambios de infraestructura, datos
locales, Airflow, scraping, CKAN ni Componente A.


## 16. Auditoría integral histórica — aprobada; estado posterior en §17

**Autoridad operativa actual:** esta sección y la cabecera actual de
[AUDITORIA_ALINEACION_Y_PROGRESO.md](AUDITORIA_ALINEACION_Y_PROGRESO.md).
Las restricciones de carga pendiente y comandos de limpieza de §12–15 son
históricos, no instrucciones para repetir ejecuciones ni limpiar recursos.
El detalle incluye evidencia archivo/línea, inventario, árbol actual/objetivo,
responsabilidades, riesgos y plan P0–P3. Se revisan las 50 filas de §9 sin cerrar
historias por presencia de código o por pruebas simuladas.

### Estado contrastado

- **Validado por ejecución manual y resultados inspeccionados:** Gold COPY,
  igualdad SQL/Parquet de **30.144.987 filas**, **113 artefactos**, **21 tablas**,
  idempotencia `reused:true` y dbt ocho vistas/dos tests exitosos.
- **Validado ahora mediante consultas ligeras:** head 0016; release Gold validado;
  ocho vistas con misma invocación dbt, permisos mínimos y lectura SQL del rol
  privado en la misma BD. No se repiten conteos ni comparaciones masivas.
- **Pendiente real:** desplegar API 1.4. El HTTP actual anuncia **1.3.0**, devuelve
  **14.029** empresas legacy y **404** en la ruta Gold. No se declara HTTP Gold
  validado. Su lectura SQL real sí devuelve 20 indicadores para expediente 2/2012.
- **Hechos a refactorizar tras aprobación:** seed implícito en arranque Compose,
  51 releases sintéticos legacy persistentes, modos dbt legacy aún operativos,
  scripts/Compose por historia, current local/SHA vs publicación UUID no unificados.
- **Pruebas ligeras de este corte:** ETL 148 pass/7 skip; API 27 pass/8 skip.
  Omitidas según explicación del informe. No hubo bloqueo TestClient fuera del
  sandbox; queda advertencia de deprecación. No se ejecutó toda la suite SQL.

Se mantienen las 50 historias; ninguna se cierra en esta auditoría. MB06/08/20
avanzan por evidencia real de integración; MB09/10/12/45/49 siguen parciales.
MB11/13–16/21–31/35–37/39–44/46/50 conservan sus criterios pendientes: el
inventario no acredita producto frontend, CKAN, nuevas campañas o conectores.
MB01–03/07/17–19/32–34/38/47–48 conservan sus evidencias y reservas explícitas.
El corte no modifica Linear ni acuerdos compartidos.

### Secuencia propuesta, pendiente de aprobación

1. P0: despliegue Gold HTTP y controles de caché/errores/timeout; aislar fixtures y
   separar seed/migración del arranque HTTP. No limpiar las 51 filas por defecto.
2. P1: resolver release activo de forma central, promoción auditable y consumo
   empresarial Gold compatible; conservar versionado fijado. Migrar consumidores
   dbt/orquestación y mejorar CI/deriva de esquema con fixtures pequeñas.
3. P2: extraer responsabilidades de funciones grandes, agrupar CLI y retirar
   candidatos obsoletos solo sin referencias vivas. Sin reescribir ETL ni datos.
4. P3: productos HTTP ampliados, portal/perfiles/publicación y orquestación solo
   en su alcance autorizado. Python transforma, dbt proyecta, Airflow orquesta.

### Comandos manuales pendientes y criterios

**Preparados para después de aprobar el siguiente incremento; no ejecutados en
esta auditoría.** Desde la raíz, desplegar únicamente API sin reejecutar seed:

```sh
docker compose build api
docker compose up -d --no-deps api
GOLD_RELEASE=$(etl/.venv/bin/python - <<'PYCODE'
import json
from pathlib import Path
print(json.loads(Path('etl/datos/oro/historico/current.json').read_text())['fingerprint'])
PYCODE
)
docker compose exec -T api uv run --no-sync python -m api.gold_smoke \
  --huella "$GOLD_RELEASE" > etl/datos/seleccion/gold_api_smoke.json
```

La resolución anterior lee únicamente el puntero sellado existente; es un puente
manual, no la implementación futura del resolver/promotor. Aceptar versión HTTP
1.4.0/snapshot coherente, `gold_postgres_http_smoke_passed`, 20 indicadores
Decimal/linaje exactos, sin token 401; ampliar pruebas de token erróneo,
expediente inexistente, permisos y errores. Un endpoint nuevo no sustituye por sí
solo el directorio legacy ni publica todos los datasets.

No repetir dbt ni validación completa para esta auditoría. Si un cambio futuro
lo justifica, estos comandos son **pesados**, manuales y de solo lectura/build de
proyecciones; fijan la misma huella sin generar datos financieros nuevos:

```sh
cd etl
uv run etl historico verificar-postgres-gold \
  --destino datos/oro/historico --huella "$GOLD_RELEASE" --completo \
  > datos/seleccion/gold_validacion_sql_revision.json \
  2> datos/seleccion/gold_validacion_sql_revision.log
uv run etl historico construir-vistas-gold --huella "$GOLD_RELEASE" \
  > datos/seleccion/gold_dbt_revision.json 2> datos/seleccion/gold_dbt_revision.log
```

Aceptación: fingerprint idéntico, 30.144.987 filas/113 artefactos exactos y ocho
vistas/dos tests misma invocación sin fallos, sin ejecutar el grafo legacy. No se
proporciona otra orden de COPY ni limpieza porque ya están resueltas y fuera del
alcance. Esperar aprobación antes de modificar código, infraestructura o datos.


## 17. Refactorización incremental aplicada — ejecución manual pendiente

Estado vigente; sustituye instrucciones operativas de §12–16. El diagnóstico
existente fue aprobado. El [informe único MB-20](implementacion/MB-20/INFORME_MB-20.md)
registra cambios, ocho archivos retirados, consumidores migrados, pruebas y
límites. Su evidencia JSON acumula el detalle; no se reaudita ni regenera datos.

### Implementado, ejecutado y validado

- Alembic 0017 aditiva aplicada: activación privada explícita, auditable e
  inmutable, generación 1. Historial 0001–0016 intacto. Selección automática por
  puntero local/activación SQL, sin literal SHA ni orden ambiguo por fecha.
- 19 vistas dbt de datos y dos metadata ejecutadas; permisos privados en el
  post-hook. Se elimina el comando redundante de grants. El grafo esperado deriva
  del contrato y de los tests del proyecto, no de un literal de ocho modelos.
- FastAPI 1.5 fuente probado por HTTP temporal con PostgreSQL real: los 19
  datasets, páginas sucesivas, precisión y procedencia. Nuevo catálogo y rutas
  activas/fijadas. Las muestras no reemplazan la verificación exacta previa.
- Se conservan **30.144.987 filas registradas y 113 referencias/hash**; datos
  originales y SQL Gold sin regeneración, recarga ni borrados. Comparación exacta
  masiva del corte anterior conservada. No se vuelven a contar 30 millones aquí.
- Contenedor permanente continúa 1.3 hasta reconstrucción manual; el directorio
  público mantiene 14.029 y contrato anterior. Su migración no debe inventar
  procedencia ranking para valores BI ni convertir Gold Decimal a float.
- SQL de muestras EXPLAIN final: indicadores 0,478 ms, candidatas 0,078 ms,
  caché caliente/muestra única; no p95/concurrencia. Se corrige el timeout inicial
  de paginación mediante filtro explícito release_key, sin nuevos índices.
- Pruebas: ETL completo **454 pass/60 skip**; SQL habilitado por separado
  **24 pass**; API **42 pass**, sin skips. Ruff y formato limpios. Los antiguos
  tests API de contexto externo se migran a contratos/IO/cursor locales, SQL
  transaccional y smoke real Gold; no se declara replay real de aquel producto.
- Compose único sin seed/migración implícitos. Doce comandos Gold extraídos a
  módulo funcional y registrados en la misma CLI. Reportes sin IDs MB en código
  operativo, cinco scripts antiguos retirados y backup duplicado consolidado.
  Dependencias de notebooks en grupo opt-in; lock offline, 131 versiones sin cambios.

### Retiro de sintéticos: no ejecutado

Plan de lectura `etl historico plan-retiro-sinteticos`: **51 releases**, **33
punteros activos**, **315 distribuciones**, **51 inputs**, referencias de eventos
45 al release/12 al anterior, **6 índices y 12 registros serving**. **318 recursos
relacionados** se preservan por defecto; builds/IDs constan en la evidencia. Los
conteos por FK pueden compartir filas. Los fixtures nuevos revierten cambios y
protegen la transacción exterior contra commit: no aumentan los 51 registros.

Retirar datos requiere aprobación específica posterior a revisar punteros,
inmutabilidad de eventos, recursos compartidos y retención. No hay DELETE ni
bypass de triggers preparados para ejecución accidental. No eliminar evidencia,
objetos o builds simplemente por quedar sin un consumidor actual.

### Ejecución manual necesaria

**1. dbt build completo**, desde `etl/`, sin hash manual ni regeneración. Entrada:
release sellado corriente ya cargado; salida: 21 vistas, dos tests y artefactos de
la misma invocación. Las pruebas recorren millones de filas y son manuales:

```sh
uv run etl historico construir-vistas-gold \
  > datos/seleccion/gold_dbt_refactor.json 2> datos/seleccion/gold_dbt_refactor.log
```

Aceptar `gold_dbt_build_passed`, 21 modelos y dos tests correctos, misma huella
resuelta desde current.json. Se ejecutó solo la proyección ligera y compile de
pruebas en este bloque; no atribuirle un build completo. Sin COPY ni SQL legacy.

**2. Reconstruir únicamente API**, desde la raíz; no arrancar dependencias ETL:

```sh
docker compose build api
docker compose up -d --no-deps api
docker compose exec -T api uv run --no-sync python -m api.gold_smoke \
  > etl/datos/seleccion/gold_api_refactor.json
```

Aceptar versión 1.5.0 y `gold_postgres_http_smoke_passed`, 19 nombres en `datasets`,
indicadores cotejados con SQL, páginas sin duplicados y anonimato 401. No-store,
Decimal/estado/operando/procedencia exactos; contratos públicos conservados. Este
smoke ya pasó en servidor temporal; falta demostrar el contenedor reconstruido.

**3. Verificaciones ligeras reproducibles**, sin secretos en consola:

```sh
cd etl
uv run pytest -q
GOLD_POSTGRES_TESTS=1 uv run pytest -q tests/test_releases.py tests/test_gold_release.py
uv run etl historico plan-retiro-sinteticos \
  > datos/seleccion/plan_retiro_sinteticos.json
```

La suite general omite SQL no aislado; no habilitar globalmente todas las suites
contra la BD empresarial. La segunda orden usa exclusivamente fixtures con
rollback y debe conservar IDs/punteros. No acredita concurrencia de dos sesiones
independientes: el CAS de fixtures comparte una conexión protegida.

### Continuidad y dependencias reales

Permanecen autorizados: migrar consumidores/worker adapters y modelos legacy antes
de retirar sus fórmulas, dividir ingest/reconcile grandes y completar pruebas de
consumo. El directorio público/DTO de procedencia heredado necesita revisión de
compatibilidad compartida antes de sustituirse por la nueva cohorte y fuentes.
Se mantienen esas rutas mientras ese consumidor exista; no son la autoridad del
Gold privado. No retirar datos ni cambiar contratos de A para resolverlo.

No se marca completa la refactorización ni las 50 historias por estos bloques.
Las aprobaciones pendientes específicas son el retiro persistente y cualquier
ruptura compartida; las decisiones menores de implementación siguen autorizadas.


## 18. Continuidad recuperada y conexión académica local

Esta sección sustituye los pendientes de despliegue/build de §17. No es una nueva
auditoría general. Las 50 filas de §9 conservan sus reservas; los avances de este
bloque afectan MB-04/05/06/08/10/12/20/49 sin cerrar historias.

**Validado mediante artefactos existentes:** `gold_dbt_refactor.json` acredita
21 modelos y dos pruebas, invocación `ce564946-2aa9-447e-8bda-48591b141ff8`.
`gold_api_refactor.json` acredita smoke de 19 datasets, 20 indicadores con precisión
y linaje, anonimato 401. `gold_validacion_sql.json` conserva la comparación exacta
de 30.144.987 filas y 113 artefactos; `gold_idempotencia.json`, reutilización.
No se repitieron esas operaciones. Consulta HTTP actual: versión **1.5.0**;
directorio público: **14.029**, todavía legacy. SQL actual: **0017_gold_activation**.

**Implementado:** conexiones ETL/API/Alembic/dbt/Airflow derivadas de PostgreSQL
compartido, workspace uv ETL/API con dbt aislado, runtime privado y arranque sin
seed. Se completó el preparador: conserva `AIRFLOW_WEB_PASSWORD`, lo aplica a
`admin`, conserva otros usuarios y rechaza symlinks del runtime antes de escribir.
Se corrigió el token local corto al mínimo requerido; `.env` sigue ignorado.
`rol_asistente` y sus credenciales permanecen intactos. README/API documentan la
excepción académica y ya no instruyen cargas seed para arrancar la API.

**Ejecutado:** preparación de `.env`/runtime; conexión TCP local autenticada como
`postgres` con la contraseña objetivo. No fue necesario ejecutar ALTER PASSWORD.
La consulta de propietarios acredita objetos de `rol_datos` (tablas, esquemas,
funciones), `rol_dbt` (21 relaciones y ACL por defecto) y `rol_airflow` (78
relaciones y su BD metadata). Se conservan propietarios/ACL y roles, sin DROP ni
REASSIGN. Hay conexiones activas antiguas de `rol_api_privado` y `rol_airflow`.

**Validado en este bloque:** ETL **458 pass/60 skip**; API **42 pass** (la ejecución
seleccionada conjunta fue 51 pass/1 skip, incluida resolución del puntero y cuatro
regresiones nuevas de configuración). SQL opt-in no ejecutado en este corte.
Ruff, formato y `docker compose config --quiet` aprobados. Los skips ETL mantienen
los límites de §17; no acreditan concurrencia ni integración de los DAGs Gold.

**Pendiente manual:** reconstrucción de clientes con la nueva configuración,
smoke con el token actualizado, login Airflow y migración **0018_local_connection**.
Esta revisión nueva solo pone cinco roles B en NOLOGIN; conserva propietarios,
membresías y datos, y rechaza ejecutarse si quedan sesiones con esos roles.
0001–0017 no se modifican. No ejecutar 0018 antes de reiniciar los clientes.

Desde la raíz, ejecutar manualmente (build puede consumir espacio; sin recrear DB):

```sh
uv run python infra/scripts/prepare_environment.py
docker compose build api airflow
docker compose up -d --no-deps api airflow
docker compose exec -T api uv run --no-sync --package observatorio-api python -m api.gold_smoke
```

Comprobar en `http://127.0.0.1:8080` el login `admin` con `AIRFLOW_WEB_PASSWORD`.
Verificar sesiones antes de desactivar roles; la consulta no muestra contraseñas:

```sh
docker compose exec -T db psql -X -U postgres -d observatorio_local -c "SELECT datname,usename,count(*) FROM pg_stat_activity WHERE datname IN ('observatorio_local','airflow_metadata') GROUP BY datname,usename ORDER BY 1,2;"
```

Solo si no quedan clientes con roles B antiguos, desde `etl/`:

```sh
uv run alembic upgrade 0018_local_connection
uv run alembic current
```

Después verificar `rolcanlogin=false` de los cinco roles B y `rol_asistente`
inalterado. Si hay sesiones legacy, identificar/reconfigurar su consumidor;
no terminarlas automáticamente. Revisar salidas antes de marcar migración validada.
No repetir dbt build ni COPY. El contenedor DB existente conserva su configuración
de creación histórica; cambiar `.env` no cambia ese metadato ni requiere recrearlo.

**Pendientes funcionales conservados:** directorio público/DTO y procedencia
requieren compatibilidad compartida; migrar workers antes de retirar fórmulas
legacy dbt; 51 releases sintéticos conservados y retiro con aprobación específica;
concurrencia no acreditada; Airflow Gold, perfiles y CKAN posteriores. El usuario
compartido elimina el aislamiento SQL, pero no se eliminan triggers, FK, guards,
validaciones Gold, autenticación ni firma de cursores. Excepción solo local.


## 19. Refactorización integral incremental — código validado, runtime final pendiente

Esta sección sustituye la secuencia de §18. No se repitió auditoría general,
procesamiento Gold, COPY ni build dbt. Evidencia acumulada en el JSON único de
MB-20, clave `integral_refactor_20261207`; contiene consultas ligeras, HTTP
temporal, dependencias de sintéticos y lista exacta de 85 archivos retirados.
Las 50 historias siguen en §9; las historias sin evidencia nueva conservan su
estado, reservas y dependencias. No hubo cambios en Linear.

### Matriz de decisiones y evidencia

| Decisión | Implementado | Ejecutado/validado | Pendiente o límite |
|---|---|---|---|
| Un backend FastAPI | `api/src/api/main.py`, Compose `api` | API permanente 1.5.0 comprobada en §18; 42 tests actuales | Desplegar la versión fuente de este bloque |
| Una BD empresarial | `POSTGRES_DB=observatorio_local`; `bd/connection.py` | Conexión TCP postgres; catálogos SQL inspeccionados | `airflow_metadata` es técnica; no se creó otra BD |
| Un Compose y `.env` raíz | `docker-compose.yml`, `.env.example`, preparador | Compose válido; `.env` ignorado; sin DSN por servicio | Docker DB existente conserva metadatos históricos de creación |
| Usuario único B | ETL/API/Alembic/dbt/Airflow usan settings postgres | TCP con contraseña correcta aceptado e incorrecta rechazada; código/fixtures probados | API/Airflow permanentes todavía conectan con roles antiguos |
| Propietarios/dependencias | `bd/status.py`; 0018 NOLOGIN conserva roles/ACL | Dependencias de rol_datos/rol_dbt/rol_airflow identificadas | No DROP/REASSIGN; rol_asistente intacto |
| Migración 0018 | Guard de BD, usuario y sesiones B; sin cambiar 0001–0017 | SQL actual 0017 comprobado | Administrativa manual tras reiniciar clientes; no aplicada |
| Autenticación | Bearer, secreto mínimo, cursor firmado, auth Airflow desde raíz | Privado anónimo 401 y 42 tests API; fichero admin preparado | Login real Airflow con configuración nueva, manual |
| Directorio 14.080 | `repositories/companies.py`: Gold activo LEFT JOIN atributos anteriores | SQL y HTTP temporal: 14.080; 63 altas/12 bajas; detalle nuevo 200 | Contenedor permanente anterior aún 14.029 hasta reinicio |
| Procedencia/precisión | Membresía/identidad Gold; cifras legacy con su procedencia original | Nuevo miembro sin cifras fabricadas; DTO compartido intacto | Finanzas públicas Gold requieren revisión de DTO float y fuentes |
| Release automático | `resolve_release`, activación SQL privada, puntero local en ETL | Generación 1; 32 pruebas SQL seleccionadas; HTTP/SQL coinciden | No promoción automática por fecha ni entre UUID sintéticos |
| Python autoridad financiera | Indicadores Gold Python; dbt solo proyecta | Grafo parseado 21 modelos/2 tests; ningún SQL alternativo restante | Modelos SQL persistidos antiguos se conservan, no se reconstruyen |
| Un proyecto dbt | `analytics/dbt_project.yml`, solo `models/gold`, `tests/gold` | Parse real del proyecto; build completo previo acreditado | Sin repetir tests que recorren millones de filas |
| Sin pipelines por historia | Nuevo worker `orchestration/gold.py` y DAG único de consumo | Worker completo probado con SQL/HTTP temporal; cinco regresiones | Importación real Airflow aprobada; ejecución del DAG pendiente de reconstrucción |
| Sin seed implícito | ETL operations con `--help`; API depende solo de DB | Compose inspeccionado/validado | Seed manual de compatibilidad sigue disponible; no ejecutado |
| Dependencias/configuración | Lock uv raíz ETL/API; dbt aislado; sin dbt embebido en Airflow | `uv lock --check --offline`; contexto Docker corregido | Build Docker final manual; no instalar dependencias extras |
| Limpieza controlada | 85 archivos retirados tras migrar consumidores; fórmulas/constructores antiguos eliminados | Imports/lint/pruebas y búsqueda de consumidores; lista en evidencia | Se conservan lectores/versiones y auxiliares de perfiles necesarios |
| Valores fijos | Sin 14.029 en código operativo; piloto central `PROFILE_PILOT_SIZE` | Fixture del piloto usa tres empresas; cohorte deriva del release | 500 sigue como decisión aprobada de perfiles, no límite financiero |
| Sintéticos | Plan de solo lectura con FKs/triggers/builds/huella de aprobación | 51 releases; 33 punteros; 315 distribuciones; 51 inputs; 12 registros serving | Retiro físico no preparado para ejecución: inmutabilidad y retención requieren decisión/aprobación |
| Gold protegido | Sin cambios de tablas, artefactos, fórmulas Gold ni revisiones aplicadas | Metadata: 30.144.987 filas registradas, 113 artefactos del corte previo | Igualdad exacta se acredita por evidencia previa, sin nueva lectura masiva |
| Calidad | 457 pass/53 skip ETL, 42 pass API, 32 pass SQL seleccionadas | Ruff/formato/Compose/lock; HTTP temporal real | Concurrencia entre sesiones y capacidad p95 todavía no acreditadas |

### Cambios concretos y fronteras conservadas

El directorio anterior partía de `public.v_empresa`. Ahora parte de
`analytics.gold_empresa`, filtrada por `release_key` resuelto de la activación
validada, en la misma transacción REPEATABLE READ para conteo/página. No elige
fecha máxima, no incrusta huella ni cantidad esperada. El nombre, RUC, categoría
y CIIU de referencia proceden de Gold; provincia, ciudad y fichas existentes
son complementos del producto anterior. Si cambia CIIU, no se reutiliza su
etiqueta anterior. La división sigue formato J62. No se usan ventas Gold en el
DTO float público. Las nuevas empresas devuelven cifras vacías cuando no hay
filas del producto anterior; no se atribuye BI a un ranking ni se inventan nulos
como observaciones anuales. El contrato compartido no se modificó.

Se retiraron los tres DAGs anteriores, los dos workers legacy y sus 31 specs,
el constructor financiero sin consumidores (incluía 14.029 y ratios duplicados),
el sellador de tablas dbt legacy y las CLI duplicadas de bootstrap/ensayo.
Los servicios de lectura/versionado, datos persistentes y contratos/primitivas
con pruebas vigentes se conservan. El proyecto dbt solo contiene las 21
proyecciones Gold y sus dos pruebas: desaparecen macros y modelos financieros,
históricos, de identidad y ensayo del grafo anterior. El nuevo DAG únicamente
verifica consumo del release ya cargado; no extrae, transforma, carga, promueve
ni construye dbt. Esto no equivale a un orquestador de futuras ediciones.

Se eliminaron los locks redundantes de ETL/API después de verificar el workspace
raíz. dbt conserva su lock/venv separado. Se corrigió el `.dockerignore` específico
de Airflow que excluía el lock raíz y el manifiesto API requeridos por su build.
El runtime Airflow ya no instala otro dbt ni conserva DSN/contraseñas duplicadas
en `.local/airflow/config.json`; el preparador retira ese archivo generado, tras
migrar sus consumidores, y solo prepara el archivo de autenticación efectivo.
Los comandos antiguos de archivos/perfiles siguen señalados como compatibilidad:
son auxiliares del producto público/perfiles, no alternativa operativa a Gold.

### Revisión individual por familia de las 60 omisiones

| Familia anterior | Omitidas | Decisión y comprobación actual |
|---|---:|---|
| Control/ledger | 16 | Conservar: integridad, estado, watermarks, concurrencia. Requiere fixtures aisladas; algunas transacciones confirman. No ejecutar globalmente contra datos validados |
| Silver financiero | 1 | Conservar: parser y registro de recursos; adaptar aislamiento antes de habilitar localmente |
| Contratos históricos/ensayo SQL | 1 | Conservar: FK, Decimal, rollback, idempotencia; fixture SQL explícita |
| Guard cancelación | 1 | Conservar opt-in; evidencia anterior válida; no se repite sin cambio de guard |
| Activación Gold | 1 | Ejecutada y aprobada con rollback exterior en selección SQL |
| Bootstrap histórico | 3 | Retiradas: fijaban 14.029/118.803/219 y exigían archivos obsoletos; hechos históricos quedan en evidencias, no gates del Gold actual |
| Modelos SQL históricos | 2 | Retiradas con modelos que usaban ROA de cierre y crecimiento sobre base negativa; semántica aprobada probada en `test_historical_consolidation.py` y `test_historical_gold_indicators.py` |
| Identidad | 5 | Conservar: catálogo, conflictos, temporalidad, identificación; rollback local en fixtures. Habilitación global solo en CI/aislamiento explícito |
| Cargador público de compatibilidad | 5 | Conservar mientras permanezcan sus tablas/lectores; adaptar fixture sin colisiones antes de usar localmente |
| Mecánica de DAG legacy | 2 | Retiradas con worker que creaba fixtures/checkpoints persistentes. Cuatro casos de normalización fiscal migrados a `test_financial_periods.py`; cinco nuevos tests del consumidor Gold |
| Releases | 12 | Ejecutadas y aprobadas con rollback exterior protegido, sin persistir nuevos releases/punteros |
| Deriva de esquema | 8 | Ejecutadas y aprobadas en lectura; preservan contratos de tablas/vistas existentes |
| Staging/COPY previo | 3 | Conservar: integridad, idempotencia, recuperación. Fixture actual confirma recursos; aislar antes de habilitar contra datos reales |

Resultado: siete omisiones obsoletas retiradas, 53 conservadas; de estas,
**21 aprobadas por separado** (12 releases + 1 activación + 8 esquema), y 32
sin ejecutar en este bloque. La suite general sigue omitiendo las 53 porque
requieren opt-in o URL de pruebas. `TEST_DATABASE_URL` sustituye la variable de
operación antigua en fixtures/CI; no existe en `.env` ni habilita cargas de B.
La selección SQL aprobó 32 pruebas en total, incluidas once que ya eran unitarias.
Además se retiraron seis tests que aprobaban implementaciones desaparecidas:
cuatro del adaptador retirado, uno de imports del ciclo anterior y uno del plan
por specs. No se eliminaron pruebas para ocultar fallos: sus implementaciones
se retiraron, y la nueva ruta tiene pruebas de fallos y HTTP/SQL real.

### Secuencia manual final y aceptación

Código fuente preparado; operaciones pesadas/administrativas corresponden a la
ejecución manual solicitada por el usuario. Si se construyeron imágenes antes
de terminar este bloque, requieren el build final para incluir estos cambios.
Desde la raíz:

```sh
uv run python infra/scripts/prepare_environment.py
docker compose build api airflow
docker compose up -d --no-deps api airflow
docker compose exec -T api uv run --no-sync --package observatorio-api python -m api.gold_smoke
docker compose exec -T airflow /opt/runtimes/etl-env/bin/etl historico verificar-consumo
docker compose exec -T airflow airflow dags list-import-errors
uv run --directory etl etl historico estado-conexiones
```

Aceptar smoke `gold_postgres_http_smoke_passed` con `directory_total=14080`,
19 datasets, precisión/linaje y 401; worker `gold_consumption_verified`; ausencia
de errores de importación del DAG; login Airflow `admin` con la contraseña raíz.
Los 14.080 son criterio de aceptación de esta edición, nunca literal en código.
Comprobar en Airflow el único DAG nuevo `observatorio_gold_consumption` y probarlo
manualmente cuando API esté disponible; sus DAGs antiguos no se deben disparar.
La ejecución del worker no acredita por sí sola una ejecución del DAG.

`estado-conexiones` consulta roles, sesiones, propietarios y metadata registrada;
no recorre tablas de contenido. Si no hay sesiones con los cinco roles B antiguos:

```sh
uv run --directory etl alembic upgrade 0018_local_connection
uv run --directory etl alembic current
uv run --directory etl etl historico estado-conexiones
```

Aceptar revisión 0018 y `local_connections_validated`; roles B NOLOGIN;
`rol_asistente` y propietarios/ACL conservados. Si quedan clientes antiguos,
identificarlos y migrarlos antes de repetir; no terminarlos automáticamente.
No se recrea ni reinicia PostgreSQL para esta transición.

Revisión reproducible de sintéticos, desde la raíz, **solo lectura**:

```sh
uv run --directory etl etl historico plan-retiro-sinteticos
```

El plan informa IDs exactos, builds compartidos, FKs, triggers y
`approval_scope_sha256`. Los triggers impiden DELETE de release, distribution,
release_input y event; event referencia tanto release como previous_id. Antes
de preparar un retiro físico ejecutable se necesita aprobar política de retención
para eventos/metadatos y resolver los 33 punteros. No se prepara SQL que desactive
triggers ni borre referencias para sortear esas reglas. Orden propuesto:
punteros → serving → distribuciones/inputs → release, condicionado a aquella
política; builds, recursos y objetos se conservan hasta demostrar ausencia de
todos sus consumidores. **Cero registros borrados; retiro físico no aprobado.**

La refactorización aún no se declara completa: faltan salidas del despliegue final,
0018, login/ejecución DAG y concurrencia. La importación real en Airflow 3.4
reconoció únicamente `observatorio_gold_consumption`, sin errores; no ejecutó tareas. Finanzas públicas Gold, futura ingesta
orquestada, perfiles, CKAN, frontend y dashboard conservan sus criterios y fases.


## 20. Base única y esquema public — aplicado y validado

Autoridad operativa vigente; sustituye los pendientes de §18–19 para esta
intervención. Corte local 07-12-2026; ejecuciones Airflow/dbt posteriores a
medianoche UTC 08-12 pertenecen al mismo día local. Rama
`fix-implementacion-airflow`, cambios conservados sin commits ni descartes.
Evidencia única: `implementacion/MB-20/evidencias/VALIDACION_PLATA_SELECCION_20261205.json`,
clave `public_schema_transition_20261207`. Incluye inventario por objeto,
OIDs/restricciones previas, hashes de metadata y estados reales de las ejecuciones.

### Orden ejecutado y precondiciones

1. Se construyó/desplegó API con las conexiones postgres y se reconfiguró Airflow
   todavía contra su metadata original. SQL verificó sesiones postgres y ausencia
   de sesiones de los cinco roles antiguos. Smoke permanente: directorio 14.080,
   19 productos, precisión/procedencia y anonimato 401.
2. Se aplicó **0018_local_connection**: únicamente NOLOGIN de rol_datos, rol_api,
   rol_api_privado, rol_dbt y rol_airflow. No cambia propietarios, ACL, contraseñas,
   datos ni rol_asistente. Es anterior al traslado porque primero migra clientes.
3. Se detuvieron API/Airflow, manteniendo PostgreSQL activo. Inventario detectó
   colisiones de empresa, release, índices homónimos y alembic_version ETL/Airflow.
   Se ensayó 0019 con rollback, incluido el avance de versión mediante la vista
   temporal; después se aplicó **0019_public_layout**.
4. Tablas, vistas, secuencias, índices y funciones de B se movieron a public con
   prefijos por responsabilidad. ALTER RENAME/SET SCHEMA mantiene los OIDs y archivos
   físicos; funciones se adaptan sin perder sus guardas. Las FK siguen enlazando
   los mismos OIDs. Se conservaron permisos por objeto y se trasladaron los grants
   por defecto antes de retirar los esquemas vacíos con **DROP SCHEMA RESTRICT**.
5. Se transfirió Airflow detenido mediante pg_dump → psql en streaming, sin archivo
   dump/backup. Una instantánea consistente proporcionó hashes SHA256 por cada
   tabla y estado exacto de secuencias; el destino solo confirmó después de esos
   cotejos. Los primeros intentos se revirtieron por una comparación bigint/int de
   secuencia corregida; no hubo pérdida de metadata. Tras validar propietarios/ACL
   se retiró **airflow_metadata**. La segunda invocación del transferidor fue
   idempotente: `airflow_metadata_already_integrated`.
6. Se reconstruyeron/desplegaron API y Airflow usando public. dbt ejecutó sus vistas
   y controles. El smoke encontró una consulta de claves que aún filtraba el literal
   gold en pg_namespace: se corrigió a public y prefijo gold_, sin relajar la API,
   y se incorporó `gold_dataset_keys`. Build final: 21 modelos y tres pruebas pass.
7. Se compararon propietarios/ACL de las 39 vistas con el inventario. dbt había
   omitido SELECT de rol_release al recrear sus 21 vistas: se restauró el grant y
   se agregó al post-hook junto con rol_serving_private y propietario rol_dbt.
   La comparación final de ACL, incluidos otorgantes y opciones, pasó. Después se
   reejecutó solo el catálogo dbt y su prueba (un modelo/un test pass), validando
   el post-hook definitivo sin repetir escaneos financieros.
8. Se ejecutó el DAG por el scheduler permanente, luego se reinició Airflow con la
   imagen final y se repitió. Ambos runs y la tarea verify terminaron en success.
   Nueva ejecución de Alembic quedó en head sin recrear esquemas anteriores.

### Estado SQL/runtime final

| Comprobación | Evidencia validada |
|---|---|
| Base del proyecto | **observatorio_local**, incluyendo metadata Airflow; airflow_metadata retirada tras cotejo. Se conserva postgres administrativa estándar |
| Esquema de aplicación | **public**, único namespace no sistémico; control/core/staging/publication/serving/gold/analytics retirados sin CASCADE |
| Inventario final | **130 tablas**: 70 propias de B, incluidas versiones/catálogo, más 60 Airflow; **39 vistas, 25 secuencias y 276 índices**. Listado nominal/propietarios en evidencia |
| Migraciones | ETL **public.etl_alembic_version=0019_public_layout**; Airflow **public.alembic_version=b4f1a7d2c903** |
| Conservación física | **199 relaciones físicas previas** con mismo OID, relfilenode, propietario y ACL; **393 restricciones** con OID, tablas referidas y validación idénticos |
| Vistas | 39 propietarios/ACL conservados; las 21 proyecciones administradas por dbt pueden cambiar de OID al reconstruirse |
| Gold | **30.144.987 filas registradas / 113 artefactos**, mismo release, huella del manifiesto sellado SQL/archivo y generación activa. Traslado in situ, sin COPY ni nueva comparación fila a fila de Gold |
| Histórico sectorial | **4.662 filas** antes/después, mismo hash SQL de todas sus columnas; A–U, 222 registros por sección; FK nueva validada |
| Metadata Airflow | **60 tablas y 18 secuencias** cotejadas exactamente dentro de la transferencia; propietarios/ACL verificados. Su ejecución posterior añade únicamente actividad operativa normal |
| API permanente | **gold_postgres_http_smoke_passed**, **14.080 empresas**, 19 datasets, 20 indicadores cotejados, paginación/Decimal/procedencia y 401 sin token |
| dbt | **gold_dbt_build_passed**, 21 vistas y **3 pruebas**, invocación `1b2e9776-1323-4b70-b8ca-19b03ca5dfca`; modelos materializados solo en public |
| DAG primera ejecución | `public-layout-validation`: success; tarea verify success, 2026-12-08 00:45:12–00:45:18 UTC |
| DAG tras reinicio | `public-layout-validation-repeat`: success; verify success, 00:51:29–00:51:37 UTC |
| Reejecución | Alembic head, transferencia idempotente y segundo DAG; SQL posterior sigue mostrando únicamente public y no existe airflow_metadata |
| Usuarios | Conexiones empresariales/servicios postgres; los cinco logins anteriores desactivados, conservados como propietarios/grupos. rol_asistente y credencial sin cambios |
| Sintéticos | **51**, mismo hash de registros y dependencias/FK preservadas. Sin retiros, borrados, modificaciones de filas ni revisión nueva de su contenido |

No se repitió generación, extracción, carga ni comparación masiva Gold. La
conservación se acredita por DDL in situ sin reescritura, almacenamiento/OIDs/ACL,
restricciones/guardas conservadas, manifiesto sellado y evidencia exacta previa.
Los controles dbt actuales recorren datos existentes; no recalculan finanzas.

### Nombres y configuración posteriores

- Gold físico: `public.gold_empresa`, `public.gold_release`, `public.gold_artifact`,
  etc. Proyecciones: `public.v_gold_empresa`, `public.v_gold_release`, etc.
- Operación: `public.control_*`, `public.core_*`, `public.staging_*`,
  `public.publication_*`, `public.serving_*`. Las tablas públicas anteriores
  empresa/cifras_anuales/ficha/documento/indicador_sector y vistas compartidas
  conservan nombres, datos y permisos para no romper A.
- Airflow conserva sus nombres estándar de tablas en public. ETL usa
  etl_alembic_version para evitar colisión. Durante 0019 hubo una vista updatable
  temporal con el nombre anterior para que Alembic terminara su actualización;
  el transferidor retiró solo esa vista antes de restaurar la versión Airflow.
- Compose raíz fija SQL_ALCHEMY_CONN a observatorio_local y SQL_ALCHEMY_SCHEMA a
  public; el inicializador ya no crea una BD técnica adicional. dbt profile,
  fuentes, aliases, ETL, API, monitor y lectores de metadata usan public.
- Las referencias al esquema original en migraciones **0001–0018** y en el contrato
  físico v1 congelado son históricas, no instrucciones de ejecución ni namespaces
  creados por los consumidores actuales. No se reescribe el contrato de los
  artefactos sellados ni se alteran revisiones aplicadas.

### Secciones CIIU y delimitación del Observatorio

`public.seccion_ciiu(codigo,nombre)` contiene A–U. Se rechazaron códigos ajenos
antes de crear la FK desde indicador_sector; la prueba real de inserción Z
terminó en SQLSTATE 23503 y rollback, sin cambiar el histórico.
J se etiqueta **Información y comunicación**, no Tecnología. El filtro empresarial
sigue siendo C/G/M/K y los prefijos tecnológicos **J61/J62/J63/J582**; el catálogo
sectorial completo no modifica ni restringe retrospectivamente esa cohorte.
Las descripciones históricas publicadas se preservan aparte del nuevo catálogo.

### Pruebas, repetición y alcance

- ETL: **458 pass / 55 skip** en suite general. Las dos omisiones nuevas de public
  se ejecutaron por separado; 53 omisiones anteriores conservan el análisis de §19.
- Public: **3 pass** (contrato del stream + dos pruebas PostgreSQL de rechazo/FK y
  trigger Gold), con rollback exterior y sin fixtures persistentes.
- API: **42 pass**. Advertencia Starlette/httpx existente; no cambio de contrato.
- Probe real ETL: **12 controles aprobados**, estado fixture_probe_rolled_back:
  COPY nativo a pg_temp, Decimal/token/arrays, PK/FK/CHECK/overflow, ACL históricas,
  denegación, inmutabilidad, reutilización y rollback. **Cero filas Gold reales cargadas**.
- Ruff, formato y Compose correctos. Graphviz es opcional para renderizar DAGs;
  su ausencia no impidió las dos ejecuciones y no se agregó esa tecnología.

Operación cotidiana, desde la raíz, sin nuevas migraciones ni hashes manuales:

```sh
uv run --directory etl alembic current
uv run --directory etl etl historico estado-conexiones
docker compose exec -T api uv run --no-sync --package observatorio-api python -m api.gold_smoke
```

`etl integrar-airflow --retirar-origen` queda como operación de transición
protegida e idempotente; no forma parte del arranque de servicios ni de un DAG.
No se debe recrear airflow_metadata para repetirla. Los DAGs anteriores se
conservan pausados en la metadata histórica, no como archivos ejecutables actuales.

**Bloqueos de esta intervención: ninguno pendiente.** Se completaron despliegue,
0018/0019, traslado, catálogo/FK, API permanente, dbt y dos ejecuciones reales del
DAG. No se acredita p95/concurrencia, nueva ingesta orquestada, publicación de
finanzas Gold mediante el DTO público, Company Profiles, CKAN ni frontend. Las
50 historias de §9 conservan sus alcances; los avances no cierran productos ajenos
a esta intervención. Sin cambios de A, contratos/ADR compartidos, tickets o commits.


## 21. Modelo de 90 tablas aprobado — implementación incremental 08-12-2026

> **Registro histórico superado para la ejecución:** los comandos de migración/despliegue de esta sección se ejecutaron después. El estado final y su evidencia vigente están en §22. No repetir comandos de corte 0022–0027.

La aprobación del usuario integra la simplificación de las 49 tablas no Gold
con 19 persistencias Gold y dos proyecciones derivadas. Objetivo vigente aprobado:
**30 tablas B más 60 Airflow = 90**, conservando cifras_anuales por compatibilidad
contractual con A. **Estado físico confirmado: 68 B + 60 Airflow = 128;
0021_gold_storage aplicada. 0022–0026 implementadas, no aplicadas. Objetivo de esta
instalación: 30 B + 60 Airflow = 90 por contrato ranking comprobado.**
La continuación de esta sección contiene las guardas, evidencia y comandos vigentes.

### Decisión y alcance de la consolidación

Las once tablas no Gold objetivo son empresa_referencia, cifras_anuales, ficha, documento,
indicador_sector, seccion_ciiu, etl_alembic_version, control_resource,
publication_release, publication_distribution y publication_event. La identidad
estable y la activación/publicación unificada ya tienen código y migraciones
preparadas (0023–0026); su aplicación sigue pendiente.
Control/Core/Staging se consolidan en contratos, manifiestos y Parquet; los 51
releases sintéticos deben conservar contenido, IDs, distribuciones y evidencia.
No se autoriza su borrado por aprobar este objetivo. No cambia A ni su contrato.

### Bloques iniciales — evidencia histórica anterior a la continuación

1. **Entorno raíz ejecutado/validado.** Grupo uv analytics con dbt-core 1.12.7 y
   dbt-postgres 1.11.0; python-dateutil 2.9.0.post0. Un uv.lock/.venv; retirados
   analytics/pyproject.toml y analytics/uv.lock. dbt permanece en analytics/public.
   El wrapper usa el intérprete actual y suministra el contrato de contenido.
   Los entornos antiguos no se eliminaron; no hay limpieza de almacenamiento.
2. **Contenido/almacenamiento separados.** Contrato de contenido v1 intacto;
   almacenamiento v3 y firma independiente. Dos consultas versionadas preservan
   artifact_id/artifact_row, columnas, tipos y nulos. El verificador acepta solo
   esas dos relaciones virtuales; comprueba nulos requeridos expresamente porque
   PostgreSQL no publica NOT NULL de vistas. El loader preparado omite COPY solo
   para dichas vistas y conserva validación de conteos lógicos.
3. **Código sin persistencia productiva retirado.** identity (ocho tablas core
   vacías) y financial/history_store, junto con pruebas de su almacenamiento SQL.
   Se conservan clasificación CIIU, validación contractual y aritmética financiera
   pura. No se retiraron control/releases: tienen consumidores pendientes de migrar.
4. **API por dominio.** 1.6.0 añade GET /v1/privado/gold/analisis/cohorte: concepto,
   alcance, unidad, año, panel y versión opcional. Lee agregados Python sin fórmulas
   SQL; Decimal, sumas exactas y procedencia. Token y no-store conservados.
   OpenAPI 1.6 generado; pruebas de compatibilidad pública aprobadas. No desplegado.

### Evidencia real

Fuente única: MB-20/evidencias/VALIDACION_PLATA_SELECCION_20261205.json,
clave storage_refactor_20261208.

| Control | Resultado ejecutado |
|---|---|
| Cobertura original vs proyección, EXCEPT ALL en ambos sentidos | 197.120 = 197.120; 0 faltantes/0 sobrantes |
| Panel común original vs proyección | 5.090 = 5.090; 0 faltantes/0 sobrantes |
| Tipos, orden de columnas y typmod | Iguales; comparación nativa PostgreSQL |
| Filas y ordinal máximo con 8 lectores/16 consultas | 197.120/197.119 y 5.090/5.089; resultados idénticos |
| p50/p95 SQL cobertura | 26,04/33,55 ms |
| p50/p95 SQL panel común | 72,59/95,58 ms |
| p50/p95 API nueva en ASGI host | 45,78/105,56 ms; 16 respuestas 200, 8 lectores |
| dbt entorno raíz | Compile exitoso: 21 modelos/3 tests; SELECT del catálogo compilado: 19 datasets con claves lógicas |
| Suite conjunta | 500 aprobadas, 49 omitidas, una deprecación Starlette/httpx; fixture SQL opt-in incluido |
| Instalación/corte Gold de fixtures | pg_temp: tipos y equivalencia; 21 tablas -> 19 + 2 vistas; rollback, versión pública intacta |
| Lint/formato | Ruff aprobado; 160 archivos comprobados |
| API permanente | HTTP 200; directorio 14.080; versión 1.5.0, todavía no contiene el código nuevo |
| Gold y sintéticos | 113 artefactos/30.144.987 filas lógicas registradas; 51 sintéticos; sin nuevas cargas |

La concurrencia es una muestra local pequeña, no prueba sostenida ni p95 de un
contenedor nuevo. No se repitió la comparación exhaustiva de 30 millones de filas.
Las 49 omisiones conservan sus reservas SQL/operativas; no se cuentan como éxitos.
No se ejecutaron DAGs ni se modificó Airflow. La suite HTTP requirió salir del
sandbox: TestClient quedaba bloqueado antes de acceder a PostgreSQL.

### Migraciones 0020/0021 — preparación histórica, aplicación confirmada abajo

- 0020_gold_projections: crea dos vistas paralelas y sus ACL; no cambia activación
  ni retira tablas. SQL offline validado. Se corrigió env.py offline para escribir
  etl_alembic_version, nunca la versión Airflow; revisiones aplicadas intactas.
- 0021_gold_storage: gate explícito approve_gold_retirement=true si hay releases;
  bloqueos/timeout, comparación de tipos y EXCEPT ALL en la misma transacción.
  Reorienta solo los wrappers dbt conocidos conservando OID/ACL; DROP TABLE
  RESTRICT de las dos derivadas y renombra las vistas. Exige además catálogo dbt con claves lógicas, antes del retiro, para no romper
  paginación. Cualquier dependencia no revisada aborta toda la transacción. Sin CASCADE ni rematerialización automática.
  La prueba pg_temp valida el corte de fixtures, no equivale a aplicar Alembic
  contra datos reales ni a acreditar todavía el despliegue completo de 29 tablas.

Comandos locales vigentes, desde la raíz:

```bash
uv sync --locked --all-packages --group analytics
uv run --no-sync etl historico verificar-proyecciones-gold
uv run --no-sync pytest
GOLD_PROJECTION_SQL_TESTS=1 uv run --no-sync pytest etl/tests/test_gold_projection_sql.py
```

La ejecución conjunta registrada usa GOLD_PROJECTION_SQL_TESTS=1 (500/49);
sin opt-in, la prueba pg_temp se omite (499/50).

Comandos administrativos **solo después de aprobación específica** y revisión
final de dependencias/locks; no se ejecutaron:

```bash
uv run --no-sync alembic -c etl/alembic.ini upgrade 0020_gold_projections
uv run --no-sync etl historico construir-vistas-gold --solo-vistas
uv run --no-sync etl historico verificar-proyecciones-gold
uv run --no-sync alembic -c etl/alembic.ini -x approve_gold_retirement=true upgrade 0021_gold_storage
```

El último comando retira únicamente las dos tablas derivadas (202.210 filas
físicas reproducidas por vistas); no borra los Parquet, Gold restantes o sintéticos.
Estado histórico de este bloque: aún faltaban consumidores, manifiestos y migraciones.
La continuación de §21 sustituye ese pendiente con las implementaciones 0022–0026. No ejecutar upgrade head sin
revisar el alcance. La nueva API requiere reconstruir/recrear solo api en una
etapa administrativa manual; no reconstruir Airflow por esta intervención.

### Validación del DAG de perfiles · 20 de diciembre de 2026

**Estado previo (BD, solo lectura).** `perfil_empresa` tenía 14.080 filas, 14.080 expedientes y 14.080 RUC distintos, sin duplicados. Por estado: no encontrado 12.289, verificado 607, restringido 509, ambiguo 501 y pendiente de revisión 174. `v_ficha_empresa` mantenía 14.080 fichas.

**608 frente a 607.** El 608 es el número de empresas verificadas por el descubrimiento (`universo_con_dominios.csv`, y también el resultado de `discover_domains` en el run `manual__2026-12-16T21:54:09.496974+00:00`). El 607 es el número de perfiles extraídos y cargados, es decir, las filas `verificado` de la BD. La diferencia es el expediente 732775 (RUC 1191790908001, dominio lodelmomentoloja.com). Su portada se capturó con HTTP 200 y la identidad se verificó por nombre comercial SRI, pero la extracción no obtuvo ningún campo y `extraer-perfiles` descarta los perfiles `sin_evidencia` (`commands/company_profiles.py:443`). La publicación del descubrimiento no escribe filas verificadas, así que la BD conserva su estado anterior, `no_encontrado` con `sin_fuente_documentada`, que ya no coincide con el CSV. Esa discrepancia queda abierta. Mi corrida por CLI del 16-12 informó 609 y 608, con un verificado más en cada paso. Ese estado intermedio se sobrescribió con el run de Airflow posterior, y no se conservó una copia por RUC, por lo que **el RUC que explica ese cambio queda no determinado**.

**Configuración efectiva.** Siete tareas en cadena: `authorize_pilot`, `select_universe`, `collect_declared_sites`, `discover_domains`, `capture`, `extract` y `load`, con pool `etl_io`, sin horario y `max_active_runs=1`. Lee los 12 paquetes `crudo/sercop/json/releases_*.zip` (1,5 GB, en flujo, sin extraer) y `etl/seed/dominios.csv`. Escribe en `seleccion/perfiles_corporativos/` (`universo.csv`, `sitios_sercop.*`, `lotes/`, `capturas/`, `perfiles.json`) y en `public.perfil_empresa`. Ese directorio ocupa 236 MB con 626 dominios capturados, de modo que un lote acotado necesita menos de 100 MB (el lote de 200 empresas ocupó 12 MB) frente a los 11 GB libres. El DAG original no permitía acotar el alcance. Se añadieron dos parámetros: `companies_per_category` (0 = cohorte completa, comportamiento anterior) y `sercop_requests`. Con un valor positivo el lote escribe en `acotado_<N>/`. `gold_materialization` y `gold_deployment` no se tocaron.

**Corridas del lote de 200 empresas** (parámetros `companies_per_category=40`, `approve_profiles=true`):

| Run | Resultado | Descubrimiento (verif./no enc./restr./amb./pend.) | Perfiles |
|---|---|---|---|
| `manual__20261220_acotado_a` (`sercop_requests=3`) | 7/7 éxito | 25 / 109 / 24 / 20 / 22 | 25 extraídos, 25 cargados |
| `manual__20261220_acotado_b` (`sercop_requests=0`, con corrección) | 7/7 éxito | 25 / 108 / 23 / 24 / 20 | 25 y 25 |
| `manual__20261220_acotado_c` (idéntico a b) | 7/7 éxito | 25 / 108 / 23 / 24 / 20 | 25 y 25 |

La corrida `a` modificó siete filas, todas dentro del lote y con evidencia registrada en `evidencia_descubrimiento`. Tres pasaron de `ambiguo` (`dominio_compartido`) a otro estado. Era un defecto del lote acotado: el dominio compartido solo se buscaba entre las fuentes del lote, sin ver a las empresas ajenas. Se corrigió (`discover_pilot_domains(..., shared_sources=...)` y el DAG añade las fuentes de la cohorte completa), con una prueba nueva, y la corrida `b` restauró esos tres casos. Frente a la tabla original quedan cuatro filas distintas, todas con evidencia registrada. Los cambios de causa observable son errores o respuestas del sitio en el momento de la consulta (`bloqueado_por_robots` → `error:HTTP 403`; `error:HTTP 500` → verificado; `bloqueado_por_robots` → coincidencia parcial de token; y una verificada que cambió de `marca_documentada` a `nombre_comercial_sri`). No se puede acreditar por qué el sitio respondió distinto, así que esa causa queda como variación del origen. De `b` a `c` no hubo ningún cambio (0 filas) y el descubrimiento tardó 2 s por reutilización de lotes. Tras cada corrida la tabla mantuvo 14.080 filas, 14.080 expedientes y 14.080 RUC distintos, de modo que no hay perfiles duplicados. El estado final tras `c` es 608 verificados (los 607 más uno del lote), 12.289 no encontrados, 507 restringidos, 502 ambiguos y 174 pendientes.

**API.** `GET /v1/empresas/721037/perfil-corporativo` devolvió 200 con dominio, evidencia de descubrimiento (`razon_social_en_pagina|https://tuti.com.ec/politica-de-privacidad/`), `estado_verificacion` y `fuentes` por campo (json_ld, meta, heading_section). `GET /v1/privado/empresas/721037/ficha` devolvió 200 con Bearer y 401 sin credencial, con `estado_web`, `evidencia_web` y `sitio_web`. El expediente 89655, no verificado, devolvió 404.

**Verificaciones separadas.** Corrección del 21-12-2026: `dbt parse` simple **no** pasó. Termina con código 2 porque `gold_dataset` exige el contrato de contenido que solo entrega el comando ETL, una guarda intencional contra regenerar Gold. En ese momento las pruebas Gold de dbt (`tests/gold/*`) no se habían ejecutado. Después `etl historico construir-vistas-gold --solo-pruebas` las ejecutó con el contrato y PostgreSQL en solo lectura: `gold_dbt_tests_passed`, 3 pruebas y 0 modelos. No se regeneró Gold. La suite pytest terminó con 416 pruebas exitosas y 18 omitidas. No se lanzó una corrida masiva nueva de la cohorte completa con el DAG modificado.

### Seguimiento de las 50 historias

La matriz §9 sigue siendo el estado central de las 50. Se actualizaron las filas
04/06/08/10/18/19/20/47 y los informes afectados con evidencia de esta ronda.
Las otras 42 historias mantienen sus estados y reservas; no se declaran completas
por esta aprobación. 09/17/21/29/45 dependen aún de publicación/identidad/consumo
consolidados. 13–16/46 siguen diferidas; no se integraron CKAN ni frontend.

El siguiente bloque de aquella etapa era consolidar publicación e identidad.
Su implementación y el bloqueo operativo concreto están en la continuación.
El objetivo físico integral sigue **en curso**, con excepción contractual acreditada.

### Continuación §21 — objetivo de 90 tablas y archivo controlado de fixtures

**Corte 08-12-2026.** El usuario ejecutó 0020/0021: 21 vistas dbt construidas,
cobertura 197.120 y panel común 5.090 equivalentes, cero faltantes/adicionales.
Consulta de solo lectura de esta continuación confirma head `0021_gold_storage`,
128 tablas físicas en public, 60 de Airflow, 113 artefactos, 51 releases sintéticos,
118.803 filas ranking legacy y 14.080 empresas del Gold activo. HTTP permanente:
`/openapi.json` 200/1.5.0; `/v1/empresas?limit=1` 200/total 14.080.
No se repitieron cargas, generación ni comparación exhaustiva de 30 millones.
Las indicaciones anteriores de «0021 no aplicada» son evidencia histórica superada.

#### Implementado, todavía no aplicado a las tablas permanentes

| Revisión / bloque | Reducción física | Total proyectado tras aplicar | Contenido y consumidores |
|---|---:|---:|---|
| 0022_retire_unused_storage | 20 | 108 | 8 core, 5 staging histórico/ensayo, 3 control financiero y 4 control_pipeline. Consumidores SQL retirados; validaciones Python canónicas preservadas |
| 0023_publication_prepare | 0 | 108 | Aditiva: definición, sello dbt, contratos de inputs e índice incorporados a publication_release; FK a Gold; eventos anteriores importados sin perder fechas/actores/generaciones |
| 0024_publication_cutover | 7 | 101 | Serving 2, Publication 5: producto/build/input/active/Gold-activation físicos sustituidos por metadatos embebidos y proyecciones de eventos |
| 0025_retire_control_storage | 11 | 90 | Staging financiero 2 y Control 9. Conserva control_resource inmutable, manifiestos originales y controles Gold |
| 0026_business_identity | 0 | 90 | empresa→empresa_referencia con FK estables; empresa compatible por vista. cifras_anuales física y congelada por contrato, también en instalación vacía |

Objetivo **aprobado: 90 físicas = 30 B + 60 Airflow**, también en instalación vacía.
Gold **19**, Control **1**, Publication **3**, dominio **7**, Core/Staging/Serving **0**.
Son **38 retiros adicionales** desde 128; sumados a las dos derivadas Gold ya
retiradas, 70→30 tablas propias. Se conserva cifras_anuales por decisión expresa.
Los nombres exactos y el orden hijo→padre están versionados en
`etl/src/etl/bd/model_transition_v1.py` (`UNUSED`, `PUBLICATION`, `CONTROL`).
Todas las bajas usan RESTRICT, evidencia y aprobación explícita si hay contenido.
Dependencias externas no revisadas abortan el bloque, sin eliminación transitiva.

**Contrato que justifica el objetivo 90 aprobado.** `contracts/README.md` exige revisión
compartida de incompatibilidades. `rag/src/rag/cliente_b/__init__.py` consume cifras
con procedencia `scvs_ranking`, URL/fecha y campos numéricos de ese producto.
`api/src/api/repositories/provenance.py` las atribuye al MANIFEST ranking. Gold
multifuente no es una sustitución semántica exacta de esos valores/flags/origen.
Se conservan las 118.803 filas; 0026 impide INSERT/UPDATE/DELETE financieros.
No se cambió el contrato ni código A. Eliminar esta tabla exige acordar primero
la nueva semántica compartida; conservarla forma parte del objetivo aprobado.

**Código simplificado.** Retirados control/service, financial/process y silver,
warehouse/load y quality, releases/serving y retirement, junto con pruebas de esas
implementaciones sustituidas. No se retiraron pruebas solo para bajar omisiones:
regresión de años/cuentas trasladada al parser histórico canónico; nuevas pruebas
cubren archivos, Decimal, orden/cursor, gates y las cinco migraciones. No existe
fábrica operativa de releases sintéticos ni un segundo pipeline financiero SQL.
`releases/service.py` conserva promoción CAS, licencia y reconciliación; escribe
solo eventos. `warehouse/gold_release.py` registra identidades faltantes al activar,
conserva atributos previos y usa la misma autoridad de eventos. No hay fórmulas
financieras nuevas en SQL/dbt. API sirve páginas de publicaciones desde Parquet
verificado, sin duplicar payloads SQL. El directorio sigue tomando membresía Gold.
`bd` carga solo atributos/perfiles/documentos/indicadores sectoriales; retirado
`--seed` y su mount, no se borraron datasets. CI usa el workspace raíz también
para dbt y deja de invocar pruebas/módulos retirados.

#### Preservación y política concreta de archivo — aprobada; ejecución manual pendiente

Evidencia original conservada: `.local/model-transition/evidence.json`, 1.421.397
bytes, 42 tablas de metadata/ensayo y metadata Gold, columnas y filas nativas
`row_to_json::text`, catálogo/OID/ACL de las 60 tablas Airflow. SHA:
`8fc25b66e72cf389397ce5a32718456969214a8f66875beeaefc38ce5670ef50`.
Archivo 0600/ignorado; no sobrescribirlo, no publicarlo en Git. Incluye las **12
filas completas de Serving**, con sus claves y payloads; **dos payloads distintos**,
`{id:1,value:1}` y `{id:2,value:2}`. No se copian nuevamente hechos Gold.

**Resultado de la comprobación acotada de los sintéticos:**

| Señal independiente | Evidencia real |
|---|---|
| Publicaciones y distribuciones | 51 releases, 33 productos, 315 distribuciones: 255 privadas y 60 públicas; todas enlazan exclusivamente esos 51 |
| Tipo de producto/build/población | 51/51 synthetic; sello authored_fixture=true; accounts=0 e indicators=0 |
| Contrato declarado | 51/51 institución de fixtures propios, URL https://example.invalid/releases-fixtures, fields id/value integer, PK id, restriction synthetic_only |
| Generador histórico | git show 5a9e125:etl/src/etl/releases/service.py (create_synthetic) y etl/tests/test_releases.py; valida esquema Arrow cerrado y construye valores de ensayo, sin leer cifras empresariales |
| Filas observables | Seis índices synthetic, 12 filas SQL, dos payloads distintos; los 51 manifiestos declaran dos filas cada uno y tres hashes de inputs distintos |
| Activaciones históricas | 45 eventos; todos actor pytest y motivo de fixture de pruebas |
| Dependencias SQL | Solo publication_active, publication_distribution, publication_event, publication_release_input, serving_record y serving_release_index; migradas o preservadas |
| Consumidores y compromisos | Sin referencias a esos productos/fixtures en rag/src, widget, contratos compartidos, portal, API de negocio o DAG vigente; A consume ranking/directorio/documentos, que se conservan |

Los contratos de ensayo heredaron textos como source_id=corporate y provenance_ref
al MANIFEST SCVS. Esas descripciones **no demuestran que existan cifras SCVS en los
fixtures**: las señales de autoría, el esquema cerrado y los payloads observados
son coincidentes. No se inspeccionaron los bytes ausentes. No hay pg_stat_statements;
no se puede acreditar la inexistencia absoluta de consumidores externos o SQL
ad hoc. Muestra acotada de logs API: 61 líneas/57 peticiones HTTP entre
2026-12-08T00:37:19Z y 13:36:45Z, cero referencias a los productos sintéticos;
no equivale a una prueba de ausencia de consumo en toda su historia. Detalle
privado: `.local/model-transition/fixture-consumers.json`. No se encontró obligación empresarial vigente en código/contratos/evidencia
revisados; la aprobación se limita a los 51 UUID del snapshot, no a futuros productos.

**Almacenes contrastados, sin restaurar ni regenerar:**

- El único volumen de objetos etiquetado al proyecto es
  `observatorio_almacenamiento`: raíz vacía, cero archivos y cero coincidencias.
  `observatorio_datos_postgres` se identificó por metadata y **no se exploró**.
  No aparecen otros volúmenes de objetos etiquetados al Observatorio. Los volúmenes
  anónimos no atribuibles no se examinaron como si fueran copias del proyecto.
- `.local/mb05/storage`: 285 directorios, 472 archivos, 1.591.090.932 bytes por stat.
  Se leyeron para hash solo diez candidatos de tamaño coincidente, sin recorrer
  contenido de los archivos grandes. **126 referencias** coinciden por SHA/tamaño
  con dos contenidos repetidos: dictionary y methodology. **Cero rutas registradas
  completas presentes**; no hay coincidencias de CSV, Parquet o manifiestos de
  estos releases. Una coincidencia parcial no acredita un release recuperado.
- Detalles privados: `.local/model-transition/historical-files.json` y
  `.local/model-transition/volume-files.json`. Se conserva el reporte anterior
  missing-files.json como evidencia del estado de las rutas registradas.

**Política `authored-fixtures-v1`, aprobada expresamente, implementada pero no aplicada:**

1. Archivar únicamente releases del snapshot firmado que cumplan **todas** las
   señales cerradas de autoría. Nombre synthetic o un solo marcador no basta.
   Cualquier dato de Serving fuera de id/value enteros, claves/año o conteo
   acreditados impide archivar y aborta la migración.
2. Conservar sin cambios IDs, manifiestos, identidades SHA, contratos embebidos,
   eventos y las 315 distribuciones (incluidos hashes y tamaños originales).
   No eliminar releases ni inventar objetos. No declarar sus archivos recuperados.
3. 0024 añade `publication_release.archive_record`: status=archived_fixture,
   availability=not_served, versión de política y digest de evidencia; por release
   registra cantidad/digest de las filas de Serving en el snapshot original.
   No traslada payloads a otro Serving oculto ni agrega tablas físicas.
4. Bajo bloqueo exclusivo y en una transacción, se suspende únicamente el trigger
   immutable de publication_release para rellenar la nueva columna; se restaura
   antes de commit y se comparan **todas las columnas originales**. Los demás
   triggers de integridad permanecen activos; cualquier fallo revierte el bloque.
5. Las vistas de versiones/descargas y activación excluyen archivados. Se elige
   primero el último evento y después se aplica el filtro: no hay fallback a una
   versión anterior. SQL rechaza promociones/rollback de archivados y nuevos
   INSERT con archive_record; Python también impide promoverlos. API devuelve 404
   mediante sus vistas de consumo, sin anunciar enlaces inexistentes.
6. Las publicaciones **no archivadas** siguen exigiendo bytes, hash, tamaño y
   equivalencia SQL/Parquet cuando tienen índice. Si aparece una publicación real,
   no se exime por faltar archivos: 0024 aborta sin storage_root válido o archivos.
   Gold usa sus controles propios y no se clasifica jamás como fixture.
7. Se requiere además `-x archive_historical_fixtures=true`: aprobar 90 tablas
   por sí solo no sustituye la bandera. **El usuario aprobó específicamente esta
   política y los retiros A/B/C de 0022–0026; queda pendiente su ejecución manual.**
   No es necesario reconstruir fixtures para completar el corte.

La antigua instrucción de recuperar los 315 archivos queda sustituida por esta
política selectiva. Se retiró el comando transitorio verificar-archivos-publicacion,
que dependía de Serving; la comprobación real permanece dentro de 0024, y los
lectores/promoción conservan sus guardas. No se debilita globalmente la integridad.

#### Validación real y límites

Suite final ejecutada: **509 aprobadas / 17 omitidas / una deprecación Starlette**
en 6,09 s, con `MODEL_TRANSITION_SQL_TESTS=1`. Ruff del alcance B aprobado,
159 archivos de código/pruebas preparados más soporte de migraciones. El lint
del repositorio entero encuentra incidencias en A; no se corrigen fuera del alcance.

- Alembic ejecuta **0021→0026** en un esquema temporal de sesión: fixture vacío
  alcanza 30 propias, igual que el fixture histórico acotado; rollback.
  Compara las cuatro tablas preservadas, registro de nueva identidad y 51 sintéticos.
  Las vistas Gold conservan resultados; versiones/distribuciones de fixtures se
  excluyen intencionalmente. No copia hechos Gold ni tablas Airflow.
- Pruebas SQL verifican rechazo de escritura en ranking congelado, generación CAS
  obsoleta y publicación Gold sin licencia. Las pruebas del gate impiden evidencia
  alterada/desactualizada y falta de aprobación. Parquet compara Decimal exacto
  superior a 2^53, nulos, orden/cursor, hash y payload SQL completo. Lectura
  concurrente del fixture: 16 consultas/8 lectores, resultados idénticos;
  no acredita rendimiento sostenido del contenedor pendiente.
- El test de migraciones **ya no simula la comprobación de archivos**: ejecuta
  el verificador real con los 51 fixtures archivados, sin storage_root ni objetos.
  Comprueba que una publicación no archivada en un catálogo mixto sigue fallando
  si falta almacenamiento. La prueba independiente usa bytes Parquet pequeños,
  hash/tamaño y Decimal reales. No acredita bytes ausentes de fixtures.
  SQL rechaza reactivar archivados y falsificar archive_record por INSERT.
- CI de instalación vacía desde revisiones históricas y pruebas dbt preparado;
  no ejecutado aquí en GitHub. El ensayo local empieza en 0021, no acredita una
  reconstrucción completa 0001→head. No se recreó PostgreSQL para probarla.
- Pruebas dbt posteriores al build de 21 vistas, nuevo contenedor API y rendimiento
  sostenido tras cutover: **pendientes**. Mediciones Gold/ASGI anteriores se conservan
  como evidencia acotada, no se extrapolan al nuevo runtime de publicación.

#### Secuencia operativa vigente

La aprobación específica de archivo y retiros ya fue recibida. La secuencia
0022–0026 anterior queda sustituida por **§22**, que incorpora 0027 y el reinicio
controlado de Airflow. No arrancar Airflow con la configuración nueva antes del
traslado; crearía otra metadata dentro de la misma base. No regenerar el snapshot.

La matriz de las 50 historias en §9 queda actualizada para 04/06/08/09/18/19/20.
Las demás mantienen su estado, sin inventar cierres de perfiles/CKAN/frontend.
No se alteraron contratos compartidos, A ni Airflow en esta continuación.
No se ejecutaron retiros físicos nuevos, commits, push, DAGs o reconstrucciones.

## 22. Cierre operativo: public B y esquema airflow — 0022–0027

**Decisión aprobada 08-12-2026:** una instancia, una base del proyecto
observatorio_local, un volumen PostgreSQL, un Compose y un .env raíz. Destino:
**public=30 tablas B, airflow=60 internas, total=90**. Postgres administrativa y
las plantillas del motor no son bases del proyecto y no se eliminan.

El usuario aprobó explícitamente authored-fixtures-v1 y los retiros físicos A/B/C.
Los 51 releases, 315 distribuciones e IDs/manifiestos/hashes/eventos se conservan;
las 12 filas de Serving permanecen íntegras en la evidencia sellada. No reconstruir
fixtures. Cifras_anuales se conserva física por compatibilidad contractual A.
**Cierre real informado tras ejecución administrativa manual:** migraciones,
despliegue, reinicio y DAG completados. Esta actualización registra esos
resultados sin volver a ejecutarlos ni tocar datos.

### Implementado y comprobado

0027_airflow_layout depende de 0026_business_identity. Traslada exclusivamente
las tablas de la lista versionada airflow_layout_v1.json. ALTER TABLE SET SCHEMA
lleva sus secuencias OWNED BY, índices, restricciones y tipos automáticos; no hay
COPY, dump, INSERT de metadata, renombre de tablas ni reconstrucción de índices.
No toca public.etl_alembic_version excepto su actualización normal por Alembic.
Airflow conserva su versión interna b4f1a7d2c903 en airflow.alembic_version.

Inventario acotado real, runtime fijado Airflow 3.4.0:

| Objeto | Cantidad | Tratamiento |
|---|---:|---|
| Tablas internas | 60 | SET SCHEMA; OID/relfilenode/owner/ACL y filas iguales |
| Secuencias OWNED BY | 18 | Siguen a la tabla; last_value/is_called iguales |
| Índices | 152 | Siguen a la tabla; mismos OID, expresiones, claves y estado |
| Restricciones | 148 | OID, claves, validación y deferrabilidad conservados |
| Triggers internos | 260 | OID/función/argumentos/estado conservados |
| Tipos fila/array automáticos | 120 | Mismos OID/propietarios/permisos; namespace nuevo |
| Tablas TOAST e índices TOAST | 46 + 46 | Permanecen en pg_toast, mismos OID y almacenamiento |
| Tipos propios de columnas / rutinas / triggers de usuario | 0 / 0 / 0 | No hay otros objetos personalizados que trasladar |
| FK hacia/desde B / default ACL de rol_airflow | 0 / 0 | No se trasladan permisos por defecto de B |

Inventario privado: .local/model-transition/airflow-layout-inventory.json.
La migración rechaza versión/forma inesperada, instalación parcial, colisiones,
objetos personalizados no revisados y sesiones de otros clientes del proyecto.
Las conexiones compartidas postgres impiden distinguir de forma fiable procesos
antiguos por rol: se exige detener API/Airflow y cerrar clientes SQL antes de 0027.
Toma bloqueos exclusivos, hashes nativos por tabla antes/después y coteja los
catálogos; hashes de metadata se calculan dentro de PostgreSQL, sin exportar
conexiones/passwords/XCom. Presupuesto acotado: 64 MiB metadata y timeout 30 s.
Cualquier diferencia revierte la transacción. No modifica filas ni heap; verifica
que los objetos B restantes en public tampoco cambiaron. No usa DROP CASCADE.

Compose fija SQL_ALCHEMY_SCHEMA=airflow y los mappings importables de
infra/airflow/observatorio_airflow_settings.py. Psycopg2 recibe options y asyncpg
server_settings, ambos search_path=airflow,public y application_name específico.
**No ALTER ROLE postgres SET search_path, no PGOPTIONS global.** ETL/API/dbt siguen
en public, incluido el intérprete ETL del worker. Los propietarios históricos y
roles NOLOGIN existentes se conservan; no se añaden usuarios/credenciales.

La clave Fernet actual se conservó exactamente en el .env raíz ignorado, 0600,
sin mostrarla, regenerarla ni rotarla. Había cero conexiones/variables cifradas.
Compose exige AIRFLOW_FERNET_KEY antes de recrear el servicio. prepare_environment
crea una clave válida solo para un entorno nuevo sin runtime previo; si existe
runtime y falta la clave raíz, aborta para impedir una rotación implícita. JWT,
token API y passwords efectivos no cambiaron. Pruebas de validez/idempotencia y
de rechazo de rotación aprobadas.

El inicializador 02-airflow.sh prepara solo el esquema en la misma base; no crea
airflow_metadata. Se retiraron el antiguo traslado entre bases y su CLI
integrar-airflow. El comando estado-airflow inventaría ahora ambas ubicaciones;
verificar-modelo compara los OID/ACL originales ya en airflow y exige 30+60.
El DAG de consumo exige esa distribución, lee Gold activo y verifica catálogo,
directorio y autenticación por HTTP; no extrae, transforma, copia o activa datos.

**Ejecutado y validado en esta ronda:**

- Suite conjunta: **518 pass / 17 skip**, una deprecación Starlette, 7,35 s;
  flags MODEL_TRANSITION_SQL_TESTS=1 y AIRFLOW_LAYOUT_SQL_TESTS=1.
- 0021→0026 real con Alembic en pg_temp, sin simular archivos; 30 tablas B,
  51 fixtures archivados y catálogo mixto protegido, rollback.
- 0026→0027 real con Alembic sobre esquemas de ensayo que replican la estructura
  real de las 60 tablas/152 índices/FK: solo dos filas propias de prueba. No se
  copió el historial ni secretos. Conserva ambos historiales Alembic, dos filas,
  índices, claves, propietario histórico y ACL explícita de lector; rollback.
- Rama nueva: 0027 crea únicamente el esquema vacío; la inicialización nativa
  de Airflow corresponde al servicio. Reejecución con metadata ya aislada no
  vuelve a moverla. Sesiones ajenas, falta de aprobación y colisión se rechazan.
- Drivers **realmente instalados**: proceso hijo, consultas de solo lectura,
  sync/async=observatorio_local/postgres/search_path airflow,public y ORM=airflow.
  Cierre de pools limpio. Esto no modifica la configuración del servicio vigente.
  Evidencia privada airflow-connections.json.
- Ruff/formato B aprobados. CI adaptado para inicialización y rama nueva; no se
  ejecutó GitHub ni una instancia vacía completa. No se recreó PostgreSQL para
  probarla ni se afirma un despliegue permanente aprobado por existir código.

### Ejecución cerrada y validación final — 08-12-2026

Los resultados de la ejecución administrativa manual fueron comunicados y
confirmados por el usuario. Se registran aquí como ejecución real; los comandos
de corte 0022–0027 anteriores ya no son instrucciones por ejecutar y no deben
repetirse sobre esta instalación.

| Estado | Evidencia / resultado |
|---|---|
| Implementado | Migraciones 0022–0027, archivo `authored-fixtures-v1`, esquema `airflow`, conexiones síncrona/asíncrona y API1.6; no se alteraron 0001–0021, Gold, contratos compartidos ni A |
| Ejecutado | Alembic `0027_airflow_layout` en head; dbt invocation `b49204ed-6f34-49f1-967b-03234a3b3662`; despliegue FastAPI1.6; reinicio controlado de Airflow; run `observatorio_gold_consumption / consumo_gold_20261208T192614Z` |
| Validado | `public=30`, `airflow=60`, total90; Airflow conserva60 tablas,18 secuencias,152 índices,148 restricciones y260 triggers; dbt `gold_dbt_build_passed` (21 modelos/3 pruebas); API `gold_postgres_http_smoke_passed` (19 datasets,14.080 empresas, Decimal/linaje y anonimato401); motores sync/async Airflow; DAG y tarea `verify` en success; `consolidated_model_verified` |
| Conservado | 113 artefactos Gold/30.144.987 filas lógicas; contrato ranking; 51 fixtures archivados,315 distribuciones y metadata; 12 filas de Serving en evidencia; cero archivados activos o anunciados para descarga |
| Pendiente | Confirmación de instalación completamente vacía desde cero; prueba de carga concurrente sostenida; perfiles, CKAN y frontend; limpieza de historial Git antes de publicar |

Los resultados de ejecución de este cierre provienen del reporte operativo
confirmado por el usuario. No se repitieron dbt, DAG, migraciones, smoke HTTP ni
lecturas masivas para producir esta actualización.

#### DAGs previos pausados: comprobación acotada

Consulta SQL de solo lectura en la metadata activa identificó tres DAGs
pausados: `observatorio_enterprise`, `observatorio_historical` y
`observatorio_identity_verify`. Sus rutas registradas apuntan a
`enterprise_pipeline.py`, `historical_backfill.py` e
`identity_verification.py`. El contenedor Airflow no contiene esos archivos; el
workspace actual tampoco los conserva. Sí hay código fuente histórico en
`airflow.dag_code`, usado por Airflow como metadata/consulta de código, pero no
es un archivo que el scheduler pueda parsear como DAG desde el directorio actual.
El único archivo de DAG instalado/versionado es `gold_consumption.py`.

Clasificación: los tres DAGs son metadata histórica pausada, sin archivos
DAG ejecutables en el runtime inspeccionado. Cada uno conserva una versión
registrada y una fila `dag_code`; la consulta de `dag_run` devuelve **cero
registros de ejecución** para los tres. No se borró ni actualizó metadata. Por
lo tanto, no hay historial de runs que conservar, pero sí definiciones/versiones
históricas que permanecen intactas. No se concluye que sus dependencias externas
o integraciones puedan reconstruirse; no se necesitan para el DAG Gold actual.
Los seis DAGs operativos adicionales de §23 son manuales y aún no se han ejecutado.

#### Comandos de consulta para revalidar el cierre

```bash
cd /home/miguel/Documents/EPN/Tesis/observatorio-epn
docker compose exec -T db psql -X -U postgres -d observatorio_local -v ON_ERROR_STOP=1 -c "SELECT n.nspname,count(*) AS tables FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('public','airflow') AND c.relkind='r' GROUP BY n.nspname ORDER BY n.nspname;"
docker compose exec -T db psql -X -U postgres -d observatorio_local -v ON_ERROR_STOP=1 -c "SELECT dag_id,is_paused,fileloc FROM airflow.dag WHERE dag_id IN ('observatorio_enterprise','observatorio_historical','observatorio_identity_verify') ORDER BY dag_id;"
docker compose exec -T airflow sh -c 'find /workspace/infra/airflow/dags -maxdepth 1 -type f -printf "%f\n" | sort'
```

Estas verificaciones no ejecutan DAGs ni alteran estado. Para el run ya cerrado,
consultar su estado/historial; no volver a dispararlo automáticamente.

### Instalación vacía y límites de la validación

En un volumen realmente nuevo, preparar .env **antes** del primer arranque de db.
Los inicializadores históricos crean sus roles NOLOGIN de compatibilidad y el
esquema airflow, nunca una segunda base. Alembic prepara las 30 tablas B y deja
airflow vacío hasta la inicialización nativa. Procedimiento solo de instalación
nueva, no ejecutar sobre el volumen actual:

```bash
# EXCLUSIVAMENTE instalación nueva; no es el procedimiento actual.
uv sync --locked --all-packages --group analytics
uv run --no-sync python infra/scripts/prepare_environment.py
docker compose up -d db
uv run --no-sync alembic -c etl/alembic.ini upgrade 0027_airflow_layout
docker compose run --rm --no-deps airflow airflow db migrate
docker compose up -d --no-deps api airflow
docker compose exec -T airflow python -m observatorio_airflow_settings
uv run --no-sync etl estado-airflow
```

Es Airflow quien construye sus 60 tablas nativas según la versión fijada, ya en
su esquema. No ejecutar db reset/init ni recrear el volumen existente. No hay
seed empresarial: una instalación vacía no acredita Gold cargado ni puede pasar
el DAG sin un release validado; no se regeneró ni recargó Gold para simularlo.
Se probó Alembic de esta rama nueva con rollback y el ORM/ambos drivers reales;
no se ejecutó una instalación completa nueva ni una ejecución real del DAG en
esta ronda administrativa manual.

**Estado final:** implementado, ejecutado y validado para el alcance local de esta
refactorización; ejecución confirmada por el usuario y comprobación acotada de los
DAGs pausados realizada en solo lectura. Pendientes: instalación vacía integral,
concurrencia sostenida, perfiles/CKAN/frontend y publicación GitHub segura. La
matriz §9 actualiza las historias afectadas sin cerrar las 50 por extensión. No se
hicieron commits, push, borrados ni reescrituras de historial. A, contratos y Gold
permanecen intactos.

## Instalación y provisión de datos

Requisitos: Python 3.12, uv y Docker Compose. Desde la raíz:

```sh
cp .env.example .env
# Ajusta ETL_DATOS_DIR a una carpeta local autorizada; por defecto .local/datos.
uv sync --locked --all-packages --group analytics
uv run --no-sync etl --help
uv run --no-sync pytest
```

No se descargan ni regeneran datos al instalar. Solicita los originales a los custodios autorizados y dispónlos fuera de Git con esta estructura según los procesos que se operarán:

```text
ETL_DATOS_DIR/
├── crudo/       # fuentes originales y MANIFEST.csv
├── universo/2025/universo_2025.csv
├── plata/       # solo si existe producto validado que deba consumirse
└── oro/         # solo si existe producto validado que deba consumirse
```

El proceso de selección requiere la cohorte `universo/2025/universo_2025.csv`; la API usa `crudo/MANIFEST.csv`. Compose monta `ETL_DATOS_DIR` como `/app/etl/datos`. No incluyas `.env`, datos fuente, Plata, Gold, salidas de prueba ni evidencia privada en Git. La autorización/licencia de redistribución de las fuentes debe verificarse con sus custodios; no se deduce de que una URL sea pública.

A conserva su código sin cambios. Sus dos archivos requeridos son `universo/2025/piloto_500.csv` (fallback del cliente de B consumido por RAG) y `crudo/2025/bi_ciiu.csv` (configuración RAG y `rag/tests/test_pipeline.py`). En una instalación nueva, el custodio autorizado debe entregar copias fuera de Git bajo `.local/datos/`; desde la raíz, exportar `RAG_FUENTE_EMPRESAS=.local/datos/universo/2025/piloto_500.csv` y `RAG_CATALOGO_CIIU=.local/datos/crudo/2025/bi_ciiu.csv`. La prueba A usa una ruta fija que no respeta esa variable: sin modificar A, su responsable debe crear, solo localmente, `mkdir -p etl/datos/crudo/2025` y `ln -s ../../../../.local/datos/crudo/2025/bi_ciiu.csv etl/datos/crudo/2025/bi_ciiu.csv` (si no existe). B debe coordinar con A el custodio, permiso de uso y canal de entrega; A debe confirmar la vigencia de la prueba y decidir si la adapta bajo su propio control. No se ha verificado una licencia de redistribución, así que esos archivos no se publican en Git.

Compose no carga seeds ni ejecuta migraciones como efecto implícito del arranque. La instalación nueva completa aún requiere una validación separada antes de declararse reproducible; la base existente no debe recrearse para esa prueba.


## Pendientes y criterios de cierre (complemento operativo)

- **Instalación limpia:** comprobar una instalación vacía en entorno desechable, sin tocar `observatorio_local`, y verificar migraciones, esquema Airflow, API, dbt y DAG.
- **Concurrencia:** medir carga sostenida con consultas representativas y publicar latencias/errores reproducibles.
- **Datos:** confirmar licencias y canal de provisión con custodios; mantener datos fuera del repositorio.
- **Componente A:** coordinar entrega externa de sus dos archivos de runtime/prueba. No editar `rag/`, `widget/` ni `contracts/` unilateralmente.
- **Historias diferidas:** Company Profiles, CKAN, frontend/dashboard y fuentes adicionales requieren alcance, permisos y criterios propios.

## 23. Orquestación integral de procesos existentes

### Inventario y límites

Las rutas operativas comprobadas en `etl/src/etl/cli.py` son las transformaciones históricas completas de SCVS (estados financieros, rankings y atributos), INEC REEM (microdatos y tabulados), BCE y los pasos de cohorte/recuperación/auditoría/análisis/consolidación/Gold. `etl/src/etl/commands/gold.py` añade validación, planificación, carga PostgreSQL, dbt, activación y verificadores. Los comandos de fuente son de rango histórico fijo y eligen internamente ediciones disponibles; no aceptan actualmente filtros de año/edición. Los DAGs no anuncian filtros que la lógica ETL no aplica.

No hay conectores de adquisición/updater verificados para SCVS, INEC o BCE; esos archivos deben ser provistos externamente en `ETL_DATOS_DIR`. Tampoco hay pipeline ENESEM, SRI, SERCOP, ARCOTEL, SEPS, Superintendencia de Bancos, CKAN o Company Profiles completo. No se registran DAGs para estas ausencias. El piloto legacy de perfiles/web fue retirado en la consolidación 2026-12; el 14-12-2026 se implementó un piloto nuevo (50 empresas, 10/categoría) sobre `fuentes/`+`procesamiento/company_profiles.py`, con universo real seleccionado -- pero ninguna captura real se ha ejecutado todavía: requiere que un humano complete `dominio_verificado` para cada empresa antes de la primera corrida.

### DAGs implementados

| Historia/proceso | DAG | Tareas reales y orden | Implementación/evidencia | Estado |
|---|---|---|---|---|
| MB-07, MB-18; SCVS Bronze→Plata | `observatorio_scvs_silver` | aprobación humana → rama SCVS completa o `registry_only` → validación de Plata | CLI `historico financieros/ranking/atributos/validar-plata/cruzar-ruc` | Implementado; rama de registros ejecutada por scheduler; SCVS completo no reejecutado para evitar regenerar históricos |
| MB-32–34; contexto INEC | `observatorio_inec_context` | aprobación humana → REEM y tabulados en paralelo | CLI `historico reem/reem-tabulados` | Implementado; no ejecutado |
| MB-38; contexto BCE | `observatorio_bce_context` | aprobación humana → transformación BCE | CLI `historico bce` | Implementado; no ejecutado |
| MB-17–20; cohorte y trazabilidad de recuperación | `observatorio_cohort_recovery` | aprobación → crear cohorte en directorio exclusivo del run → plan de espacio → aprobación de extracción → recuperar → auditar → analizar → preparar propuesta | CLI `seleccionar`, `recuperar-cohorte`, `auditar-recuperacion`, `analizar-variables`, `plan-consolidacion` | Implementado; no ejecutado; no pisa la cohorte canónica |
| MB-17, MB-20; materialización Gold | `observatorio_gold_materialization` | aprobación → materializar → verificar manifiesto/hashes → auditar semántica | CLI existente `gold`, `verificar-gold`, `auditar-semantica-gold` | Implementado; no ejecutado |
| MB-08–10, MB-20; despliegue Gold | `observatorio_gold_deployment` | planificar capacidad → aprobación de carga y bytes disponibles → cargar → verificar PostgreSQL → dbt → aprobación separada → activar release | CLI existente `plan-integracion-gold`, `cargar-gold`, `verificar-postgres-gold`, `construir-vistas-gold`, `activar-gold` | Implementado; no ejecutado |
| MB-10, MB-17, MB-45; consumo | `observatorio_gold_consumption` | smoke read-only PostgreSQL/HTTP/anonimato/API | CLI `historico verificar-consumo` (vía `etl_tasks.run_etl`, igual que los otros seis DAGs) | Ejecutado con éxito contra el stack real (`gold_consumption_verified`); el DAG continúa manual |

Todos usan `schedule=None`, `catchup=False` y máximo una corrida activa por DAG. SCVS/REEM/BCE, selección de cohorte, materialización Gold requieren `approve_*`, `approved_by` y motivo; recuperación además compara el espacio real del volumen con el plan. Carga exige release esperado y compara capacidad declarada con planificación. Activación tiene una segunda aprobación y actor/motivo, generación esperada y la misma huella Gold validada. Gold materialization consulta metadata Airflow de solo lectura para exigir una corrida de cohorte exitosa; despliegue exige una corrida de materialización exitosa. ETL corre mediante binario fijo del runtime ETL; XCom se limita a estados, rutas de run y resumen de plan. Pools `etl_heavy` (1 slot) y `etl_io` (2 slots) deben aprovisionarse en la instancia existente, sin crear servicios o bases. Compose comparte el directorio de datos configurado con Airflow worker y ETL.

### Matriz de procesos e historias

| Alcance del plan | Código/proceso disponible | DAG/tarea | Pendiente o bloqueo comprobable |
|---|---|---|---|
| SCVS rankings, BI compañía/bi ranking, financieros, CIIU, segmentos e indicadores | `fuentes/{rankings,attributes,financial_statements}.py` | `observatorio_scvs_silver` | Descarga/actualizador, selección de año/edición y controles explícitos del inventario Bronze aún no implementados |
| INEC REEM, establecimientos, tabulados | `fuentes/reem.py`, `fuentes/reem_tabulados.py` | `observatorio_inec_context` | Ediciones adicionales/ENESEM sin pipeline; REEM se ejecuta sobre rango definido por módulo |
| BCE cuentas nacionales | `fuentes/bce.py` | `observatorio_bce_context` | Adquisición de fuentes y series/deflactores adicionales pendientes |
| Cohorte e identidad estable | `selection.py`, `recovery.py` | Sin DAG en esta fase | La elección de cohorte y recuperación precisan parámetros/rutas explícitos y una revisión de outputs/checkpoints; no se sobreescribe la cohorte actual automáticamente |
| Auditoría, análisis y propuesta de consolidación | `audit.py`, `analysis.py`, `consolidation.py` | Sin DAG en esta fase | Paso posterior a definir ruta/linaje de una ejecución y aprobación del producto de cohorte; comandos manuales siguen disponibles |
| Bronze inventario, hashes/manifiestos generalizados y actualización incremental | contratos de metadata y utilidades de manifiesto parciales | Sin DAG | Falta contrato y verificador común de inventario para estas fuentes; no existe adquisición automática |
| Conciliación, indicadores, agregados, REEM/BCE Gold, artefactos sellados | `procesamiento/gold*.py`, contratos Gold | `observatorio_gold_materialization` | Gate, fixture de integración y despliegue antes de operación; no generar ahora |
| PostgreSQL, dbt y activación | `publicacion/`/CLI existentes | `observatorio_gold_deployment` | Requiere carga y release candidato aprobados; no activar ahora |
| Company Profiles (MB-21–31) | Piloto nuevo implementado 14-12-2026 sobre `fuentes/`+`procesamiento/company_profiles.py`: política de crawling (robots.txt, sitemap, 3s/dominio, 3 dominios simultáneos), extracción con procedencia por campo (JSON-LD > meta > secciones), deduplicación por hash, universo real de 50 empresas (10/categoría) seleccionado | Sin DAG | Falta la verificación humana de los 50 dominios y la primera captura real; publicación (API/Postgres) y escalar a la cohorte completa quedan para después |
| CKAN/publicación externa (MB-13–16) | outbox de release, sin consumidor CKAN | Sin DAG | Integración, credenciales, licencia, idempotencia remota y reconciliación pendientes |
| Fuentes adicionales MB-35–44 | No hay pipelines actuales para ENESEM/SRI/SERCOP/ARCOTEL/SEPS/SB/SENAE/SENADI/ACTI | Sin DAG | Discovery, acceso, contratos, población y grano aprobados antes de implementar |
| API, compatibilidad A, salud/consumo | FastAPI Gold activa | `observatorio_gold_consumption` | Prueba concurrente sostenida pendiente; no se cambian contratos compartidos |
| Backup, alertas y mantenimiento | backup streaming parcial; no operación programada | Sin DAG | Política de retención, destino independiente, restore drill y canal de alerta pendientes |

### Matriz historia → orquestación → código/evidencia

| Historia | DAG/tarea | Implementación/evidencia | Estado del alcance de orquestación |
|---|---|---|---|
| MB-01 | — | Inventarios de ediciones/entradas y manifiestos existentes; no downloader | Adquisición y refresco pendientes |
| MB-02 | — | Este plan y decisiones vigentes; contratos/ADR compartidos sin cambios | Documentación actualizada |
| MB-03 | — | `etl/contracts/metadata.py`, contratos Gold y source templates | Falta aplicar verificación integral a cada inventario de fuente |
| MB-04 | CI Airflow: DagBag/grafo | `.github/workflows/etl.yml`, `infra/airflow/verify_dags.py` | Implementado; ejecución remota del cambio pendiente |
| MB-05 | — | `docker-compose.yml`, una instancia y montaje externo | Compose validado; instalación limpia integral pendiente |
| MB-06 | — | Alembic head 0027 y modelo validado previamente | Sin nueva migración |
| MB-07 | `observatorio_scvs_silver`: financial_statements, validate_silver | CLI históricos SCVS y fixtures ETL | DAG implementado; no ejecutado aquí |
| MB-08 | `observatorio_gold_deployment`: build_dbt | `publicacion/gold_dbt.py`, CLI dbt | DAG implementado; CI remota pendiente |
| MB-09 | — | `etl/releases/*`, archive fixtures | DAGs no interactúan con fixtures; evidencia preservada |
| MB-10 | `observatorio_gold_consumption`: verify | API Gold + `etl/publicacion/consumption.py` (CLI `historico verificar-consumo`) | Ejecutado con éxito vía el DAG enrutado por `etl_tasks.run_etl` (`gold_consumption_verified`) |
| MB-11 | — | Frontend diferido | No hay proceso orquestable |
| MB-12 | Todos los DAGs de §23 | Configuración Airflow, Compose y run exitoso histórico; `observatorio_gold_consumption` re-verificado tras enrutarse por `etl_tasks.run_etl` | Implementado; el resto de los DAGs nuevos no se ha ejecutado |
| MB-13 | — | Sin cliente CKAN; viabilidad local confirmada (14-12-2026), sin desplegar | Pendiente de integración; bloqueado por ADR0009 (borrador suspendido), no por disponibilidad técnica |
| MB-14 | — | Contratos/metadatos disponibles parcialmente | Licencias y distribución CKAN pendientes |
| MB-15 | — | Outbox de releases sin consumidor CKAN | Sin DAG de sync ficticio |
| MB-16 | — | Portal/dashboard diferido | Sin tarea publicadora vigente |
| MB-17 | `observatorio_cohort_recovery`: select_cohort; `observatorio_gold_materialization` | `procesamiento/selection.py`, `procesamiento/gold.py` | Flujo implementado en DAG; no ejecutado |
| MB-18 | `observatorio_scvs_silver`; cohorte/recovery | Fórmulas Python y CLI histórica | Orquestación disponible; defecto Plata empleo sigue pendiente |
| MB-19 | `observatorio_cohort_recovery`: select_cohort | Identidad estable por expediente; RUC referencia | Selección aislada por run; no escribe la cohorte canónica |
| MB-20 | Gold materialization / deployment | Manifiesto, auditoría, integración, carga y activación | DAGs implementados con gates; sin ejecución/carga |
| MB-21 | `observatorio_company_profiles` | Captura, extracción y persistencia ejecutadas por scheduler para piloto | 24/50 dominios verificados; 24 perfiles en PostgreSQL; precisión independiente pendiente |
| MB-22 | `observatorio_company_profiles` | Descubrimiento documentado, coincidencia de identidad por razón social/RUC/nombre comercial | Verificación conservadora; 26/50 sin dominio confirmado, con motivos en el manifiesto; precisión independiente pendiente |
| MB-23 | `observatorio_company_profiles` | `fuentes/company_profiles.py::capture_domain`/`capture_pilot` | 24 capturas reales 200; redirecciones HTTPS mismo host y reintentos transitorios probados |
| MB-24 | `observatorio_company_profiles` | `procesamiento/company_profiles.py::extract_fields` | 24 fichas parciales; campos y cobertura medidos en el piloto |
| MB-25 | — | Reutiliza la ficha como URL, sin descargar archivos | Logos/binarios no implementados; derechos y retención requieren definir alcance |
| MB-26 | `observatorio_company_profiles` | `fuentes/company_profiles.py::select_pilot_universe` | Universo 50 seleccionado contra Gold real y procesado por lotes DAG |
| MB-27 | `observatorio_company_profiles` | `procesamiento/company_profiles.py::extract_fields` (misión/visión) | Ejecutado sobre HTML real; misión 2/24, visión 1/24; captura de otros campos medida |
| MB-28 | `observatorio_company_profiles` | Captura de dominios confirmados | 24 sitios accesibles procesados; motivos de 26 rechazos trazados; ambiguos no se publican |
| MB-29 | `observatorio_company_profiles` | Persistencia PostgreSQL y lectura por API existente de perfiles | 24 registros persistidos; no se escala a 14.080 hasta revisar precisión/cobertura independiente |
| MB-30 | — | Evaluación IA opcional no aprobada | No implementada |
| MB-31 | Sin DAG | Universo piloto de 50 ya seleccionado como base | Sin expansión: precisión no medida; 24 dominios validados de forma dependiente y 26 rechazos |
| MB-32 | `observatorio_inec_context`: reem | `fuentes/reem.py` + tests | Implementado manual; no ejecutado |
| MB-33 | INEC context; Gold materialization/deployment | REEM estadísticas y Gold persistido | DAGs disponibles; no reejecutados |
| MB-34 | `observatorio_inec_context`: tabulations | `fuentes/reem_tabulados.py` | Implementado manual; no ejecutado |
| MB-35 | — | Investigación ENESEM sin ETL | Bloqueo: no existe transformación/conector |
| MB-36 | — | Sin estimador o reproducción ENESEM | Bloqueado por MB-35 y diseño muestral |
| MB-37 | `etl historico cruzar-ruc sri` | Catastros provinciales nacionales por RUC; persistencia PostgreSQL y FastAPI | 24 ZIP oficiales descargados, 64.565 establecimientos/14.078 empresas; diccionarios XLSX bloqueados por timeout del host |
| MB-38 | `observatorio_bce_context`: process; Gold deployment | `fuentes/bce.py`, `procesamiento/gold_context.py` (retropolacion 2012-2017 añadido 14-12-2026) | Implementado manual; cobertura 2012-2025 lista en código, pendiente de materialización Gold autorizada |
| MB-39 | `etl historico cruzar-ruc sercop` | Paquetes OCDS CSV nacionales por año; versiones, proveedores, adjudicaciones, montos y contratos vinculados por RUC | 12 ZIP oficiales 2015–2026 y cinco JSON previos; 1.497.325 registros/2.396 empresas persistidos; CC BY 3.0 Ecuador |
| MB-40 | — | ARCOTEL publica estadísticas por servicio y reportes mensuales gratuitos; publicación multiformato/RUC no comprobados para el cruce | Discovery con recursos visibles; no hay diccionario/identificador empresarial y licencia reutilizable verificados aún |
| MB-41 | — | SEPS publica bases EPS y diccionario mensual (RUC, 14 variables, desde 2015) | Validación de cohorte posible por RUC; formato/licencia de descarga pendientes y población distinta de SCVS |
| MB-42 | — | Portal público SB con catastro Excel/PDF y estadísticas sectoriales | El catastro no prueba cobertura financiera por RUC; no importar listados de personas ni datos crediticios |
| MB-43 | — | Sin integración SB | Reportes prohíben comercialización y requieren atribución; no hay contrato de reutilización verificado para el producto |
| MB-44 | — | Discovery SENAE/SENADI/ACTI pendiente | No crear DAG hasta go/no-go |
| MB-45 | `observatorio_gold_consumption`: verify | Directorio Gold y API privada/pública | Integrado; carga sostenida pendiente |
| MB-46 | — | Dashboard diferido | Sin frontend vigente |
| MB-47 | — | Benchmarks limitados en informes previos | Prueba de carga sostenida pendiente |
| MB-48 | — | `storage/backup.py` y tests de primitive | No hay backup periódico/restore DAG; destino/política pendientes |
| MB-49 | — | Config de autenticación API/Airflow y roles vigentes | No se automatiza rotación/seguridad sin política aprobada |
| MB-50 | — | Evaluación académica pendiente | No hay ejecución que orquestar |

### Validación, operación y estado

CI ejecuta `infra/airflow/verify_dags.py` dentro de la imagen Airflow para comprobar importación sin errores, inventario esperado, ausencia de schedule, concurrencia, pools y precedencia de gates/dependencias. `infra/airflow/tests/test_etl_tasks.py` añade fixtures del puente de ejecución para salida JSON acotada, fallo de proceso, timeout y aprobación; las transformaciones se prueban por la suite ETL existente. En este worktree se ejecutaron compilación Python, pruebas directas de esos casos del runner, `docker compose config` con valores descartables de interpolación y `git diff --check`. No se ejecutaron transformaciones históricas ni DAGs, ni se modificó PostgreSQL/Gold. La verificación real de DagBag y la ejecución de pytest/ruff añadidas quedan pendientes de CI remoto posterior al cambio.

Antes de cualquier trigger operativo, crear pools una vez en el Airflow existente:

```bash
docker compose exec airflow airflow pools set etl_io 2 "I/O and bounded verification"
docker compose exec airflow airflow pools set etl_heavy 1 "Memory and disk intensive ETL"
```

La guía `GUIA_OPERATIVA_B.md` contiene conf completos para disparo manual. La primera ejecución de cada DAG debe revisarse en UI y logs; las corridas pesadas y activación siguen sujetas a aprobación humana. Esta sección actualiza el estado de MB-04, MB-12 y las dependencias pendientes; no declara completadas las historias que carecen de integración real.

## 24. Continuidad verificada el 15-12-2026

- MB-21–29. El DAG de perfiles terminó sus seis tareas por scheduler. En el universo de 50, 21 dominios fueron verificados y 29 quedaron sin verificación. Se persistieron 21 perfiles. La evaluación reproducible `etl historico evaluar-perfiles` confirma: 17 sin fuente documentada, 4 términos pendientes/restrictivos, 5 bloqueos robots.txt, 2 HTTP 301 y 1 HTTP 500. Las 21 capturas devolvieron HTTP 200; 21 perfiles parciales. Cobertura: nombre comercial 21/21, logo 11/21, descripción 18/21, ubicación 2/21, visión 1/21, productos 1/21, misión/servicios 0/21. Ninguna página mostró el RUC, por lo que la precisión independiente sigue sin medirse; el match automatizado documenta dominio corporativo y marca en página, no verificación legal individual. No escalar aún a 14.080.
- MB-37. Se descargó el catastro provincial SRI de Napo, 4.162.806 bytes. El diccionario confirma RUC, razón social, CIIU, establecimiento, nombre comercial, provincia y estados. El cruce produjo 19 establecimientos de 13 empresas.
- MB-39. La API OCDS oficial respondió. Cinco registros de muestra identificaron mediante EC-RUC cinco adjudicaciones de dos empresas. Licencia declarada CC BY 3.0 Ecuador. Los Parquet de cohorte están en Plata.
- Los endpoints privados de registros están implementados y publicados por HTTP en API 1.9.0: sin token retornan 401 y con el token configurado 200; para los expedientes de muestra se leyeron cuatro filas SRI y una SERCOP. DagBag aprobó los ocho DAGs vigentes. Los seis DAGs `observatorio_scvs_silver`, `observatorio_inec_context`, `observatorio_bce_context`, `observatorio_cohort_recovery`, `observatorio_gold_materialization` y `observatorio_gold_deployment` finalizaron con éxito por scheduler mediante `validate_only`; `validate_existing` tuvo éxito y las tareas de escritura quedaron `skipped`. No es una ejecución integral de las ramas de transformación/publicación.
- La validación SCVS local de artefactos existentes abarcó 14 años y reportó cero errores; en el scheduler la rama de escritura se omitió y el validador de artefactos finalizó correctamente. Tras reanudar el stack existente, PostgreSQL quedó saludable. No se recrearon volúmenes ni se regeneró Gold.
- El PIB 2025 suma trimestres brutos conciliados de oferta y demanda. Resultado derivado 130320.560391881 millones USD. La metodología BCE describe sumar trimestres para los valores anuales.
- CKAN conserva 19 entradas de vista previa sin recursos. ADR0009 sigue pendiente de revisión compartida.

## 25. Evaluación de cobertura de Company Profiles y fuentes adicionales

`etl historico evaluar-perfiles` genera un resumen agregado en el directorio local ignorado y conserva hashes de los tres insumos. El diagnóstico del piloto limita el siguiente lote a resolver los casos no verificados y a revisar identidad con evidencia independiente antes de ampliar el universo. No se habilita una campaña incremental de las 14.080 hasta medir precisión independiente y cobertura de campos.

Invocación usada para este piloto:

```bash
etl historico evaluar-perfiles \
  --dominios .local/datos/seleccion/perfiles_corporativos/universo_con_dominios.csv \
  --manifiesto .local/datos/seleccion/perfiles_corporativos/capturas/manifiesto.json \
  --perfiles .local/datos/seleccion/perfiles_corporativos/perfiles.json
```

- SRI confirma en el catálogo de Datos Abiertos que el RUC provincial se publica en CSV/XLSX y su licencia figura como Creative Commons Attribution, sin versión indicada en la ficha. La adquisición actual es la provincia de Napo, no el catastro nacional: [ficha oficial RUC Napo](https://www.datosabiertos.gob.ec/dataset/registro-unico-de-contribuyentes-ruc-napo).
- SERCOP documenta búsqueda OCDS por palabra clave/proveedor y por OCID; publica registros JSON y paquetes descargables CSV/XLSX desde 2015, con licencia CC BY 3.0 Ecuador. La integración se mantiene selectiva por proveedor/RUC y no descarga el histórico masivo: [API](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/api), [descargas](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos) y [política/licencia OCDS](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/documentos/politica-publicacion-SERCOP-OCDS.pdf).
- SEPS publica bases del sector no financiero, un diccionario de 14 variables disponible desde enero de 2015 y con RUC como identificador. La población son organizaciones EPS (asociaciones/cooperativas), no el universo empresarial SCVS; queda como fuente de validación para los RUC que coincidan, pero no se integra al panel financiero SCVS. El recurso ORG 2026 muestra descargas, aunque la ficha consultada no deja verificadas aquí formato/licencia exactos: [bases sector no financiero](https://estadisticas.seps.gob.ec/index.php/sdm_categories/bases-no-financiero/) y [diccionario](https://estadisticas.seps.gob.ec/wp-content/uploads/2025/08/01.-Diccionario-de-variables_-Base-Organizaciones-EPS.pdf).
- ARCOTEL declara gratuito el servicio de estadísticas y publica reportes mensuales y archivos por servicio; falta comprobar una tabla descargable estable con diccionario y RUC empresarial que permita enlazarla a la cohorte. No se crea conector: [portal de estadísticas](https://www.arcotel.gob.ec/estadisticas-de-telecomunicaciones2/) y [reportes mensuales](https://www.arcotel.gob.ec/reportes-estadisticos-mensuales/).
- Superintendencia de Bancos ofrece un catastro exportable a Excel/PDF y estadísticas sectoriales; para los reportes estadísticos consultados exige citar la fuente y prohíbe comercializarlos. Los informes disponibles no demuestran un contrato abierto ni un cruce financiero por RUC con la cohorte; el Registro de Datos Crediticios requiere alta/autorización y se excluye. No se integra: [catastro](https://appweb.superbancos.gob.ec/gen/publico/reportes/catst.jsf), [portal estadístico](https://www.superbancos.gob.ec/estadisticas/portalestudios/) y [servicios financieros](https://www.superbancos.gob.ec/estadisticas/portalestudios/servicios-financieros/).

## 26. Continuidad incremental · 15 de diciembre de 2026

- Company Profiles: `observatorio_company_profiles` corrió por scheduler hasta `success` (run `manual__2026-12-15T23:59:45.603853+00:00`); se restauró su estado pausado. El upsert dejó 24 expedientes en `public.perfil_empresa`. La evaluación actual es 24/50 (48 %), 24 capturas 200 y cobertura por campo: nombre 24, logo 16, descripción 15, misión 2, visión 1, productos 4, servicios 6, ubicación 2. Identidad: 0 páginas exponen RUC; precisión independiente no calculada. Los 26 rechazos incluyen 17 sin fuente documentada, 4 términos pendientes, 3 robots, 1 error 500 y 1 301 no resuelto por host ajeno. El lote ampliado no está autorizado por calidad aún.
- El recolector limita redirecciones a HTTPS entre el host documentado y su variante exacta con/sin `www`, solo en puerto 443; reintenta 429/5xx y errores de transporte como máximo tres veces, con `Retry-After` truncado a 30 segundos. Se añadieron pruebas de host ajeno, downgrade y respuesta 503. El extractor recoge `og:image` relativo y bloques de secciones multilínea; no inventa valores faltantes.
- `observatorio_gold_consumption` ejecutó por scheduler y terminó `success`; es una validación de lectura. Gold no se reconstruyó. La ejecución de perfiles verifica captura, extracción y persistencia reales, pero no sustituye ejecuciones de transformaciones históricas SCVS/INEC/BCE.
- El espacio medido al cierre fue 28 GiB libres. No se generaron copias de datos ni se descargaron archivos SRI/SERCOP nacionales.
- SRI: CKAN oficial lista 24 catastros provinciales para las 24 provincias identificadas en los prefijos de los RUC de cohorte. Pichincha declara `SRI_RUC_Pichincha` CSV y diccionarios `SRI_RUC_DD`/`SRI_RUC_PM` XLSX; CC Attribution sin versión en metadatos. Aunque `package_show` respondió, HEAD/Range al host de archivos falló por conectividad, así que solo permanece Napo (19 registros/13 empresas). SERCOP: tres búsquedas de prueba por razón social no devolvieron resultados y tres búsquedas por RUC respondieron HTTP 429; se detuvieron para respetar los límites. Permanecen cinco adjudicaciones de dos empresas. Evidencia ampliada en `implementacion/MB-21/PILOTO_REAL.md` y `implementacion/MB-37/FUENTES_OFICIALES.md`.
- Endpoints existentes: `GET /v1/empresas/{expediente}/perfil-corporativo` y, con autenticación privada, `GET /v1/privado/empresas/{expediente}/registros/{sri|sercop}`. Los últimos exponen la cobertura como `muestra_parcial`; la respuesta vacía no prueba ausencia de actividad.

## 27. Continuidad nacional y validación independiente · 15 de diciembre de 2026

- MB-21/22/24: se contrastaron independientemente 13 de las 24 asociaciones dominio-RUC del piloto con documentos del dominio, SCVS, ARCOTEL, Armada y/o Bolsa de Valores. Los otros 11 quedan sin promoción; dos tienen diferencia explícita entre el dominio corporativo documentado y el candidato. El campo `nombre_comercial` coincidió en 13/13 de esa submuestra; otros campos siguen sin precisión medida. Completitud 24/50 no equivale a exactitud general. Informe: `implementacion/MB-21/VALIDACION_INDEPENDIENTE_DOMINIOS_20261215.md`. No se modificó el extractor ni se abrió un lote mayor.
- MB-37: el inventario de adquisición contiene los 24 ZIP provinciales con enlaces directos previstos, la carpeta `.local/datos/crudo/sri/` y los dos diccionarios de descarga única. El entorno no resuelve el host de descargas; el único ZIP local sigue siendo Napo. La transformación lee fila a fila dentro del ZIP, vincula solo sociedades por RUC a la cohorte, y persiste razón social, marca, actividad/CIIU, estados tributarios, fecha de inicio/actualización y ubicación cantonal; no captura contactos. Guarda hashes/licencia/provincias, declara alcance parcial hasta que estén los 24 ZIP y reutiliza Plata antes de volver a leer fuentes cuando los hashes de insumos y cohorte no cambian. Con datos actuales: 19 establecimientos/13 empresas, 1/24 provincias, todos los campos seleccionados no nulos en las 19 filas y 27 GiB libres al cierre.
- MB-39: el portal SERCOP ofrece paquetes OCDS masivos JSON/CSV/XLSX por año, mes y tipo, con historia desde 2015 y actualizaciones diarias. Se prioriza JSON porque el parser actual consume `releases`; los archivos deben quedar bajo `.local/datos/crudo/sercop/` como `ocds-*.json`. Ningún paquete nacional se adquirió por límites/red del entorno; los 5 JSON locales persisten como 5 adjudicaciones/2 empresas. CSV/XLSX tabulares y conflictos de versiones reiteradas entre cortes quedan excluidos explícitamente hasta contar con regla de lectura/versionado. Licencia documentada: Creative Commons 3.0 Ecuador.
- La API privada de registros ahora toma su etiqueta de cobertura de la procedencia Parquet; tras la ingesta local actual reporta `cobertura_parcial_cohorte`. Los endpoints no cambiaron de ruta.
- No fue posible ejecutar Airflow en esta sesión: `docker compose ps` devolvió `permission denied` al socket Docker. El DAG BCE convierte seis hojas XLSX a Parquet fuera de ORO/Gold, pero no se simuló una ejecución ni se escribió a la base. El control de 27 GiB y los hashes respaldan la integración local de muestras SRI/SERCOP; idempotencia nacional y recuperación de DAG quedan pendientes de un runner Docker accesible y paquetes nacionales.
- Se mantiene ADR0009 pendiente. Las revisiones de ARCOTEL/SEPS/Superintendencia de Bancos quedan en `implementacion/MB-37/FUENTES_OFICIALES.md`: SEPS ofrece 14 campos con RUC pero distinta población y formato/licencia por recurso pendiente; ARCOTEL presenta 188 ficheros estadísticos de sector en 2025 sin clave RUC empresarial uniforme; SB publica reportes agregados y prohíbe comercializar los informes. No se crean conectores sin recurso, licencia y diccionario verificados.

## 28. Ingesta nacional operativa · 16 de diciembre de 2026

- **MB-37 SRI — implementada, descargada, ejecutada y validada.** Los 24 catastros oficiales se descargaron con HTTP 200, CRC verificado y 618.676.140 bytes; los 24 CSV tienen los mismos 21 encabezados. `observatorio_scvs_silver` ejecutó su rama `registry_only`: 64.565 establecimientos, 14.078 empresas de 14.080, 24 archivos/hash, cobertura geográfica de origen 24/24 y periodo de actividad observado 1921–2026. Los campos publicados faltantes siguen nulos. El literal `ELECTRONICO` aparece en 34 filas y no se clasifica como provincia. El motivo de los dos RUC no enlazados no se determinó. PostgreSQL y FastAPI disponibles; tablas y ruta API documentadas en `implementacion/MB-37/FUENTES_OFICIALES.md`. Diccionarios XLSX: adquisición bloqueada por timeout del host SRI, no bloquea la transformación.
- **MB-39 SERCOP — implementada, descargada, ejecutada y validada.** Los doce paquetes oficiales CSV anuales 2015–2026 ocuparon 451.881.872 bytes; estructura de siete tablas, OCDS 1.1 y CC BY 3.0 Ecuador verificados. El filtro por identificador de proveedor `EC-RUC-*`, clave `(OCID, adjudicación)`, fecha/ID de release, estados y monedas dejó 1.497.325 registros de 2.396 empresas (2.396/14.080); 1.497.317 tienen monto de adjudicación, 96.254 fecha de firma y 89.505 monto de contrato en USD. Fechas publicadas: 2015-01-05–2026-12-15. No se agregaron adjudicaciones multi-proveedor ni se asumieron montos cuando faltan.
- **Persistencia y HTTP.** `public.registro_empresa_fuente` conserva clave única, expediente, RUC, payload, alcance, licencia, archivo y SHA-256. Ocupa 4.160 MB; el filesystem quedó con 22 GiB libres. `GET /v1/privado/empresas/{expediente}/registros/{sri|sercop}` respondió 401 sin token y 200 con token. La respuesta SERCOP limita a 1.000 filas y marca truncamiento; devuelve cobertura temporal. Gold activo no se regeneró.
- **Airflow, recuperación e idempotencia.** El DAG existente `observatorio_scvs_silver`, run `manual__20261216_registros_recovery`, terminó en `success` ejecutando la tarea `integrate_official_registries`; las tareas históricas financieras y de Gold quedaron `skipped`. El primer intento se canceló durante un anti-join lento y la transacción revirtió SERCOP sin perder SRI. El reintento añadió índice y estadísticas al staging, leyó los Parquet ya materializados, publicó ambas fuentes y conservó los artefactos sin reescritura. Las claves únicas, conteos y hash de insumos permiten repetirlo sin duplicados.
- **Company Profiles (MB-21–31):** no se amplía el lote. Continúan 24 capturas de las 50 seleccionadas y 13/24 identidades de dominio corroboradas independientemente; el expediente de calidad no respalda generalizar precisión a las 14.080. Siguiente paso: validar los once vínculos pendientes con evidencia corporativa/registral independiente y evaluar campos publicados antes de abrir lotes incrementales.
- **Fuentes y decisiones pendientes:** ADR0009 sigue pendiente de aprobación compartida y no bloquea estos conectores. SRI mantiene descarga pendiente de `SRI_RUC_DD.xlsx` y `SRI_RUC_PM.xlsx`; los enlaces oficiales y el destino manual están en `implementacion/MB-37/FUENTES_OFICIALES.md`. ARCOTEL, SEPS y Superintendencia de Bancos permanecen sin conector: faltan clave RUC/licencia/formato y valor a nivel empresa verificados para la cohorte.
- **Validación global:** suite completa `385 passed, 18 skipped`, 1 advertencia deprecada de Starlette. `dbt debug` conectó al proyecto `observatorio_analytics` y PostgreSQL; no se ejecutaron modelos que pudieran reemplazar vistas Gold.

## 29. Explotación SRI/SERCOP y cierre de calidad · 16 de diciembre de 2026

- **MB-37 SRI — ejecución nacional reconciliada.** Se cotejaron los 14.080 RUC de la cohorte con los 24 CSV provinciales. El cruce exacto por RUC societario da 64.565 establecimientos de 14.078 empresas (99,986%). Expediente 729487: el RUC solo aparece como persona natural con nombre distinto, por lo que la regla societaria lo excluye. Expediente 762658: el RUC no aparece en ninguno de los 24 catastros; la evidencia no permite atribuir por qué. No se creó vínculo por nombre.
- **MB-39 SERCOP — calidad validada para el proveedor de mayor volumen.** La transformación v4 conserva release/version count y todos los `contract.id` publicados. En los doce ZIP anuales, el expediente 45451 tiene 826.383 procesos OCID y 826.383 adjudicaciones únicas; cada award aparece en una sola versión en los paquetes descargados y ninguno de los awards incluidos tiene proveedor compartido. Hay 826.382 contratos únicos, 826.382 adjudicaciones con monto USD y USD 85.972.150,63 sumados una vez por adjudicación; un award carece de monto y otro no publica contrato. Se identificaron 3.620 RUC compradores desde `releases.buyer_id`. El CSV publica buyer y suppliers-award, pero no la tabla OCDS `parties.roles`; la interpretación se restringe a esos campos. Detalle: `implementacion/MB-39/VALIDACION_CALIDAD_OCDS.md`.
- **MB-39 alcance total:** PostgreSQL conserva 1.497.325 adjudicaciones únicas de 2.396 empresas y 1.493.113 procesos; 12 paquetes anuales cubren 2015–2026, más los cinco JSON conservados. Claves naturales verificadas: 1.497.325/1.497.325 únicas. La suma monetaria se limita a adjudicaciones con monto y moneda USD publicada; el año analítico usa `fecha_adjudicacion` y no rellena fechas ausentes desde fechas de publicación.
- **dbt — ejecutado y consultado:** se crearon `public.v_sri_empresa_resumen` (14.078 empresas/64.565 establecimientos) y `public.v_sercop_adjudicacion_anual_entidad`, con procesos, awards/versiones, contratos OCDS únicos, montos por unidad, año de adjudicación y comprador. Se agregó migración 0031 para que el propietario dbt pueda leer los registros fuente. No se recalculó ni reemplazó Gold.
- **FastAPI 1.10.0 — probado por HTTP real.** El detalle mantiene su ruta y permite `limite` (máximo 1.000) y `desplazamiento`; la prueba del proveedor devolvió 2 de 826.383 filas en offset 1.000 con siguiente offset 1.002. `/v1/privado/empresas/{expediente}/resumen-fuentes` devuelve indicadores SRI/SERCOP y lista paginada de compradores por RUC, incluida la distinción numérica 826.383 procesos/awards, 826.382 contratos únicos y 3.620 compradores. OpenAPI respondió 200. Contrato API versionado en `api/contracts/openapi-v1.10.0.json`.
- **Company Profiles MB-21–31 — cambio implementado, nueva corrida pendiente.** El discovery ahora consulta por RUC nombre comercial, actividad, estado tributario y número de establecimientos SRI; el nombre comercial más frecuente solo corrobora páginas de dominios previamente documentados y se registra como evidencia SRI. No se generaron dominios. La nueva integración aún no se ejecutó contra el piloto; la última muestra publicada sigue en 24/50 y 13/24 asociaciones corroboradas. No se declara precisión nueva ni se amplía a 14.080. El código solo puede promocionar casos con dominio documentado y coincidencia verificable.
- **MB-40–43 (fuentes pendientes):** SEPS publica `ORGANIZACIONES-2026` y un diccionario con RUC/razón social/estado/actividad/ubicación para población EPS, pero no quedó comprobado el enlace directo ni licencia del archivo; no se importó. ARCOTEL da estadísticas gratuitas, incluido el ámbito empresas de telecomunicaciones, sin RUC empresarial uniforme verificado. La Superintendencia de Bancos ofrece una consulta interactiva con Excel/PDF, sin licencia ni identificador exportado verificados. No se implementaron conectores especulativos; ADR0009 sigue pendiente y no bloqueó estas historias.
- **Airflow — transformación real validada.** Tras reconstruir el runtime ETL del servicio, el DAG existente `observatorio_scvs_silver` terminó `success` en `manual__20261216_registro_contratos`. `integrate_official_registries` corrió 126 s y devolvió `reutilizado=true` para SRI (24 archivos, 64.565 filas, 14.078 empresas) y SERCOP (17 archivos, 1.497.325 filas, 2.396 empresas); tareas financieras, ranking, atributos y validación Silver quedaron `skipped` por `registry_only`. Reportó 22.106.632.192 bytes libres. Las claves únicas y conteos no variaron tras la persistencia; no se regeneró Gold.
- **Estado operativo:** PostgreSQL `observatorio_local` saludable; FastAPI 1.10.0 devolvió OpenAPI por HTTP 200 con 38 rutas; scheduler y DAG processor Airflow completaron la corrida y el verificador validó los ocho DAGs, sus tareas y compuertas. La suite completa terminó `389 passed, 18 skipped`, con 1 advertencia deprecada de Starlette. Ruff check y formato pasan para los archivos Python modificados; `git diff --check` limpio. No se realizó push.

<a id="estado-vigente"></a>

## 30. Cohorte completa y explotación local · 16 de diciembre de 2026

La ampliación solicitada sustituye el piloto. La unidad de análisis es el expediente de la cohorte 2025. Hay 14.080 fichas en `public.v_ficha_empresa`, con 14.080 expedientes y 14.080 RUC distintos. La vista enlaza el Gold activo por versión, SCVS por expediente y RUC, y SRI por sociedad. El nombre comercial, actividad, CIIU y estado tributario resumen por moda los valores publicados en establecimientos. Las discrepancias se consultan en el detalle. Un campo nulo o una lista sin registros indica ausencia de evidencia vinculada.

### Consumo y cobertura

- [Portal público local](http://127.0.0.1:8001/portal) y [OpenAPI](http://127.0.0.1:8001/docs). El directorio público muestra cifras de ranking del último ejercicio disponible. Las consultas privadas requieren Bearer. Se probaron 401 anónimo y 200 autenticado, y 404 para expediente ajeno.
- `GET /v1/privado/empresas/{expediente}/ficha` incluye identidad, situación legal, establecimientos, contratación por año, medidas, indicadores, comparación sectorial y enriquecimiento. Para 7154 devolvió 226 establecimientos, 602 medidas, 280 indicadores y 42 comparaciones. Para 729487 devolvió cero establecimientos y 258 medidas. Para 45451 respondió con tres grupos temporales de contratación. Los endpoints originales de registros y compradores conservan su paginación.
- `/v1/privado/empresas/ranking` admite búsqueda por nombre o RUC, sector, CIIU, provincia, límite y desplazamiento. `/v1/privado/empresas/sectores` devolvió cinco grupos. `/v1/privado/gold/contexto?anio=2023&actividad=C` devolvió 120 estadísticas REEM y 66 registros BCE. El contexto de 2025 no devuelve serie BCE. Los registros se conservan con sus indicadores de elegibilidad, sin imputar años.
- El Gold activo sigue en `cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3`. Hay 123.439 empresa-años observados de 197.120 posibles entre 2012 y 2025. De 5.238.661 medidas conciliadas, 3.648.071 tienen valor exacto. De 2.468.780 indicadores, 1.899.134 tienen valor exacto. Los recuentos por claves naturales coinciden con los totales. Se conservan el estado y los motivos originales.
- La carga del [directorio SCVS](https://mercadodevalores.supercias.gob.ec/reportes/directorioCompanias.jsf) del 16-12-2026 leyó 231.495 filas. Hubo 13.939 coincidencias exactas y 141 sin coincidencia. No se infiere cancelación. SRI aporta 64.565 establecimientos de 14.078 sociedades, con nombre comercial en 9.963 sociedades. SERCOP aporta 1.497.325 adjudicaciones de 2.396 empresas. El control de expediente y RUC encontró cero registros huérfanos entre las tres fuentes. Los dos casos SRI ausentes se explican en §29.
- El listado público, las fichas y el perfil web tienen alcances distintos. La página pública usa los contratos de ranking existentes. La ficha consolidada es privada. El endpoint corporativo solo expone dominios actualmente verificados. Nueve capturas previas permanecen en PostgreSQL como antecedente con estado no verificado y quedan excluidas de la publicación.

### Descubrimiento y validación

El DAG recorrió 57 lotes de hasta 250 empresas con tres dominios concurrentes, intervalo mínimo de tres segundos, cuatro páginas de contenido por dominio, control de robots, redirecciones y reutilización por hash. El catálogo de [Turismo](https://www.datosabiertos.gob.ec/dataset/catastro-turistico-total) de febrero de 2025, CC Attribution, aportó 763 establecimientos de 72 sociedades, 27 con dirección web. Se comprobaron nombres comerciales SRI que ya contienen hosts y fuentes documentadas por expediente y RUC. Se usó búsqueda web puntual para corroboración. No se ejecutaron 14.080 búsquedas externas. SCVS no incluye una columna de sitio web en los dos insumos leídos.

**Sitios declarados por proveedores en SERCOP.** Los registros OCDS (CC BY 3.0 Ecuador) traen `contactPoint.url` por parte, identificada por RUC. El paquete tabular anual no incluye ese campo. La API por proceso (`/PLATAFORMA/api/record?ocid=`) declara `X-RateLimit-Limit: 60` y entregó cerca de un registro por minuto, lo que habría requerido decenas de horas. La descarga masiva JSON anual (`/PLATAFORMA/download?type=json&year=<año>&month=0&method=all`) sí incluye el campo. Se descargaron los 12 paquetes 2015–2026 (1,7 GB, ZIP íntegros) en `crudo/sercop/json/`. `etl historico descubrir-sitios-sercop` los lee en flujo, normaliza el host, elige el declarado con mayor frecuencia (si otro alcanza la mitad se conserva como ambiguo) y deja un caché JSONL. Para los RUC con URL no se consulta la API. El resultado es un CSV con el esquema de `dominios.csv` y `tipo_fuente=contratacion_publica`, y la identidad se decide por el contenido de la página. De 2.396 empresas con adjudicaciones, 1.852 (77 %) declaran sitio en algún proceso. El DAG de perfiles incluye la tarea `collect_declared_sites` y sus tiempos de descubrimiento y captura se ampliaron a 4 y 3 horas. La corrida inicial se hizo con el CLI del host. Después el DAG se ejecutó en Airflow (véase la validación del 20-12-2026).

El descubrimiento sobre 14.080 empresas tomó unos 80 minutos (3 dominios concurrentes, 3 s por dominio, robots). Resultado: 609 verificadas (385 por nombre comercial SRI en la portada, 192 por razón social, 20 por nombre comercial, 8 por RUC y 4 por marca documentada), 500 ambiguas, 510 restringidas, 175 pendientes y 12.286 sin candidato verificado. Se capturaron 609 dominios y se extrajeron y cargaron 608 perfiles (605 parciales y 3 completos). Una verificada (expediente 732775) no produjo perfil extraíble y permanece sin cargar. Cobertura de campos en los 608: nombre comercial 602, logo 211, descripción 356, misión 47, visión 47, productos 185, servicios 171 y ubicación 44. La verificación depende en 385 casos solo del nombre comercial del SRI, y la precisión de identidad sigue sin muestra independiente. Las 11.684 empresas sin adjudicaciones SERCOP siguen sin mecanismo masivo autorizado.

| Estado | Empresas | Evidencia |
|---|---:|---|
| Verificado | 608 | Perfil consultado por HTTP y cargado. 596 de las 609 verificadas en el descubrimiento tienen sitio declarado en SERCOP |
| Ambiguo | 500 | Conflictos, múltiples dominios o coincidencia parcial de tokens |
| Pendiente de revisión | 175 | Identidad, acceso histórico, errores o direcciones declaradas |
| Restringido | 510 | Bloqueados por robots o con condiciones pendientes o restrictivas. No se capturan |
| No encontrado | 12.287 | Sin candidato en las fuentes procesadas. No demuestra inexistencia de un sitio |

Hubo 22 respuestas de contenido HTTP 200 y una solicitud sin respuesta útil. Se extrajeron 17 nombres, 9 enlaces de logo, 10 descripciones, una misión, una visión, tres campos de productos, tres de servicios y una ubicación. Los 13 pares RUC-dominio con [contraste previo](implementacion/MB-21/VALIDACION_INDEPENDIENTE_DOMINIOS_20261215.md) coincidieron 13/13 al normalizar www. Esta referencia interviene en la selección y no permite estimar la precisión general. Dos asociaciones adicionales están en Turismo y otras dos tienen razón social coincidente. La precisión del resto de campos sigue sin una muestra etiquetada independiente. No se descargaron logos binarios.

Bajo `ETL_DATOS_DIR/seleccion/perfiles_corporativos/` quedan el universo, el CSV de intentos y motivos, los lotes, el manifiesto, las capturas, perfiles y evaluación. Dos extracciones y cargas consecutivas con las páginas guardadas dieron el mismo SHA-256 `c8614379ffd76c5b4e50fc63dfd24d63c0cc88e70c0bb9ddc2441c3138e83880`. Se excluyeron textos de navegación y banners genéricos. La consulta de los 17 perfiles confirmó dominio y URL.

### Contexto regulatorio y catálogo

`uv run --no-sync etl historico contexto-regulatorio` transforma los archivos de `crudo/reguladores/` y persiste `plata/historico/reguladores/contexto.json` con origen, licencia conocida y SHA-256. Se probaron por HTTP los tres valores de `/v1/privado/empresas/contexto-regulatorio/{fuente}`.

| Fuente | Recurso y alcance | Límite |
|---|---|---|
| arcotel | [CSV oficial](https://www.datosabiertos.gob.ec/dataset/cuentas-internet-fijos-y-moviles) de cuentas móviles y fijas. Trece períodos con cuatro columnas válidas, entre 2010 y 2022 | Otros 19 períodos tienen columnas ambiguas. Se requiere un archivo corregido. Creative Commons Non-Commercial (Any) |
| seps | [Organizaciones EPS 2026](https://estadisticas.seps.gob.ec/?sdm_process_download=1&download_id=3290), ZIP TSV de 14 campos. 205.701 pares corte-RUC hasta octubre, cero duplicados y cero coincidencias con la cohorte. 111 agregados por corte, estado y sector | Población EPS distinta. Licencia de redistribución sin verificar |
| bancos | [Catastro público](https://www.superbancos.gob.ec/bancos/catastro-publico/) consultado el 16-12-2026. Conteo de entidades autorizadas por sección, 23 privadas nacionales, una extranjera y cuatro públicas | Sin enlace por RUC ni serie financiera a partir de esta página. Licencia de redistribución sin verificar |

**Condiciones de uso verificadas el 16-12-2026.** Ni las páginas de SEPS y de Superintendencia de Bancos ni el catálogo nacional declaran licencia para estos datos, y ninguna de las dos entidades figura como organización en datosabiertos.gob.ec. SEPS y bancos quedan como contexto privado sin redistribución. No se infirió licencia. Para ARCOTEL sigue pendiente un archivo corregido de los 19 períodos ambiguos.

**ENESEM 2024.** Se incorporaron los microdatos anonimizados del Tomo I, las tabulaciones oficiales y el diseño muestral del INEC. El ETL procesó 4.630 observaciones con ponderador y produjo 144 celdas agregadas para 18 actividades y ocho indicadores. La reconstrucción de los totales publicados difiere menos de una milésima por redondeo. El microdato no incluye RUC, por lo que solo se expone como contexto sectorial y nunca se atribuye a empresas individuales. El CLI terminó correctamente y el endpoint privado devolvió los agregados por actividad. La rama condicional del DAG INEC se ejecutó dos veces con éxito (`manual__20261216_enesem` y `manual__20261216_enesem_reanudacion`). La tarea `tabulations` devolvió 4.630 observaciones, 18 grupos y 144 celdas. La segunda corrida reutilizó REEM y reescribió `plata/historico/inec/enesem/2024.json` con el mismo SHA-256 `b70be12c1935b2f20682956bd0dcf298edffb4318a478c41f02cf7211887111e`. La rama escribe el archivo de forma atómica y no conserva un caché propio. La idempotencia es por salida determinista, no por omisión del cálculo. `GET /v1/privado/gold/contexto?anio=2024&actividad=C` devolvió 200 con Bearer y 401 anónimo, con la actividad C y diferencias absolutas del orden de 1e-7 frente a la tabla oficial.

**SENAE.** El catálogo oficial identifica el conjunto de declaraciones de importación (régimen general) con licencia CC BY. El parcial de unos 62 MB conserva el encabezado. Las 30 columnas son tipo de importación, estado, fecha, distrito, régimen, subpartida y códigos, país de origen, unidades, peso, FOB, flete, seguro, CIF, cantidades y tributos. El diccionario oficial (ODS) confirma que cada fila es un ítem de declaración. No hay RUC, razón social ni otro identificador del importador. Por tanto no existe vínculo verificable por empresa y no se integra como dato de ficha. Solo serviría como contexto de comercio exterior por subpartida, país y mes, con un cruce subpartida-CIIU que no se ha verificado en una fuente ecuatoriana. Por eso no se completó la descarga de los 454.712.247 bytes. Si se aprueba ese contexto, se reanuda el archivo con solicitudes de rango, SHA-256 y tamaño del catálogo.

Los archivos de entrada locales son `internet.csv`, `arcotel.json` (package_show), `organizaciones2026`, `bancos.html` y `turismo.xlsx`. El directorio está en `crudo/scvs/directorio/directorio_20261216.xlsx`. La adquisición de estos cortes fue directa. El refresco automático de los portales queda pendiente.

`uv run --no-sync etl historico preparar-ckan` generó 19 paquetes privados en `seleccion/ckan/<huella>.json` y verificó por HTTP la versión, clave de dataset, total y primera página de cada recurso. Incluye procedencia, claves, estado de licencia y URL versionada, sin token ni filas. Falta un catálogo desplegado, distribución aprobada y sincronización externa.

**ADR0009 requiere decisión conjunta sobre tres puntos.**

1. Aprobar el catálogo híbrido con FastAPI como autoridad de consulta y definir qué datasets pueden distribuirse como archivos inmutables por versión, con licencia, visibilidad y retención.
2. Autorizar esquema y rol CKAN aislados dentro de `observatorio_local`, sin acceso directo a los esquemas de B y Airflow.
3. Aprobar o diferir el despliegue de CKAN, Solr y Redis en el Compose único con presupuesto de almacenamiento para índices y distribuciones.

### Ejecuciones de Airflow

Los identificadores de la tabla comparten el prefijo `manual__20261216_`. Se registran únicamente ejecuciones reales. Los parámetros de validación no acreditan transformación.

| DAG | Corrida | Resultado |
|---|---|---|
| observatorio_scvs_silver | completa | Éxito en financieros, rankings, atributos, validación y registros. Se corrigió la selección de ramas que antes omitía dos tareas. 1.398.926 filas financieras aceptadas en 14 años |
| observatorio_inec_context | enesem, enesem_reanudacion | Éxito. La rama ENESEM corrió dos veces con la misma salida SHA-256. La reanudación reutilizó REEM por SHA-256 |
| observatorio_inec_context | reintento, reuso | Éxito en REEM y tabulados. Se eliminó la dependencia del comando file y se reutilizaron los cuatro Parquet por SHA-256. 12.377.920 filas de empresas 2012–2024 y 1.241.279 en 2025. Un duplicado anterior a 2012 queda separado |
| observatorio_bce_context | integral, reuso | Éxito de transformación en ambos casos |
| observatorio_cohort_recovery | integral | Selección, extracción, auditoría, análisis y propuesta aislados por corrida |
| observatorio_company_profiles | `manual__2026-12-16T21:54:09.496974+00:00` | Éxito en las 7 tareas, cohorte completa, 2 h. `collect_declared_sites` leyó 12 paquetes JSON (1.852 empresas con URL) y 120 solicitudes a la API. Descubrimiento: 608 verificadas, 12.288 no encontradas, 509 restringidas, 501 ambiguas, 174 pendientes. Se extrajeron y cargaron 607 perfiles |
| observatorio_company_profiles | `manual__20261220_acotado_a`, `_b`, `_c` | Lote de 200 empresas (40 por categoría), éxito en las 7 tareas cada vez. Véase la validación del 20-12-2026 |
| observatorio_company_profiles | directorio, fuentes, reuso | Éxito desde selección hasta carga. Se corrigió el tipo del parámetro de expediente del primer intento. Último ajuste de filtros repetido dos veces con el CLI del contenedor |
| observatorio_gold_consumption | reintento, reuso | Consumo real de la versión activa y prueba de anonimato tras actualizar el control de tablas |
| observatorio_gold_materialization | Sin ejecutar | Escribe en el destino canónico de Gold. Requiere autorización de regeneración y justificación del cambio de versión |
| observatorio_gold_deployment | Sin ejecutar | Depende de materialización válida, espacio para carga, huella, generación y autorización de activación |

Se verificaron los ocho grafos. Se restituyó el estado de pausa inicial. Había 21 GiB libres al inicio y unos 20 GiB al cierre. Se mantuvieron 33 tablas B, 60 tablas Airflow y el rol del asistente. No se modificó Gold. La última ejecución completa registrada terminó con 399 pruebas exitosas y 18 omitidas; queda una advertencia de deprecación Starlette. La suite completa del 16-12-2026 terminó con 413 pruebas exitosas y 18 omitidas en unos 4 s, con 14 pruebas nuevas del descubrimiento SERCOP. La interrupción al 86 % descrita antes no se reprodujo. `ruff check` y `ruff format --check` pasan en `etl`, `api`, `infra` y `analytics`. `dbt parse` terminó bien. `dbt compile` y los tests singulares de Gold no se ejecutaron, porque `gold_dataset` exige el contrato de contenido del comando ETL y no se regeneró Gold. `etl historico verificar-consumo` pasó contra la API activa con 401 anónimo, 33 tablas en `public` y 60 en `airflow`. El chequeo global anterior detectó ocho errores en RAG, fuera del alcance de B.

### Seguimiento de las 50 historias

| Historia | Estado y siguiente criterio |
|---|---|
| MB-01 | Inventario local ampliado con directorio y reguladores. Pendiente refresco de cortes. |
| MB-02 | Decisiones de B documentadas. Revisión conjunta de ADR0009 pendiente. |
| MB-03 | Origen y hashes disponibles. Faltan licencias y diccionarios pendientes. |
| MB-04 | Suite local ejecutada. CI remota sin ejecutar. |
| MB-05 | Compose activo y validado. Instalación limpia sin ensayar. |
| MB-06 | Aplicada 0033: cuatro columnas opcionales de contacto web. Permanecen 33 tablas B y 60 de Airflow. |
| MB-07 | Plata financiera ejecutada y validada. Persisten reservas contables de ediciones anteriores. |
| MB-08 | Tres pruebas Gold dbt ejecutadas y aprobadas en solo lectura el 20-12. Vistas existentes consultables; sin reconstrucción Gold. |
| MB-09 | Versión activa y metadatos conservados. Sin nueva activación. |
| MB-10 | Consumo HTTP de 19 productos verificado. |
| MB-11 | Directorio financiero público disponible en /portal. Falta evaluación de usuarios. |
| MB-12 | Seis DAGs con éxito real. Perfiles: corrida completa y revisión final de siete tareas en éxito el 20-12, con reanudación documentada. Dos DAGs siguen sujetos a autorización Gold. |
| MB-13 | Paquetes CKAN preparados. Despliegue pendiente. |
| MB-14 | Metadatos y acceso comprobados. Redistribución pendiente por recurso. |
| MB-15 | Preparación por versión ejecutada. Sin consumidor de publicación en CKAN. |
| MB-16 | Interfaz de catálogo pendiente de despliegue. |
| MB-17 | Selección integral y recuperación aislada ejecutadas. |
| MB-18 | Medidas e indicadores activos consultados. Falta resolver las reservas históricas de empleo. |
| MB-19 | Identidad por expediente y RUC verificada para toda la cohorte. |
| MB-20 | Integridad y lectura comprobadas. Nueva materialización y despliegue sin ejecutar. |
| MB-21 | Ficha base para 14.080 empresas. Contacto registral SCVS importado por identidad: 13.939 directorios coincidentes, 13.927 teléfonos publicados, separados del contacto web. |
| MB-22 | Ampliación del 21-12-2026: SERCOP masivo (1.853 empresas con sitio) y ProEcuador DIREX (656 empresas de la cohorte, 580 fuentes nuevas) elevan las verificadas de 602 a 835. API por proceso cerrada por equivalencia (268 de 269). Faltan fuentes para 11.694 empresas. Antes: reutilizados 12 ZIP JSON SERCOP: 1.852 empresas con URL masiva y 1.853 con URL en el caché total. 120 solicitudes adicionales, 11 errores y 769 búsquedas pendientes según el recolector. Descarga automática de paquetes faltantes implementada y probada con fixtures. Las cifras no equivalen a dominios verificados. |
| MB-23 | Captura completa ejecutada con rastreo de páginas interiores por enlaces reales (profundidad 2, hasta 8 páginas, robots, redirección controlada, reutilización por estrategia). Corregidos URLs con acentos y enlaces malformados. Corregido HTTP 200 sin HTML ni path. |
| MB-24 | Extracción de logos diferidos, contactos explícitos y páginas con SHA-256; filtros de menús y títulos genéricos comprobados. Solo se conservan campos previos de la misma identidad y dominio, con sus páginas. Falta precisión independiente por campo. |
| MB-25 | Enlaces de logo desde JSON-LD, metadatos e imágenes identificadas; carga diferida cubierta por regresión del caso 732775. PDF y binarios pendientes de permisos y retención. |
| MB-26 | Selección por cohorte 2025 ejecutada sin muestreo. |
| MB-27 | Páginas interiores ejecutadas: misión 49 → 303, visión 49 → 305, historia 0 → 151 y valores 0 → 169 en la cohorte completa. Precisión por campo sin anotar. |
| MB-28 | Campaña completa y revisión de RUC ejecutadas, con revisiones inmutables de artefactos y transiciones reales de Airflow. |
| MB-29 | 835 identidades verificadas consultables en la ampliación del 21-12-2026 (796 parciales y 39 completos), con historia y valores en API 1.13. Antes: 602 identidades verificadas consultables: 597 fichas parciales, cuatro completas y una sin campos. 732775 publica logo; GASDYNCA ya no publica Home; RAGAPO queda ambiguo por otro RUC en Interlive. Cero discrepancias CSV/SQL. |
| MB-30 | Evaluación de IA opcional pendiente. |
| MB-31 | Clasificación de 14.080 empresas por categoría y división CIIU, con causas y recuperabilidad. 835 verificadas (5,93 %), antes 602 (4,28 %). Muestra de identidad de 150 casos preparada sin anotaciones, por lo que la precisión independiente sigue sin determinar. |
| MB-32 | REEM transformado y reutilizado. |
| MB-33 | Contexto por actividad disponible en la API privada. |
| MB-34 | Tabulados y establecimientos procesados. Conservar grano y edición. |
| MB-35 | ENESEM 2024 ejecutado por CLI y por la rama Airflow, con salida idempotente. Pendiente ampliar ediciones viables. |
| MB-36 | 144 estimaciones por actividad e indicador reproducen la tabla oficial con diferencia menor a 0,001. Microdatos anonimizados sin RUC, solo contexto sectorial. |
| MB-37 | SRI nacional integrado. Dos ausencias explicadas en §29. |
| MB-38 | BCE procesado y series consultadas. Sin imputación de ejercicios faltantes. |
| MB-39 | SERCOP nacional disponible por empresa y año. |
| MB-40 | ARCOTEL consultable. Solicitar corrección de las columnas ambiguas. |
| MB-41 | SEPS integrado como contexto mensual, sin coincidencias por RUC. Licencia de redistribución no declarada. |
| MB-42 | Catastro SB consultado y procesado. Sin identificador empresarial en el listado. |
| MB-43 | Conteos SB consultables. Estados financieros bancarios pendientes de recurso y condiciones. |
| MB-44 | SENAE evaluado: sin identificador de importador, por lo que no hay vínculo por empresa. Contexto por subpartida pendiente de decisión. SENADI y ACTI pendientes. |
| MB-45 | API 1.13.0 desplegada con historia y valores (snapshot `openapi-v1.13.0.json`). Antes: API 1.12.0 desplegada, contrato local versionado y campos opcionales de contacto. La ficha privada conserva por separado el contacto registral SCVS y su procedencia. |
| MB-46 | Portal financiero comprobado en Chrome con 14.080 empresas. Presenta campos corporativos disponibles y logo. Dashboard sectorial y catálogo pendientes. |
| MB-47 | 150 consultas locales con tres lectores, mediana 36 ms, p95 204 ms y máximo 546 ms. Prueba acotada, sin garantía de capacidad sostenida. |
| MB-48 | Sin copias nuevas ni restauración por restricción de esta ejecución. |
| MB-49 | Acceso privado comprobado. Rotación y política operativa pendientes. |
| MB-50 | Registro de ejecución actualizado. Evaluación y transferencia académica pendientes. |

## 31. Continuidad comprobada · 20 de diciembre de 2026

La matriz anterior incorpora este corte. El repositorio se recibió limpio en
`feat/componente-b`, commit `5d76376`. Se preservaron los informes y evidencia
anteriores. No se encontraron historias `MB-` en la conexión Linear disponible;
los estados de las 50 historias son los de esta matriz contrastada con ejecución,
sin atribuir actualizaciones externas ni porcentajes globales de avance.

**Implementado, ejecutado y comprobado.** El DAG completo de perfiles terminó
`success` de 13:02 a 15:42 de Ecuador. Una revisión posterior dentro del mismo
DAG terminó a las 15:50 reutilizando fuentes y capturas. Se corrigieron el caso
732775, la pérdida de campos ante recapturas incompletas, la sobrescritura de
evidencia, variantes `www`, el umbral de dominios SERCOP y una contradicción real
entre RAGAPO y el RUC declarado en Interlive. Se conserva también el fallo del
primer intento de reanudación, corregido sin repetir búsqueda ni captura masiva.

Resultado final: 602 verificadas, 12.283 no encontradas, 512 restringidas, 502
ambiguas y 181 pendientes; 14.080 filas y RUC distintos, sin discrepancias entre
CSV y SQL. Hay 378 logos, 435 descripciones, 49 misiones, 49 visiones, 258 correos
y 202 teléfonos web. El directorio SCVS local aporta además 13.927 teléfonos
registrados con procedencia, sin atribuirles verificación por llamada.
API 1.12 y portal comprobados; migración 0033 aditiva aplicada. Permanecen 33
tablas B, 60 Airflow, `rol_asistente`, los 19 datasets, 113 artefactos Gold y los
51 releases sintéticos. Espacio al cierre: aproximadamente 9,7 GiB.

La suite de B terminó con 434 pruebas aprobadas y 18 omitidas; cinco pruebas
de adaptadores Airflow y sus ocho grafos también pasaron. Las tres pruebas Gold
dbt están **ejecutadas y aprobadas**, sin materializar ni reconstruir Gold.
`uv run --no-sync etl historico construir-vistas-gold --solo-pruebas` reproduce
el control con el contrato de contenido y PostgreSQL en solo lectura únicamente
para ese subproceso. Se corrigió además el validador del grafo para reconocer las
dos vistas SRI/SERCOP ya existentes. La versión activa sigue siendo
`cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3`.

La cobertura histórica comprobada en SQL es 2012–2025, 123.439 empresas-año de
14.080 empresas. Las 73.681 combinaciones sin observación no se convierten en
ceros. Las reservas históricas de calidad y comparabilidad del plan se conservan:
aprobar conteos y estados dbt no prueba la exactitud independiente de cada importe.

**Implementado y probado con fixtures; sin descarga nueva requerida.** La descarga
automática de JSON SERCOP faltantes tiene control de espacio, ZIP y reemplazo
atómico. En la ejecución real se reutilizaron los doce ZIP existentes. La API
SERCOP atendió 120 solicitudes adicionales, con 11 errores; 769 búsquedas siguen
pendientes según el recolector. Los CSV adicionales SRI de mercados en línea y
agregadores se descargaron con sus diccionarios y no ofrecen campos de URL.

**Pendiente.** La precisión independiente por categoría/campo necesita referencias
anotadas, incluida la separación de marca, grupo y persona jurídica. Se mantienen
nulos esos porcentajes; una coincidencia SRI o la detección de un RUC contradictorio
no permite certificar las otras asociaciones. También siguen pendientes páginas
interiores, licencias/retención de binarios, refresco de reguladores, reservas
históricas, nuevas ediciones ENESEM, programación periódica y evaluación académica.

**Dependencias y autorizaciones conservadas.** SENAE sigue limitado al recurso
evaluado sin identificador del importador; no se completó la descarga masiva del
parcial existente. ARCOTEL requiere aclarar columnas, SEPS no aporta coincidencias
por RUC en el corte integrado y los estados bancarios necesitan recurso y condiciones
verificables. CKAN híbrido conserva sus 19 paquetes preparados, pero su esquema/rol,
distribuciones y servicios requieren revisión conjunta de ADR0009 y capacidad.
No se materializó/desplegó Gold, retiraron sintéticos, crearon backups ni modificaron
A, sus contratos o ADR compartidos. No se hicieron commits ni push.

Informe único de perfiles, métricas completas y evidencias:
[MB-21/PILOTO_REAL.md](implementacion/MB-21/PILOTO_REAL.md).

## 32. Cobertura, enriquecimiento y calidad de Company Profiles · 21 de diciembre de 2026

Informe completo, tablas por categoría y campo, y evidencias en [MB-21/PILOTO_REAL.md](implementacion/MB-21/PILOTO_REAL.md#continuidad--21-de-diciembre-de-2026).

**Resultado.** La cohorte completa de 14.080 empresas se reprocesó con el DAG `observatorio_company_profiles`. Las verificadas pasaron de 602 a 835 (4,28 % a 5,93 %), los perfiles completos de 4 a 39 y los parciales de 597 a 796. Misión pasó de 49 a 303, visión de 49 a 305, logos de 378 a 541, descripciones de 435 a 649, correos de 258 a 443 y teléfonos de 202 a 306. Se agregaron historia (151) y valores (169).

**Qué lo produjo.** Tres mecanismos: (1) la descarga masiva JSON de SERCOP, que sustituye a la API por proceso limitada a 60 solicitudes por hora y cuyas 769 búsquedas pendientes resultaron redundantes (268 de 269 consultas coinciden); (2) el Directorio de Exportadores de ProEcuador, con 656 empresas de la cohorte; (3) el rastreo de páginas interiores por enlaces reales, que además recuperó la identidad de 105 empresas en páginas de contacto, legales o "nosotros" y de 34 por redirección entre sitios. Se revisaron además el catálogo nacional (1.596 paquetes), SCVS, SRI y gremios. Ninguno otorga sitio web por RUC.

**Calidad.** De las 835 verificadas, 17 muestran su RUC y 270 más su razón social completa en las páginas capturadas. 548 no muestran ninguno de los dos y, de ellas, 510 se aceptaron solo por el nombre comercial del SRI, el nombre comercial o una marca. No hay RUC contradictorio entre ellas. La precisión independiente sigue sin determinar: se preparó una muestra reproducible de 150 casos en 32 estratos, sin anotaciones humanas.

**Defectos encontrados y corregidos durante la ejecución real.** Un enlace con acento detuvo la primera corrida completa. Un `href` con host malformado detuvo la segunda. La regla de fuente HTTPS descartó los 447 candidatos de ProEcuador y se corrigió con una excepción limitada a ese directorio. Se detectaron textos de pie de página y menús tomados como "valores" o "descripción" y se filtraron. Un error inesperado en una empresa ahora queda registrado como causa reintentable y no detiene la cohorte.

**Almacenamiento.** Quedan 3,7 GiB libres por el crecimiento del emulador Android del usuario, ajeno al proyecto. El mayor duplicado es REEM (10,7 GB extraídos y 0,68 GB de original) y el historial Git contiene los mismos CSV. No se eliminó nada. Se necesita autorización para depurar.

**Pendiente.** Fuentes para 11.694 empresas sin dominio documentado, anotación humana de la muestra, 587 sitios bloqueados por robots, licencias de SEPS y Superbancos, ADR0009 y la autorización de Gold. No se hizo push.

## 33. Continuidad integral · 24 de diciembre de 2026

Informe detallado y evidencias: [MB-21/PILOTO_REAL.md](implementacion/MB-21/PILOTO_REAL.md#continuidad-integral--24-de-diciembre-de-2026). Esta sección sustituye a la matriz de §30 para las historias que cambian; las demás conservan su estado de §30.

**Resultado.** 1.271 identidades web verificadas (835 el 21-12): 49 perfiles completos, 802 ricos, 366 básicos y 54 con solo nombre comercial; 67 % ricos o completos sobre los verificados. CSV, PostgreSQL y API coinciden en las 14.080 filas. La ficha pública de cada empresa agrega SRI, cifras e indicadores, contratación pública, comparación con su sector y división CIIU y la procedencia de cada fuente. 12.807 empresas sin sitio web tienen igualmente SRI y cifras.

**Defectos de producción corregidos (con prueba):** lotes de descubrimiento reutilizados con reglas anteriores; evidencia intermedia evaluada antes que el nombre comercial del SRI (215 etiquetas corregidas sin red); extracción que leía el estado del manifiesto y resucitaba identidades descartadas; RUC de otra empresa de la cohorte en páginas capturadas no revisado (1 caso, tatoo.ws); textos de plantilla, menús y fragmentos publicados como descripción o misión; muestra de identidad no reproducible ni puntuable desde el archivo anotado.

### Seguimiento de las 50 historias (cambios del 24-12)

| Historia | Estado y siguiente criterio |
|---|---|
| MB-12 | DAG de perfiles con ocho tareas: nueva `revalidate_identity` sin red entre captura y extracción. `verify_dags.py` aprobado. Corrida `manual__20261224_etiquetas_identidad` falló por diseño (capturas de más de 24 h en modo reutilización) y se sustituyó por la revisión sin red. |
| MB-21 | Ficha consolidada pública (`/ficha-ampliada`, API 1.18) con comparación sectorial y procedencia por fuente. `auditar-fuentes-empresa` cuantifica cada fuente. |
| MB-22 | Precedencia de evidencias corregida; contradicción con RUC de otra empresa de la cohorte aplicada a todas las páginas capturadas. 1.271 verificadas. Faltan fuentes para unas 11.700 empresas. |
| MB-23 | Rastreo profundo: dos enlaces por categoría, páginas interiores y sitemap, 12 páginas por dominio, sin rutas adivinadas. Huella de lotes incluye el código. |
| MB-24 | `rejected_text` descarta plantillas, menús y fragmentos; `semantic_audit` mide publicidad, HTML, textos repetidos y misión igual a visión en cada evaluación. |
| MB-26 | Muestra estratificada de 150 casos, 18 estratos, semilla y población (1.271) en el archivo, pesos que suman la población, clasificación automática en seis categorías. Sin anotar. |
| MB-27 | Misión 407, visión 407, historia 214 y valores 219 tras filtros. Precisión por campo sin anotar. |
| MB-28 | Reetiquetado e idempotencia comprobados (segunda ejecución: 0 cambios, mismo SHA-256). Comparación por expediente desde `historial/` con `comparar-descubrimiento`. |
| MB-29 | Niveles de perfil en API 1.17 (`nivel_perfil`, `perfiles_sin_elementos`); 1.271 conciliados en cuatro niveles. |
| MB-31 | Cobertura web 9,03 % de la cohorte (1.271). Precisión estricta y amplia (marca) con estimador estratificado e intervalo, lista para anotaciones humanas. |
| MB-18 / MB-20 | `auditar-calidad-financiera`: 0 claves duplicadas, 222 empresas con 369 años intermedios ausentes, 1.148 empleados atípicos (753 empresas), resumen y estado difieren en 113 costos y 163 utilidades. Balances descuadrados 2015: 229 de 237 por patrimonio negativo publicado como 0 en la fuente. Sin cambios al Gold. |
| MB-45 | API 1.18 con snapshots 1.15 a 1.18: ficha ampliada, resumen sectorial, niveles de perfil. |
| MB-46 | Portal comprobado en Chrome: indicadores clave, panorama sectorial, filtros por sector, provincia y tamaño, ficha con pestañas, comparación sectorial con rango típico y comparación entre empresas. Sin errores de consola. |
| MB-47 | Tres lectores concurrentes: ficha ampliada mediana 359 ms (p95 419 ms), resumen sectorial 36 ms, listado filtrado 16 ms, 0 errores. Prueba acotada. |
| MB-49 | `.env.example` sin secretos; `prepare_environment.py` regenera los publicados. Los secretos del stack local no se rotaron por decisión del usuario (entorno local sin despliegue). |

**Pendientes que requieren decisión humana:** anotar la muestra de identidad (150 casos); aprobar o rechazar una fórmula alternativa de margen bruto basada en el costo del estado financiero (10.360 empresas-año con el costo solo en el estado financiero, 9.579 de ellas en 2012–2013); decidir si derivar patrimonio = activo − pasivo para los 229 balances de 2015 publicados con patrimonio 0; licencia del contacto registral SCVS antes de mostrarlo públicamente; ADR0009 y despliegue de CKAN; servicio de búsqueda comercial para empresas sin fuente; materializar o desplegar Gold; push.

## 34. Estado vigente de las 50 historias · actualizado el 26 de diciembre de 2026 (cierre)

**Esta es la única matriz vigente.** Sustituye a las de §21, §30 y §33 y a la de `AUDITORIA_ALINEACION_Y_PROGRESO.md`, que se conservan como historia. Cada estado se comprobó en código, ejecución, base de datos, API, portal o evidencia (24 y 25-12-2026). Informe técnico: [MB-21/PILOTO_REAL.md](implementacion/MB-21/PILOTO_REAL.md).

Estados: **Cerrada** (criterios cumplidos y comprobados en local), **Funcional con reservas** (opera con datos reales; queda una condición documentada), **Parcial**, **Pendiente**, **Bloqueada** (depende de una decisión humana o un tercero).

| Historia | Objetivo | Estado | Criterios cumplidos y evidencia | Pendiente | Dependencia | Siguiente acción | Decide |
|---|---|---|---|---|---|---|---|
| MB-01 | Inventario, línea base y evidencia duradera | Cerrada con reserva histórica | `MANIFEST.csv`, informes MB-01 | Refrescar cortes de reguladores | Reguladores | Refrescar cortes al publicar los emisores | B (técnico) |
| MB-02 | ADR híbrido y propiedad de esquemas | Bloqueada | `PROPUESTA_CKAN_ADR0009.md` definitiva | Revisión conjunta A/B y redacción de ADR0009 | Componente A | Revisión conjunta y redacción de ADR0009 | A y B |
| MB-03 | Contrato de fuente, licencias, unidades y CIIU | Funcional con reservas | Licencias comprobadas por fuente con URL oficial (`LICENSES` en `ckan.py`, tabla en `PROPUESTA_CKAN_ADR0009.md`): INEC CC BY 4.0; SRI, SERCOP y Turismo CC BY; SCVS sin licencia; BCE derechos reservados. 26-12: licencia por ficha SRI de ventas (2021 sin licencia, excluido de la redistribución), SERCOP CC BY 3.0 EC verificado en la política OCDS, MINTEL CC BY 4.0 con un recurso con datos personales no procesado. 27-12: licencias verificadas en la ficha de cada conjunto nuevo: SENAE importaciones general y simplificado CC BY (redistribuible con atribución), SENESCYT oferta académica CC BY-NC (procesamiento y portal con atribución, fuera del catálogo abierto), BCE en el catálogo nacional mayormente CC BY-NC (solo «cuentas nacionales trimestrales desagregadas» CC BY), Common Crawl con términos públicos | Licencia o autorización expresa de SCVS y BCE (terceros) | SCVS, BCE | Solicitar licencia o autorización expresa | Emisores; tutor |
| MB-04 | CI y fixtures | Funcional con reservas | Suite local: ETL 441 + API 65 aprobadas, 20 opt-in omitidas por diseño; opt-in nuevos ejecutados en local (mínimo privilegio con rollback); `verify_dags.py` aprobado. 26-12 (tarde): 564 aprobadas, 27 opt-in omitidas; opt-in de mínimo privilegio y contrato de A aprobados; prueba de exposición de datos personales. 26-12 (noche): 580 aprobadas; con todas las opt-in seguras, 599 (solo quedan fuera la sonda de activación Gold y la transición de modelo, que corre en CI). 26-12 (cierre): 607 aprobadas sin opt-in (ETL 522, API 79, Airflow 6); con las opt-in seguras, 625 (ETL 533, API 86, Airflow 6); la sonda de mínimo privilegio se aisló del precalentamiento de cachés, que la hacía fallar según el orden. 27-12: 616 aprobadas sin opt-in (ETL 531, API 79, Airflow 6); con las opt-in seguras, 633 (541, 86 y 6), medidas antes de la última prueba unitaria | Ejecutar la CI remota (requiere push) | Push autorizado | Push y revisar la CI | Usuario |
| MB-05 | Entorno mínimo PG16, API y secretos | Cerrada | Compose único, `prepare_environment.py --verify`, `.env.example` sin secretos | Ensayo de instalación limpia (opcional) | — | — | — |
| MB-06 | Migraciones y manifiestos | Cerrada | Alembic 0037 (una cabeza; 0036 y 0037 son índices aditivos), 33 tablas B, 60 Airflow | — | — | — | — |
| MB-07 | Plata financiera SCVS con contrato | Cerrada | Plata validada; Gold activo `cff67994…` | — | — | — | — |
| MB-08 | Modelos dbt financieros | Cerrada | 3 pruebas Gold dbt aprobadas en solo lectura | — | — | — | — |
| MB-09 | Release aislado, exports inmutables, puntero | Cerrada | Versión activa, 51 sintéticos conservados | — | — | — | — |
| MB-10 | Endpoints financieros y OpenAPI | Cerrada | API 1.25, un snapshot OpenAPI por versión en `api/contracts/`, prueba de contrato. 26-12: API 1.30 (aditiva: hogares y personas, ciudades inteligentes, economía digital, propiedad industrial). API 1.32: contratación tecnológica, ecosistema, modelos y gobierno digital. API 1.33–1.38: IA, índices, inteligencia empresarial, ACTI y hallazgos; `/v1/contexto/tic/proyeccion` marcada obsoleta (sustituida por `/v1/contexto/proyecciones`); especificación de la integración HTTP para A con implementación de referencia probada (`MB-10/INTEGRACION_HTTP_COMPONENTE_A_20261226.md`). 27-12: API 1.39–1.40 con filtros opcionales en /v1/empresas, ficha con atributos y documentos, cobertura web, presencia tecnológica, comercio exterior, oferta académica y vista previa de datos abiertos; la prueba de contrato acepta solo cambios compatibles | — | — | — | — |
| MB-11 | Vista financiera propia | Cerrada | Portal: series, Finanzas en español, comparación sectorial | Evaluación de usuarios (MB-50) | MB-50 | Sesiones de usabilidad | Usuario |
| MB-12 | Airflow con DAGs y pools | Funcional con reservas | 9 DAGs verificados; `observatorio_source_watch` (diario, en pausa) con propuesta de procesamiento y detección de estructura; `scope` selectivo en SCVS e INEC; lote real INEC `scope=tabulations` con artefactos idénticos; 3 DAGs huérfanos (solo metadatos). 26-12 (cierre): vigilancia remota de ediciones nuevas (tarea `remote`, solo metadatos, modo de actualización por fuente: automática, detección automática con descarga manual o manual); corregida la tarea duplicada `watch__1` que creaba el propio DAG. 27-12: tarea enrich en observatorio_company_profiles (atributos, PDF y presencia tecnológica) y foreign_trade en observatorio_bce_context (SENAE en flujo, solo recursos nuevos); imagen de Airflow reconstruida con pypdf; DAGs verificados y en pausa | Activar la vigilancia; retirar los huérfanos con `airflow dags delete <id> -y` | Autorización operativa | Activar `observatorio_source_watch`; retirar 3 huérfanos | Usuario |
| MB-13 | Prueba de CKAN | Bloqueada | 19 paquetes privados validados contra el API | Ensayo tras ADR0009 | MB-02 | Ensayo de CKAN tras ADR0009 | A y B |
| MB-14 | Metadatos DCAT y licencia por recurso | Cerrada | 19 paquetes válidos contra el contrato de metadatos (`validar-catalogo`): `license_id`, extras, evidencia HTTPS, versión fijada y sin credenciales. Auditoría del requisito de 6 conjuntos abiertos: 5 INEC elegibles y preparados, 0 publicados (`AUDITORIA_CATALOGO_ABIERTO_20261225.md`). 26-12: 8 conjuntos elegibles y preparados con descarga local (/v1/datos-abiertos), entre ellos SRI ventas, SERCOP nacional y MINTEL; 0 publicados. 26-12 (tarde): 12 conjuntos (12 productos, 24 recursos, 9 operaciones, 5 instituciones), verificados por SHA-256 con `verificar-publicacion` contra el API local; DCAT para cosecha; 0 publicados (`MB-14/AUDITORIA_CATALOGO_ABIERTO_20261225.md` §8). 26-12 (cierre): 16 productos, 32 recursos, 12 operaciones y 6 instituciones con la encuesta ACTI 2012–2014; historial de altas, bajas y cambios por huella; verificación de consumidor (SHA-256 y filas) y 16 paquetes CKAN válidos; 0 publicados. 27-12: 17 productos con SENAE; cada CSV con Parquet y, si pesa hasta 2 MB, JSON (SHA-256 y filas en metadatos.formatos); vista previa por API; verificación de consumidor de CSV y formatos; CKAN y DCAT con todos los formatos; 0 publicados | — | — | — | — |
| MB-15 | Publicación idempotente al catálogo | Bloqueada | `sync_packages` idempotente; regla de público solo con licencia abierta y sin recursos privados; simulación: 19 por crear | Desplegar CKAN tras ADR0009 | MB-02 | Desplegar CKAN y ejecutar `publicar-catalogo --aplicar` | A y B |
| MB-16 | Integración visual catálogo y plataforma | Bloqueada | Fuentes y licencias visibles en cada ficha del portal | Enlaces a paquetes CKAN cuando exista el catálogo (MB-15) | MB-15 | Enlazar paquetes desde las fichas | B tras MB-15 |
| MB-17 | Concordancia SCVS/INEC y CIIU | Cerrada | Cohorte TEC/G/C/M/K y divisiones CIIU en API | — | — | — | — |
| MB-18 | Inventario de años y cuentas | Cerrada | `auditar-calidad-financiera`: cobertura 2012–2025, huecos, duplicados. Conciliación del 25-12 (`conciliar-cobertura`): 5.090 es el panel común (alguna cifra en los 14 ejercicios); 4.634 con ventas en los 14; 415 del panel sin ventas en 2012 (413 empiezan en 2019); etiquetas del tablero y del portal corregidas | — | — | — | — |
| MB-19 | Backfill financiero comparable | Cerrada | 123.439 empresas-año; variantes analíticas complementarias servidas por API 1.20 y portal con estado y fórmula. 26-12 (cierre): la utilidad neta publicada como 0 queda marcada por ejercicio en la ficha (`utilidad_neta_cero`): 96 % de la cohorte en 2014 y unas 6.900 empresa-año de 2015–2021 con resultado del ejercicio distinto de 0; el Gold no cambia y el diccionario documenta el sesgo de margen neto, ROA y ROE en esos años | — | — | — | — |
| MB-20 | Conservar y conciliar 2012–2015 | Cerrada | 350 balances descuadrados (3.860 medidas) conciliados: 276 explicados con patrimonio derivado, 72 sin explicar y 2 con componentes en discrepancia; valores originales intactos | — | — | — | — |
| MB-21 | Modelo de perfil, evidencia y completitud | Cerrada | Ficha pública consolidada, niveles de identidad y completitud separados, procedencia por campo | — | — | — | — |
| MB-22 | Identidad, RUC, dominios compartidos | Funcional con reservas | 1.271 verificadas; contradicciones con RUC de otra empresa; precedencia corregida. 27-12: 1.699 sitios verificados; identidad jurídica confirmada en 504 (antes 380); los candidatos por nombre exigen identidad fuerte | Precisión humana (MB-26) | MB-26 | Anotar la muestra | Usuario (anotador) |
| MB-23 | Captura con reintentos y política común | Cerrada | Robots RFC 9309, variantes www, rastreo profundo sin rutas adivinadas, huella de lotes con código | — | — | — | — |
| MB-24 | JSON-LD, texto institucional, procedencia | Cerrada | `rejected_text`, `semantic_audit`, procedencia por campo | — | — | — | — |
| MB-25 | PDF, activos y logos con derechos | Cerrada con reserva | Política aplicada: logos y textos de terceros solo como enlace con fuente; ningún binario almacenado (tabla de licencias por recurso). 27-12: pipeline de PDF implementado y ejecutado (enlaces del propio sitio, robots.txt, 25 MB, texto nativo con pypdf en memoria, hechos con URL, SHA-256, página y fragmento; migración 0038). El archivo no se almacena; logos solo por enlace (§38) | OCR para los PDF sin capa de texto (requiere instalar Tesseract); documentos de la SCVS tras CAPTCHA | Decisión de instalar OCR | Instalar OCR solo si se aprueba | Usuario |
| MB-26 | Muestra de revisión de identidad | Funcional con reservas | 150 casos, 18 estratos; herramienta interactiva con progreso, filtros, exportación y métricas idénticas al ETL; clasificación automática oculta hasta el veredicto. 27-12: la muestra de 150 sigue siendo la del universo anterior; los 428 sitios nuevos no tienen anotación | **Anotación humana** | Anotador humano | Revisar los 150 casos con la herramienta HTML y ejecutar `evaluar-perfiles --anotaciones` | Usuario (anotador) |
| MB-27 | Misión, visión, valores, historia, servicios | Funcional con reservas | Misión 407, visión 407, historia 214, valores 219. 27-12: misión 540, visión 535, historia 283; atributos ampliados (redes, certificaciones, fundación) con procedencia | Precisión por campo (anotación) | MB-26 | Precisión por campo tras la anotación | Usuario (anotador) |
| MB-28 | Campaña completa y baseline | Cerrada | Cohorte completa, idempotencia en transacción revertida, comparación por expediente | — | — | — | — |
| MB-29 | API y ficha pública de perfiles | Cerrada | `/perfil-corporativo` con niveles; portal con advertencia de identidad no confirmada | — | — | — | — |
| MB-30 | Evaluación opcional de IA | Pendiente (opcional) | — | Corpus anotado (MB-26) | MB-26 | Evaluar solo si hay corpus anotado | Usuario (opcional) |
| MB-31 | Plan para la cohorte y cobertura | Funcional con reservas | 1.271 (9,03 %) verificadas; causas por empresa. 27-12: nueva estrategia de descubrimiento con el grafo de dominios de Common Crawl: dominio identificado en 2.231 empresas (antes 1.500) y verificado en 1.699 (antes 1.271); las demás fuentes evaluadas (OCDS sin correos, gremios sin listados, Wikidata con 85 entidades, SCVS con CAPTCHA) no aportan cobertura | 10.744 empresas sin dominio documentado; muchas probablemente no tienen sitio .ec | Decisión de alcance | Decidir fuente para las empresas sin dominio | Usuario y tutor |
| MB-32 | Contrato REEM, UTF-16, cuarentena | Cerrada | Lectura en flujo desde el ZIP, sin CSV permanentes | — | — | — | — |
| MB-33 | Agregados nacionales REEM | Cerrada | 33.256 estadísticas en Gold; contexto por actividad | — | — | — | — |
| MB-34 | Backfill 2006–2015 y establecimientos | Cerrada | Tabulados y establecimientos procesados. 26-12 (cierre): comparabilidad documentada con la declaración del INEC y un contraste de los microdatos 2006–2024 (2006–2008 sin ventas; ampliación de cobertura hasta 2013; salto RIMPE de 2022); 2006–2011 no se integra al Gold por no ser comparable (`MB-34/COMPARABILIDAD_REEM_2006_2025.md`) | — | — | — | — |
| MB-35 | Armonización ENESEM/TIC | Cerrada | Serie TIC armonizada 2016–2024: 7 ediciones, 13 conceptos con equivalencias entre cuestionarios, 49 comparaciones contra el cuadro 1-A oficial (diferencia máxima 0,00049); API `/v1/contexto/tic/serie` y portal. Proyección exploratoria (API 1.26): 9 de 13 series, backtest sin fuga temporal; sin serie oficial de IA. 26-12: registro MINTEL de habilidades digitales 2021 (conocimiento de IA, datos masivos e IoT; n = 1.291 sin ponderadores) en la vista TIC; una sola observación, sin proyección | — | — | — | — |
| MB-36 | Estimadores y validación oficial | Cerrada | 144 estimaciones con diferencia < 0,001 frente al tabulado | — | — | — | — |
| MB-37 | SRI por empresa | Cerrada | 14.078 empresas, 13.881 con establecimientos abiertos. 26-12: serie de ventas del formulario 104 (2017–2026) conciliada con el piloto (462 comparaciones, 0 diferencias) y contrastada con la CCQ (sin conciliación exacta; borrador de consulta). 26-12 (tarde): estado de cada explicación y cambios metodológicos por año (§12 de `VENTAS_COMPRAS_SRI_20261226.md`); catastros de economía digital integrados | 2 sin SRI explicadas (RUC SCVS de persona natural; compañía extranjera) | — | — | — |
| MB-38 | Series macro BCE | Cerrada | 14 años de PIB, contexto sin inferencia empresarial | — | — | — | — |
| MB-39 | SERCOP por empresa | Cerrada | 2.396 empresas, CC BY 3.0 Ecuador. 26-12: agregado nacional OCDS 2015–2026 (2,83 M de procesos), independiente de la cohorte, con contratos atípicos separados. 26-12 (tarde): diagnóstico sin corrección (782 atípicos, 91–100 % del monto contratado; 661 con razón entera y 83 cercana a 10ⁿ, hipótesis) en `VALIDACION_CALIDAD_OCDS.md`. 26-12 (noche): mecanismo verificado en el JSON oficial (645 de 783 = adjudicación × cantidad); contratación tecnológica clasificada por CPC de ítem con muestra de validación (`MB-45/ANALITICA_TECNOLOGICA_20261226.md`) | — | — | — | — |
| MB-40 | ARCOTEL | Bloqueada | Archivo con columnas ambiguas. 26-12: 9 conjuntos en el catálogo nacional, todos CC No Comercial; CSV de cuentas de internet ambiguo y hasta 2022 (`MB-40/ARCOTEL_CATALOGO_NACIONAL_20261226.md`). Conectividad cubierta por la ENEMDU TIC | Versión con licencia abierta y formato regular | ARCOTEL | Solicitarla si se decide | Emisor |
| MB-41 | SEPS | Cerrada como contexto | 20.719 organizaciones, 0 de la cohorte | Licencia de redistribución | SEPS | Licencia de redistribución | Emisor |
| MB-42 | Superbancos, acceso moderno | Parcial | Catastro procesado, sin identificador empresarial | Recurso con RUC | Superbancos | Recurso con RUC | Emisor |
| MB-43 | Ingesta de periodos regulados | Bloqueada | — | MB-42 | MB-42 | — | Emisor |
| MB-44 | Discovery SENAE/SENADI/ACTI | Cerrada | SENAE sin identificador de importador. 26-12: SENADI integrado (7.154 solicitudes 2011–2021, CC BY 4.0; ETL, Airflow, API, portal y conjunto abierto); ACTI no disponible en el catálogo (`MB-44/SENADI_ACTI_20261226.md`). 26-12 (cierre): ACTI encontrada fuera del catálogo, en el sitio del INEC, e integrada (ronda 2012–2014: ETL, API, portal y conjunto abierto). 27-12: SENAE integrado como contexto nacional (régimen general 2013–2026 y simplificado, procesados en flujo; sin identificador de importador, por lo que no se vincula a empresas); con SENADI y ACTI, el descubrimiento queda resuelto | — | — | — | — |
| MB-45 | API de series y comparaciones | Cerrada | Ficha ampliada; analítica complementaria: evolución por empresa (variación interanual, CAGR, percentil), rankings dinámicos y evolución sectorial (HHI, CR4, medianas, SERCOP), con fórmulas en el diccionario. 26-12 (cierre): inteligencia empresarial con control de supervivencia y selección (rankings SCVS completos, panel balanceado, alto crecimiento Eurostat–OCDE, exposición a compras públicas) y pares por división y tamaño en la ficha. 27-12: presencia tecnológica declarada por empresa y sector (experimental) | — | — | — | — |
| MB-46 | Dashboard financiero, territorial, TIC y perfiles | Cerrada | Portal con 7 vistas (empresas, rankings, sectores, territorio, TIC, calidad, fuentes), evolución por empresa, exportación CSV de datos públicos; verificado en Chrome en escritorio y a 390 px sin desplazamiento horizontal. 26-12: la vista TIC separa empresas, hogares y personas, gobiernos locales, registros administrativos e innovación, con mapas esquemáticos, series, filtros, procedencia y descargas; 6 vistas revisadas a 390 px sin desplazamiento (se corrigió el de la serie TIC). 26-12 (cierre): 9 vistas; hallazgos verificados con boletín descargable en la portada; reintento y estado de carga en 16 secciones; barra de vistas de una fila en móvil; enlace para saltar al contenido; 9 vistas revisadas sin desplazamiento horizontal. 27-12: pestaña «Presencia digital» en la ficha, filtros por sitio, tecnología, identidad y ciudad, cobertura del perfil web, presencia tecnológica, formación TIC y comercio exterior | Evaluación con usuarios (MB-50) | MB-50 | — | — |
| MB-47 | Observabilidad y rendimiento | Funcional con reservas | Tablero de calidad `/v1/calidad` y vista en el portal; vigilancia con estructura y propuesta; rendimiento reproducible: 176,5 sol./s y p99 157 ms con 8 lectores, 0 errores; precalentamiento de cachés. 26-12: 187,7 sol./s y p99 117 ms con 8 lectores (`MB-47/RENDIMIENTO_20261226.json`); resúmenes de cohorte guardados 60 s (120 → 2 ms); sección `fuentes_contexto` en el tablero. 26-12 (cierre): vigilancia remota de ediciones nuevas sin descargar datos. 27-12: inventario de datos en el tablero de calidad (Bronce, Plata, filas por tabla, registros por fuente y año, perfiles y productos abiertos) y resumen de automatización por modo en la vigilancia remota | Activar el DAG de vigilancia; sin Prometheus (decisión documentada) | Autorización operativa | Activar la vigilancia | Usuario |
| MB-48 | Copias y recuperación | Pendiente por restricción | 26-12: copia lógica completa medida en flujo, sin escribirla (1,57 GB comprimidos de 18 GB, 109 s, índice legible), y propuesta de retención y RPO/RTO (`MB-48/MEDICION_COPIA_LOGICA_20261226.md`). 27-12: sin cambios de estado; la base creció con los documentos y atributos (ver §38) | Autorización de copias fuera de desarrollo | Restricción vigente | Copias solo fuera de desarrollo | Usuario |
| MB-49 | Seguridad de acceso y secretos | Funcional con reservas | Propuesta de mínimo privilegio validada en transacción revertida (13 endpoints con `rol_api`, RLS que oculta el directorio SCVS); plan de rotación `--plan` sin valores: 5 secretos publicados, Fernet no; cabeceras defensivas y CSP. Revalidación con conexión única, rollback verificado y rol sin superusuario ni BYPASSRLS (14 endpoints); `check_deployment.py` 14 de 15 en local | Aplicar la propuesta y rotar antes de desplegar | Despliegue | Aplicar `least_privilege_proposal.sql` y rotar con la guía §14 | Usuario |
| MB-50 | Evaluación académica y transferencia | Funcional con reservas | Manual de usuario, diccionario de datos, instrumento de usabilidad (8 escenarios y SUS), plantilla y metodología en `implementacion/MB-50/`; guía operativa actualizada. 26-12: fuentes de transformación digital (ENEMDU TIC, ciudades inteligentes, catastros SRI, SENADI), acreditación de la cifra de IA (193 de 1.283, 15,04 %) y protección verificada de los datos personales del recurso MINTEL (`FUENTES_TRANSFORMACION_DIGITAL_20261226.md`) | Sesiones con usuarios reales y defensa | Usuarios reales | Sesiones (8 escenarios y SUS) y defensa | Usuario |

### Diagnóstico para terminar el Componente B

Conteo: **31 cerradas, 10 funcionales con reservas, 1 parcial, 2 pendientes y 6 bloqueadas** (27-12: MB-25 se cierra con reserva al implementar el pipeline de PDF y MB-44 al integrar SENAE como contexto; 26-12, cierre: MB-34 se cierra al documentar la comparabilidad del REEM; las demás 21 abiertas se revisaron una por una en §37 y siguen esperando una acción humana, de A o de terceros; 26-12, cuarta parte: MB-44 pasa de parcial a funcional con reservas al integrar SENADI; tercera parte del 25-12: 28, 12, 2, 2 y 6; segunda parte del 25-12: 27, 13, 2, 2 y 6; primera parte: 26, 12, 4, 3 y 5; 24-12: 23, 11, 8, 4 y 4). En esta tercera parte se cerró MB-35 (serie TIC 2016–2024). El 26-12 se añadió evidencia sin cambiar estados (MB-03, MB-14, MB-35, MB-37, MB-39) y se ampliaron con evidencia nueva MB-12, MB-14, MB-15, MB-45, MB-46, MB-47 y MB-49. La columna «Decide» indica quién debe actuar: «Usuario» es una autorización o una tarea humana del estudiante, «A y B» requiere revisión conjunta, y «Emisor» depende de un tercero. Salvo la evaluación opcional de IA (MB-30), cada historia abierta espera una acción humana (anotar, evaluar con usuarios, autorizar, activar) o de terceros (licencias, CKAN, emisores).

**Indispensable para la defensa:**
1. Anotar la muestra de 150 casos para reportar la precisión de identidad con su intervalo. Es el único resultado central que hoy está sin determinar.
2. Fijar la postura sobre las variantes financieras: reportarlas como analíticas o adoptarlas como fórmula.
3. Una evaluación breve con usuarios del portal y una guía de uso (MB-50).
4. Push y ejecución de la CI remota.

**Deseable, no indispensable:** ensayo de CKAN tras ADR0009, activación de la vigilancia diaria, aplicación de la propuesta de mínimo privilegio, observabilidad persistente y licencias pendientes. La matriz de trazabilidad con OE1–OE7 del plan individual, los productos de la propuesta y estas historias está en [implementacion/MB-50/EVALUACION_OBJETIVOS.md](implementacion/MB-50/EVALUACION_OBJETIVOS.md).


## 35. Transformación digital, catálogo verificable y validación integral · 26 de diciembre de 2026

Resumen de la cuarta parte del 26-12. Los estados están en §34; aquí solo se enlaza la evidencia.

- **Fuentes nuevas.** Todas tienen ETL, Airflow (sin DAG nuevo), API, portal y conjunto abierto (`implementacion/MB-50/FUENTES_TRANSFORMACION_DIGITAL_20261226.md`):
  - ENEMDU TIC 2022–2025 (hogares y personas), reproducida desde microdatos;
  - madurez de ciudades inteligentes del MINTEL (GAD municipales);
  - catastros de economía digital del SRI;
  - solicitudes de propiedad industrial del SENADI.
- **Fuentes evaluadas y no integradas:**
  - ARCOTEL: licencia no comercial y CSV ambiguo (`MB-40`);
  - API de trámites de gob.ec: viable con extracción controlada, pendiente;
  - ACTI: no disponible.
  - Sin conjuntos oficiales de IA, ciberseguridad ni profesionales TIC.
- **Catálogo abierto.** 12 productos, 24 recursos, 9 operaciones y 5 instituciones, verificados por SHA-256 desde el API local. Publicados: 0, porque falta el despliegue EPN (`MB-14` §8).
- **Cifra de IA del MINTEL.** 193 de 1.283 respuestas válidas (15,04 %), con población y límites. Los datos personales del recurso «2023» no llegan a ninguna superficie pública (prueba automática).
- **Anomalías.**
  - SERCOP, contratos atípicos: diagnóstico sin corrección (`MB-39`).
  - SRI frente a CCQ: estado de cada explicación y cambios metodológicos (`MB-37` §12).
  - Borradores de consulta a MINTEL, SENADI y SERCOP: no enviados.
- **Arquitectura.**
  - Se conservan una base, un Compose, la configuración centralizada y el proyecto dbt.
  - `cli.py` se divide en módulos `commands/`.
  - `register_bronze` y `write_json_atomic` eliminan bloques duplicados.
  - Los resúmenes de cohorte se guardan 60 s.
- **Validación integral.** `implementacion/MB-50/VALIDACION_FINAL_20261225.md`, actualización del 26-12 (tarde).

**Decisiones que requieren al estudiante:**
1. Criterio de conteo de conjuntos (productos u operaciones) y despliegue EPN para publicarlos.
2. Borrar o conservar la copia local del recurso MINTEL con datos personales, y enviar o no el aviso a MINTEL.
3. Enviar o no las consultas redactadas (SRI, CCQ, MINTEL, SENADI, SERCOP).
4. Alcance de SENAE y búsqueda de ACTI fuera del catálogo.


## 36. Analítica tecnológica, gobierno digital y preparación para producción · 26 de diciembre de 2026 (noche)

Los estados de las historias están en §34: no cambian de categoría, pero se amplió la evidencia de MB-04, MB-10, MB-39, MB-45, MB-46, MB-47, MB-49 y MB-50. Evidencia:
- **Contratación pública tecnológica.** Clasificación por CPC de ítem sobre 2,83 M de procesos; atípicos verificados; gasto ejecutado no publicado; muestra de 358 procesos sin etiquetar (`implementacion/MB-45/ANALITICA_TECNOLOGICA_20261226.md` §1 y `MB-39`).
- **Ecosistema de empresas tecnológicas.** Cohorte TEC con sesgo de supervivencia declarado, denominadores REEM (ruptura RIMPE de 2022 documentada con la metodología del INEC) y empleo atípico depurado (§2).
- **Especialistas TIC.** Desde la ocupación ENEMDU, con error estándar; sin publicación oficial equivalente encontrada (§3).
- **Modelos predictivos.** 18 series con validación temporal; 9 no proyectadas con motivo (§4).
- **Gobierno digital.** Instantánea de gob.ec con 9.397 trámites, asociación de 213 de 223 GAD a su cantón (`MB-50/FUENTES_TRANSFORMACION_DIGITAL_20261226.md` §10).
- **Fuentes fuera del catálogo.** No hay datos abiertos oficiales de IA, ciberseguridad ni titulados TIC (§10 del mismo documento).
- **Producción.** Operación sin superusuario validada (`MB-49` §9); comprobación de despliegue 23 de 24; 599 pruebas con las opt-in seguras; 8 vistas a 390 px (`MB-50/VALIDACION_FINAL_20261225.md`).
- **Arquitectura.** `commands/derived_analytics.py`; lectura única de artefactos en el API; dos defectos de Airflow corregidos con prueba de regresión.
- **Evaluación académica y contraste con otras plataformas.** `MB-50/EVALUACION_OBJETIVOS.md` §7–8.

**Decisiones del estudiante** (además de las de §35):
1. Validar la muestra de 358 procesos de contratación tecnológica (precisión de la clasificación).
2. Autorizar la operación sin superusuario: credenciales nuevas y ventana sin tráfico.
3. Pedir a SENESCYT los datos de matrícula y titulación por campo TIC, que hoy tienen licencia no abierta, si el tutor los considera necesarios.
4. Programar nuevas instantáneas de gob.ec para tener evolución temporal: hoy hay una sola.


## 37. Fase de profundización: IA, inteligencia empresarial, comunicación y auditoría de historias · 26 de diciembre de 2026 (cierre)

La API pasa de la versión 1.32 a la 1.38. Las cifras y las decisiones están en los informes enlazados; los estados, en §34.

### Funcionalidades nuevas, con datos reales

- **Observatorio de IA.** Separa conocimiento, investigación, inversión pública y adopción. OpenAlex registra 358 trabajos de IA en 2025 (8,5 por cada mil). Hay 69 procesos públicos con mención de IA: 39 tienen una solución de IA como objeto. No existe medición oficial de adopción.
- **Talento TIC.** Proviene de la ENEMDU, con intervalos de confianza del diseño y regla de publicación. En 2025 el ingreso medio es de 1.093 USD frente a 473. La brecha por sexo de ese año no es publicable (n = 14).
- **Inteligencia empresarial.** Se mide con los rankings SCVS completos (41–155 mil sociedades) y el Gold:
  - permanencia medida desde 2018;
  - brecha cohorte–población: en comercio, 9,4 % con pérdidas en la cohorte frente a 22,3 % en el sector;
  - efecto de composición en tecnología: −1,1 % de crecimiento anual en panel balanceado frente a +1,9 % en el agregado;
  - alto crecimiento según Eurostat–OCDE y exposición a compras públicas;
  - comparación con pares por división y tamaño en la ficha.
- **Contratación tecnológica.** Estructura de mercado: 51 % de los procesos de 2025 tuvo un solo oferente y los 10 mayores proveedores concentran el 50 % del monto.
- **Índices exploratorios.** Siguen el manual OCDE/JRC, con bandas de rango por sensibilidad y sin índice nacional.
- **Modelos predictivos.** Incluyen diagnóstico de residuos; las proyecciones TIC quedan unificadas.
- **Catálogo abierto.** Explorador, historial de versiones, DCAT-AP y CKAN. Ahora tiene 16 productos y 32 recursos, todos verificados; ninguno está publicado.
- **Automatización.** La vigilancia remota de ediciones nuevas declara el modo de actualización de cada fuente.
- **Encuesta ACTI 2012–2014.** Se encontró fuera del catálogo nacional y está integrada: el 40,5 % de las empresas fue innovadora y el 17,6 % innovó adquiriendo software.
- **Comunicación.** Hay diez hallazgos verificados en la portada, con advertencia y fuente, y un boletín descargable.
- **Portal.** Reintento en cada sección, estado de carga, navegación móvil de una fila y enlace para saltar al contenido.
- **Herramienta de validación humana.** Reúne 150 identidades y 358 procesos con progreso guardado, importación y exportación. No tiene veredictos: falta la anotación.

### Errores encontrados y corregidos en esta fase

| Hallazgo | Corrección |
|---|---|
| Utilidad neta publicada como 0: 96 % de la cohorte en 2014; en 2015–2021, unas 6.900 empresa-año con resultado del ejercicio distinto de 0. La mediana oficial del margen neto es 0 en 2014 y 2017 | Se marca por ejercicio en la ficha. La rentabilidad comparada usa el resultado del ejercicio. Se corrigió la nota que llamaba «dato real» a la mediana de ROA igual a 0. El Gold no se modifica |
| Los rankings SCVS 2012–2017 casi no registran salidas (menos del 0,25 % anual) | La permanencia se mide desde 2018 |
| «La serie de empresas del REEM no es comparable antes y después de 2022» | El INEC la declara comparable. Lo sostenible es que el salto de 2022 coincide con la entrada del RIMPE (MB-34) |
| Tarea duplicada `watch__1` en `observatorio_source_watch` | Una sola tarea `watch` |
| Adjudicaciones sin fecha (catálogo electrónico) excluidas de la evolución sectorial | Se asignan por año del paquete OCDS |
| Gráficos de la primera fila de cada grilla con la mitad de altura | Ancho final de la columna |
| Sonda de mínimo privilegio dependiente del orden de las pruebas | Espera al hilo de precalentamiento |
| Proyección TIC duplicada (dos artefactos y dos endpoints) | El portal usa `modelos-predictivos`; el endpoint antiguo queda obsoleto |

### Auditoría individual de las 22 historias abiertas

**Cerrada:** MB-34, por la comparabilidad documentada. Las otras 21 siguen abiertas:

| Historia | Por qué sigue abierta (revisado el 26-12) |
|---|---|
| MB-02, MB-13, MB-15, MB-16 | Dependen de la revisión conjunta del ADR0009 (CKAN) con A. La parte técnica de B está lista: 16 paquetes válidos |
| MB-03 | Faltan licencias de SCVS y BCE (terceros) |
| MB-04 | La CI remota exige un push |
| MB-12, MB-47 | Activar la vigilancia diaria requiere autorización |
| MB-22, MB-26, MB-27 | Falta la anotación humana; la herramienta está lista |
| MB-25 | El procesamiento de PDF y binarios no está implementado y requiere derechos. Cerrarla sería artificial |
| MB-30 | Opcional; depende del corpus anotado |
| MB-31 | Falta decidir la fuente para las empresas sin dominio |
| MB-40, MB-41, MB-42, MB-43 | Dependen de emisores: licencia abierta o identificador de empresa |
| MB-44 | Falta decidir el alcance de SENAE; ACTI quedó integrada |
| MB-48 | La copia se midió, pero la restauración exige una segunda base. Pendiente por restricción |
| MB-49 | Aplicar el mínimo privilegio y rotar credenciales requiere autorización |
| MB-50 | Faltan sesiones con usuarios y la defensa |

### Complejidad del repositorio, con métricas reales

| Componente | Tamaño |
|---|---|
| ETL | 103 archivos Python, 25,5 mil líneas, 82 comandos `historico` |
| API | 30 archivos, 4,8 mil líneas; 42 rutas públicas y 28 privadas |
| Airflow | 8 DAG |
| dbt | 28 archivos |
| Portal | Un solo HTML de 1.445 líneas |
| Pruebas | 71 archivos en ETL y 17 en la API |

Resultado de la auditoría:
- No se encontraron funciones ni módulos sin uso: las coincidencias fueron rutas, comandos y pruebas registrados por decorador.
- Duplicaciones eliminadas: la proyección TIC y el endpoint de pares, que se descartó antes de publicarlo porque la ficha ampliada ya tenía una comparación sectorial.
- Se conservan los 36 snapshots de OpenAPI, 6,4 MB en total. La convención de un snapshot por versión es deliberada.

### Decisiones que solo puede tomar el estudiante

1. Anotar las 150 identidades y los 358 procesos con la herramienta de validación. Son los únicos resultados centrales sin determinar.
2. Autorizar el push para la CI, la activación de la vigilancia y la operación sin superusuario.
3. Revisar con A el ADR0009 y las diferencias del contrato (`/documentos`, `/indicadores`) descritas en `MB-10/INTEGRACION_HTTP_COMPONENTE_A_20261226.md`.
4. Decidir si se adopta como variante analítica el margen sobre el resultado del ejercicio, para los años en que la utilidad neta no es utilizable.
5. Definir el alcance de SENAE y la política de copias fuera del equipo de desarrollo.


## 38. Más datos reales, scraping ampliado y datos listos para publicar · 27 de diciembre de 2026

La API pasa de la versión 1.38 a la 1.40. Los estados de las historias están en §34.

### Antes y después

| Indicador | Antes | Después |
|---|---:|---:|
| Empresas de la cohorte | 14.080 | 14.080 |
| Con dominio identificado (verificado o candidato) | 1.500 | 2.231 |
| Con dominio verificado | 1.271 | 1.699 |
| Identidad jurídica confirmada | 380 | 504 |
| Perfiles completos / ricos / básicos | 49 / 806 / 368 | 58 / 1.069 / 492 |
| Verificadas sin contenido extraíble | 48 | 80 |
| Con logo / descripción / misión | 821 / 967 / 407 | 1.104 / 1.302 / 540 |
| Con productos / servicios | 659 (cualquiera de los dos) | 585 / 435 |
| Con redes oficiales / certificaciones / año de fundación | — | 1.261 / 145 / 316 |
| Con evidencia tecnológica | — | 601 (615 sumando los PDF) |
| PDF públicos procesados (empresas) | 0 | 489 (227) |
| Conjuntos abiertos preparados / recursos CSV / formatos derivados | 16 / 32 / 0 | 17 / 38 / 65 |
| Conjuntos publicados en un servidor externo | 0 | 0 |

### Qué se hizo

- **Descubrimiento de dominios.** Se lee en flujo el bloque `.ec` del grafo de dominios de Common Crawl: 19.316 dominios, 153 KB en Bronce.
  - La etiqueta de cada dominio se empareja con la razón social y los nombres comerciales del SRI.
  - Un candidato solo se acepta si el sitio muestra el RUC, la razón social o el nombre comercial del SRI.
  - Resultado: 1.443 empresas con candidato, +424 verificadas y ninguna perdida; 199 candidatos quedaron pendientes por falta de identidad fuerte.
  - La concurrencia entre dominios se volvió configurable. Cada sitio sigue con una solicitud a la vez y su intervalo.
- **Fuentes evaluadas sin resultado.**
  - OCDS de SERCOP: no publica correos, solo URL, que ya se usaban.
  - Directorios de cámaras y gremios: no publican listados de socios con web.
  - Wikidata: solo 85 entidades ecuatorianas con sitio oficial.
  - Consulta de compañías de la SCVS: requiere CAPTCHA, que no se evade.
- **Extracción profunda sin red** sobre las capturas:
  - redes oficiales;
  - certificaciones que la empresa dice tener (no las que asesora o audita);
  - fundación con contexto propio;
  - cobertura provincial;
  - evidencia tecnológica en tres niveles, con procedencia por campo.
- **PDF públicos (MB-25).**
  - Solo enlaces del propio sitio verificado, con robots.txt, intervalo por dominio y 25 MB como máximo.
  - Texto nativo con pypdf, en memoria y sin guardar el archivo.
  - Hechos con página y fragmento: identidad, año, certificaciones, fundación, colaboradores, cifras financieras por línea y tecnología.
  - Migración aditiva 0038: fuente `documento_web` y `perfil_empresa.atributos`.
  - Resultado: 489 documentos de 227 empresas, 6.347 páginas; 62 sin capa de texto (requieren OCR, no instalado); 192 con el RUC o la razón social de la empresa.
- **Presencia tecnológica (experimental).** Por categoría (IA, datos, nube, ciberseguridad, comercio electrónico, automatización, software, transformación digital), nivel y sector, siempre sobre las empresas con sitio verificado. No es adopción comprobada.
- **SENAE.**
  - Régimen general 2013–2026: 26 CSV, 17,84 M líneas, 5,77 GB leídos en flujo sin guardarlos.
  - Régimen simplificado (courier): 15 CSV, 3,32 M líneas.
  - Las series usan solo líneas con salida autorizada e importación a consumo; el desglose por régimen y estado conserva todas.
  - Bienes TIC por categoría y origen. El FOB por courier se multiplicó por 6,0 entre 2019 y 2025.
  - Recibo con SHA-256 por archivo.
- **SENESCYT.** Oferta académica de las IES (CC BY-NC, fuera del catálogo abierto): 583 carreras TIC vigentes de 8.014 (7,3 %); 27 mencionan IA.
- **Catálogo.**
  - Parquet para cada CSV y JSON cuando el CSV pesa hasta 2 MB.
  - Vista previa por API.
  - Verificación de consumidor de CSV y formatos derivados, también con `curl` y `sha256sum` (103 de 103 archivos coinciden).
  - CKAN y DCAT con todos los formatos.
- **Carga y consolidación.** El tablero de calidad gana el inventario: archivos y bytes de Bronce por fuente, Plata por carpeta, filas por tabla, registros por fuente y año, perfiles por estado y productos abiertos. Se registraron en el manifiesto 37 archivos que se usaban sin registro (catastros RUC del SRI, paquetes SERCOP y directorio SCVS).
- **Automatización.**
  - Tareas `enrich` (perfiles) y `foreign_trade` (SENAE, solo recursos nuevos).
  - Imagen de Airflow reconstruida con pypdf.
  - La vigilancia remota conoce las fuentes en flujo por su recibo.
  - Modos: 5 automáticas, 9 con detección automática y 3 manuales.
  - Programaciones en pausa.
- **Portal y API.**
  - Ficha con pestaña «Presencia digital».
  - Filtros por sitio, tecnología, identidad y ciudad.
  - Cobertura del perfil web por sector y motivo.
  - Presencia tecnológica, formación TIC y comercio exterior.
  - Hallazgos de comercio transfronterizo y presencia de IA.

### Errores encontrados y corregidos

| Error | Corrección |
|---|---|
| El FOB del SENAE sumaba admisiones temporales, depósitos y reimportaciones: 2013 daba 35.400 M USD | Las series usan solo líneas autorizadas a consumo, que son el 83 % del FOB en la muestra verificada. El desglose completo se conserva |
| El JSON de recursos grandes ocupaba 4 veces el CSV (163 MB adicionales) | JSON solo con CSV de hasta 2 MB y eliminación de derivados obsoletos |
| Clasificación de documentos por la primera página («Papel comercial» quedaba como auditoría) | El título del enlace manda |
| Evidencia tecnológica tomada de políticas de cookies | Se ignoran los documentos legales |
| Un mismo PDF enlazado con dos URL | Deduplicación por empresa y SHA-256 |
| Años de fundación de terceros («Briggs, fundada en 1908») y certificaciones de consultoras | Reglas de contexto |
| La lista de comprobación de despliegue repetía `/v1/contexto/proyecciones` | Reemplazada por endpoints nuevos |
| El delimitador de los CSV del SENAE cambia de coma a barra vertical desde 2022 | Detección automática por archivo |
| Un corte de red detenía el procesamiento del SENAE | Tres reintentos por recurso; los recibos permiten reanudar sin repetir lo hecho |
| La vigilancia remota tomaba las copias ODS del SENAE como edición nueva | Filtro de formato por fuente |
| El capítulo 27 (combustibles) de 2013-07 a 2013-12 suma 11.340 M USD, el 53,7 % del archivo | Se marca como anomalía probable de la fuente y no se corrige; 2013 se lee con esa advertencia |

Hay además un caso menor detectado y no corregido: 3 empresas con dominios declarados sin fuente pasaron a «no encontrado» al verificarse su candidato de Common Crawl sin coincidencia.

### Bloqueos reales

- **Publicación externa.** No hay servidor EPN ni dominio configurado. La comprobación de despliegue aprueba 23 de 24 puntos; solo falta HTTPS, que depende del servidor.
- **OCR.** Requiere instalar Tesseract en el sistema y en la imagen; afecta a 62 PDF.
- **Documentos de la SCVS.** Su consulta exige CAPTCHA, que no se evade.
- **Fuentes con licencia no comercial o reservada.** El BCE en su mayor parte, SENESCYT y ARCOTEL solo se procesan internamente o se muestran con atribución.
- **Cobertura web.** 10.744 empresas no tienen un dominio documentado en ninguna fuente permitida; no se infieren dominios.

### Decisiones pendientes

1. Autorizar la instalación de Tesseract (sistema e imagen de Airflow) para los 62 PDF sin capa de texto.
2. Definir el servidor y el dominio EPN de destino y autorizar la publicación del catálogo.
3. Anotar con revisión humana una muestra de los 428 sitios nuevos, además de las muestras ya pendientes de identidad (150) y contratación (358).
4. Revisar con A el ADR0009 antes de exponer los atributos web y los documentos públicos al asistente.
