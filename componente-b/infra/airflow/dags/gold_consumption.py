"""Read-only check of the integrated release; transformation is owned by ETL Python."""

from datetime import timedelta

import pendulum
from airflow.sdk import dag, task
from etl_tasks import run_etl


@dag(
    dag_id="observatorio_gold_consumption",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args={"execution_timeout": timedelta(minutes=5)},
    tags=["private", "gold"],
)
def gold_consumption():
    @task(pool="etl_io", retries=1, retry_delay=timedelta(seconds=5))
    def verify():
        return run_etl(["historico", "verificar-consumo"], timeout=300, parse_json=True)

    verify()


gold_consumption()
