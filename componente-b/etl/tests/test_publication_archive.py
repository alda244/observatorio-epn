"""Only explicitly approved, independently evidenced fixtures may be archived."""

import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from etl.bd.publication_archive_v1 import archive_fixtures, authored_fixture


@pytest.fixture
def historical_fixture():
    return dict(
        product_id="synthetic.example",
        population="synthetic",
        gold_release_key=None,
        product_definition={"kind": "synthetic"},
        legacy_index={"kind": "synthetic"},
        build_seal={
            "kind": "synthetic",
            "seal": {"authored_fixture": True, "input_sha256": "a" * 64},
        },
        manifest={
            "accounts": 0,
            "indicators": 0,
            "input": {
                "sha256": "a" * 64,
                "contract": {
                    "sha256": "a" * 64,
                    "institution": "Observatorio EPN - fixtures sinteticos propios",
                    "resource_url": "https://example.invalid/releases-fixtures",
                    "fields": {"id": "integer", "value": "integer"},
                    "primary_key": ["id"],
                    "nullable_fields": [],
                    "unit": "synthetic integer",
                    "publication_restrictions": ["synthetic_only"],
                },
            },
        },
    )


def test_fixture_requires_specific_approval_and_evidence(historical_fixture):
    assert authored_fixture(historical_fixture)
    c = Mock()
    c.execute.return_value.mappings.return_value.all.return_value = [historical_fixture]
    with pytest.raises(ValueError, match="Specific archival approval"):
        archive_fixtures(c, None, {})
    with pytest.raises(ValueError, match="preservation evidence"):
        archive_fixtures(c, None, {"archive_historical_fixtures": "true"})


@pytest.mark.parametrize(
    "path,value",
    [
        (("product_id",), "empresa.real"),
        (("population",), "cohorte"),
        (("gold_release_key",), 1),
        (("product_definition", "kind"), "scvs_financial"),
        (("legacy_index", "kind"), "scvs_financial"),
        (("build_seal", "kind"), "production"),
        (("build_seal", "seal", "authored_fixture"), False),
        (("build_seal", "seal", "input_sha256"), "b" * 64),
        (("manifest", "accounts"), 1),
        (("manifest", "indicators"), 1),
        (
            ("manifest", "input", "contract", "fields"),
            {"expediente": "integer", "activo": "decimal"},
        ),
        (("manifest", "input", "contract", "institution"), "SCVS"),
        (("manifest", "input", "contract", "resource_url"), "https://www.supercias.gob.ec"),
        (("manifest", "input", "contract", "publication_restrictions"), []),
    ],
)
def test_name_or_one_marker_cannot_exempt_real_data(historical_fixture, path, value):
    candidate = deepcopy(historical_fixture)
    parent = candidate
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    assert not authored_fixture(candidate)


def test_mislabelled_business_payload_stops_archival_before_any_ddl(historical_fixture):
    # Even a declared fixture must not hide a unique financial payload in Serving.
    candidate = dict(
        historical_fixture,
        id="00000000-0000-0000-0000-000000000001",
        period="2025",
        legacy_index={"kind": "synthetic", "record_count": 1},
    )
    original = json.dumps({"id": candidate["id"]})
    evidence = {
        "tables": {
            "publication_release": {"columns": [["id", "uuid", True]], "rows": [original]},
            "serving_record": {
                "rows": [
                    json.dumps(
                        {
                            "release_id": candidate["id"],
                            "entity_id": 1,
                            "fiscal_year": 2025,
                            "category": None,
                            "in_pilot": None,
                            "payload": {"id": 1, "activo": "100.00"},
                        }
                    )
                ]
            },
        }
    }
    c = Mock()
    c.execute.return_value.mappings.return_value.all.return_value = [candidate]
    c.scalars.return_value.all.return_value = [original]
    with pytest.raises(ValueError, match="outside the closed fixture schema"):
        archive_fixtures(c, evidence, {"archive_historical_fixtures": "true"})
    assert not any("ALTER TABLE" in str(call) for call in c.execute.call_args_list)
