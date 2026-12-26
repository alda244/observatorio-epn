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

Resultado: **aprobada** en tres ejecuciones consecutivas, de unos 5 s cada una. Las dos primeras ejecuciones, previas a esas tres, excedieron 60 s en cuatro endpoints (`QueryCanceled`). *(Actualización: la hipótesis de caché fría no se comprobó; ver §6.)* Antes de aplicar la propuesta conviene repetir la prueba en frío. Después de cada ejecución se comprobó en la base: RLS desactivada, 0 políticas y sin grants nuevos.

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


## 6. Revalidación estricta (25-12-2026, tarde)

Prueba: `LEAST_PRIVILEGE_PROBE=1 LEAST_PRIVILEGE_REPORT=<json> uv run --no-sync pytest -q api/tests/test_least_privilege.py`. Evidencia: `MINIMO_PRIVILEGIO_PRUEBA_20261225.json`. Resultado: **aprobada**, 14 endpoints públicos con 200.

| Garantía | Cómo se comprueba | Resultado |
|---|---|---|
| Una sola conexión | `pg_backend_pid()` en cada lectura y un listener `checkout` en el pool del API | PID único 92233; 0 conexiones del pool. Las rutas que usan su propio engine (releases privadas) no participan: son privadas y responden 401 antes de consultar |
| El rollback cubre todo | Fotografía antes y después en otra sesión: RLS, políticas en `public`, objetos con SELECT para `rol_api` y CONNECT de PUBLIC | `[false, 0, 10, true]` antes y después |
| Rol efectivo | `current_user`, `rolsuper`, `rolbypassrls`, propiedad de la tabla y `row_security_active` | `rol_api`; sin superusuario; sin BYPASSRLS; no es dueño; RLS activa |
| Cachés | Todas las `lru_cache` y la caché de frescura se vacían antes, así que se calculan con `rol_api` | Sí |
| Denegación | Vistas privadas (`v_gold_medida_observada`, `v_gold_observacion_fuente`, `v_bce_pib_anual`): `permission denied`; filas SCVS: 0; inserción: denegada; `/v1/privado/...` (descarga CSV, registros SCVS, ficha privada, catálogo Gold) sin token: 401 | Cumple |

Limitación: la sesión es de `postgres` con `SET LOCAL ROLE`. La prueba acredita los privilegios del rol, pero no el comportamiento de un usuario con login propio, porque una sesión de superusuario podría ejecutar `RESET ROLE`. Eso se acredita al crear la credencial (decisión de despliegue).

Latencia dentro de la prueba, con cachés vacías y luego llenas (ms): evolución sectorial 2.401 → 6; evolución de empresa 460 → 7; ficha ampliada 411 → 26; ranking 172 → 164; resumen territorial 115 → 96; el resto ≤ 83.

### Los cuatro tiempos de espera iniciales

Lo comprobado:
1. Con el código de la versión en que ocurrieron (`f56f8c9`, en un worktree temporal), 3 ejecuciones aprobaron en unos 4,5 s, sin esperas por bloqueo ni consultas de más de 2 s (muestreo de `pg_stat_activity` cada segundo).
2. Con carga concurrente sobre el API de Docker (8 y 16 lectores), la prueba aprobó 2 de 2. El muestreo mostró lo contrario: las consultas del API de Docker esperaron un bloqueo de relación (`Lock/relation`) mientras duró la transacción de prueba, porque `ENABLE ROW LEVEL SECURITY` toma `ACCESS EXCLUSIVE`. Con 16 lectores, el p99 de esa carga subió a unos 3 s, sin errores. Registro: `BLOQUEOS_DURANTE_LA_PRUEBA_20261225.log`.
3. `v_ficha_empresa`, común a los cuatro endpoints, pertenece a `postgres` y no es `security_invoker`, así que la RLS no se le aplica.

Conclusión: **causa no determinada y no reproducida**. La caché fría no se pudo probar (vaciar la caché del sistema operativo requiere privilegios del equipo). La contención por bloqueos con otra sesión es posible, pero no se observó en la dirección necesaria. Medida tomada: la propuesta fija `SET LOCAL lock_timeout = '5s'` y advierte que se aplique sin tráfico; la prueba no debe ejecutarse con usuarios conectados.

## 7. Contrato consumido por A

`contracts/README.md` (compartido, sin cambios) lista `GET /empresas`, `GET /empresas/{expediente}`, `GET /empresas/{expediente}/documentos` y `GET /indicadores`. El `openapi.yaml` compartido sigue sin redactar.

