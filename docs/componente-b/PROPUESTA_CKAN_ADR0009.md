# Propuesta técnica para ADR0009: catálogo CKAN y plataforma propia

| Campo | Valor |
| --- | --- |
| Estado | Propuesta definitiva de B, pendiente de revisión conjunta A/B |
| Fecha | 2026-12-24 (sustituye la versión del 2026-12-14) |
| Autor | Componente B (Eduardo Muzo) |
| Relacionado | `portal-datos/README.md`, `docs/adr/0002-postgresql-esquemas-roles.md`, `etl/src/etl/publicacion/ckan.py`, MB-13 a MB-16 |

Este documento **no es el ADR0009**: es la base para redactarlo y aprobarlo entre A y B. No se crea ni modifica nada en `docs/adr/`, que es compartida. No se desplegó ningún servicio de CKAN.

## 1. Decisión propuesta

CKAN es el **catálogo de descubrimiento** de los productos del Observatorio; FastAPI es la **única fuente de datos vivos** y PostgreSQL la **única base**. CKAN guarda metadatos y enlaces, nunca una copia de los datos analíticos (sin DataStore ni FileStore para datos de B).

| Pieza | Responsabilidad | No hace |
|---|---|---|
| PostgreSQL `observatorio_local` | Datos de B en `public`, Airflow en `airflow`, metadatos de CKAN en un esquema `ckan` con rol `rol_ckan` | No admite lecturas de CKAN sobre `public` ni `airflow` |
| FastAPI | Directorio, fichas, perfiles, series Gold por versión, descargas por versión y licencia | No gestiona usuarios ni búsqueda de catálogo |
| CKAN (+ Solr, Redis) | Fichas de dataset, búsqueda, organizaciones, licencias declaradas por recurso, enlaces a FastAPI | No recalcula, no almacena filas, no publica recursos sin licencia verificada |
| Airflow | Publica o actualiza el catálogo tras activar una versión Gold | No escribe en Gold desde CKAN |
| Portal (`/portal`) | Consulta empresarial y enlaces al catálogo | No duplica la búsqueda de CKAN |

## 2. Correspondencia con los productos reales

`etl.publicacion.ckan.prepare_catalog` se ejecutó de nuevo el 24-12-2026 contra el API: **19 paquetes privados, uno por producto Gold**, versión `cff67994…`. Para cada uno comprobó que el recurso fijado en la versión responde con la misma huella y el mismo total de filas que el catálogo (p. ej. `empresa` 14.080, `empresa_anio` 123.439, `indicador` 2.468.780, `medida_observada` 10.866.263).

| Origen | Paquetes | Licencia comprobada (25-12-2026) | Publicable en abierto |
|---|---:|---|---|
| SCVS | 15 | No declarada en el portal ni en su paquete del catálogo nacional | No |
| INEC (REEM) | 2 | Creative Commons Atribución 4.0 | Sí, con atribución |
| BCE | 1 | El sitio declara todos los derechos reservados | No |
| Referencias de fuentes | 1 | La más restrictiva de SCVS, INEC y BCE | No |

### Licencias por recurso

Registro aplicado por `etl.publicacion.ckan.LICENSES`: cada paquete preparado lleva `licencia`, `publicable`, `atribucion` y `evidencia_licencia`. Un producto con varias fuentes toma la condición más restrictiva (`license_for`).

