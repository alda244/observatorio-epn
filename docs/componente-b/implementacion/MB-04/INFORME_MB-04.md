# MB-04 — Integración y validación del Componente B

**Corte: 8 de diciembre de 2026.** Resumen público; los reportes operativos y evidencias privadas permanecen fuera de Git.

- **Implementado:** secuencia Alembic 0022–0027 y verificaciones del modelo consolidado.
- **Ejecutado:** el responsable confirmó Alembic `0027_airflow_layout` en `head`, despliegue FastAPI 1.6, build dbt y consumo Gold por Airflow.
- **Validado:** 90 tablas (30 B en `public`, 60 Airflow en `airflow`); dbt 21 modelos/3 pruebas; smoke API Gold y DAG de consumo en `success`.
- **Pendiente:** CI remoto, instalación vacía completa y pruebas opt-in con PostgreSQL en una instancia desechable. Esta rama ejecutó 510 pruebas, con 22 omitidas por configuración/fixtures opt-in.

No se modificaron las migraciones previas ni se repitieron cargas Gold.
