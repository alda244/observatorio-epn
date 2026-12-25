# Análisis de alternativas para la publicación de datos abiertos (OE1) · 25-12-2026

Análisis técnico de B que sirve de insumo para ADR0009. **No decide**: la decisión es conjunta de A y B. Antecedentes: borrador histórico de ADR0009 (commit `7851ab4`, retirado de `docs/adr`) y `PROPUESTA_CKAN_ADR0009.md` (24-12-2026).

## Alternativas

- **A. Solo CKAN.** Catálogo, búsqueda, almacenamiento de recursos (DataStore o FileStore) y API de acción de CKAN.
- **B. Desarrollo propio.** Portal y API FastAPI que sirven datos, metadatos y descargas, sin catálogo externo.
- **C. Híbrido** (propuesta actual de B). CKAN como catálogo de descubrimiento con metadatos y enlaces; FastAPI como única fuente de datos vivos; una sola base PostgreSQL.

## Criterios y evidencia

| Criterio | A. Solo CKAN | B. Propio | C. Híbrido | Evidencia en el repositorio |
|---|---|---|---|---|
| Metadatos estándar del catálogo | Modelo de paquete y recurso de CKAN, con licencias por recurso | Hay que implementarlos (hoy: metadatos con correspondencia DCAT en `open_data.py`) | Los de CKAN, alimentados desde B | `validate_package` (19 de 19), `metadatos.json` de 5 conjuntos |
| Datos versionados y consultas analíticas (fichas, rankings, series) | Exige extensiones o copiar filas en DataStore | Ya implementado (API 1.26, Gold por versión) | Igual que B | `api/contracts/openapi-v1.26.0.json` |
| Duplicación de datos | Alta (copia en DataStore) | Ninguna | Ninguna: CKAN guarda solo enlaces | Propuesta §1 |
| Operación | CKAN, Solr y Redis | Solo los servicios actuales | Servicios actuales más CKAN, Solr y Redis | Propuesta §5 (capacidad estimada) |
| Licencias por recurso y control de lo privado | Nativo en CKAN | Implementado en B (`is_public`, canal privado con token) | Ambos: B decide y CKAN declara | `test_ckan.py`, `test_least_privilege.py` |
| Descubrimiento y búsqueda de conjuntos | Nativo | Básico (portal) | Nativo (CKAN) | — |
| Integración con A | A consumiría la API de CKAN | A consume FastAPI (contrato en `contracts/`) | A consume FastAPI; CKAN es opcional para A | `contracts/README.md` |
| Esfuerzo pendiente para publicar | Desplegar y cargar copias | Desplegar el portal en la EPN | Desplegar el portal y CKAN; `publicar-catalogo --aplicar` | `etl historico publicar-catalogo` (simulación: 19) |

## Observaciones

- Con lo ya implementado, **B satisface sin CKAN** la consulta y la descarga en formatos abiertos de OE4 y la API de OE5. Lo que CKAN añade es el catálogo de descubrimiento y la interoperabilidad con portales de datos abiertos.
- El requisito de seis conjuntos depende de las licencias de origen, no de la tecnología: ninguna alternativa vuelve publicable un dato SCVS.
- Ningún objetivo, salvo el análisis de OE1, exige CKAN. La elección entre B y C queda para ADR0009.
