"""Build gates use complete evidence, never an approval boolean alone."""

import json

import pytest

from etl.publicacion.build import validate_artifacts


def artifacts():
    graph = {
        "metadata": {"invocation_id": "a"},
        "nodes": {"model.x": {"resource_type": "model"}, "test.x": {"resource_type": "test"}},
    }
    results = {
        "metadata": {"invocation_id": "a"},
        "results": [
            {"unique_id": "model.x", "status": "success"},
            {"unique_id": "test.x", "status": "pass"},
        ],
    }
    return graph, results


@pytest.mark.parametrize("case", ["negative", "incomplete", "mismatched", "duplicate", "skipped"])
def test_gate_no_confia_en_booleano(case):
    graph, results = artifacts()
    assert validate_artifacts(json.dumps(graph), json.dumps(results))[1] == "a"
    if case == "negative":
        results["results"][1]["status"] = "fail"
    if case == "skipped":
        results["results"][1]["status"] = "skipped"
    if case == "incomplete":
        results["results"].pop()
    if case == "mismatched":
        results["metadata"]["invocation_id"] = "b"
    if case == "duplicate":
        results["results"].append(results["results"][0])
    with pytest.raises(ValueError):
        validate_artifacts(json.dumps(graph), json.dumps(results))
