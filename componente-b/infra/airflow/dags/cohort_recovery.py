"""Run-scoped cohort review, recovery, audit and consolidation planning."""

from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, task
from etl_tasks import require_approval, run_etl, safe_run_key, validation_branch

PARAMS = {
    "validate_only": Param(False, type="boolean"),
    "approve_cohort_selection": Param(False, type="boolean"),
    "approve_extraction": Param(False, type="boolean"),
    "approved_by": Param("", type="string", maxLength=120),
    "reason": Param("", type="string", maxLength=500),
    "baseline_file": Param(
        "/var/lib/observatorio/datos/universo/2025/universo_2025.csv", type="string"
    ),
}


@dag(
    dag_id="observatorio_cohort_recovery",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=12)},
    tags=["manual", "identity", "recovery", "scvs"],
)
def cohort_recovery():
    @task(task_id="authorize_selection")
    def authorize_selection():
        from airflow.sdk import get_current_context

        return require_approval(
            get_current_context()["params"], "approve_cohort_selection", expected=True
        )

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=1))
    def select_cohort(_approval):
        from airflow.sdk import get_current_context

        context = get_current_context()
        run_key = safe_run_key(context["run_id"])
        cohort_path = f"/var/lib/observatorio/datos/ejecuciones/{run_key}/cohorte"
        result = run_etl(
            [
                "historico",
                "seleccionar",
                "--anterior",
                context["params"]["baseline_file"],
                "--destino",
                cohort_path,
            ],
            timeout=3600,
        )
        return {"cohort_file": cohort_path + "/empresas.parquet", "run_key": run_key, **result}

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=1))
    def plan_extraction(cohort):
        recovery_dir = f"/var/lib/observatorio/datos/ejecuciones/{cohort['run_key']}/recuperacion"
        result = run_etl(
            [
                "historico",
                "recuperar-cohorte",
                "--cohorte",
                cohort["cohort_file"],
                "--destino",
                recovery_dir,
                "--plan",
            ],
            timeout=3600,
            parse_json=True,
        )["result"]
        return {
            **cohort,
            "recovery_dir": recovery_dir,
            "required_free_bytes": result["required_free_bytes"],
            "free_bytes": result["free_bytes"],
            "input_bytes": result["input_bytes"],
            "cohort_rows": result["cohort_rows"],
        }

    @task(task_id="authorize_extraction")
    def authorize_extraction(plan):
        from airflow.sdk import get_current_context

        params = get_current_context()["params"]
        approval = require_approval(params, "approve_extraction")
        required = plan["required_free_bytes"]
        actual_free = plan["free_bytes"]
        if actual_free < required:
            raise ValueError("Available data storage is below the recovery plan requirement")
        return {**approval, **plan, "available_data_bytes": actual_free}

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=12))
    def extract(plan):
        result = run_etl(
            [
                "historico",
                "recuperar-cohorte",
                "--cohorte",
                plan["cohort_file"],
                "--destino",
                plan["recovery_dir"],
            ],
            timeout=12 * 3600,
        )
        return {**plan, "extraction": result}

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=6))
    def audit(extracted):
        result = run_etl(
            [
                "historico",
                "auditar-recuperacion",
                "--recuperacion",
                extracted["recovery_dir"],
                "--cohorte",
                extracted["cohort_file"],
                "--destino",
                f"/var/lib/observatorio/datos/ejecuciones/{extracted['run_key']}/auditoria",
            ],
            timeout=6 * 3600,
        )
        return {
            **extracted,
            "audit_dir": (
                f"/var/lib/observatorio/datos/ejecuciones/{extracted['run_key']}/auditoria"
            ),
            "audit": result,
        }

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=4))
    def analyze(audited):
        run_key = audited["run_key"]
        audit_dir = audited["audit_dir"]
        analysis_dir = f"/var/lib/observatorio/datos/ejecuciones/{run_key}/analisis"
        run_etl(
            [
                "historico",
                "analizar-variables",
                "--recuperacion",
                audited["recovery_dir"],
                "--auditoria",
                audit_dir,
                "--destino",
                analysis_dir,
            ],
            timeout=4 * 3600,
        )
        return {**audited, "analysis_dir": analysis_dir}

    @task(pool="etl_io", execution_timeout=timedelta(hours=2))
    def consolidation_plan(analysis):
        run_key = analysis["run_key"]
        proposal = f"/var/lib/observatorio/datos/ejecuciones/{run_key}/propuesta.json"
        run_etl(
            [
                "historico",
                "plan-consolidacion",
                "--recuperacion",
                analysis["recovery_dir"],
                "--auditoria",
                analysis["audit_dir"],
                "--analisis",
                analysis["analysis_dir"],
                "--destino",
                proposal,
            ],
            timeout=2 * 3600,
        )
        return {"status": "proposal_prepared_for_review", "proposal_file": proposal}

    approval = authorize_selection()
    validation_branch(approval, ["validar-existentes", "cohorte"])
    selection = select_cohort(approval)
    extraction_plan = plan_extraction(selection)
    consolidation_plan(analyze(audit(extract(authorize_extraction(extraction_plan)))))


cohort_recovery()
