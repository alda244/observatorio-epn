# Rendimiento del API y del portal (25-12-2026)

Equipo local: 16 núcleos, 30 GiB de RAM, PostgreSQL 16 en Docker. Procedimiento reproducible:

```bash
uv run --no-sync python infra/scripts/measure_api_performance.py --frio --destino <salida.json>
```

El script toma 30 empresas, 6 de cada sector (TEC, G, C, M, K), muestreadas entre las 100 de mayor venta de cada uno. Arma una carga mixta de 240 solicitudes sobre los 12 endpoints públicos que usa el portal y la repite con 4, 8 y 16 lectores concurrentes. Con `--frio` reinicia el contenedor `api` (vacía sus cachés en memoria, no la de PostgreSQL) y mide la primera y la segunda solicitud de cada endpoint. Muestrea CPU y memoria con `docker stats`. Un 404 de `perfil-corporativo` es la respuesta esperada para una empresa sin sitio verificado y no cuenta como error: hubo 21 en las 30 empresas. Evidencia: `MB-21/evidencias/RENDIMIENTO_API_20261225_B.json`.

## Resultados

| Lectores | Solicitudes/s | Mediana | p95 | p99 | Máximo | Errores | CPU db (máx.) | CPU api (máx.) |
|---|---|---|---|---|---|---|---|---|
| 4 (incluye calentamiento) | 48,8 | 18 ms | 299 ms | 1.384 ms | 1.566 ms | 0 | 839 % | 44 % |
| 8 | 176,5 | 32 ms | 124 ms | 157 ms | 178 ms | 0 | 148 % | 31 % |
| 16 | 175,3 | 72 ms | 192 ms | 207 ms | 218 ms | 0 | 168 % | 37 % |

- El rendimiento se satura en unas 176 solicitudes/s: con 16 lectores sube la latencia, no el caudal.
- Memoria: api 89–93 MiB; db 280–360 MiB.
- Medición anterior (carga más liviana, sin los endpoints analíticos): 168,6 solicitudes/s y p99 de 133 ms con 8 lectores.
- El p99 de 1,4 s con 4 lectores corresponde al calentamiento: la primera ficha de cada sector y división CIIU calcula su distribución de pares (unos 0,4 s), y en ese momento el precalentamiento en segundo plano compite por la base.

En caliente, con 8 lectores, la mediana por endpoint va de 10 ms (`perfil-corporativo`) a 124 ms (`resumen-territorial`). `ficha-ampliada` tiene una mediana de 56 ms.

Primera solicitud tras reiniciar el API frente a la segunda:

| Endpoint | Frío | Caliente |
|---|---|---|
| `sectores/{s}/evolucion` | 2.602 ms (sin precalentamiento: 4.173 ms) | 4 ms |
| `ficha-ampliada` | 371 ms | 18 ms |
| `evolucion` de empresa | 7 ms (sin precalentamiento: 1.107 ms) | 7 ms |
| `estado-datos` | 212 ms | 3 ms (caché de 60 s) |
| Resto | ≤ 110 ms | ≤ 110 ms |

## Cambios de esta sesión

- **Precalentamiento.** Al arrancar, un hilo en segundo plano llena las cachés de la versión Gold activa: distribución de ventas por sector y evolución de los cinco sectores. La evolución sectorial queda en unos 50 ms unos 25 s después del arranque. Se desactiva con `API_WARM_CACHE=0`.
- **`estado-datos`.** El corte del directorio se leía como `max(corte_directorio)` de `v_ficha_empresa`, y la vista calculaba el `LATERAL` de SRI para 14.080 empresas (112 ms, según EXPLAIN ANALYZE). Ahora se lee de `registro_empresa_fuente` (`fuente='scvs'`, mismo valor 2026-12-16) y el resultado se guarda 60 s. En caliente baja de 105 ms a 3 ms.
- Ya existentes: índices 0036 (`actualizado_en`) y 0037 (cubriente parcial por concepto, que llevó el CR4 de un recorrido secuencial de 2 GB a 0,44 s), y cachés por versión Gold.

## Invalidación de cachés

Las cachés pesadas (`_sales_distribution`, `_sector_evolution`, `_peer_distribution`) usan como clave la `release_key` activa. Al activar otra versión Gold, la clave cambia y la versión anterior sale de la caché por tamaño: no hace falta reiniciar. Los artefactos (TIC, calidad, variantes) se cachean por fecha de modificación del archivo. `estado-datos` caduca a los 60 s.

## N+1 y consultas por solicitud

- `ficha-ampliada` hace un número fijo de consultas (base, sucursales, contratación, cifras, indicadores, procedencia y comparación desde la caché), sin consultas por fila.
- El ranking es una sola consulta con funciones de ventana.
- En el portal, la comparación pide la ficha de cada empresa comparada (máximo 4) y la reutiliza desde la caché del navegador.

## Portal (Chrome, en caliente)

| Vista | Listo |
|---|---|
| HTML (DOMContentLoaded) | 109 ms |
| Empresas: directorio y KPIs | unos 190 ms desde el inicio de la navegación |
| Rankings | 103 ms |
| Sectores (6 gráficos) | 21 ms |
| Territorio | 123 ms |
| TIC (cuadros y serie) | 60 ms |
| Calidad | 24 ms |
| Fuentes | 20 ms |
| Ficha: resumen | 365 ms |

## Recursos

| Recurso | Uso |
|---|---|
| Base `observatorio_local` | 18 GB |
| Datos `ETL_DATOS_DIR` | 13 GB |
| Disco del equipo | 95 % ocupado, 14 GB libres |

El disco es el recurso crítico: una nueva materialización Gold o una descarga grande requiere comprobar antes el espacio, como ya exigen los DAGs.


## Actualización del 26-12-2026

Medición repetida con `measure_api_performance.py --frio` (`RENDIMIENTO_20261226.json`; 240 solicitudes por nivel, 0 errores):

| Lectores | Sol./s | Mediana | p95 | p99 |
|---:|---:|---:|---:|---:|
| 4 | 68,2 | 10 ms | 308 ms | 1.423 ms |
| 8 | 187,7 | 34 ms | 96 ms | 117 ms |
| 16 | 195,8 | 69 ms | 126 ms | 153 ms |

- **Con 4 lectores** el p99 refleja el arranque en frío: la primera evolución sectorial tarda 2,6 s.
- **Con 8 lectores** mejora frente al 25-12 (176,5 sol./s, p99 157 ms).
- **Barrido de los 23 endpoints GET** sin parámetros obligatorios: ninguno supera 200 ms en caliente.
- **Consulta más costosa:** `/v1/empresas/resumen-territorial`, con 120 ms en cada llamada. Ahora reutiliza el resultado 60 s, igual que el resumen sectorial, y baja a 2 ms en caliente.
- **Endpoints de contexto TIC:** 12–16 ms, con respuestas de 146–310 KB.
- **Pruebas dbt de Gold:** tardan unos 4 minutos porque recorren 5,2 millones de medidas. No están en el camino del API. Optimizarlas requeriría índices o materializaciones persistentes, que no se aplicaron.
- **Disco:** 15 GB libres (95 %). Los artefactos nuevos de Plata ocupan menos de 1 MB y los recursos abiertos 56 MB en total.