| Fuente | URL de evidencia | Licencia | Restricciones | Atribución | Alcance de publicación |
|---|---|---|---|---|---|
| SCVS (ranking, estados financieros, directorio) | [ranking](https://appscvsmovil.supercias.gob.ec/ranking/), [directorio en el catálogo nacional](https://www.datosabiertos.gob.ec/dataset/directorio-de-companias) | No declarada | Sin autorización expresa de redistribución | Superintendencia de Compañías, Valores y Seguros | Consulta privada y agregados para la tesis; publicación abierta solo tras autorización o licencia |
| INEC (REEM, ENESEM) | [directorio de empresas](https://www.ecuadorencifras.gob.ec/directoriodeempresas/) | CC BY 4.0 | Citar la fuente; sin restricciones adicionales declaradas | Instituto Nacional de Estadística y Censos | Publicable |
| BCE (PIB anual) | [información económica](https://www.bce.fin.ec/informacioneconomica) | Derechos reservados en el sitio; en el catálogo nacional sus paquetes combinan CC BY y CC BY-NC | Reproducción sin licencia abierta | Banco Central del Ecuador | Contexto citado; redistribución tras confirmación |
| SERCOP (OCDS) | [contrataciones abiertas](https://www.datosabiertos.gob.ec/dataset/contrataciones-abiertas-ecuador) | CC BY (3.0 Ecuador en los paquetes) | Citar la fuente | Servicio Nacional de Contratación Pública | Publicable |
| SRI (catastro de RUC) | [catastro en el catálogo nacional](https://www.datosabiertos.gob.ec/dataset/inscripciones-catastro-2023) | CC BY (versión no especificada) | Citar la fuente | Servicio de Rentas Internas | Publicable tras confirmar la versión |
| Ministerio de Turismo (catastro) | [catastro turístico](https://www.datosabiertos.gob.ec/dataset/catastro-turistico-total) | CC BY | Citar la fuente | Ministerio de Turismo | Publicable |
| SEPS, Superintendencia de Bancos, ARCOTEL | Portales de cada entidad | No declarada en los recursos descargados | Sin autorización expresa | Entidad emisora | Solo contexto agregado |
| Sitios corporativos | Cada sitio | Derechos del titular | Textos y logos de terceros | Empresa titular | Solo metadatos, enlaces y extractos breves con fuente |

Productos que hoy sirve FastAPI y que el catálogo aún no incluye, candidatos a paquetes propios:

| Producto | Endpoint | Licencia | Publicable |
|---|---|---|---|
| Resumen sectorial (agregado, sin datos individuales) | `/v1/empresas/resumen-sectorial` | Deriva de SCVS | Cuando SCVS declare licencia |
| Contratación pública por empresa y año | `/v1/empresas/{exp}/ficha-ampliada` | SERCOP, CC BY 3.0 Ecuador | Sí, con atribución |
| Actividad y establecimientos SRI | `/v1/empresas/{exp}/ficha-ampliada` | SRI, Creative Commons (versión no especificada) | Tras confirmar la versión |
| Perfiles web verificados | `/v1/empresas/{exp}/perfil-corporativo` | Textos de terceros; logos sin derechos de redistribución | Solo metadatos y enlaces |

El canal público de distribuciones por versión (`/v1/datasets/...`) no contiene hoy ningún producto real autorizado; sus 315 distribuciones pertenecen a los 51 releases sintéticos que se conservan.

## 3. Publicación y actualización incremental

1. Cada paquete se identifica por `observatorio-<producto>`; cada versión Gold añade un recurso con la URL fijada en esa versión (`/v1/privado/gold/<huella>/datasets/<producto>/datos`). Las versiones anteriores permanecen como recursos históricos.
2. Una tarea `publish_catalog` al final del DAG `observatorio_gold_deployment` ejecuta `prepare_catalog` y aplica `package_create` o `package_patch` por nombre con la API de acción de CKAN. Es idempotente: si la huella ya figura entre los recursos, no escribe nada.
3. Un recurso solo pasa a público cuando su licencia está verificada en `MANIFEST.csv`. Hasta entonces el paquete es privado y el recurso apunta al canal con token.
4. Retirar una versión desactiva su recurso en CKAN, pero conserva los metadatos para la trazabilidad.

## 4. Consumo desde el portal

El portal enlaza cada sección (finanzas, sucursales, contratación) con el paquete CKAN que documenta su fuente y su licencia. La consulta de datos sigue siendo FastAPI. A obtiene datos de B solo por API, sin cambios para el asistente.

## 5. Recursos

Medido el 24-12-2026: `api` 73 MiB, `airflow` 1,3 GiB y `db` 316 MiB de RAM; base `observatorio_local` de 18 GB; 15 GiB libres en el disco de 270 GiB.

| Servicio nuevo | CPU | Memoria (estimada) | Disco (estimado) |
|---|---|---|---|
| CKAN 2.11 | 1 vCPU | 1 GiB | Imagen de unos 1,5 GB |
| Solr | 0,5 vCPU | 1 GiB (heap acotado) | Índice menor de 100 MB para unos 25 paquetes |
| Redis | mínima | menos de 100 MiB | despreciable |
| Esquema `ckan` en `db` | — | — | Del orden de MB (metadatos) |

Las cifras de CKAN son estimaciones que deben medirse con `docker compose build` y `docker system df` antes de desplegar. No hay copia de datos, así que el disco crece solo por las imágenes.

## 6. Compatibilidad con la infraestructura consolidada

- Se cumplen una sola base (`ckan` es un esquema, como `airflow`), un Compose raíz (tres servicios nuevos), configuración en el `.env` raíz y ningún workspace uv ni proyecto dbt adicional.
- CKAN necesita su propio rol y que `search_path` apunte a `ckan`. Hay que comprobar que sus migraciones respetan ese esquema sin crear objetos en `public`. Es el primer criterio del ensayo.
- Solr y Redis son inherentes a CKAN.

## 7. Componentes ya implementados (independientes del despliegue)

| Pieza | Dónde | Comprobación |
|---|---|---|
| Preparación de los 19 paquetes contra Gold | `etl.publicacion.ckan.prepare_catalog` | Huella de versión y total de filas por recurso iguales al catálogo Gold (25-12-2026) |
| Licencia, atribución y alcance por recurso | `LICENSES`, `license_for`, `ckan_license_id` (`cc-by`, `notspecified`, `other-closed`; con varias fuentes, la más restrictiva) | Pruebas; 2 paquetes con licencia abierta (REEM), 17 cerrados |
| Contrato de metadatos | `validate_package` y `etl historico validar-catalogo` (solo lectura): nombre válido en CKAN, título, notas, autor, versión de 64 hex, `license_id` coherente con la licencia, extras obligatorios sin duplicados, evidencia de licencia en HTTPS, recursos con la versión fijada en la URL y sin credenciales | 19 de 19 paquetes válidos (25-12-2026) |
| Recursos públicos y privados | `is_public`: un paquete solo es público si su licencia lo permite **y** ningún recurso apunta a `/v1/privado/` | Los 2 paquetes REEM con licencia abierta siguen privados porque hoy solo se sirven por el canal privado; ser públicos requiere un recurso público (decisión del ADR) |
| Sincronizador idempotente | `sync_packages` | Pruebas con cliente en memoria: crea, conserva versiones anteriores, respeta licencias |
| Comando de publicación | `etl historico publicar-catalogo` (simulación por defecto; `--aplicar` requiere `CKAN_API_URL` y `CKAN_API_KEY`) | Simulación: 19 paquetes por crear en un CKAN vacío |
| Integración con Airflow | Tarea `publish_catalog` al final de `observatorio_gold_deployment`, con el parámetro `publish_catalog=false` por defecto | `verify_dags.py` aprobado |

## 8. Decisiones que requieren revisión del Componente A

1. **Esquema `ckan` en la base compartida:** crear el esquema y `rol_ckan` en `observatorio_local`, donde también vive `rol_asistente`. Requiere confirmar que no afecta a los permisos ni a la indexación de A.
2. **Servicios nuevos en el Compose raíz:** CKAN, Solr y Redis comparten el archivo y los recursos del equipo con los servicios de A. Hay que acordar puertos y límites de memoria.
3. **Uso del catálogo por el asistente:** decidir si A indexará los metadatos de CKAN o seguirá consultando solo el API de B.
4. **Redacción y aprobación de `docs/adr/0009-arquitectura-hibrida-componente-b.md`,** que es carpeta compartida.

## 9. Pendiente para convertirla en ADR0009

1. Revisión conjunta A/B de las decisiones de §8 y redacción del ADR.
2. Ensayo de CKAN con esquema `ckan` aislado, rol sin permisos cruzados y retirada limpia.
3. Licencias por recurso de SCVS y BCE (§2).
4. Decidir si desplegar ahora (unos 2,5 GB de imágenes con 15 GiB libres) o diferir.
