# MB-20 — Gold validado e integración

**Corte: 8 de diciembre de 2026.**

- **Conservado:** 14.080 empresas, 113 artefactos y 30.144.987 filas lógicas; no se regeneró ni recargó Gold.
- **Ejecutado y validado:** dbt `gold_dbt_build_passed` (21 modelos, 3 pruebas; invocation `b49204ed-6f34-49f1-967b-03234a3b3662`); API 1.6 pasó el smoke HTTP con 19 datasets, Decimal y linaje; el DAG de consumo Gold terminó correctamente.
- **Validación posterior:** `consolidated_model_verified`; contrato de ranking conservado y fixtures archivados no disponibles para activación/descarga.
- **Pendiente:** consulta concurrente sostenida; Company Profiles, CKAN y frontend continúan diferidos.

Las evidencias con datos operativos se mantienen fuera del repositorio público.
