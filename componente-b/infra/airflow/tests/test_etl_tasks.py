"""Fixture tests for the bounded CLI bridge used by Airflow TaskFlow tasks."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "dags"))

import etl_tasks  # noqa: E402


def executable(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "etl-fixture"
    path.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_run_etl_returns_small_structured_result(monkeypatch, tmp_path):
    monkeypatch.setattr(
        etl_tasks,
        "ETL_BIN",
        str(executable(tmp_path, "import json; print(json.dumps({'status': 'checked'}))\n")),
    )

    result = etl_tasks.run_etl(["fixture"], parse_json=True)

    assert result["status"] == "success"
    assert result["result"] == {"status": "checked"}
    assert result["output_bytes"] > 0


def test_run_etl_surfaces_bounded_failure_diagnostics(monkeypatch, tmp_path):
    monkeypatch.setattr(
        etl_tasks,
        "ETL_BIN",
        str(executable(tmp_path, "import sys; print('fixture failure'); sys.exit(2)\n")),
    )

    with pytest.raises(RuntimeError, match="fixture failure"):
        etl_tasks.run_etl(["fixture"])


def test_run_etl_enforces_timeout(monkeypatch, tmp_path):
    monkeypatch.setattr(
        etl_tasks,
        "ETL_BIN",
        str(executable(tmp_path, "import time; time.sleep(2)\n")),
    )

    with pytest.raises(TimeoutError):
        etl_tasks.run_etl(["fixture"], timeout=0.05)


def test_approval_fails_closed_and_requires_audit_fields():
    with pytest.raises(ValueError):
        etl_tasks.require_approval(
            {"approved_by": "Ana", "reason": "reason long enough"}, "approve"
        )
    with pytest.raises(ValueError):
        etl_tasks.require_approval(
            {"approve": True, "approved_by": "Ana", "reason": "short"}, "approve"
        )
    assert etl_tasks.require_approval(
        {"approve": True, "approved_by": "Ana Rivera", "reason": "Reviewed and approved"},
        "approve",
    )["approved"]


def test_run_id_is_safe_for_path_segments():
    assert etl_tasks.safe_run_key("manual__2026/../run:one") == "manual__2026_run_one"
    with pytest.raises(ValueError):
        etl_tasks.safe_run_key("../")