En `rag/src/rag/cliente_b`, A lee una exportación CSV (`piloto_500.csv`, ausente en este equipo) con la «forma prevista» de `GET /empresas`; `ClienteBHttp` todavía no existe.

| Verificación | Tipo | Resultado |
|---|---|---|
| `api/tests/test_consumer_contract.py::test_openapi_exposes_the_fields_component_a_uses` | Contrato, sin red | Listado y detalle exponen expediente, nombre, ciudad, ciiu, provincia, grupo y ventas. No exponen en el listado activo, patrimonio, utilidad neta, ingreso total, `alerta_empleados` ni `en_top50_tec`, que A trata como opcionales |
| `test_live_api_answers_component_a_examples` (`CONSUMER_LIVE=1`) | API local en vivo con preguntas reales de A (P21–P24) | Aprobada: Ambato J 81, Cuenca J62 154, Loja J61 30, Quito G4711 41 empresas |
| Integración en vivo A→B | — | **No ejecutable**: A no tiene cliente HTTP. `documentos` e `indicadores` no tienen ruta equivalente en `/v1` (existe `/v1/datasets/{dataset}/indicadores`); requiere acordar el contrato (A y B) |

## 8. Comprobación de despliegue EPN

`uv run --no-sync python infra/scripts/check_deployment.py --base-url <url> --version 1.26.0` hace solo solicitudes GET y comprueba contrato, portal con CSP, cabeceras, 9 endpoints públicos, licencia en los datos TIC, 401 de rutas privadas y HTTPS. En local: 14 de 15; solo falla HTTPS, como corresponde. Evidencia: `COMPROBACION_DESPLIEGUE_LOCAL_20261225.json`.

Para ejecutarla en la EPN falta:
- servidor y dominio asignados por la EPN, con certificado TLS;
- autorización de despliegue;
- credenciales nuevas con login aplicando la propuesta de mínimo privilegio;
- rotación de los secretos publicados.

**Riesgo urgente pendiente de autorización:** cinco secretos en uso figuran en el historial publicado del repositorio (`prepare_environment.py --plan`). No se enumeran sus valores.

## 9. Operar sin el superusuario postgres (26-12-2026)

**Situación verificada.** El ETL, dbt y Airflow se conectan como `postgres`.
- Los roles dueños sin login ya existen: `rol_datos` posee 80 relaciones de `public`, `rol_dbt` las vistas Gold y `rol_airflow` las 230 tablas de Airflow.
- Solo 9 objetos de B siguen perteneciendo a `postgres`: 4 tablas (`bce_pib_nominal`, `perfil_empresa`, `registro_empresa_fuente`, `seccion_ciiu`) y 5 vistas (`empresa`, `publication_active`, `publication_gold_activation`, `v_empresa_referencia`, `v_ficha_empresa`). También el esquema `airflow`.
- El código de B no usa funciones reservadas al superusuario: no aparecen `pg_terminate_backend`, `ALTER SYSTEM`, `COPY FROM PROGRAM` ni `CREATE EXTENSION`.

**Propuesta (no aplicada).** Está en `infra/postgres/superuser_independence_proposal.sql`:
- cambiar los 9 dueños a `rol_datos`;
- dar `CREATE` en `public` a `rol_datos` y `rol_dbt`;
- pasar el esquema `airflow` a `rol_airflow`;
- crear usuarios con login (`etl_app`, `airflow_app` y el usuario del API, miembro de `rol_api`), con credenciales nuevas que crea el responsable y que no figuran en el repositorio.

**Validación.** `SUPERUSER_PROBE=1 pytest etl/tests/test_superuser_independence.py` dio 2 aprobadas el 26-12. En una transacción revertida:
1. aplica la propuesta;
2. asume un rol sin superusuario, miembro de los roles dueños;
3. comprueba que puede actuar como dueño de todo `public`, crear y alterar tablas y vistas, escribir en las tablas del ETL y de Alembic, y leer Gold y la ficha pública;
4. como `rol_airflow`, crea tablas en su esquema y lee los DAGs;
5. tras revertir, confirma que los dueños siguen siendo los mismos y que no quedan roles de prueba.

**Para aplicarla hace falta autorización:**
- una ventana sin tráfico, porque `ALTER ... OWNER` toma bloqueos breves;
- crear las credenciales nuevas en `.env`;
- cambiar `POSTGRES_USUARIO` del ETL y de Airflow.
