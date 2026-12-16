"""Procesa la cohorte activa y enriquece solo dominios comprobados."""

from datetime import timedelta

import pendulum
from airflow.sdk import Param, dag, task
from etl_tasks import require_approval, run_etl

BASE = "/var/lib/observatorio/datos/seleccion/perfiles_corporativos"
PARAMS = {
    "approve_profiles": Param(False, type="boolean"),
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
    default_args={"retries": 0, "execution_timeout": timedelta(hours=4)},
    tags=["manual", "perfiles"],
)
def company_profiles():
    @task(task_id="authorize_pilot")
    def authorize_pilot():
        from airflow.sdk import get_current_context

        return require_approval(get_current_context()["params"], "approve_profiles")

    @task(pool="etl_io", execution_timeout=timedelta(minutes=5))
    def select_universe(_approval):
        import shutil
        from pathlib import Path

        root = Path("/var/lib/observatorio/datos")
        if shutil.disk_usage(root).free < 1_000_000_000:
            raise RuntimeError("Espacio insuficiente para perfiles")
        directory = max((root / "crudo/scvs/directorio").glob("directorio_????????.xlsx"))
        return run_etl(
            [
                "historico",
                "seleccionar-perfiles",
                "--directorio",
                str(directory),
                "--destino",
                f"{BASE}/universo.csv",
            ],
            timeout=300,
        )

    @task(pool="etl_io", execution_timeout=timedelta(hours=1))
    def collect_declared_sites(_select):
        return run_etl(
            [
                "historico",
                "descubrir-sitios-sercop",
                "--universo",
                f"{BASE}/universo.csv",
                "--semilla",
                "/workspace/etl/seed/dominios.csv",
                "--destino",
                f"{BASE}/sitios_sercop.csv",
                "--limite-solicitudes",
                "120",
            ],
            timeout=3600,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(hours=4))
    def discover_domains(_collect):
        return run_etl(
            [
                "historico",
                "descubrir-dominios-perfiles",
                "--fuentes",
                f"{BASE}/sitios_sercop.csv",
                "--fuentes",
                "/workspace/etl/seed/dominios.csv",
                "--universo",
                f"{BASE}/universo.csv",
                "--destino",
                f"{BASE}/universo_con_dominios.csv",
            ],
            timeout=4 * 3600,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(hours=3))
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
            timeout=3 * 3600,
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
    load(extract(capture(discover_domains(collect_declared_sites(select_universe(approval))))))


company_profiles()
