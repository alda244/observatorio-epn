# MB-12 — Orquestación Airflow

**Corte: 8 de diciembre de 2026.**

- **Implementado y ejecutado:** Airflow usa la misma base PostgreSQL y el esquema `airflow`, con `search_path` específico; se verificaron conexiones síncrona y asíncrona.
- **Validado:** 60 tablas internas, 18 secuencias, 152 índices, 148 restricciones y 260 triggers. El DAG `observatorio_gold_consumption`, su run `consumo_gold_20261208T192614Z` y la tarea `verify` finalizaron en `success`.
- **Revisión acotada:** tres DAGs anteriores permanecen pausados como metadata; no tienen archivos ejecutables ni runs asociados. Se mantuvo su historial.
- **Pendiente:** validar Airflow en una instalación vacía completa.

No se borró metadata ni se dispararon DAGs al preparar la rama.
