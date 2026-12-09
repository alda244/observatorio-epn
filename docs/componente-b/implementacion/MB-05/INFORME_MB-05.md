# MB-05 — Infraestructura local del Componente B

**Corte: 8 de diciembre de 2026.** Las rutas locales y credenciales no se publican.

- **Implementado:** un Compose raíz, una base `observatorio_local`, un volumen PostgreSQL, `.env` raíz y conexiones de B como `postgres`.
- **Ejecutado y validado:** PostgreSQL contiene 30 tablas B en `public` y 60 internas de Airflow en `airflow`; Airflow fue reiniciado de forma controlada y verificó conexiones sync/async.
- **Pendiente:** acreditar toda la instalación en un volumen vacío. No se recreó ni se migró la base real durante la preparación de la rama.

Los archivos fuente y productos ETL se configuran mediante `ETL_DATOS_DIR` y quedan fuera de Git.
