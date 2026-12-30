"""Manual Gold integration, SQL validation and human-approved activation."""

from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, task
from etl_tasks import require_approval, require_successful_dag_run, run_etl, validation_branch

PARAMS = {
    "validate_only": Param(False, type="boolean"),
    "approve_load": Param(False, type="boolean"),
    "approve_activation": Param(False, type="boolean"),
    "approved_by": Param("", type="string", maxLength=120),
    "reason": Param("", type="string", maxLength=500),
    "available_storage_bytes": Param(0, type="integer", minimum=0),
    "capacity_path": Param("/", type="string"),
    "generation_expected": Param(0, type="integer", minimum=0),
    "release_actor": Param("", type="string", maxLength=120),
    "release_reason": Param("", type="string", maxLength=500),
    "expected_release_id": Param("0" * 64, type="string", pattern="^[0-9a-f]{64}$"),
    "materialization_run_id": Param("NOT_SET", type="string", minLength=1, maxLength=250),
    # Publicación opcional en CKAN tras activar; sin CKAN desplegado queda en False.
    "publish_catalog": Param(False, type="boolean"),
}


@dag(
    dag_id="observatorio_gold_deployment",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=8)},
    tags=["manual", "gold", "postgres", "publication"],
)
def gold_deployment():
    @task(task_id="verify_materialization_run", pool="etl_io")
    def verify_materialization():
        from airflow.sdk import get_current_context

        run_id = get_current_context()["params"]["materialization_run_id"]
        return require_successful_dag_run("observatorio_gold_materialization", run_id)

    @task(
        task_id="plan_integration",
        pool="etl_io",
        retries=1,
        retry_delay=timedelta(seconds=30),
        execution_timeout=timedelta(hours=1),
    )
    def plan(_materialization_run):
        from airflow.sdk import get_current_context

        path = "/var/lib/observatorio/datos/oro/historico"
        release_id = get_current_context()["params"]["expected_release_id"]
        return run_etl(
            ["historico", "plan-integracion-gold", "--destino", path, "--huella", release_id],
            timeout=3600,
            parse_json=True,
        )

    @task(task_id="authorize_load")
    def authorize_loading(plan_result):
        from airflow.sdk import get_current_context

        context = get_current_context()
        params = context["params"]
        require_approval(params, "approve_load")
        if plan_result["result"]["fingerprint"] != params["expected_release_id"]:
            raise ValueError("Planned Gold release differs from expected_release_id")
        estimated = plan_result["result"]["estimated_database_free_bytes"]
        available = params["available_storage_bytes"]
        if available < estimated:
            raise ValueError("Verified available storage is below the integration plan estimate")
        return {"load_approved": True, "estimated_bytes": estimated, "available_bytes": available}

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=8))
    def load_gold(_approval):
        from airflow.sdk import get_current_context

        params = get_current_context()["params"]
        return run_etl(
            [
                "historico",
                "cargar-gold",
                "--destino",
                "/var/lib/observatorio/datos/oro/historico",
                "--espacio-disponible-bytes",
                str(params["available_storage_bytes"]),
                "--huella",
                params["expected_release_id"],
                "--ruta-capacidad",
                params["capacity_path"],
            ],
            timeout=8 * 3600,
        )

    @task(
        pool="etl_io",
        retries=1,
        retry_delay=timedelta(seconds=30),
        execution_timeout=timedelta(hours=3),
    )
    def verify_relational(_loaded):
        from airflow.sdk import get_current_context

        path = "/var/lib/observatorio/datos/oro/historico"
        return run_etl(
            [
                "historico",
                "verificar-postgres-gold",
                "--destino",
                path,
                "--huella",
                get_current_context()["params"]["expected_release_id"],
            ],
            timeout=3 * 3600,
        )

    @task(
        pool="etl_heavy",
        retries=1,
        retry_delay=timedelta(seconds=30),
        execution_timeout=timedelta(hours=3),
    )
    def build_gold_views(_verified):
        from airflow.sdk import get_current_context

        release_id = get_current_context()["params"]["expected_release_id"]
        return run_etl(
            ["historico", "construir-vistas-gold", "--huella", release_id], timeout=3 * 3600
        )

    @task(task_id="authorize_activation")
    def authorize_promotion(_views_result):
        from airflow.sdk import get_current_context

        params = get_current_context()["params"]
        require_approval(params, "approve_activation")
        actor = str(params["release_actor"]).strip()
        reason = str(params["release_reason"]).strip()
        if len(actor) < 3 or len(reason) < 12:
            raise ValueError("Activation requires release_actor and release_reason")
        return {"actor": actor, "reason": reason}

    @task(pool="etl_io", execution_timeout=timedelta(minutes=10))
    def activate(_approval):
        from airflow.sdk import get_current_context

        params = get_current_context()["params"]
        return run_etl(
            [
                "historico",
                "activar-gold",
                "--generacion-esperada",
                str(params["generation_expected"]),
                "--actor",
                params["release_actor"],
                "--motivo",
                params["release_reason"],
                "--destino",
                "/var/lib/observatorio/datos/oro/historico",
                "--huella",
                params["expected_release_id"],
            ],
            timeout=600,
        )

    upstream = verify_materialization()
    validation_branch(
        upstream,
        ["verificar-postgres-gold", "--destino", "/var/lib/observatorio/datos/oro/historico"],
    )
    plan_result = plan(upstream)
    activation_approval = authorize_promotion(
        build_gold_views(verify_relational(load_gold(authorize_loading(plan_result))))
    )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=15))
    def publish_catalog(_activation):
        """Sincroniza el catálogo CKAN con la versión recién activada, solo si se pidió."""
        from airflow.sdk import get_current_context

        if not get_current_context()["params"].get("publish_catalog"):
            return {"status": "omitido", "motivo": "publish_catalog=false"}
        huella = get_current_context()["params"]["expected_release_id"]
        run_etl(["historico", "preparar-ckan"], timeout=300)
        return run_etl(
            ["historico", "publicar-catalogo", "--huella", huella, "--aplicar"], timeout=600
        )

    publish_catalog(activate(activation_approval))


gold_deployment()
