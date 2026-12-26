"""Manual source-to-Silver workflows backed by the existing ETL CLI."""

from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, task
from etl_tasks import require_approval, run_etl, validation_branch

APPROVAL_PARAMS = {
    "validate_only": Param(False, type="boolean"),
    "approve_reprocessing": Param(False, type="boolean"),
    "approved_by": Param("", type="string", maxLength=120),
    "reason": Param("", type="string", maxLength=500),
}
# `scope` limita el reprocesamiento a la parte de la fuente que cambió (propuesta de la vigilancia).
SCVS_PARAMS = {
    **APPROVAL_PARAMS,
    "registry_only": Param(False, type="boolean"),
    "scope": Param("all", enum=["all", "financial_statements", "rankings", "attributes"]),
}
INEC_PARAMS = {**APPROVAL_PARAMS, "scope": Param("all", enum=["all", "reem", "tabulations"])}
# Contexto económico y digital nacional: BCE, formulario 104 y catastros del SRI, SERCOP
# (nacional y tecnológico, con el ecosistema de la cohorte), MINTEL y SENADI.
ECONOMIC_PARAMS = {
    **APPROVAL_PARAMS,
    "scope": Param(
        "all",
        enum=[
            "all",
            "bce",
            "sri_sales",
            "sercop_national",
            "sercop_technology",
            "digital_skills",
            "digital_services",
            "innovation",
            "foreign_trade",
        ],
    ),
}


def _approval(context):
    return require_approval(context["params"], "approve_reprocessing")


def _in_scope(name):
    from airflow.sdk import get_current_context

    return get_current_context()["params"]["scope"] in ("all", name)


@dag(
    dag_id="observatorio_scvs_silver",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=SCVS_PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=6)},
    tags=["manual", "scvs", "silver"],
)
def scvs_silver():
    @task(task_id="authorize_reprocessing")
    def authorize():
        from airflow.sdk import get_current_context

        return _approval(get_current_context())

    @task.branch(task_id="select_processing_path")
    def select_processing_path(_approval_record):
        from airflow.sdk import get_current_context

        params = get_current_context()["params"]
        if params["validate_only"]:
            return "validate_existing"
        if params["registry_only"]:
            return "integrate_official_registries"
        if params["scope"] != "all":
            return params["scope"]
        return ["financial_statements", "rankings", "attributes"]

    @task(task_id="validate_existing", pool="etl_heavy")
    def validate_existing(_selection):
        return run_etl(["historico", "validar-plata"], timeout=2 * 3600, parse_json=True)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=8))
    def financial_statements(_approval_record):
        return run_etl(["historico", "financieros"], timeout=8 * 3600)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=4))
    def rankings(_approval_record):
        return run_etl(["historico", "ranking"], timeout=4 * 3600)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=2))
    def attributes(_approval_record):
        return run_etl(["historico", "atributos"], timeout=2 * 3600)

    @task(
        task_id="validate_silver",
        pool="etl_heavy",
        execution_timeout=timedelta(hours=2),
        trigger_rule="none_failed_min_one_success",
    )
    def validate(_statements, _rankings, _attributes):
        return run_etl(["historico", "validar-plata"], timeout=2 * 3600, parse_json=True)

    @task(
        task_id="integrate_official_registries",
        pool="etl_io",
        execution_timeout=timedelta(hours=6),
        trigger_rule="none_failed_min_one_success",
    )
    def registry_records(_selection, _validated=None):
        from airflow.sdk import get_current_context

        if get_current_context()["params"]["validate_only"]:
            return {"status": "skipped_validate_only"}
        import shutil

        free_bytes = shutil.disk_usage("/var/lib/observatorio/datos").free
        if free_bytes < 1_000_000_000:
            raise RuntimeError("Menos de 1 GB disponible para publicar registros oficiales")
        sri = run_etl(["historico", "cruzar-ruc", "sri"], timeout=3 * 3600, parse_json=True)
        sercop = run_etl(["historico", "cruzar-ruc", "sercop"], timeout=3 * 3600, parse_json=True)
        return {"sri": sri["result"], "sercop": sercop["result"], "free_bytes": free_bytes}

    approval = authorize()
    selected = select_processing_path(approval)
    validated = validate(financial_statements(selected), rankings(selected), attributes(selected))
    registry_records(selected, validated)
    validate_existing(selected)


scvs_silver()


@dag(
    dag_id="observatorio_inec_context",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=INEC_PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=8)},
    tags=["manual", "inec", "silver"],
)
def inec_context():
    @task(task_id="authorize_reprocessing")
    def authorize():
        from airflow.sdk import get_current_context

        return _approval(get_current_context())

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=8))
    def reem(_approval_record):
        if not _in_scope("reem"):
            return {"status": "skipped_by_scope"}
        return run_etl(["historico", "reem"], timeout=8 * 3600)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=3))
    def tabulations(_approval_record):
        from pathlib import Path

        if not _in_scope("tabulations"):
            return {"status": "skipped_by_scope"}
        result = run_etl(["historico", "reem-tabulados"], timeout=3 * 3600)
        survey = Path("/var/lib/observatorio/datos/crudo/inec/enesem")
        if (survey / "BDD_Enesem_TomoI_CSV.zip").is_file():
            result["enesem"] = run_etl(["historico", "enesem"], timeout=600, parse_json=True)[
                "result"
            ]
        if any(survey.glob("tic_*/*.zip")):
            result["enesem_tic"] = run_etl(
                ["historico", "enesem-tic"], timeout=600, parse_json=True
            )["result"]
        households = Path("/var/lib/observatorio/datos/crudo/inec/enemdu_tic")
        if any(households.glob("*/2_BDD_DATOS_ABIERTOS*.zip")):
            result["enemdu_tic"] = run_etl(
                ["historico", "enemdu-tic"], timeout=900, parse_json=True
            )["result"]
        return result

    approval = authorize()
    validation_branch(approval, ["validar-existentes", "inec"])
    reem(approval), tabulations(approval)


