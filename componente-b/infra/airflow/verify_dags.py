"""Airflow-runtime verification of DAG imports, schedules, gates and dependency edges."""

from __future__ import annotations

import json
import os
import sys

from airflow.dag_processing.dagbag import DagBag

EXPECTED = {
    "observatorio_gold_consumption": {"verify"},
    "observatorio_scvs_silver": {
        "authorize_reprocessing",
        "integrate_official_registries",
        "financial_statements",
        "rankings",
        "attributes",
        "validate_silver",
    },
    "observatorio_inec_context": {"authorize_reprocessing", "reem", "tabulations"},
    "observatorio_bce_context": {
        "authorize_reprocessing",
        "process",
        "sri_sales",
        "sercop_national",
        "sercop_technology",
        "digital_skills",
        "digital_services",
        "innovation",
        "foreign_trade",
    },
    "observatorio_cohort_recovery": {
        "authorize_selection",
        "select_cohort",
        "plan_extraction",
        "authorize_extraction",
        "extract",
        "audit",
        "analyze",
        "consolidation_plan",
    },
    "observatorio_gold_materialization": {
        "verify_cohort_run",
        "authorize_materialization",
        "materialize",
        "verify_release",
        "verify_semantics",
    },
    "observatorio_gold_deployment": {
        "verify_materialization_run",
        "plan_integration",
        "authorize_load",
        "load_gold",
        "verify_relational",
        "build_gold_views",
        "authorize_activation",
        "activate",
        "publish_catalog",
    },
    "observatorio_source_watch": {"watch", "quality", "remote"},
    "observatorio_company_profiles": {
        "authorize_pilot",
        "select_universe",
        "collect_declared_sites",
        "discover_domains",
        "capture",
        "revalidate_identity",
        "extract",
        "load",
        "enrich",
    },
}


SCHEDULED_READ_ONLY = {"observatorio_source_watch"}


def main() -> None:
    folder = os.environ.get("AIRFLOW__CORE__DAGS_FOLDER", "/workspace/infra/airflow/dags")
    # The real DagFileProcessor adds each DAG file's own directory to sys.path before
    # exec'ing it, which lets sibling modules (e.g. etl_tasks.py) be imported. A bare
    # DagBag() call in a standalone script does not do this, so replicate it here.
    if folder not in sys.path:
        sys.path.insert(0, folder)
    bag = DagBag(dag_folder=folder, safe_mode=True)
    if bag.import_errors:
        raise SystemExit(f"DAG import errors: {bag.import_errors}")
    if set(bag.dags) != set(EXPECTED):
        raise SystemExit(f"Unexpected DAG inventory: {sorted(bag.dags)}")
    report = {}
    for dag_id, expected_tasks in EXPECTED.items():
        current = bag.dags[dag_id]
        tasks = set(current.task_ids)
        # Solo la vigilancia de solo lectura se programa, y debe crearse en pausa; los DAGs que
        # escriben datos siguen siendo manuales y con aprobación.
        scheduled_ok = dag_id in SCHEDULED_READ_ONLY and current.is_paused_upon_creation
        if (
            (current.schedule is not None and not scheduled_ok)
            or current.catchup
            or current.max_active_runs != 1
        ):
            raise SystemExit(f"Unsafe scheduling/concurrency for {dag_id}")
        if dag_id not in {
            "observatorio_gold_consumption",
            "observatorio_company_profiles",
            "observatorio_source_watch",
        }:
            selector = (
                "select_processing_path" if dag_id == "observatorio_scvs_silver" else "select_mode"
            )
            expected_tasks = expected_tasks | {selector, "validate_existing"}
            if current.get_task("validate_existing").downstream_task_ids:
                raise SystemExit("Validation must never authorize a write")
        if tasks != expected_tasks:
            raise SystemExit(f"Unexpected tasks in {dag_id}: {sorted(tasks)}")
        for task in current.tasks:
            if task.pool not in {"default_pool", "etl_io", "etl_heavy"}:
                raise SystemExit(f"Unprovisioned pool {task.pool} in {dag_id}.{task.task_id}")
        if dag_id == "observatorio_scvs_silver":
            validate = current.get_task("validate_silver")
            if validate.upstream_task_ids != {
                "financial_statements",
                "rankings",
                "attributes",
            }:
                raise SystemExit("SCVS validation must depend on all three source transformations")
        if dag_id == "observatorio_gold_deployment":
            if (
                "verify_materialization_run"
                not in current.get_task("plan_integration").upstream_task_ids
            ):
                raise SystemExit(
                    "Gold deployment must depend on a successful materialization DAG run"
                )
            if "activate" not in current.get_task("authorize_activation").downstream_task_ids:
                raise SystemExit("Gold activation must follow its human approval task")
        if dag_id == "observatorio_cohort_recovery":
            if "authorize_selection" not in current.get_task("select_cohort").upstream_task_ids:
                raise SystemExit("Cohort selection must require human approval")
            if "extract" not in current.get_task("authorize_extraction").downstream_task_ids:
                raise SystemExit("Cohort extraction must follow its human approval task")
            if current.get_task("select_cohort").downstream_task_ids != {"plan_extraction"}:
                raise SystemExit("Cohort selection must feed its measured extraction plan")
        if dag_id == "observatorio_gold_materialization":
            if (
                "verify_cohort_run"
                not in current.get_task("authorize_materialization").upstream_task_ids
            ):
                raise SystemExit("Gold materialization must depend on a successful cohort DAG run")
            if "authorize_materialization" not in current.get_task("materialize").upstream_task_ids:
                raise SystemExit("Gold materialization must require its human approval task")
        if dag_id == "observatorio_company_profiles":
            chain = [
                "authorize_pilot",
                "select_universe",
                "collect_declared_sites",
                "discover_domains",
                "capture",
                "revalidate_identity",
                "extract",
                "load",
            ]
            for upstream, downstream in zip(chain, chain[1:], strict=False):
                if upstream not in current.get_task(downstream).upstream_task_ids:
                    raise SystemExit(f"Company profiles: {downstream} must depend on {upstream}")
        report[dag_id] = sorted(tasks)
    print(json.dumps({"status": "airflow_dags_verified", "dags": report}, sort_keys=True))


if __name__ == "__main__":
    main()
