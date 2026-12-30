"""Physical retirement refuses unapproved, tampered or stale preservation evidence."""

import json
from unittest.mock import patch

import pytest

from etl.bd.model_transition_v1 import digest, retirement_gate


class Connection:
    def execute(self, sql):
        pass

    def scalar(self, sql):
        if "current_database" in str(sql):
            return "observatorio_local"
        if "current_user" in str(sql):
            return "postgres"
        return True


def test_guard_requires_approval_digest_and_unchanged_rows(tmp_path):
    path = tmp_path / "evidence.json"
    content = {"tables": {"core_company": {"columns": [], "rows": []}}}
    fingerprint = digest(content)
    path.write_text(json.dumps(dict(content, sha256=fingerprint)))
    args = dict(retirement_evidence=str(path), retirement_digest=fingerprint)
    with pytest.raises(ValueError, match="approval"):
        retirement_gate(Connection(), ("core_company",), args)
    args["approve_model_retirement"] = "true"
    with patch(
        "etl.bd.model_transition_v1.table_evidence", return_value=content["tables"]["core_company"]
    ):
        retirement_gate(Connection(), ("core_company",), args)
    with patch("etl.bd.model_transition_v1.table_evidence", return_value={"rows": ["new"]}):
        with pytest.raises(ValueError, match="changed"):
            retirement_gate(Connection(), ("core_company",), args)
    args["retirement_digest"] = "invalid"
    with pytest.raises(ValueError, match="digest"):
        retirement_gate(Connection(), ("core_company",), args)
    args["retirement_digest"] = fingerprint
    path.write_text(json.dumps(dict(content, sha256="tampered")))
    with pytest.raises(ValueError, match="digest"):
        retirement_gate(Connection(), ("core_company",), args)
