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


def _approval(context):
    return require_approval(context["params"], "approve_reprocessing")


@dag(
    dag_id="observatorio_scvs_silver",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=APPROVAL_PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=6)},
    tags=["manual", "scvs", "silver"],
)
def scvs_silver():
    @task(task_id="authorize_reprocessing")
    def authorize():
        from airflow.sdk import get_current_context

        return _approval(get_current_context())

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=8))
    def financial_statements(_approval_record):
        return run_etl(["historico", "financieros"], timeout=8 * 3600)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=4))
    def rankings(_approval_record):
        return run_etl(["historico", "ranking"], timeout=4 * 3600)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=2))
    def attributes(_approval_record):
        return run_etl(["historico", "atributos"], timeout=2 * 3600)

    @task(task_id="validate_silver", pool="etl_heavy", execution_timeout=timedelta(hours=2))
    def validate(_statements, _rankings, _attributes):
        return run_etl(["historico", "validar-plata"], timeout=2 * 3600, parse_json=True)

    approval = authorize()
    validation_branch(approval, ["validar-plata"])
    validate(financial_statements(approval), rankings(approval), attributes(approval))


scvs_silver()


@dag(
    dag_id="observatorio_inec_context",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=APPROVAL_PARAMS,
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
        return run_etl(["historico", "reem"], timeout=8 * 3600)

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=3))
    def tabulations(_approval_record):
        return run_etl(["historico", "reem-tabulados"], timeout=3 * 3600)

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
    params=APPROVAL_PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=4)},
    tags=["manual", "bce", "silver"],
)
def bce_context():
    @task(task_id="authorize_reprocessing")
    def authorize():
        from airflow.sdk import get_current_context

        return _approval(get_current_context())

    @task(pool="etl_heavy", execution_timeout=timedelta(hours=4))
    def process(_approval_record):
        return run_etl(["historico", "bce"], timeout=4 * 3600)

    approval = authorize()
    validation_branch(approval, ["validar-existentes", "bce"])
    process(approval)


bce_context()
