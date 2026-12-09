"""Read-only check of the integrated release; transformation is owned by ETL Python."""

import json
import os
import subprocess
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task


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
        result = subprocess.run(
            ["/opt/runtimes/etl-env/bin/python", "-m", "etl.publicacion.consumption"],
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("Gold consumption check failed; review private worker logs")
        return json.loads(result.stdout)

    verify()


gold_consumption()
