"""Company Profiles pilot: discovery, capture, extraction, load. Manual only.

Una sola corrida aprobada encadena los cuatro pasos del CLI existente
(`etl historico seleccionar-piloto-perfiles` -> `descubrir-dominios-perfiles`
-> `capturar-perfiles` -> `extraer-perfiles` -> `cargar-perfiles`); ninguno
busca un dominio por su cuenta, y `cargar-perfiles` solo reescribe una fila
si su contenido cambió desde la última captura.
"""

from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, task
from etl_tasks import require_approval, run_etl

BASE = "/var/lib/observatorio/datos/seleccion/perfiles_corporativos"
PARAMS = {
    "approve_profiles_pilot": Param(False, type="boolean"),
    "approved_by": Param("", type="string", maxLength=120),
    "reason": Param("", type="string", maxLength=500),
}


@dag(
    dag_id="observatorio_company_profiles",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params=PARAMS,
    default_args={"retries": 0, "execution_timeout": timedelta(hours=2)},
    tags=["manual", "perfiles"],
)
def company_profiles():
    @task(task_id="authorize_pilot")
    def authorize_pilot():
        from airflow.sdk import get_current_context

        return require_approval(get_current_context()["params"], "approve_profiles_pilot")

    @task(pool="etl_io", execution_timeout=timedelta(minutes=5))
    def select_universe(_approval):
        return run_etl(
            [
                "historico",
                "seleccionar-piloto-perfiles",
                "--destino",
                f"{BASE}/universo_piloto.csv",
            ],
            timeout=300,
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=30))
    def discover_domains(_select):
        return run_etl(
            [
                "historico",
                "descubrir-dominios-perfiles",
                "--fuentes",
                "/workspace/etl/seed/dominios.csv",
                "--universo",
                f"{BASE}/universo_piloto.csv",
                "--destino",
                f"{BASE}/universo_con_dominios.csv",
            ],
            timeout=1800,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=30))
    def capture(_discovery):
        return run_etl(
            [
                "historico",
                "capturar-perfiles",
                "--dominios",
                f"{BASE}/universo_con_dominios.csv",
                "--destino",
                f"{BASE}/capturas",
            ],
            timeout=1800,
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=5))
    def extract(_capture):
        return run_etl(
            [
                "historico",
                "extraer-perfiles",
                "--manifiesto",
                f"{BASE}/capturas/manifiesto.json",
                "--destino",
                f"{BASE}/perfiles.json",
            ],
            timeout=300,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=5))
    def load(_extract):
        return run_etl(
            ["historico", "cargar-perfiles", "--perfiles", f"{BASE}/perfiles.json"],
            timeout=300,
            parse_json=True,
        )

    approval = authorize_pilot()
    load(extract(capture(discover_domains(select_universe(approval)))))


company_profiles()
