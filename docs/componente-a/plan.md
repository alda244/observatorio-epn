# Plan

## Sprint 1 · Investigación, corpus y protocolo

| Entregable | Estado |
| --- | --- |
| Casos de uso | Hecho: [casos-de-uso.md](casos-de-uso.md) |
| Protocolo de evaluación con 50 preguntas, métricas y SUS | Hecho: [protocolo-evaluacion.md](protocolo-evaluacion.md) |
| Revisión bibliográfica | Hecho: [estado-del-arte.md](estado-del-arte.md); falta pasarla a Zotero |
| Casos de uso del actor Gobierno | Hecho: CU-08 y CU-09 en [casos-de-uso.md](casos-de-uso.md) |
| Elección del LLM | Hecho: GPT-6 Luna, [ADR 0009](../adr/0009-gpt-6-luna.md) |
| Validación de la elección | Pendiente. RAGAS parcial: 173 de unas 250 respuestas, cortado por falta de crédito de la API de Anthropic ([evaluacion.md](evaluacion.md#ragas-sobre-las-dos-rondas-15-dic-2026-parcial)). Falta completar RAGAS (reanudable) y la revisión manual de 20 respuestas de GPT-6 Luna |
| Borrador del contrato con B | Hecho: [`contracts/openapi.yaml`](../../contracts/openapi.yaml), por revisar con B |

## Sprint 2 · Ingesta e índice

| Entregable | Estado |
| --- | --- |
| Ingesta idempotente, fragmentación y recuperación híbrida | Hecho |
| Índice en pgvector con HNSW y trazas en tabla | Hecho |
| uv y CI | Hecho: `rag/uv.lock` y `.github/workflows/rag.yml` |
| BGE-M3 y recalibración de umbrales | Hecho: [comparacion-embeddings.md](comparacion-embeddings.md) |
| Fichas del Company Profile en el índice | Hecho con las 54 fichas no pendientes de B: [evaluacion.md](evaluacion.md#con-el-company-profile) |
| Cliente HTTP de la API de B | Hecho: `RAG_FUENTE_B=http`, probado contra la API en local ([evaluacion.md](evaluacion.md#con-la-api-de-b)) |

## Sprint 3 · Motor RAG

| Entregable | Estado |
| --- | --- |
| Conteos por sector y territorio (CU-08) | Hecho: modo `datos` con `total` de `GET /v1/empresas` ([evaluacion.md](evaluacion.md#consultas-de-datos-cu-08-y-cu-09)) |
| Series por empresa (CU-09) | Hecho con las empresas del índice; falta buscar el expediente por nombre en la API (H35) |
| Las cifras citan la fuente de la SCVS, no la ficha recuperada (H29) | Hecho: la cifra lleva su propia cita al ranking ([evaluacion.md](evaluacion.md#cita-propia-de-las-cifras-22-dic-2026)). Falta confirmar con el juez si explica la fidelidad baja de P29 (H47) |
| Correcciones de la recuperación: P24 y F08 (H14, H16, H41, H45) | Hecho: acierto@5 0,947, MRR 0,921 y rechazo 1,000 ([evaluacion.md](evaluacion.md#correcciones-de-la-recuperación-15-dic-2026)). P10 sigue pendiente (H3, H48) |
| Contexto limitado a la empresa nombrada (H50) | Pendiente: antes, una detección del nombre más estricta |
| Preguntas de referencia `agregado` y `serie` | Hecho: 20 preguntas, 20 correctas |
| Preguntas de referencia `perfil` | Pendiente |
| API `/chat` | Hecho en local, con página de demostración y versión portátil ([asistente.md](asistente.md#api-y-página-de-demostración)). Falta CORS y límite de uso, antes del despliegue |
| Ablación del LLM: extractivo, reordenador + extractivo y LLM elegido, con las 50 preguntas, la misma recuperación, RAGAS y revisión manual de 20 respuestas | Pendiente: cierra la [justificación del LLM](justificacion-llm.md#5-pendiente-para-cerrar-la-justificación); depende del crédito para RAGAS |

## Dependencias con B

```mermaid
flowchart LR
    U[Webs oficiales del piloto] --> D[Documentos del Company Profile]
    D --> I[Ingesta de A con texto real]
    C[Contrato OpenAPI] --> API[API de B]
    API --> S6[Integración, sprint 6]
```

| Qué necesita A | Estado |
| --- | --- |
| Revisión del contrato OpenAPI | Pendiente con B: la API usa el prefijo `/v1` y nombres de campo que el borrador no tiene |
| Webs oficiales verificadas del piloto | 57 de 500 fichas en la semilla de B; el resto, plazo por coordinar |
| Documentos en `GET /empresas/{expediente}/documentos` | Después de las webs |
| API de B | Integrada en local el 01-dic-2026: listado y detalle con cifras 2012–2025 y ficha. Despliegue, sprint 6 |
| `*.sh text eol=lf` en `.gitattributes` | Pendiente con B: está en `feat/etl-notebooks` y no en `main`; sin esa regla, en Windows la base no arranca |

Sin la API levantada, A usa `piloto_500.csv` y `etl/seed/profiles.csv` con la misma forma que la API.

## Integración con el portal

La reunión con el equipo del portal está por coordinar. Preguntas para esa reunión:

| Pregunta | Por qué importa |
| --- | --- |
| Framework y versión de React | Compatibilidad del widget |
| ¿Usa FragUI como dependencia? | Reutilizar componentes |
| Dominio y autenticación | CORS y sesión |
| ¿Dónde se despliega `/chat`? | Configuración final |
