# Diccionario de datos e indicadores

Consulta el [esquema vigente de la API](http://127.0.0.1:8001/openapi.json) con el servicio local en ejecución. Todos los importes están en USD nominales. La ausencia de un valor nunca se interpreta como cero.

## 1. Identidad y clasificación de la empresa

| Campo | Significado | Fuente |
|---|---|---|
| `expediente` | Identificador de la compañía en la SCVS | SCVS |
| `ruc` / `ruc_referencia` | Registro Único de Contribuyentes (13 dígitos) | SCVS, contrastado con SRI |
| `razon_social` / `nombre` | Nombre legal | SCVS |
| `nombre_comercial` | Nombre comercial registrado | SRI |
| `sector` / `grupo` | Categoría de la cohorte: TEC (tecnología), G (comercio), C (manufactura), M (actividades profesionales), K (finanzas y seguros) | Observatorio, a partir de CIIU |
| `ciiu`, `division_ciiu` | Actividad económica CIIU y su división (letra y dos dígitos) | SCVS |
| `tamano` | grande, mediana, micro_pequena | SCVS (ranking) |
| `provincia`, `canton`, `ciudad` | Ubicación del domicilio | SCVS |
| `actividad_economica`, `estado_contribuyente`, `establecimientos` | Actividad principal, estado y número de establecimientos | SRI |

## 2. Cifras financieras (`cifras`)

Cada fila: `anio`, `concept`, `scope` (alcance del formulario), `unit`, `valor`, `status` (`reported`, `missing_or_ineligible`, `source_discrepancy`).

| Concepto | Significado |
|---|---|
| ventas (`sales_revenue`) | Ingresos por ventas |
| costo_ventas_produccion | Costo de ventas y producción; alcance `summary_*` (resumen) o `statement_*` (estado financiero) |
| utilidad_neta | Resultado neto del ejercicio; resumen o estado financiero |
| activo, pasivo, patrimonio (`statement_total`) | Totales del balance |
| activo_corriente, pasivo_corriente, inventarios | Componentes del balance |
| gastos_financieros, impuesto_renta, gasto_personal | Componentes de resultados |
| empleados (`reported_persons_not_FTE`) | Personas reportadas, no equivalentes a tiempo completo |

## 3. Indicadores oficiales (Gold activo, fórmula `master-v3-approved`)

| Indicador | Fórmula | Unidad |
|---|---|---|
| margen_neto | utilidad neta / ventas | proporción |
| margen_bruto | (ventas − costo de ventas del resumen) / ventas | proporción |
| roa_promedio | utilidad neta / activo promedio de dos ejercicios consecutivos | proporción |
| roe_promedio | utilidad neta / patrimonio promedio de dos ejercicios consecutivos | proporción |
| liquidez_corriente | activo corriente / pasivo corriente | veces |
| prueba_acida | (activo corriente − inventarios) / pasivo corriente | veces |
| capital_trabajo | activo corriente − pasivo corriente | USD |
| endeudamiento_activos | pasivo / activo | proporción |
| endeudamiento_patrimonio | pasivo / patrimonio | veces |
| autonomia_patrimonial | patrimonio / activo | proporción |
| peso_pasivo_corriente | pasivo corriente / pasivo | proporción |
| rotacion_activos_promedio | ventas / activo promedio | veces |
| crecimiento_ventas, crecimiento_activos, crecimiento_empleo | variación frente al año anterior | proporción |
| variacion_utilidad | utilidad neta − utilidad neta del año anterior | USD |
| ventas_por_empleado | ventas / personas reportadas | USD por persona |
| remuneracion_media | gasto de personal / personas reportadas | USD por persona |
| intensidad_gasto_financiero | gastos financieros / ventas | proporción |
| tasa_impositiva_efectiva | impuesto a la renta / utilidad antes de impuestos | proporción |

**Limitación de la utilidad neta del resumen SCVS (verificada el 26-12-2026).** Margen neto, ROA, ROE y variación de la utilidad usan `utilidad_neta` con alcance `summary_net_result`. En la cohorte, la fuente la publica como 0 para el 96 % de las empresas en 2014 (5.164 de 5.389), y en 2015–2021 hay unas 6.900 empresa-año con utilidad neta 0 y resultado del ejercicio distinto de 0 (por ejemplo, 927 con resultado negativo en 2019). En esos casos el indicador oficial se calcula con un 0 que no describe la rentabilidad; la mediana oficial del margen neto es 0 en 2014 y 2017. El Gold no se modifica: la ficha ampliada marca cada ejercicio afectado en `indicadores_analiticos.utilidad_neta_cero` (motivos `contradice_resultado_del_ejercicio` y `ejercicio_sin_publicacion_en_la_fuente`, este último cuando más de la mitad de la cohorte publica 0 ese año), y la inteligencia empresarial compara rentabilidad con el resultado del ejercicio (`/v1/empresas/inteligencia-empresarial`, `calidad_utilidad_neta`).

Razones de «no calculable» (`reason`): `nonconsecutive_or_missing_previous_year` (requiere el año anterior), `missing_operand:<concepto>` (falta el dato), `missing_or_ambiguous_operand:<concepto>` (ausente o ambiguo), `quality_blocked_operand:<concepto>` (dato con alerta de calidad), `nonpositive_or_invalid_denominator`, `nonpositive_growth_base`, `nonpositive_average_stock_operand`, `inventory_outside_current_assets`.

## 4. Indicadores analíticos complementarios (`indicadores_analiticos`, versión `variantes-v1`)

No reemplazan a los oficiales. Los calcula `etl historico calcular-variantes-financieras`.

| Bloque | Campos | Regla |
|---|---|---|
| margen_bruto_alternativo | `oficial`, `estado_oficial`, `valor`, `estado`, `motivo`, `costo_usado`, `formula` | Usa el costo del estado financiero cuando el resumen falta (`resumen_ausente`) o publica 0 con estado positivo (`resumen_cero_con_estado_positivo`) |
| patrimonio_derivado | `publicado`, `valor`, `evidencia`, `formula` | activo − pasivo cuando el balance no cuadra porque el patrimonio se publicó 0 o sin signo; `evidencia` = corroborado por años adyacentes, publicado sin signo o solo igualdad contable |
| empleo_atipico | `valor`, `estado`, `clase`, `fuentes` | Más de 20 veces (o menos de 1/20) de la mediana propia; `salto_aislado` (inconsistente) o `cambio_de_nivel` |
| diferencias_resumen_estado | `concepto`, `resumen`, `estado_financiero`, `diferencia` | Resumen y estado financiero difieren en más de 1 USD |

## 5. Perfil web (`/perfil-corporativo`)

| Campo | Significado |
|---|---|
| `dominio`, `sitio_web` | Sitio oficial verificado |
| `nivel_identidad` | `identidad_juridica_confirmada`, `marca_comercial` o `evidencia_insuficiente` |
| `nivel_perfil` | `completo` (6 campos obligatorios), `rico` (3 o más de 7 elementos), `basico` (1–2), `solo_nombre`, `sin_evidencia` |
| `elementos_publicados` | Cuántos de: descripción, misión, visión, productos, servicios, logo, contacto |
| campos de texto y `fuentes` | Descripción, misión, visión, historia, valores, productos, servicios, ubicación, correo, teléfono, cada uno con la página de procedencia |
| `evidencia_descubrimiento` | Mecanismo que aceptó el dominio y fuente que lo declaró |

## 6. Agregados (`/resumen-sectorial`)

Por sector y división CIIU: `empresas`, `ventas_totales`, `con_web_verificada`, perfiles por nivel (`perfiles_completos`, `perfiles_ricos`, `perfiles_basicos`, `perfiles_sin_elementos` = solo nombre + sin evidencia) e identidad (`identidad_confirmada`, `identidad_por_marca`, `identidad_no_confirmada`).


## 7. Analítica complementaria (API 1.24)

Productos analíticos que no forman parte de las fórmulas Gold aprobadas. Describen la **cohorte del Observatorio**, no el mercado nacional. Implementación: `api/src/api/repositories/analytics.py`.

| Métrica | Fórmula | Población y denominador | Período | Restricciones y faltantes |
|---|---|---|---|---|
| Variación interanual (`variacion_<medida>`) | valor(t) / valor(t−1) − 1 | La propia empresa | Años consecutivos 2012–2025 | Solo si t−1 existe y es positivo; con años faltantes no se calcula |
| CAGR (`crecimiento_compuesto`) | (final / inicial)^(1 / años) − 1 | La propia empresa | Primer y último año con valor | Solo con inicial y final positivos y al menos un año de distancia |
| Percentil de ventas en la categoría (`percentil_ventas_sector`) | % de empresas de la categoría con ventas menores | Empresas de la misma categoría TEC/G/C/M/K con ventas reportadas ese año | Por año | Ventas no reportadas no entran |
| Participación (`participacion`, ranking) | valor de la empresa / suma de la población filtrada | Empresas del filtro (año, categoría, provincia) con la medida reportada | Año elegido | Solo medidas aditivas (ventas, activo, pasivo, patrimonio, utilidad); no es cuota de mercado nacional |
| CR4 | suma de las 4 mayores ventas / suma de ventas | Empresas de la categoría con ventas positivas | Por año | Cohorte; con cobertura baja (2012: 46 %) es una cota de la cohorte observada |
| HHI | Publicado por el Gold (`concentracion_hhi_cohorte`, panel disponible) | Igual que el Gold | 2012–2025 | Se reutiliza; no se recalcula |
| Medianas sectoriales | Mediana de indicadores oficiales calculables | Empresas de la categoría con el indicador calculado | Por año | No calculables se excluyen |
| Contratación sectorial | Conteo y suma de adjudicaciones SERCOP | Empresas de la categoría | Año de adjudicación | Montos solo de adjudicaciones con valor informado |

Endpoints: `/v1/empresas/{exp}/evolucion`, `/v1/empresas/ranking-publico` (indicador, año, categoría, provincia, paginación acotada a 100) y `/v1/empresas/sectores/{sector}/evolucion`. La serie TIC armonizada (`/v1/contexto/tic/serie`) está descrita en [el inventario de fuentes oficiales](https://github.com/alda244/observatorio-epn/blob/61393a9042f92a6d42ebc6091fe3a576b6a2d17c/docs/componente-b/implementacion/MB-37/FUENTES_OFICIALES.md).


## 8. Proyección exploratoria de indicadores TIC (API 1.26; obsoleta desde 1.37)

**Obsoleta (26-12-2026):** la vista TIC del portal usa ahora `/v1/contexto/proyecciones` (series `enesem_tic.*`, con ingenuo, deriva y lineal, MASE y diagnóstico de residuos), que duplicaba esta proyección con un método más completo. `/v1/contexto/tic/proyeccion` sigue respondiendo sin cambios, marcado `deprecated` en OpenAPI, hasta una versión mayor; el comando `proyectar-tic` se retiró. Artefacto: `plata/historico/inec/enesem_tic/proyeccion.json`, generado por `etl historico enesem-tic` (también desde el DAG `observatorio_inec_context`). Implementación: `etl/src/etl/procesamiento/tic_projection.py`.

| Campo | Significado |
|---|---|
| `observado` | Valores oficiales del total nacional, por año y cuestionario; no se modifican |
| `proyectable`, `motivo` | Si la serie admite proyección. Excluye las series con menos de 6 años, saturadas (todos los años ≥ 90 %) o con ruptura en el cambio de cuestionario (salto 2021→2022 mayor que el máximo cambio interanual dentro de un mismo cuestionario) |
| `ambito_tecnologico` | Qué mide la serie: conectividad, nube, comercio electrónico, etc. Ninguna mide IA ni ciencia de datos; la inversión en TIC no es adopción de IA |
| `metodos.ingenuo` / `metodos.lineal` | Último valor observado; recta de mínimos cuadrados sobre los años reales, acotada a [0, 1] |
| `mae`, `error_maximo`, `evaluaciones`, `errores_por_corte` | Backtest de origen móvil (al menos 4 años de entrenamiento; solo años anteriores al objetivo) a 1 y 2 años: error absoluto en proporción |
| `estimaciones` | Valores para `ultimo_anio_observado + 1` y `+ 2`; `acotada` indica que la recta salió de [0, 1] |
| `metodo_recomendado` | El de menor error a un año, excluidos los acotados (empate: ingenuo) |
| `caracter` | Siempre `exploratorio`: 9 años, 5 evaluaciones a un año y 4 a dos |


## 9. Ventas y compras del formulario 104 (SRI, API 1.27)

`/v1/contexto/ventas-sri` y el panel de Territorio. Fuente: SRI, Datasets, Ventas - Compras (diccionario DD-04-2021-V01 hasta 2024 y DD-17-2025-V01 desde 2025). Grano: año, mes, provincia, cantón y sector CIIU N1 (agregados; sin contribuyente). Unidad: USD corrientes, como texto decimal exacto.

| Campo | Definición del SRI | Observación |
|---|---|---|
| `total_ventas` | «Valor registrado de todas las operaciones gravadas» | Comparable entre años; incluye exportaciones en la práctica (identidades por fila) |
| `exportaciones` | Exportaciones de bienes y servicios | Celdas vacías en 2017 y 2018, tratadas como faltantes |
| `ventas_netas_tarifa_gravada` | Operaciones con tarifa diferente de cero (`TARIFA_12` hasta 2024, misma definición) | No comparable entre 2025 (incluye variable y 5 %) y 2026 (las excluye) |
| `ventas_netas_tarifa_0` | Operaciones con tarifa cero | — |
| `ventas_netas_tarifa_variable`, `ventas_netas_tarifa_5` | Desde 2025 | Nulas antes de 2025 (no publicadas, no cero) |
| `total_compras`, `importaciones` | Compras declaradas e importaciones | — |
| `acumulado` | Suma de los meses publicados del año frente a los mismos meses del año anterior | Variación `null` con motivo si faltan meses, la base es cero o negativa, o hay celdas vacías; `incompleta` si la fuente tiene vacíos |
| `redistribucion_csv` | Años con licencia CC BY verificada en su ficha | 2021 excluido |

«Ventas locales» (total − exportaciones) es un cálculo **provisional** que solo figura en el informe de calidad.


## 10. Contexto independiente de la cohorte y datos abiertos (API 1.28)

| Endpoint o campo | Contenido |
|---|---|
| `/v1/contexto/tic/habilidades-digitales` | MINTEL 2021: `total` y `por_tipo` con `respuestas_validas`, `si` y `proporcion` («Si» sobre respuestas válidas) para 8 indicadores; `grupos_suprimidos` (< 20); `poblacion`, `periodo` y `limites` |
| `/v1/datos-abiertos` | Catálogo local: por conjunto, `elegible`, `preparado` y `publicado` (siempre `false` sin URL externa verificada) y metadatos con distribuciones, licencia por recurso, corte y SHA-256 de origen |
| `/v1/datos-abiertos/{conjunto}/{archivo}` | Descarga local de recursos nombrados en los metadatos de conjuntos elegibles y preparados; cualquier otro archivo responde 404 (por ejemplo, el SRI de 2021) |
| SERCOP nacional (`sercop_contratacion_nacional.csv`) | `procesos`, `valor_referencial_usd`, `adjudicaciones`, `adjudicaciones_activas`, `monto_adjudicado_usd` (valor corregido), `adjudicaciones_multiproveedor`, `proveedores`, `contratos`, `monto_contratado_usd`, `contratos_atipicos` y `monto_contratado_atipico_usd` (contrato > 10 × adjudicación) por año del paquete, método y categoría |

## 11. Transformación digital fuera de las empresas (API 1.29–1.30)

| Endpoint o campo | Contenido |
|---|---|
| `/v1/contexto/tic/hogares-personas` (`indicador`, `anio`) | ENEMDU TIC (INEC). Unidad: hogares o personas según el indicador (`unidades`). Por edición, indicador y dominio (`nacional`, `area`, `sexo`, `provincia`) trae `valor` (proporción 0–1), `error_estandar`, `cv`, `ic95`, `n_muestra`, `numerador_expandido`, `denominador_expandido` y `precision` (baja si CV > 15 %). Incluye `validacion_porcentajes_oficiales`, `poblacion_publicada_distinta` y `serie_historica_publicada` (2014–2020, valores del INEC no reproducidos) |
| `/v1/contexto/tic/ciudades-inteligentes` (`anio`) | NMCIS (MINTEL). Unidad: GAD municipal. Por edición: `gad_publicados`, `gad_con_respuesta` y `tasa_respuesta`, más `por_pregunta` (`codigo`, `nivel` 1–5, `dimension`, `gad_si`, `gad_no`, `gad_sin_respuesta`, `proporcion_si` = sí / (sí + no)), `por_nivel`, `por_dimension`, `por_provincia` e `internet_hogares` (mediana cantonal; `excluido` con motivo en 2020). También `internet_cantones` (2022–2025), `rupturas_internet` y `contraste_enemdu` |
| `/v1/contexto/economia-digital` | Catastros del SRI. `prestadores_servicios_digitales`: `entradas`, `prestadores_distintos` (nombres normalizados), `por_categoria` (clasificación propia; reglas en `clasificacion`), registrados y domiciliados. `mercados_en_linea` y `agregadores_de_pago`: `sociedades`, `por_anio_de_inicio`, `registro` (RUC de sociedad, razón social, desde) y `ruc_repetidos_con_otra_razon_social`. No mide ventas |
| `/v1/contexto/innovacion/patentes` | SENADI. Por año: `solicitudes`, `residentes` (titular de Ecuador), `no_residentes`, `meses`, `completo`, `por_modalidad`, `residentes_por_modalidad`, `por_sector` (normalizado) y `paises_principales`. Cuenta solicitudes, no concesiones |
| `catalogo.json` → `conteo` | `productos`, `recursos`, `operaciones` e `instituciones` de los conjuntos elegibles y preparados, con su detalle y el mínimo requerido (6) |
| `verificar-publicacion` (salida) | Por conjunto: `recursos`, `fallos` (HTTP o SHA-256) y `verificado`. Globales: `url_externa_https`, `publicados_verificables` (0 si la URL es local) y `cumple_minimo_de_seis` |
| SERCOP nacional → `diagnostico_atipicos` | Por paquete: `contratos`, `monto_usd`, `razon_cercana_a_potencia_de_diez`, `razon_entera`, `mayor_monto_sobre_valor_referencial` y `principales` (cinco por `ocid`). Describe sin corregir |
| `/v1/calidad` → `fuentes_contexto` | Una fila por fuente de contexto: `fuente`, `unidad`, `cobertura`, `validacion` y `alertas` |

## 12. Analítica tecnológica y gobierno digital (API 1.31–1.32)

| Endpoint o campo | Contenido |
|---|---|
| `/v1/contexto/contratacion-tecnologica` | Por año: `procesos`, `procesos_tecnologicos` (mayoría de ítems con CPC tecnológico), `participacion_procesos`, `monto_adjudicado_usd`, `monto_contratado_sin_atipicos_usd`, `participacion_10_mayores`, `contratos_atipicos`, `atipicos_por_cantidad`, `por_grupo` (hardware, telecomunicaciones, software y servicios de TI, datos), `subcategorias` (IA, analítica, ciberseguridad, nube, gobierno digital; indicativas), `componentes_tecnologicos`, `candidatos_solo_texto`. También `por_categoria`, `entidades_principales`, `ejemplos_por_subcategoria` (ocid y objeto), `metodo` (tabla CPC y patrones), `verificacion_atipicos` y `muestra_validacion` (sin etiquetar) |
| `/v1/empresas/ecosistema-tecnologico` | Cohorte TEC (CIIU J61, J62, J63, J582). `serie` anual: `empresas_con_ventas`, `ventas_totales_usd`, `mediana_ventas_positivas_usd`, `cr4`, `hhi`, `empleo_declarado`, `empleo_depurado`, `empleo_atipico_excluido`, medianas de margen neto, ROA y crecimiento de ventas, y denominadores REEM sección J (`reem_j_*`, `cobertura_ventas_reem_j`, cota inferior). Además `subsectores`, `provincias`, `ranking_ventas`, `comparacion_cohorte_2024` y `contratacion_tecnologica` (participación por RUC) |
| `/v1/contexto/tic/hogares-personas` → `especialistas_tic` | Por edición: proporción de especialistas TIC entre las personas ocupadas (núcleo y amplia, CIUO-08) y de mujeres entre ellos, con error estándar, IC 95 %, CV y precisión |
| `/v1/contexto/proyecciones` | Por serie: `observado`, `modelos` (por modelo y horizonte: `evaluaciones`, `mae`, `rmse`, `mase`, `mape` en mensuales), `recomendado`, `motivo_recomendacion`, `pronostico` (`valor`, `intervalo_80` o null) e `intervalos`. `no_proyectadas` lista indicador y motivo |
| `/v1/contexto/gobierno-digital` | Instantánea de gob.ec: `nacional` y `por_tipo_institucion` (`tramites`, `con_enlace_en_linea`, `completos_en_linea`, `con_costo`, `mediana_requisitos`, `atencion_24_horas`), `instituciones`, `instituciones_con_mas_tramites`, `ultima_modificacion_por_anio`, `cambios_desde_la_instantanea_anterior` y `gad_municipales` (cantón, trámites, enlace en línea) |
| `/v1/calidad` → `controles_independientes` | `control`, `anio`, `valor_a`, `valor_b`, `diferencia_relativa`: SERCOP CSV frente a JSON y ventas REEM frente al formulario 104 |

## 13. IA, talento, índices, inteligencia empresarial, innovación y hallazgos (API 1.33–1.38)

| Endpoint o campo | Contenido |
|---|---|
| `/v1/contexto/inteligencia-artificial` | `dimensiones` separadas, sin combinarse: `conocimiento` (MINTEL 2021, sin ponderadores), `investigacion` (OpenAlex: `serie` anual con `ia_estricta`, subcampo 1702, e `ia_amplia`, concepto, por cada mil trabajos; `instituciones`, `temas`, `acceso_abierto`, `colaboracion_internacional`), `inversion_publica` (SERCOP por `tipo`: `solucion_ia`, `infraestructura_para_ia`, `base_cientifica_con_ia`, `paquete_con_ia`, `biometria_reconocimiento_facial`, `mencion_incidental`) y `adopcion` (`disponible: false`: sin medición oficial) |
| `/v1/contexto/tic/hogares-personas` → `talento_tic` | Especialistas TIC frente al resto de ocupados (ENEMDU, diseño con estratos y UPM). `indicadores`: `ingreso_laboral_medio`, `educacion_superior`, `sector_informal`, `menores_de_35` y `mujeres`; por edición, además, `mediana_ingreso_laboral` (ponderada) y `brecha_salarial_genero`. Cada estimación lleva `error_estandar`, `ic95`, `cv`, `n_muestra` y `publicacion`: no publicable con n < 30 o CV > 0,30; referencial con CV entre 0,15 y 0,30. Brechas con `z` y `diferencia_significativa_95` |
| `/v1/contexto/contratacion-tecnologica` → `estructura_de_mercado` | Por año: `un_solo_oferente`, `mediana_oferentes`, `hhi_proveedores`, `participacion_10_mayores_proveedores`, `hhi_compradores` y `por_modalidad`; también `por_provincia_del_comprador` y `proveedores_principales` (solo sociedades) |
| `/v1/contexto/indices-digitales` | Índices exploratorios por población comparable: empresas por sector (ENESEM) y hogares por provincia (ENEMDU). `unidades`: `puntaje`, `rango`, `por_dimension`, `rangos_por_esquema` y `banda_de_rango_90` (1.000 ponderaciones de Dirichlet). Además `correlacion_de_rangos`, `varianza_primer_componente` y `no_construido` (sin índice nacional) |
| `/v1/contexto/proyecciones` → `diagnostico_residuos` | Con 10 o más residuos: `sesgo_relativo`, `autocorrelacion_lag1`, `ljung_box` (estadístico, p) y `estabilidad` (MAE de la segunda mitad sobre la primera) |
| `/v1/datos-abiertos` → `historial` | Por fecha: `altas`, `bajas`, `modificados` y `huellas` (SHA-256 de los recursos de cada conjunto) |
| `/v1/empresas/inteligencia-empresarial` | `permanencia` (rankings SCVS completos, salidas medidas desde 2018): `salidas_anuales`, `por_anio_inicial` (presentes en t+1, t+3, t+5 y en 2025) y `curva_desde_la_entrada`. `brecha_de_seleccion`: cohorte frente a todas las sociedades del sector en cada año (`mediana_ventas_usd`, `mediana_margen_resultado`, que usa el resultado del ejercicio, y `proporcion_con_perdidas`). `crecimiento`: TCAC en panel balanceado y no balanceado y `efecto_composicion`. `alto_crecimiento` (Eurostat–OCDE: ≥10 empleados y >10 % anual en 3 años, por empleo y por ventas). `distribuciones` (cuartiles por categoría y año). `patrimonio_negativo`. `tamano_por_ventas` (COPCI art. 106). `exposicion_contratacion_publica` (adjudicado / ventas del mismo año). `calidad_utilidad_neta` y `limites`. Grupos con menos de 10 empresas: `null` |
| `/v1/empresas/{expediente}/ficha-ampliada` → `comparacion_sectorial` | Además de los cuartiles del sector y la mediana de la división: `tamano_por_ventas` y `empresas_pares`, `p25_pares`, `mediana_pares` y `p75_pares` (misma división CIIU y tamaño por ventas en el mismo ejercicio; incluye a la empresa). Añade `ventas_por_empleado` |
| `/v1/contexto/innovacion/actividades` | Encuesta ACTI 2012–2014 (INEC–SENESCYT), tal como los tabulados. `tablas`: `gasto_acti`, `gasto_acti_pib`, `gasto_id_empresas`, `actividades_de_innovacion`, `apoyo_publico`, `tipo_de_innovacion` e `innovadoras_producto_o_proceso`. Cada una con `titulo`, `encabezado` y `filas` (`categoria`, `valores`; porcentajes como proporción). Las celdas por sector son porcentajes del total de empresas, no tasas sectoriales |
| `/v1/hallazgos` | `hallazgos`: `id`, `tema`, `cifra`, `texto`, `advertencia`, `fuente` y `vista` del portal, calculados por `etl historico hallazgos` desde los artefactos. `omitidos`: los que no se calcularon por falta de un artefacto |
| `ejecuciones/vigilancia/remota.json` (no publicado) | Por fuente: `modo` (`automatica`, `deteccion_automatica_descarga_manual` o `manual`), `edicion_nueva`, `recursos_no_registrados`, `registrado_en_bronce` y `error` (solo el tipo) |

## 14. Perfiles ampliados, documentos, presencia tecnológica, comercio exterior y catálogo (API 1.39)

| Endpoint o campo | Contenido |
|---|---|
| `/v1/empresas` (filtros nuevos) | `con_sitio` (sitio verificado: sí o no), `tecnologia` (categoría de evidencia tecnológica), `nivel_identidad` (`identidad_juridica_confirmada`, `marca_comercial`, `evidencia_insuficiente`) y `ciudad`. Todos son opcionales |
| `ficha-ampliada` → `atributos_web` | Solo con sitio verificado. Contiene `redes_sociales` (red → `url`, enlazada desde el sitio); `certificaciones` (`valor`, `fuente`, `evidencia`: solo las que la empresa dice tener, no las que asesora o audita); `fundacion` (`anio`, `fuente`, `evidencia`: JSON-LD `foundingDate` o frase con el nombre de la empresa o en primera persona); `cobertura_provincias`; `tecnologias` (`categoria`, `nivel`, `confianza`, `evidencia`, `fuente`); `paginas_analizadas`, `version` y `extraido_en` |
| `ficha-ampliada` → `documentos_publicos` | PDF enlazados desde el sitio verificado. Por documento: `tipo` (estados financieros, auditoría, memoria o informe anual, sostenibilidad, prospecto o valores, gobierno corporativo, certificación, catálogo, ficha técnica, legal), `titulo`, `url`, `sha256`, `paginas`, `anio_probable`, `requiere_ocr`, `identidad_en_documento` (`ruc` o `razon_social`) y `hechos` (`tipo`, `valor`, `pagina`, `evidencia`). El archivo no se almacena |
| `/v1/empresas/cobertura-web` | Por sector y total. Estado del descubrimiento: `verificadas`, `ambiguas`, `pendientes_revision`, `restringidas`, `sin_dominio`. Motivos: `sitio_no_responde`, `candidato_sin_identidad_fuerte`. Campos presentes entre los verificados: `con_logo`, `con_descripcion`, `con_mision`, `con_productos_o_servicios`, `con_correo`, `con_redes`, `con_certificaciones`, `con_fundacion`, `con_evidencia_tecnologica`, `con_documentos` |
| `/v1/empresas/presencia-tecnologica` | Por sector y categoría: `base_sitios_verificados`, conteos y proporciones de `ofrece`, `declara_usar` y `menciona`. Incluye además `poblacion` y `con_alguna_evidencia`. Es experimental y no equivale a adopción comprobada |
| `/v1/contexto/comercio-exterior` | SENAE, régimen general, procesado en flujo: `anual` (`fob_total_usd`, `fob_tic_usd`, `participacion_tic`), `tic_por_anio_y_categoria`, `tic_por_mes`, `principales_origenes_tic`, `capitulos_por_anio`, `bienes_tic` (partidas) y `recibos` (URL, bytes, SHA-256 y filas de cada CSV). `regimen_simplificado` trae lo mismo para los envíos por courier |
| `/v1/datos-abiertos/{conjunto}/{archivo}` | Sirve además los archivos `.parquet` y `.json` listados en `metadatos.formatos` (con `deriva_de`, `sha256` y `filas`) |
| `/v1/datos-abiertos/{conjunto}/{archivo}/vista` | Primeras `filas` (de 1 a 100) de un CSV autorizado: `columnas` y `filas` |
| `/v1/calidad` → `inventario` | Contiene: `bronce_por_fuente` (archivos y bytes según el manifiesto), `plata_por_carpeta`, `postgresql` (tamaño, filas por tabla, registros por fuente y año, perfiles por estado, medidas Gold por año), `datos_abiertos` y `disco` |
| `registro_empresa_fuente` (`fuente = documento_web`) | Clave: SHA-256 de expediente y URL. `archivo_origen` es la URL; `archivo_sha256`, el SHA-256 del PDF; `periodo`, el año probable. Licencia declarada: «publicado por la empresa» |
