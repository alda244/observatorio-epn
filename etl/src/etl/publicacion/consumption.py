"""Check the already integrated Gold release. No extraction, build, COPY or promotion."""

import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sqlalchemy import create_engine

from etl import config
from etl.bd.status import local_connection_status


def verify_consumption(engine, api_base, token, *, request=None):
    status = local_connection_status(engine)
    expected = {
        "0028_company_profiles": 31,
        "0029_bce_pib": 32,
        "0030_source_records": 33,
        "0031_registry_analytics_read": 33,
        "0032_company_directory": 33,
        "0033_profile_contacts": 33,
        "0034_profile_history_values": 33,
        "0035_profile_identity_level": 33,
        "0036_registry_updated_index": 33,
        "0037_gold_measure_concept_index": 33,
    }.get(status.get("revision"), 30)
    if status.get("schema_tables") != {"public": expected, "airflow": 60}:
        raise ValueError(
            f"Expected {expected} business tables in public and 60 Airflow tables in airflow"
        )
    active = status["active_gold"]
    if len(active) != 1 or not status["registered_datasets"]:
        raise ValueError("Expected one activated validated Gold release and its catalog")

    def http(path, authenticated=True):
        headers = {"Authorization": "Bearer " + token} if authenticated else {}
        req = Request(api_base.rstrip("/") + path, headers=headers)
        if request:
            return request(req)
        try:
            with urlopen(req, timeout=10) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, None

    code, release = http("/v1/privado/gold/releases/activo")
    if code != 200 or release["release_id"] != active[0]["release_id"]:
        raise ValueError("HTTP active release differs from SQL")
    code, catalog = http("/v1/privado/gold/datasets")
    # API catalog wraps dataset metadata; it never returns business rows here.
    expected = {row["dataset"] for row in status["registered_datasets"]}
    if code != 200 or {row["dataset"] for row in catalog["datos"]} != expected:
        raise ValueError("HTTP dataset catalog differs from SQL")
    code, directory = http("/v1/empresas?limit=1", False)
    if code != 200 or directory["total"] != active[0]["companies"]:
        raise ValueError("Public directory membership differs from active Gold")
    anonymous, _ = http("/v1/privado/gold/releases/activo", False)
    if anonymous != 401:
        raise ValueError("Private Gold must require authentication")
    return {
        "status": "gold_consumption_verified",
        "fingerprint": active[0]["release_id"],
        "generation": active[0]["generation"],
        "datasets": sorted(expected),
        "directory_total": directory["total"],
        "connection_transition": status["status"],
        "anonymous_status": anonymous,
        "schema_tables": status["schema_tables"],
    }


def main():
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    token = os.environ.get("API_PRIVATE_TOKEN")
    if not token:
        from dotenv import dotenv_values

        token = dotenv_values(config.RAIZ / ".env").get("API_PRIVATE_TOKEN")
    if not token or len(token) < 32:
        raise ValueError("API_PRIVATE_TOKEN requires at least 32 characters")
    try:
        result = verify_consumption(engine, os.getenv("API_BASE_URL", "http://api:8001"), token)
    finally:
        engine.dispose()
    print(json.dumps(result))


if __name__ == "__main__":
    main()
