"""Small, fixed-command bridge from Airflow to the ETL runtime."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import tempfile

ETL_BIN = "/opt/runtimes/etl-env/bin/etl"
logger = logging.getLogger("observatorio.airflow.etl")


def safe_run_key(run_id: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", run_id).strip("_- ")
    if not value:
        raise ValueError("Airflow run_id cannot produce a safe output path")
    return value


def run_etl(
    arguments: list[str],
    *,
    timeout: int = 21600,
    parse_json: bool = False,
    env: dict[str, str] | None = None,
) -> dict:
    """Run an existing CLI operation, retaining only bounded diagnostic output."""
    if not arguments or any(not part or part.startswith("-") for part in arguments[:1]):
        raise ValueError("Invalid ETL command")
    command = [ETL_BIN, *arguments]
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as output_file:
        try:
            completed = subprocess.run(
                command,
                env={
                    **os.environ,
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": "/workspace/etl/src",
                    **(env or {}),
                },
                stdout=output_file,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError(f"ETL operation exceeded {timeout}s: {arguments[0]}") from error
        output_file.flush()
        output_file.seek(0, os.SEEK_END)
        output_size = output_file.tell()
        output_file.seek(max(0, output_size - 32000))
        tail = output_file.read().splitlines()[-30:]
        if completed.returncode:
            raise RuntimeError(
                f"ETL command failed ({completed.returncode}): {arguments[0]}\n"
                + "\n".join(line[-1000:] for line in tail)
            )
        result = {
            "status": "success",
            "operation": arguments[0],
            "exit_code": completed.returncode,
        }
        if parse_json:
            output_file.seek(0)
            try:
                result["result"] = json.load(output_file)
            except json.JSONDecodeError as error:
                raise ValueError(f"ETL operation did not return JSON: {arguments[0]}") from error
        result["output_bytes"] = output_size
        structured = {key: value for key, value in result.items() if key != "result"}
        if parse_json and isinstance(result.get("result"), dict):
            payload = result["result"]
            structured["result_status"] = payload.get("status")
            errors = payload.get("errors", [])
            structured["error_count"] = errors if isinstance(errors, int) else len(errors)
            if "fingerprint" in payload:
                structured["fingerprint"] = payload["fingerprint"]
        logger.info("etl_task_result %s", json.dumps(structured, sort_keys=True))
        return result


def require_approval(params: dict, key: str, *, expected: bool = True) -> dict:
    """Fail closed unless a named operator explicitly approves this run."""
    if params.get(key) is not expected:
        raise ValueError(f"Explicit Airflow parameter {key}=true is required")
    actor = str(params.get("approved_by", "")).strip()
    reason = str(params.get("reason", "")).strip()
    if len(actor) < 3 or len(reason) < 12:
        raise ValueError("Provide approved_by and a reason of at least 12 characters")
    return {"approved": True, "approved_by": actor, "reason": reason}


def require_successful_dag_run(dag_id: str, run_id: str) -> dict:
    """Read Airflow metadata and require a prior successful manual workflow run."""
    from airflow.models.dagrun import DagRun
    from airflow.utils.session import create_session
    from sqlalchemy import text

    with create_session() as session:
        session.execute(text("SET TRANSACTION READ ONLY"))
        row = (
            session.query(DagRun)
            .filter(DagRun.dag_id == dag_id, DagRun.run_id == run_id)
            .one_or_none()
        )
        if row is None or row.state != "success" or (row.conf or {}).get("validate_only"):
            raise ValueError(f"Required upstream DAG run is not successful: {dag_id}/{run_id}")
    return {"dag_id": dag_id, "run_id": run_id, "state": "success"}


def validation_branch(first_task, arguments):
    """Separate scheduler validation from any authorized writing path."""
    from airflow.sdk import get_current_context, task

    @task.branch(task_id="select_mode")
    def choose(first_id):
        return "validate_existing" if get_current_context()["params"]["validate_only"] else first_id

    @task(task_id="validate_existing", pool="etl_heavy")
    def validate():
        import shutil

        free = shutil.disk_usage("/var/lib/observatorio/datos").free
        result = run_etl(["historico", *arguments], timeout=10800, parse_json=True)
        if result["result"].get("status") == "waiting_for_load":
            raise ValueError("La versión no está cargada en PostgreSQL")
        return {"mode": "validate_only", "free_bytes": free, "output_bytes": result["output_bytes"]}

    choose(first_task.operator.task_id) >> [first_task, validate()]
