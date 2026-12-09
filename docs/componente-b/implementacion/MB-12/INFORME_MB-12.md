# MB-12 — Orquestación Airflow

**Corte: 8 de diciembre de 2026.**

- **Implementado y ejecutado:** Airflow usa la misma base PostgreSQL y el esquema `airflow`, con `search_path` específico; se verificaron conexiones síncrona y asíncrona.
- **Validado:** 60 tablas internas, 18 secuencias, 152 índices, 148 restricciones y 260 triggers. El DAG `observatorio_gold_consumption`, su run `consumo_gold_20261208T192614Z` y la tarea `verify` finalizaron en `success`.
- **Revisión acotada:** tres DAGs anteriores permanecen pausados como metadata; no tienen archivos ejecutables ni runs asociados. Se mantuvo su historial.
- **Implementado en la rama candidata:** `observatorio_scvs_silver`, `observatorio_inec_context`, `observatorio_bce_context`, `observatorio_cohort_recovery`, `observatorio_gold_materialization`, `observatorio_gold_deployment`; se conserva `observatorio_gold_consumption`. Cada tarea invoca el CLI existente; las corridas de cohorte/Gold dependen de corridas previas exitosas verificadas en metadata Airflow. Las tareas sensibles requieren aprobación explícita. La cohorte usa directorios por corrida, sin reemplazar la cohorte canónica. Airflow comparte el montaje externo definido por `ETL_DATOS_DIR`.
- **Implementado en CI, pendiente de ejecutar remotamente:** `infra/airflow/verify_dags.py` comprueba importación, inventario, dependencia/gates, pools y que todos los DAGs nuevos sigan manuales. El job aprovisiona pools en el PostgreSQL efímero.
- **Probado localmente:** compilación de módulos Python, verificación de `docker compose config` con secretos descartables de interpolación y diff whitespace.
- **No ejecutado:** ningún DAG nuevo, ETL, dbt, carga ni activación como parte de esta refactorización. No se procesaron los datos ni se modificó `observatorio_local`.
- **Pendiente:** CI remota posterior al cambio; importación real de DagBag se efectúa dentro de CI Airflow, pero no puede ejecutarse en este entorno porque el socket Docker está denegado. Operación histórica con insumos requiere coordinación y aprobación humana. Fuentes adicionales, adquisición automática, Company Profiles completo y CKAN siguen sin implementación y no tienen DAGs ficticios.

No se borró metadata ni se dispararon DAGs al preparar la rama.
