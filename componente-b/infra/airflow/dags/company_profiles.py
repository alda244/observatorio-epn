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
    "reuse_captures": Param(False, type="boolean"),
    # record graba las respuestas web de la corrida y replay las reproduce sin red. Sirve para
    # comprobar que, con las mismas respuestas, el pipeline produce exactamente el mismo resultado.
    "web_cache_mode": Param("off", enum=["off", "record", "replay"]),
    "web_cache_name": Param("", type="string", maxLength=40, pattern="^[A-Za-z0-9_-]*$"),
    "run_tag": Param("", type="string", maxLength=40, pattern="^[A-Za-z0-9_-]*$"),
}


def _web_env():
    """Variables de grabación o reproducción de respuestas web, o un diccionario vacío."""
    from airflow.sdk import get_current_context

    params = get_current_context()["params"]
    mode, name = params.get("web_cache_mode", "off"), params.get("web_cache_name", "")
    if mode == "off":
        return {}
    if not name:
        raise ValueError("web_cache_name es obligatorio con web_cache_mode record o replay")
    return {"ETL_WEB_CACHE_MODE": mode, "ETL_WEB_CACHE_DIR": f"{BASE}/respuestas_web/{name}"}


def _reuse_captures():
    from airflow.sdk import get_current_context

    return bool(get_current_context()["params"].get("reuse_captures", False))


def _sources(base: str) -> list[str]:
    """Fuentes de dominio declaradas para el descubrimiento de la corrida."""
    from pathlib import Path

    # Primero los candidatos por nombre (Common Crawl): las fuentes declaradas prevalecen.
    names = ("sitios_commoncrawl.csv", "sitios_exportadores.csv", "sitios_sercop.csv")
    sources = [f"{base}/{name}" for name in names if Path(base, name).is_file()]
    sources.append("/workspace/etl/seed/dominios.csv")
    if base != BASE:
        # Un lote acotado necesita las fuentes de toda la cohorte para detectar dominios
        # compartidos con empresas que no pertenecen al lote.
        sources = [f"{BASE}/{name}" for name in names if Path(BASE, name).is_file()] + sources
    return sources


def _scope():
    """(directorio de trabajo, empresas por categoría o 0, solicitudes SERCOP) de la corrida."""
    from airflow.sdk import get_current_context

    params = get_current_context()["params"]
    limit = int(params["companies_per_category"])
    tag = params.get("run_tag", "")
    if tag and not limit:
        raise ValueError("run_tag solo se admite en corridas acotadas")
    base = f"{BASE}/acotado_{limit}{'_' + tag if tag else ''}" if limit else BASE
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
        if _reuse_captures():
            from pathlib import Path

            for name in (
                "sitios_sercop.csv",
                "universo_con_dominios.csv",
                "capturas/manifiesto.json",
            ):
                if not Path(base, name).is_file():
                    raise ValueError("Falta evidencia local para revisar sin red: " + name)
            return {"status": "fuentes_locales_reutilizadas", "network_requests": 0}
        common = [
            "--universo",
            f"{base}/universo.csv",
            "--semilla",
            "/workspace/etl/seed/dominios.csv",
        ]
        sercop = run_etl(
            [
                "historico",
                "descubrir-sitios-sercop",
                *common,
                "--destino",
                f"{base}/sitios_sercop.csv",
                "--limite-solicitudes",
                str(requests),
            ],
            timeout=3600,
            parse_json=True,
        )
        exporters = run_etl(
            [
                "historico",
                "descubrir-sitios-exportadores",
                *common,
                "--destino",
                f"{base}/sitios_exportadores.csv",
            ],
            timeout=1800,
            parse_json=True,
        )
        commoncrawl = run_etl(
            [
                "historico",
                "descubrir-sitios-commoncrawl",
                "--destino",
                f"{base}/sitios_commoncrawl.csv",
                "--lote",
                f"{base}/ampliacion/universo.csv",
            ],
            timeout=1800,
            parse_json=True,
        )
        return {"sercop": sercop, "exportadores": exporters, "commoncrawl": commoncrawl}

    @task(pool="etl_io", execution_timeout=timedelta(hours=4))
    def discover_domains(_collect):

        base = _scope()[0]
        args = ["historico", "descubrir-dominios-perfiles"]
        if _reuse_captures():
            args += ["--revalidar-capturas"]
        for source in _sources(base):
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
            env=_web_env(),
        )

    @task(pool="etl_io", execution_timeout=timedelta(hours=3))
    def capture(_discovery):
        base = _scope()[0]
        args = [
            "historico",
            "capturar-perfiles",
            "--dominios",
            f"{base}/universo_con_dominios.csv",
            "--destino",
            f"{base}/capturas",
        ]
        if _reuse_captures():
            args += ["--reutilizar-parciales"]
        return run_etl(
            args,
            timeout=3 * 3600,
            parse_json=True,
            env=_web_env(),
        )

    @task(pool="etl_io", execution_timeout=timedelta(minutes=10))
    def revalidate_identity(_capture):
        """Sin red: aplica a las páginas ya capturadas la precedencia de evidencias y descarta
        identidades contradichas por el RUC de otra empresa de la cohorte."""
        base = _scope()[0]
        args = ["historico", "descubrir-dominios-perfiles", "--revalidar-capturas"]
        for source in _sources(base):
            args += ["--fuentes", source]
        return run_etl(
            [
                *args,
                "--universo",
                f"{base}/universo.csv",
                "--destino",
                f"{base}/universo_con_dominios.csv",
            ],
            timeout=600,
            parse_json=True,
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
        loaded = run_etl(
            ["historico", "cargar-perfiles", "--perfiles", f"{base}/perfiles.json"],
            timeout=300,
            parse_json=True,
        )
        quality = run_etl(
            [
                "historico",
                "evaluar-perfiles",
                "--dominios",
                f"{base}/universo_con_dominios.csv",
                "--manifiesto",
                f"{base}/capturas/manifiesto.json",
                "--perfiles",
                f"{base}/perfiles_publicados.json",
                "--destino",
                f"{base}/evaluacion_calidad.json",
                "--muestra",
                "150",
            ],
            timeout=300,
            parse_json=True,
        )
        return {"load": loaded, "quality": quality}

    @task(pool="etl_io", execution_timeout=timedelta(hours=2))
    def enrich(_load):
        """Atributos (sin red), PDF públicos del sitio verificado (con red, robots.txt y 25 MB
        como máximo) y presencia tecnológica agregada."""
        attributes = run_etl(["historico", "extraer-atributos-perfiles"], timeout=1800,
                             parse_json=True)  # fmt: skip
        if _reuse_captures():
            documents = {"status": "omitido_sin_red"}
        else:
            documents = run_etl(["historico", "procesar-documentos-web"], timeout=2 * 3600,
                                parse_json=True, env=_web_env())  # fmt: skip
        presence = run_etl(["historico", "presencia-tecnologica"], timeout=600, parse_json=True)
        return {"atributos": attributes, "documentos": documents, "presencia": presence}

    approval = authorize_pilot()
    discovered = discover_domains(collect_declared_sites(select_universe(approval)))
    enrich(load(extract(revalidate_identity(capture(discovered)))))


company_profiles()
