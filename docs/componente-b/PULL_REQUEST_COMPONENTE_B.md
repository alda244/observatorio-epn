# Propuesta de Pull Request · `feat/componente-b`

**Título:** feat(componente-b): perfiles corporativos de la cohorte completa, ficha empresarial consolidada, indicadores analíticos, panel TIC y vigilancia de fuentes

## Resumen

Lleva el Componente B desde la ficha básica hasta una plataforma consultable para las 14.080 empresas del ranking SCVS 2025, con su historia financiera 2012–2025, registros SRI y SERCOP, contexto sectorial y TIC del INEC, y sitios web verificados con nivel de identidad. Todas las cifras se pueden reproducir con comandos del ETL y tienen evidencia en `docs/componente-b/implementacion/`.

## Cambios funcionales

- **Perfiles corporativos.**
  - Descubrimiento de la cohorte completa con SERCOP masivo y ProEcuador.
  - Robots según RFC 9309, variantes `www`, varios dominios declarados y rastreo de páginas interiores sin rutas adivinadas.
  - Precedencia de evidencias, contradicción por RUC de otra empresa de la cohorte, nivel de identidad (migración 0035) y niveles de completitud.
  - Resultado: **1.271 sitios verificados** (380 con identidad confirmada).
- **Calidad e idempotencia.**
  - Revisión sin red tras la captura.
  - La extracción usa el descubrimiento vigente.
  - Huella de lotes con el código.
  - `verificar-idempotencia-perfiles` repite la cadena en una transacción revertida.
  - Herramienta HTML de revisión de identidad (150 casos estratificados).
- **Ficha empresarial pública** (`/v1/empresas/{exp}/ficha-ampliada`): SRI, cifras, indicadores oficiales, contratación pública, comparación por sector y división CIIU, procedencia por fuente e indicadores analíticos complementarios (margen bruto alternativo, patrimonio derivado, empleo atípico y diferencias entre resumen y estado financiero), cada valor con su estado, fórmula y motivo.
- **Agregados:** resumen sectorial, resumen territorial, contexto TIC (ENESEM 2024, CC BY 4.0) y estado de frescura de los datos.
- **Portal:**
  - panorama sectorial, territorial y TIC;
  - filtros por sector, provincia y tamaño;
  - ficha con pestañas;
  - comparación entre empresas y comparación sectorial;
  - etiquetas de nivel de identidad.
- **ETL y calidad financiera.** REEM se lee en flujo desde el ZIP original, sin CSV derivados. Comandos nuevos:
  - `auditar-calidad-financiera`, `calcular-variantes-financieras`, `auditar-fuentes-empresa`;
  - `enesem-tic`, con validación contra los microdatos;
  - `vigilar-fuentes`.
- **Airflow:**
  - `revalidate_identity` en el DAG de perfiles;
  - `observatorio_source_watch` diario, creado en pausa;
  - procesamiento TIC en el DAG de contexto INEC;
  - `publish_catalog` opcional tras activar Gold.
- **CKAN (preparación):** licencias por recurso comprobadas en fuentes oficiales, sincronizador idempotente y `publicar-catalogo` con simulación por defecto. No se despliega CKAN.

## Migraciones (todas aditivas)

| Revisión | Cambio |
|---|---|
| 0033 | Contacto web (correo, teléfono y sus fuentes) en `perfil_empresa` |
| 0034 | Historia y valores con su fuente |
| 0035 | `nivel_identidad` con restricción de valores |
| 0036 | Índice de `registro_empresa_fuente.actualizado_en` |

Siguen siendo 33 tablas de B y 60 de Airflow, y `rol_asistente` no cambia.

## Contrato del API

API 1.13 → **1.22**, con un snapshot versionado por cada versión en `api/contracts/`. Todos los cambios son aditivos: endpoints nuevos o campos nuevos. Ningún campo existente se elimina ni cambia de tipo. Los contratos compartidos de `contracts/` no se modifican.

## Pruebas

- Suite local: **501 aprobadas**, 20 omitidas por diseño (opt-in). Ruff y formato sin hallazgos en `etl`, `api`, `infra` y `analytics`.
- Opt-in ejecutados en local con rollback o `pg_temp`: perfiles, disposición pública, esquema, proyección Gold, cancelación Gold y disposición de Airflow. Quedan omitidas la sonda de activación Gold y la transición de modelo, que necesita una base anterior a 0022 y se ejecuta en el trabajo `integracion` de la CI.
- dbt: 3 pruebas Gold aprobadas en solo lectura. `verify_dags.py`: aprobado.
- Rendimiento con 8 lectores: 168,6 solicitudes/s, p95 117 ms, p99 133 ms, 0 errores (`RENDIMIENTO_API_20261225.json`).
- Idempotencia: extracción y tabla idénticas entre repeticiones e iguales al estado persistido (`IDEMPOTENCIA_PERFILES_20261224.json`).

## Riesgos

- **Secretos:** valores en uso de cinco secretos están en commits ya publicados. Rotarlos antes de desplegar (`GUIA_OPERATIVA_B.md` §14).
- **Precisión de identidad:** sin determinar hasta que se anote la muestra. Las 308 identidades no confirmadas se muestran con advertencia.
- **Variantes financieras:** son analíticas; no reemplazan las fórmulas oficiales y lo indican en cada valor.
- **Licencias:** SCVS no declara licencia y el BCE declara derechos reservados; sus productos siguen privados.
- **Rendimiento:** la primera ficha de cada sector y división tarda unos 0,7 s hasta que entra en caché.

## Pendientes fuera de este PR

Anotación humana de la muestra, sesiones de usabilidad, ADR0009 y despliegue de CKAN, licencias de SCVS y BCE, retiro autorizado de tres DAGs huérfanos en los metadatos de Airflow y ejecución remota de la CI.

## Cómo verificar

```bash
uv sync --locked --all-packages --group analytics
uv run ruff check etl api infra analytics && uv run pytest -q
docker compose up -d && uv run --package etl alembic -c etl/alembic.ini upgrade head
open http://127.0.0.1:8001/portal
```