inec_context()


@dag(
    dag_id="observatorio_bce_context",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=ECONOMIC_PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=4)},
    tags=["manual", "bce", "sri", "silver"],
)
def bce_context():
    @task(task_id="authorize_reprocessing")
    def authorize():
        from airflow.sdk import get_current_context

        return _approval(get_current_context())

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=4))
    def process(_approval_record):
        if not _in_scope("bce"):
            return {"status": "skipped_by_scope"}
        return run_etl(["historico", "bce"], timeout=4 * 3600)

    @task(task_id="sri_sales", pool="etl_io", execution_timeout=timedelta(minutes=30))
    def sri_sales(_approval_record):
        """Ventas y compras del formulario 104 ya registradas en Bronce (no descarga)."""
        if not _in_scope("sri_sales"):
            return {"status": "skipped_by_scope"}
        return run_etl(["historico", "ventas-sri"], timeout=1800, parse_json=True)["result"]

    @task(task_id="sercop_national", pool="etl_heavy", execution_timeout=timedelta(minutes=30))
    def sercop_national(_approval_record):
        """Agregado nacional OCDS del SERCOP (independiente de la cohorte SCVS)."""
        if not _in_scope("sercop_national"):
            return {"status": "skipped_by_scope"}
        return run_etl(["historico", "sercop-nacional"], timeout=1800, parse_json=True)["result"]

    @task(task_id="sercop_technology", pool="etl_heavy", execution_timeout=timedelta(minutes=30))
    def sercop_technology(_approval_record):
        """Contratación tecnológica (OCDS JSON, CPC por ítem) y ecosistema de empresas
        tecnológicas de la cohorte, que usa sus proveedores, e inteligencia empresarial (lectura
        del Gold activo, rankings SCVS completos y adjudicaciones)."""
        if not _in_scope("sercop_technology"):
            return {"status": "skipped_by_scope"}
        procurement = run_etl(["historico", "sercop-tecnologia"], timeout=1800, parse_json=True)
        ecosystem = run_etl(["historico", "ecosistema-tecnologico"], timeout=600, parse_json=True)
        business = run_etl(["historico", "inteligencia-empresarial"], timeout=600, parse_json=True)
        return {"contratacion": procurement["result"], "ecosistema": ecosystem["result"],
                "inteligencia_empresarial": business["result"]}  # fmt: skip

    @task(task_id="digital_skills", pool="etl_io", execution_timeout=timedelta(minutes=10))
    def digital_skills(_approval_record):
        """Registro de habilidades digitales del MINTEL (solo el recurso sin datos personales)."""
        if not _in_scope("digital_skills"):
            return {"status": "skipped_by_scope"}
        return run_etl(["historico", "mintel-enhd"], timeout=600, parse_json=True)["result"]

    @task(task_id="digital_services", pool="etl_io", execution_timeout=timedelta(minutes=10))
    def digital_services(_approval_record):
        """Ciudades inteligentes (MINTEL), catastros de economía digital del SRI y trámites de
        gob.ec de la última instantánea registrada (no descarga; `registrar-gobec` es manual)."""
        if not _in_scope("digital_services"):
            return {"status": "skipped_by_scope"}
        return {
            "ciudades_inteligentes": run_etl(
                ["historico", "mintel-nmcis"], timeout=600, parse_json=True
            )["result"],
            "economia_digital": run_etl(
                ["historico", "sri-economia-digital"], timeout=600, parse_json=True
            )["result"],
            "gobierno_digital": run_etl(
                ["historico", "gobierno-digital"], timeout=600, parse_json=True
            )["result"],
        }

    @task(task_id="foreign_trade", pool="etl_heavy", execution_timeout=timedelta(hours=2))
    def foreign_trade(_approval_record):
        """Importaciones del SENAE (CC BY) en flujo: solo descarga los CSV semestrales nuevos o
        cuyo tamaño declarado cambió; los ya agregados se reutilizan desde su recibo."""
        if not _in_scope("foreign_trade"):
            return {"status": "skipped_by_scope"}
        return run_etl(["historico", "senae-importaciones"], timeout=2 * 3600,
                       parse_json=True)["result"]  # fmt: skip

    @task(task_id="innovation", pool="etl_io", execution_timeout=timedelta(minutes=10))
    def innovation(_approval_record):
        """Solicitudes del SENADI, encuesta ACTI 2012–2014 y observatorio de IA (usa la última
        consulta de OpenAlex y la contratación tecnológica ya procesadas; `openalex-ia` descarga
        y es manual)."""
        if not _in_scope("innovation"):
            return {"status": "skipped_by_scope"}
        patents = run_etl(["historico", "senadi-patentes"], timeout=600, parse_json=True)
        survey = run_etl(["historico", "acti-innovacion"], timeout=600, parse_json=True)
        ai = run_etl(["historico", "observatorio-ia"], timeout=600, parse_json=True)
        indices = run_etl(["historico", "indices-digitales"], timeout=600, parse_json=True)
        findings = run_etl(["historico", "hallazgos"], timeout=300, parse_json=True)
        return {"patentes": patents["result"], "acti": survey["result"],
                "observatorio_ia": ai["result"], "indices": indices["result"],
                "hallazgos": findings["result"]}  # fmt: skip

    approval = authorize()
    validation_branch(approval, ["validar-existentes", "bce"])
    process(approval)
    sri_sales(approval)
    sercop_national(approval)
    sercop_technology(approval)
    digital_skills(approval)
    digital_services(approval)
    innovation(approval)
    foreign_trade(approval)


bce_context()
