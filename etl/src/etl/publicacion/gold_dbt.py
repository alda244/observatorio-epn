"""Run the one dbt project in Gold mode; no financial recalculation or loading."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

from etl.publicacion.build import validate_artifacts
from etl.publicacion.gold_schema import CONTRACT


def build_views(
    engine, fingerprint: str, root: Path, *, run_only: bool = False, tests_only: bool = False
):
    if run_only and tests_only:
        raise ValueError("Seleccione solo vistas o solo pruebas")
    with engine.connect() as c:
        if c.scalar(text("SELECT current_database()")) != "observatorio_local":
            raise ValueError("Expected observatorio_local")
        if (
            c.scalar(
                text("SELECT integration_state FROM public.gold_release WHERE release_id=:id"),
                {"id": fingerprint},
            )
            != "validated"
        ):
            raise ValueError("Load must be committed and validated before dbt")
    password = engine.url.password
    if not password or engine.url.username != "postgres":
        raise ValueError("dbt requires the shared local postgres connection")
    executable = Path(sys.executable).with_name("dbt")
    if not executable.is_file():
        raise ValueError("Run uv sync --locked --all-packages --group analytics from the root")
    target = root / ".local/dbt/gold" / fingerprint / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    target.mkdir(parents=True, exist_ok=False)
    command = [
        str(executable),
        "test" if tests_only else "run" if run_only else "build",
        "--project-dir",
        str(root / "analytics"),
        "--profiles-dir",
        str(root / "analytics"),
        "--log-path",
        str(target / "logs"),
        "--vars",
        json.dumps({"gold_release_id": fingerprint, "gold_content_contract": CONTRACT}),
    ]
    env = {
        **os.environ,
        "DBT_ENV_SECRET_PASSWORD": password,
        "DBT_TARGET_PATH": str(target),
        "DBT_HOST": engine.url.host or "127.0.0.1",
        "DBT_PORT": str(engine.url.port or 5432),
        "DBT_DBNAME": "observatorio_local",
        "DBT_USER": engine.url.username,
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        "DO_NOT_TRACK": "1",
    }
    if tests_only:
        command += ["--select", "path:tests/gold"]
        env["PGOPTIONS"] = (
            env.get("PGOPTIONS", "") + " -c default_transaction_read_only=on"
        ).strip()
    with (target / "console.txt").open("w") as console:
        result = subprocess.run(
            command, env=env, stdout=console, stderr=subprocess.STDOUT, check=False
        )
    if result.returncode:
        raise ValueError("dbt build failed; inspect " + str(target / "console.txt"))
    manifest = (target / "manifest.json").read_bytes()
    results = (target / "run_results.json").read_bytes()
    if run_only or tests_only:
        graph, run = json.loads(manifest), json.loads(results)
        invocation = graph["metadata"]["invocation_id"]
        expected = {
            key
            for key, node in graph["nodes"].items()
            if node["resource_type"] == ("test" if tests_only else "model")
        }
        if (
            invocation != run["metadata"]["invocation_id"]
            or {row["unique_id"] for row in run["results"]} != expected
            or any(row["status"] != ("pass" if tests_only else "success") for row in run["results"])
        ):
            raise ValueError("Incomplete Gold projection run")
    else:
        graph, invocation = validate_artifacts(manifest, results)
    nodes = list(graph["nodes"].values())
    models = {node["name"] for node in nodes if node["resource_type"] == "model"}
    expected_models = {"gold_" + name for name in CONTRACT["tables"]} | {
        "gold_release",
        "gold_dataset",
        "registro_sri_empresa_resumen",
        "registro_sercop_adjudicacion_anual_entidad",
    }
    tests = {node["name"] for node in nodes if node["resource_type"] == "test"}
    expected_tests = {path.stem for path in (root / "analytics/tests/gold").glob("*.sql")}
    if models != expected_models or tests != expected_tests:
        raise ValueError("Unexpected dbt graph outside Gold and official company registries")
    return {
        "status": "gold_dbt_tests_passed"
        if tests_only
        else ("gold_views_projected_tests_pending" if run_only else "gold_dbt_build_passed"),
        "fingerprint": fingerprint,
        "invocation_id": invocation,
        "target": str(target),
        "models": 0 if tests_only else len(models),
        "tests": 0 if run_only else len(tests),
    }
