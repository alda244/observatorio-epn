"""Vigilancia diaria de fuentes: cambios, integridad, frescura y calidad, sin reprocesar.

Se crea en pausa. Falla (y Airflow lo registra como alerta) cuando hay alertas críticas; el
reprocesamiento de una fuente sigue exigiendo la aprobación de su DAG."""

from datetime import timedelta

import pendulum
from airflow.sdk import dag, task
from etl_tasks import run_etl


@dag(
    dag_id="observatorio_source_watch",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 12, 25, tz="America/Guayaquil"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=10),
        "execution_timeout": timedelta(minutes=30),
    },
    tags=["vigilancia", "programado"],
)
def source_watch():
    @task(pool="etl_io")
    def watch():
        return run_etl(["historico", "vigilar-fuentes"], timeout=1800, parse_json=True)

    @task(pool="etl_io", trigger_rule="all_done")
    def quality():
        """Regenera el tablero de calidad (solo lectura) aunque la vigilancia tenga alertas."""
        return run_etl(["historico", "publicar-calidad"], timeout=1800, parse_json=True)

    @task(pool="etl_io", trigger_rule="all_done")
    def remote():
        """Ediciones nuevas en fuentes externas (solo metadatos); no descarga ni reprocesa."""
        return run_etl(["historico", "vigilar-fuentes-remotas"], timeout=900, parse_json=True)

    watch() >> quality()
    watch() >> remote()


source_watch()
