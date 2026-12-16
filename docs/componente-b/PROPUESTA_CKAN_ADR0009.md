# Propuesta técnica para resolver ADR0009 (arquitectura híbrida CKAN + plataforma propia)

| Campo | Valor |
| --- | --- |
| Estado | Propuesta de B, pendiente de revisión compartida |
| Fecha | 2026-12-14 |
| Autor | Componente B (Eduardo Muzo) |
| Relacionado | `portal-datos/README.md`; `docs/adr/0002-postgresql-esquemas-roles.md`; MB-13–16 |

Este documento **no es el ADR0009** — es la propuesta de B que serviría de base para escribirlo y aprobarlo entre A y B. `docs/adr/0009-arquitectura-hibrida-componente-b.md` sigue sin existir (solo está referenciado); no se crea ni se modifica ningún archivo en `docs/adr/` como parte de este trabajo, porque esa carpeta es compartida y requiere revisión de ambos componentes.

## 1. Contexto

`portal-datos/README.md` ya adoptó una dirección: "arquitectura híbrida CKAN + plataforma propia" — CKAN como catálogo/portal de datasets, la plataforma propia (FastAPI) como API especializada para directorio, cifras y Company Profiles. Esa dirección nunca se formalizó en un ADR aprobado. Esta propuesta investiga la viabilidad técnica real (sin desplegar nada) para que la decisión se pueda tomar con evidencia, no a ciegas.

## 2. Qué publica CKAN y qué no

- CKAN cataloga **exports inmutables por release Gold** (los mismos 19 datasets ya servidos por `/v1/privado/gold/datasets/{dataset}/datos` y por el canal público de `releases/router.py`), no una copia de la base analítica. Un dataset CKAN por cada `dataset` de `v_gold_dataset`; cada "resource" de CKAN es un snapshot (Parquet/CSV) de una versión de release específica, generado una sola vez cuando esa versión se activa — no en cada consulta.
- CKAN **no** recalcula ni recibe escritura directa de Gold. La autoridad de los valores sigue siendo Postgres/FastAPI, igual que hoy con dbt.
- Company Profiles (piloto 2026-12, `public.perfil_empresa`) se cataloga igual: un dataset CKAN con snapshots periódicos, no acceso en vivo a la tabla.

## 3. Integración con PostgreSQL

Sigue el patrón ya aceptado en [ADR0002](../adr/0002-postgresql-esquemas-roles.md) (un PostgreSQL, un esquema y un rol por responsable, sin permisos cruzados):

- Nuevo esquema `ckan` en `observatorio_local`, con un rol `rol_ckan` dedicado — **no una base de datos nueva**. CKAN gestiona sus propias tablas (usuarios del portal, metadatos de datasets, organizaciones) ahí, igual que Airflow ya tiene su esquema `airflow` dentro de la misma base.
- `rol_ckan` no tiene permisos sobre `public` ni sobre `airflow`. Si CKAN necesita leer metadatos de catálogo de Gold (p. ej. qué datasets/versiones existen) para generar sus propias entradas, lo hace **por HTTP contra FastAPI** (`/v1/privado/gold/datasets`), nunca con SQL directo contra `public` — mismo principio que ya aplica a Componente A ("A obtiene los datos de B solo por la API").

## 4. Integración con FastAPI

- FastAPI sigue siendo la única autoridad de datos vivos. CKAN no implementa su propia lógica de paginación/cursor ni duplica `/v1/empresas` o `/v1/privado/gold/...`.
- Un job propio de B (CLI, no un servicio nuevo) genera el snapshot de cada dataset tras cada activación de release y lo publica como "resource" CKAN vía la API de administración de CKAN (`ckanapi`/REST), usando las credenciales de un rol de catálogo, nunca las del usuario final.
- El enlace entre un dataset CKAN y su API equivalente va en los metadatos del dataset (campo `url`/`access_url` del propio CKAN), para que quien descubra el dato en CKAN pueda consultarlo en vivo en FastAPI si lo necesita.

## 5. Despliegue local — viabilidad confirmada, nada desplegado

Investigado el 14-12-2026 contra la documentación oficial de `ckan/ckan-docker`:

| Pieza | Rol | Footprint | Dónde vive |
|---|---|---|---|
| CKAN (app) | Portal + API de catálogo | imagen Python, ~1 proceso | Nuevo servicio en el **mismo** `docker-compose.yml` |
| Solr | Índice de búsqueda de datasets | imagen `ckan/ckan-solr`, el índice es el mayor consumo de disco | Nuevo servicio, volumen propio |
| Redis | Caché/colas de CKAN | imagen stock, footprint pequeño | Nuevo servicio |
| PostgreSQL | Esquema `ckan` (ver §3) | Ya existe — es el mismo `db` del compose actual | Sin servicio nuevo |

Ningún componente nuevo exige una base de datos, un workspace uv o un proyecto dbt adicional — se cumplen las restricciones de "una sola BD, un docker-compose, un workspace uv, un dbt". Solr y Redis sí son 2 contenedores nuevos; eso es inherente a CKAN, no una elección de B.

**Capacidad real a considerar antes de desplegar:** el disco local está ajustado (12 GB libres al momento de esta propuesta, de 270 GB totales, con Gold+Postgres ya ocupando ~14 GB). El índice Solr y los snapshots de los 19 datasets añadirían un consumo no trivial — debe medirse con `docker compose build` + `docker system df` antes de decidir, no asumirse.

## 6. Responsabilidades de A y B

- **B**: owner de `portal-datos/`, del esquema `ckan`, del job de publicación de snapshots, y de la propuesta/ADR en sí (`portal-datos/README.md` ya dice "Dueño: Eduardo Muzo").
- **A**: sin cambios. CKAN no toca `rag/`, `widget/`, embeddings ni indexación vectorial — cataloga datasets de B, no interactúa con el asistente. Si A quisiera en el futuro que su propio contenido (p. ej. documentación del RAG) aparezca en el catálogo, sería una extensión posterior y explícita, no parte de esta propuesta.
- **Compartido**: el ADR0009 en sí, una vez escrito con esta base, requiere la misma revisión cruzada que cualquier ADR (igual que 0001/0002/0003/0006/0008 ya aprobados).

## 7. Qué falta para que esto se convierta en ADR0009 aprobado

1. Que alguien escriba `docs/adr/0009-arquitectura-hibrida-componente-b.md` con la plantilla estándar, usando este documento como insumo — no corresponde que B lo haga unilateralmente dado que la carpeta es compartida.
2. Decisión explícita sobre si vale la pena provisionar Solr+Redis ahora (recursos limitados) o diferir hasta tener más margen de disco.
3. Aprobación cruzada A/B, como cualquier otro ADR.

No se desplegó, instaló ni configuró ningún servicio de CKAN como parte de este documento.
