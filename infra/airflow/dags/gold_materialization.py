"""Explicitly approved Gold materialization; never scheduled automatically."""

from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, task
from etl_tasks import (
    require_approval,
    require_successful_dag_run,
    run_etl,
    safe_run_key,
    validation_branch,
)

PARAMS = {
    "validate_only": Param(False, type="boolean"),
    "approve_materialization": Param(False, type="boolean"),
    "approved_by": Param("", type="string", maxLength=120),
    "reason": Param("", type="string", maxLength=500),
    "cohort_run_id": Param("NOT_SET", type="string", minLength=1, maxLength=250),
    "include_context": Param(True, type="boolean"),
}


@dag(
    dag_id="observatorio_gold_materialization",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=12)},
    tags=["manual", "gold", "materialization"],
)
def gold_materialization():
    @task(task_id="verify_cohort_run", pool="etl_io")
    def verify_cohort():
        from airflow.sdk import get_current_context

        run_id = get_current_context()["params"]["cohort_run_id"]
        return require_successful_dag_run("observatorio_cohort_recovery", run_id)

    @task(task_id="authorize_materialization")
    def authorize(_cohort_run):
        from airflow.sdk import get_current_context

        run_id = get_current_context()["params"]["cohort_run_id"]
        approval = require_approval(get_current_context()["params"], "approve_materialization")
        return {**approval, "cohort_run": {"run_id": run_id, "run_key": safe_run_key(run_id)}}

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=12))
    def materialize(approval):
        from airflow.sdk import get_current_context

        params = get_current_context()["params"]
        run_id = approval["cohort_run"]["run_id"]
        safe_key = approval["cohort_run"]["run_key"]
        args = [
            "historico",
            "gold",
            "--recuperacion",
            f"/var/lib/observatorio/datos/ejecuciones/{safe_key}/recuperacion",
            "--cohorte",
            f"/var/lib/observatorio/datos/ejecuciones/{safe_key}/cohorte/empresas.parquet",
            "--auditoria",
            f"/var/lib/observatorio/datos/ejecuciones/{safe_key}/auditoria",
            "--propuesta",
            f"/var/lib/observatorio/datos/ejecuciones/{safe_key}/propuesta.json",
            "--destino",
            "/var/lib/observatorio/datos/oro/historico",
        ]
        args.append("--contexto" if params["include_context"] else "--sin-contexto")
        result = run_etl(args, timeout=12 * 3600)
        return {"cohort_run_id": run_id, "cohort_run_key": safe_key, **result}

    @task(
        pool="etl_io",
        retries=1,
        retry_delay=timedelta(seconds=30),
        execution_timeout=timedelta(hours=2),
    )
    def verify_release(_materialized):
        path = "/var/lib/observatorio/datos/oro/historico"
        return run_etl(
            ["historico", "verificar-gold", "--destino", path],
            timeout=2 * 3600,
            parse_json=True,
        )

    @task(
        pool="etl_heavy",
        retries=1,
        retry_delay=timedelta(seconds=30),
        execution_timeout=timedelta(hours=3),
    )
    def verify_semantics(_verified):
        path = "/var/lib/observatorio/datos/oro/historico"
        fingerprint = _verified["result"]["fingerprint"]
        result = run_etl(
            ["historico", "auditar-semantica-gold", "--destino", path, "--huella", fingerprint],
            timeout=3 * 3600,
        )
        return {"fingerprint": fingerprint, "semantic_audit": result}

    upstream = verify_cohort()
    validation_branch(
        upstream, ["verificar-gold", "--destino", "/var/lib/observatorio/datos/oro/historico"]
    )
    verify_semantics(verify_release(materialize(authorize(upstream))))


gold_materialization()
