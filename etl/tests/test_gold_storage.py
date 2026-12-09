"""Storage planning does not require PostgreSQL or mutate the immutable release."""

import json

import pytest

from etl.procesamiento.gold import materialize_gold, plan_gold
from etl.publicacion.gold import integration_plan
from etl.publicacion.gold_schema import layout_signature, tables
from etl.publicacion.gold_storage import sample_artifacts

pytest_plugins = ["test_historical_gold"]


def test_sample_is_bounded_and_retains_native_values(gold_inputs):
    materialize_gold(plan_gold(*gold_inputs, include_context=False))
    manifest, samples, inventory = sample_artifacts(gold_inputs[-1], per_group=1)
    assert manifest["status"] == "validated_local_gold"
    assert inventory["indicador"]["rows"] == 80
    assert len(samples["indicador"]) == 2
    assert samples["medida_observada"][0]["release_key"] == 1
    assert samples["medida_observada"][0]["artifact_path"].endswith(".parquet")


def test_reference_normalization_keeps_native_keys():
    table = tables["medida_observada"]
    assert "release_id" not in table.c and "artifact_path" not in table.c
    assert {"release_key", "artifact_id", "artifact_row"} <= set(table.c.keys())
    assert str(table.c.anio.type) == "SMALLINT"
    assert len(layout_signature()) == 64


def test_stale_measurement_cannot_reduce_space_gate(monkeypatch, tmp_path):
    from etl.publicacion import gold

    release = tmp_path / "releases" / ("a" * 64)
    release.mkdir(parents=True)
    (release / "manifest.json").write_text("{}")
    monkeypatch.setattr(
        gold,
        "verify_current",
        lambda _: {
            "fingerprint": "a" * 64,
            "outputs": [],
            "quality": {},
        },
    )
    report = tmp_path / "measurement.json"
    report.write_text(json.dumps({"fingerprint": "b" * 64, "tables": []}))
    with pytest.raises(ValueError, match="does not match"):
        integration_plan(tmp_path, measurement=report)
