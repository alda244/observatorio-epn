"""Real PostgreSQL + live FastAPI smoke, using the container's existing credentials."""

import argparse
import json
from decimal import Decimal
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy import text

from api.db import engine as private_engine
from api.releases.security import secret
from api.repositories.gold import company_indicators, datasets, resolve_release


def smoke(fingerprint, base_url):
    with private_engine().connect() as c:
        release = resolve_release(c, fingerprint)
        fingerprint = release["release_id"]
        key = c.execute(
            text("""SELECT expediente,anio FROM public.v_gold_indicador
            WHERE release_id=:id AND release_key=:key ORDER BY expediente,anio LIMIT 1"""),
            {"id": fingerprint, "key": release["release_key"]},
        ).one_or_none()
        if key is None:
            raise ValueError("No loaded/pinned Gold data available")
        expected = company_indicators(c, fingerprint, key.expediente, key.anio)
    url = (
        f"{base_url}/v1/privado/gold/{fingerprint}/empresas/{key.expediente}"
        f"/indicadores?anio={key.anio}"
    )
    try:
        urlopen(url, timeout=15)
    except HTTPError as error:
        if error.code != 401:
            raise ValueError("Gold endpoint must reject anonymous requests") from error
    else:
        raise ValueError("Gold endpoint allowed anonymous request")
    request = Request(url, headers={"Authorization": "Bearer " + secret("API_PRIVATE_TOKEN")})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    actual = {row["indicator"]: row for row in payload["datos"]}
    if not expected or len(actual) != len(expected) or payload["fingerprint"] != fingerprint:
        raise ValueError("Unexpected Gold HTTP coverage")
    for row in expected:
        other = actual[row["indicator"]]
        for column in [
            "formula_version",
            "unit",
            "value_exact",
            "status",
            "reason",
            "operand_ids",
            "artifact_path",
            "artifact_row",
        ]:
            if other[column] != row[column]:
                raise ValueError("Gold HTTP lineage/status differs from SQL")
        if row["value"] is None:
            if other["value"] is not None:
                raise ValueError("Gold HTTP missing value changed")
        elif not isinstance(other["value"], str) or Decimal(other["value"]) != row["value"]:
            raise ValueError("Gold HTTP Decimal changed")
    pages = verify_dataset_pages(fingerprint, base_url)
    directory_total = verify_public_membership(base_url)
    return {
        "status": "gold_postgres_http_smoke_passed",
        "datasets": pages,
        "fingerprint": fingerprint,
        "expediente": key.expediente,
        "anio": key.anio,
        "indicators": len(expected),
        "anonymous_status": 401,
        "precision_and_lineage_checked": True,
        "directory_total": directory_total,
    }


def verify_public_membership(base_url):
    """Compare public identity membership with the active release, without financial recasts."""
    with private_engine().connect() as c:
        active = resolve_release(c)
        new_member = c.scalar(
            text("""SELECT g.expediente FROM public.v_gold_empresa g
                LEFT JOIN public.empresa p USING(expediente)
                WHERE g.release_key=:key AND p.expediente IS NULL
                ORDER BY g.expediente LIMIT 1"""),
            {"key": active["release_key"]},
        )
    with urlopen(base_url + "/v1/empresas?limit=1", timeout=10) as response:
        directory = json.load(response)
    if directory["total"] != active["companies"]:
        raise ValueError("Public directory does not match active Gold membership")
    if new_member is not None:
        with urlopen(base_url + f"/v1/empresas/{new_member}", timeout=10) as response:
            detail = json.load(response)
        if detail["expediente"] != new_member or detail["cifras"]:
            raise ValueError("New cohort member must resolve without fabricated legacy figures")
    return directory["total"]


def verify_dataset_pages(fingerprint, base_url):
    """Bounded HTTP/SQL comparison and second-page checks for every catalogued dataset."""
    token = secret("API_PRIVATE_TOKEN")

    def fetch(path):
        request = Request(base_url + path, headers={"Authorization": "Bearer " + token})
        with urlopen(request, timeout=10) as response:
            if response.headers.get("Cache-Control") != "private, no-store":
                raise ValueError("Private Gold response must prevent caching")
            return json.load(response)

    checked = []
    with private_engine().connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text("SET LOCAL statement_timeout='5s'"))
        catalog = datasets(c, fingerprint)
        if not catalog:
            raise ValueError("Gold dataset catalog is empty")
        for entry in catalog:
            name, keys = entry["dataset"], entry["key_columns"]
            import re

            if any(not re.fullmatch(r"[a-z][a-z0-9_]*", key) for key in [name, *keys]):
                raise ValueError("Invalid Gold catalog identifier")
            path = f"/v1/privado/gold/{fingerprint}/datasets/{name}/datos?limit=2"
            page = fetch(path)
            query = text(
                "SELECT * FROM public.v_gold_"
                + name
                + " WHERE release_id=:id AND release_key=:key ORDER BY "
                + ",".join(keys)
                + " LIMIT 2"
            )
            expected = [
                dict(row)
                for row in c.execute(
                    query, {"id": fingerprint, "key": entry["release_key"]}
                ).mappings()
            ]
            if page["datos"] != json.loads(json.dumps(expected, default=str), parse_constant=str):
                raise ValueError("Gold HTTP values/provenance differ from SQL: " + name)
            if page["fingerprint"] != fingerprint or page["total"] != entry["rows"]:
                raise ValueError("Gold HTTP metadata differs: " + name)
            if page["next_cursor"]:
                following = fetch(path + "&" + urlencode({"cursor": page["next_cursor"]}))
                first = {tuple(row[key] for key in keys) for row in page["datos"]}
                second = {tuple(row[key] for key in keys) for row in following["datos"]}
                if first.intersection(second):
                    raise ValueError("Duplicate Gold pagination keys: " + name)
            checked.append(name)
    return checked


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--huella")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    args = parser.parse_args()
    print(json.dumps(smoke(args.huella, args.base_url), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
