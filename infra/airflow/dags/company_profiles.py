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
    # 0 procesa la cohorte completa. Un valor positivo toma las N empresas con más ventas
    # de cada categoría y escribe en un directorio aislado sin tocar los artefactos completos.
    "companies_per_category": Param(0, type="integer", minimum=0, maximum=14080),
    "sercop_requests": Param(120, type="integer", minimum=0, maximum=600),
}


def _scope():
    """(directorio de trabajo, empresas por categoría o 0, solicitudes SERCOP) de la corrida."""
    from airflow.sdk import get_current_context

    params = get_current_context()["params"]
    limit = int(params["companies_per_category"])
    base = f"{BASE}/acotado_{limit}" if limit else BASE
    return base, limit, int(params["sercop_requests"])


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
        base, limit, _ = _scope()
        args = ["historico", "seleccionar-perfiles", "--destino", f"{base}/universo.csv"]
        if limit:
            args += ["--por-categoria", str(limit)]
        else:
            directory = max((root / "crudo/scvs/directorio").glob("directorio_????????.xlsx"))
            args += ["--directorio", str(directory)]
        return run_etl(args, timeout=300)

    @task(pool="etl_io", execution_timeout=timedelta(hours=1))
    def collect_declared_sites(_select):
        base, _, requests = _scope()
        return run_etl(
            [
                "historico",
                "descubrir-sitios-sercop",
                "--universo",
                f"{base}/universo.csv",
                "--semilla",
                "/workspace/etl/seed/dominios.csv",
                "--destino",
                f"{base}/sitios_sercop.csv",
                "--limite-solicitudes",
                str(requests),
            ],
            timeout=3600,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(hours=4))
    def discover_domains(_collect):
        from pathlib import Path

        base = _scope()[0]
        sources = [f"{base}/sitios_sercop.csv", "/workspace/etl/seed/dominios.csv"]
        if base != BASE and Path(f"{BASE}/sitios_sercop.csv").is_file():
            # Un lote acotado necesita las fuentes de toda la cohorte para detectar dominios
            # compartidos con empresas que no pertenecen al lote.
            sources.insert(0, f"{BASE}/sitios_sercop.csv")
        args = ["historico", "descubrir-dominios-perfiles"]
        for source in sources:
            args += ["--fuentes", source]
        return run_etl(
            [
                *args,
                "--universo",
                f"{base}/universo.csv",
                "--destino",
                f"{base}/universo_con_dominios.csv",
            ],
            timeout=4 * 3600,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(hours=3))
    def capture(_discovery):
        base = _scope()[0]
        return run_etl(
            [
                "historico",
                "capturar-perfiles",
                "--dominios",
                f"{base}/universo_con_dominios.csv",
                "--destino",
                f"{base}/capturas",
            ],
            timeout=3 * 3600,
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=5))
    def extract(_capture):
        base = _scope()[0]
        return run_etl(
            [
                "historico",
                "extraer-perfiles",
                "--manifiesto",
                f"{base}/capturas/manifiesto.json",
                "--destino",
                f"{base}/perfiles.json",
            ],
            timeout=300,
            parse_json=True,
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=5))
    def load(_extract):
        base = _scope()[0]
        return run_etl(
            ["historico", "cargar-perfiles", "--perfiles", f"{base}/perfiles.json"],
            timeout=300,
            parse_json=True,
        )

    approval = authorize_pilot()
    load(extract(capture(discover_domains(collect_declared_sites(select_universe(approval))))))


company_profiles()
