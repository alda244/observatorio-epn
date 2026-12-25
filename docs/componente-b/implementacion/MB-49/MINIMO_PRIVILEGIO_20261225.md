# Mínimo privilegio, secretos y revisión del API (25-12-2026)

Estado: **propuesta validada en transacción revertida; no aplicada**. No se cambió ninguna credencial, rol, permiso ni secreto activo.

## 1. Situación actual

- Los servicios `api`, `etl`, `airflow` y dbt se conectan como `postgres` (superusuario). AGENTS.md lo permite para el desarrollo académico local.
- Solo dos roles tienen login: `postgres` y `rol_asistente`. Los demás roles `rol_*` existen sin login.
- `rol_asistente` (Componente A) no puede leer ninguna tabla de B, tal como fija ADR 0002: consume los datos solo por el API.
- La base permite `CONNECT` a `PUBLIC`.

Privilegios actuales por rol, medidos con `has_table_privilege` sobre los esquemas `public` y `airflow`:

| Rol | Objetos con SELECT | Objetos con escritura | Esquemas | Uso previsto |
|---|---|---|---|---|
| `rol_api` | 10 | 0 | public | API pública |
| `rol_api_privado` / `rol_serving_private` | 33 | 0 | public | API privada |
| `rol_datos` | 72 | 66 | public (con CREATE) | ETL |
| `rol_dbt` | 51 | 24 | public | dbt (dueño de las vistas Gold) |
| `rol_release` | 52 | 4 | public | Activación de releases |
| `rol_control`, `rol_staging` | 1 | 1 / 0 | public | Control y staging |
| `rol_airflow` | 60 | 60 | airflow | Metadatos de Airflow |
| `rol_asistente` | 0 | 0 | — | Componente A (solo por API) |

## 2. Hallazgo

El API público creció más allá de lo que concede `rol_api`. Con `API_DB_ROLE=rol_api` (un `SET LOCAL ROLE` por lectura, añadido en `api/db.py`), 11 de 12 endpoints públicos fallan con `InsufficientPrivilege` (SQLSTATE 42501). `rol_serving_private` tampoco alcanza: falla en 9. Si hoy se conectara el API con `rol_api`, el portal dejaría de funcionar.

## 3. Propuesta y prueba

`infra/postgres/least_privilege_proposal.sql` (no se ejecuta en la inicialización):

- `GRANT SELECT` a `rol_api` sobre exactamente 9 objetos, obtenidos de forma empírica: se ejecutaron todos los endpoints públicos agregando solo los objetos denegados hasta que todos respondieron 200. Son `v_ficha_empresa`, `perfil_empresa`, `v_gold_release`, `v_gold_empresa`, `v_gold_medida_conciliada`, `v_gold_indicador`, `v_gold_indicador_categoria`, `v_gold_agregado_cohorte` y `registro_empresa_fuente`.
- **RLS en `registro_empresa_fuente`.** La tabla guarda también el directorio SCVS con contactos (canal privado). `rol_api` solo ve SRI y SERCOP. `rol_dbt`, dueño de las vistas Gold, conserva la lectura completa.
- `REVOKE CONNECT ... FROM PUBLIC`, y se concede solo a los roles con login.

Prueba reproducible (opt-in), con todo revertido al final:

```bash
LEAST_PRIVILEGE_PROBE=1 uv run --no-sync pytest -q api/tests/test_least_privilege.py
```

La prueba aplica la propuesta dentro de una transacción, ejecuta el API en proceso con un savepoint y `SET LOCAL ROLE rol_api` por lectura, y verifica:

- los 13 endpoints públicos responden 200;
- `rol_api` ve 0 filas SCVS y más de 0 filas SRI;
- `rol_dbt` sigue viendo las filas SCVS;
- `rol_api` no puede escribir en `perfil_empresa`.

Resultado: **aprobada** en tres ejecuciones consecutivas, de unos 5 s cada una. Las dos primeras ejecuciones, previas a esas tres, excedieron 60 s en cuatro endpoints (`QueryCanceled`), probablemente por caché fría. Antes de aplicar la propuesta conviene repetir la prueba en frío. Después de cada ejecución se comprobó en la base: RLS desactivada, 0 políticas y sin grants nuevos.

Propuesta para los demás consumidores (no probada con endpoints porque no son consultas HTTP):

| Consumidor | Rol propuesto | Alcance |
|---|---|---|
| API pública | usuario con login miembro de `rol_api` | Los 9 objetos anteriores, con RLS |
| API privada | miembro de `rol_api_privado` | Sus 33 objetos actuales, sin escritura |
| ETL | miembro de `rol_datos` | Escritura en `public`; sin acceso a `airflow` |
| dbt | miembro de `rol_dbt` | Dueño de las vistas Gold |
| Airflow | miembro de `rol_airflow` | Solo el esquema `airflow` |
| Componente A | `rol_asistente` | Sin tablas de B; solo el API (ADR 0002) |
| CKAN futuro | rol nuevo de solo lectura | Lee del API, no de la base (pendiente de ADR 0009) |

Aplicarla requiere crear credenciales nuevas con login. Eso es una decisión de despliegue y no se ejecutó.

## 4. Secretos

`uv run python infra/scripts/prepare_environment.py --plan` genera un plan de solo lectura. No imprime valores, solo una huella truncada, y para cada secreto indica si figura en el historial de los archivos de entorno, sus consumidores, el orden, la verificación y la recuperación.

Resultado del 25-12-2026: `API_CURSOR_SECRET`, `API_PRIVATE_TOKEN`, `AIRFLOW_JWT_SECRET`, `AIRFLOW_WEB_PASSWORD` y `POSTGRES_PASSWORD` están publicados; la clave Fernet no.

`API_CURSOR_SECRET` en uso es un prefijo de un valor publicado. Por eso la detección considera expuesto un valor contenido dentro de una asignación publicada y no exige que coincida completo.

La rotación **no se ejecutó**: el usuario decidió mantener los secretos mientras el trabajo sea solo local. El procedimiento está en `GUIA_OPERATIVA_B.md` §14.

## 5. Revisión del API

| Control | Estado |
|---|---|
| Validación de parámetros | Tipos, patrones y enumeraciones con FastAPI y Pydantic. `indicador=drop_table`, sector `XX` y expediente no numérico devuelven 400 con un problema RFC 7807 |
| Paginación | `limit` ≤ 100 en el directorio y el ranking; `offset` ≤ 20.000 en el ranking. El directorio no acota `offset` (riesgo bajo: la cohorte es de 14.080) |
| Inyección | Todas las consultas usan parámetros enlazados; `nombre=' OR 1=1--` devuelve 0 filas |
| Endpoints privados | 401 sin token y con token incorrecto (Bearer) |
| Errores | 503 genérico sin detalle de SQL. Desde hoy se registran solo la ruta, la clase del error y el SQLSTATE |
| CORS | No se habilita: el portal se sirve desde el mismo origen |
| Cabeceras | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` y `X-Frame-Options: DENY` en todas las respuestas; CSP en `/portal` (comprobada en Chrome sin violaciones; carga logos externos y genera el CSV) |
| Datos restringidos | El directorio SCVS y sus contactos solo salen por el canal privado. El CSV del portal exporta solo datos del API público |
| Registros | Los tokens viajan en la cabecera y no aparecen en las URL registradas |
