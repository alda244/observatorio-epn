import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def setting(name: str, default=None):
    from dotenv import dotenv_values

    return os.getenv(name, dotenv_values(ROOT / ".env").get(name, default))


def database_url() -> str:
    from sqlalchemy.engine import URL

    from api.releases.security import ReleaseError

    password = setting("POSTGRES_PASSWORD")
    if (
        not password
        or setting("POSTGRES_USER", "postgres") != "postgres"
        or setting("POSTGRES_DB", "observatorio_local") != "observatorio_local"
    ):
        raise ReleaseError(503, "Conexión local postgres no configurada")
    return URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=password,
        host=setting("POSTGRES_HOST") or "127.0.0.1",
        port=int(setting("POSTGRES_PUERTO") or 5432),
        database=setting("POSTGRES_DB") or "observatorio_local",
    ).render_as_string(hide_password=False)


def data_root() -> Path:
    root = Path(setting("ETL_DATOS_DIR", str(ROOT / "etl/datos"))).expanduser()
    return root if root.is_absolute() else (ROOT / root).resolve()


def tic_series_file() -> Path:
    return data_root() / "plata/historico/inec/enesem_tic/serie.json"


def household_tic_file() -> Path:
    return data_root() / "plata/historico/inec/enemdu_tic/serie.json"


def open_data_dir() -> Path:
    return data_root() / "publicacion/abiertos"


def digital_skills_file() -> Path:
    return data_root() / "plata/historico/mintel/enhd/2021.json"


def smart_cities_file() -> Path:
    return data_root() / "plata/historico/mintel/nmcis/agregado.json"


def industrial_property_file() -> Path:
    return data_root() / "plata/historico/senadi/patentes/agregado.json"


def technology_procurement_file() -> Path:
    return data_root() / "plata/historico/sercop/tecnologia/indicadores.json"


def technology_ecosystem_file() -> Path:
    return data_root() / "plata/historico/ecosistema/tecnologico.json"


def forecasting_file() -> Path:
    return data_root() / "plata/historico/proyecciones/modelos.json"


def digital_government_file() -> Path:
    return data_root() / "plata/historico/gobierno_digital/tramites.json"


def ai_observatory_file() -> Path:
    return data_root() / "plata/historico/ia/observatorio.json"


def digital_indices_file() -> Path:
    return data_root() / "plata/historico/indices/madurez_digital.json"


def academic_offer_file() -> Path:
    return data_root() / "plata/historico/senescyt/oferta_tic.json"


def foreign_trade_file() -> Path:
    return data_root() / "plata/historico/senae/importaciones.json"


def technology_presence_file() -> Path:
    return data_root() / "plata/historico/empresas/presencia_tecnologica.json"


def key_findings_file() -> Path:
    return data_root() / "plata/historico/hallazgos.json"


def innovation_survey_file() -> Path:
    return data_root() / "plata/historico/inec/acti/2012_2014.json"


def business_intelligence_file() -> Path:
    return data_root() / "plata/historico/empresas/inteligencia.json"


def digital_registries_file() -> Path:
    return data_root() / "plata/historico/sri/economia_digital/catastros.json"


def sri_sales_dir() -> Path:
    return data_root() / "plata/historico/sri/ventas"


def tic_projection_file() -> Path:
    return data_root() / "plata/historico/inec/enesem_tic/proyeccion.json"


def quality_board() -> Path:
    return data_root() / "ejecuciones/calidad/tablero.json"


def source_watch_report() -> Path:
    return data_root() / "ejecuciones/vigilancia/ultimo.json"


def tic_context_file() -> Path:
    return data_root() / "plata/historico/inec/enesem_tic/2024.json"


def financial_variants_dir() -> Path:
    return data_root() / "plata/variantes_financieras"


def ranking_manifest() -> Path:
    default = data_root() / "crudo/MANIFEST.csv"
    return Path(os.getenv("API_RANKING_MANIFEST", str(default)))
