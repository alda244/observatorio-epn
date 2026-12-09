"""Contratos MB-03: metadata, medidas, CIIU y balances; todo offline."""

import csv
import hashlib
import json
from dataclasses import asdict, replace
from decimal import Decimal
from importlib.resources import files

import pandas as pd
import pytest
from pandera.errors import SchemaErrors

from etl.contracts import Contract, Measure, PublicationBlocked
from etl.contracts.ciiu import classify
from etl.contracts.financial import account_fields, load_contract, validate_frame, verify_manifest
from etl.contracts.metadata import SOURCE_IDS
from etl.fuentes import financial_schema as financials


@pytest.fixture
def metadata():
    data = asdict(load_contract())
    data["fields"] = dict(data["fields"])
    for name in ["primary_key", "quality_rules", "publication_restrictions", "nullable_fields"]:
        data[name] = list(data[name])
    return data


@pytest.fixture
def balances():
    from pathlib import Path

    cases = pd.read_csv(Path(__file__).parent / "fixtures/balances_gate.csv", dtype={"ruc": str})
    for field in financials.CUENTAS.values():
        if field not in cases:
            cases[field] = 0.0
    cases["ciiu"] = "J6201.01"
    return cases


def test_contrato_2025_reutiliza_cuentas_y_bloquea_republicacion():
    contract = load_contract()
    assert len(account_fields()) == 25
    assert {r["field"] for r in account_fields()} == set(financials.CUENTAS.values())
    assert set(financials.CUENTAS.values()) <= dict(contract.fields).keys()
    assert contract.primary_key == ("expediente", "anio")
    with pytest.raises(PublicationBlocked):
        contract.require_publication()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("contract_version", "2.0.0"),
        ("country", "US"),
        ("institution", ""),
        ("source_id", "unknown"),
        ("sha256", "no es un hash"),
        ("resource_url", "https://user:password@example.ec/archivo"),
        ("resource_url", "http://example.ec/archivo"),
        ("resource_path", "../archivo"),
        ("resource_path", "/archivo"),
        ("period_start", "2026-01-01"),
        ("cutoff_on", "2027-01-01"),
        ("captured_on", "fecha"),
        ("currency", "EUR"),
        ("resource_format", "unknown"),
        ("delimiter", "varios"),
        ("publication_restrictions", []),
        ("primary_key", ["desconocida"]),
        ("primary_key", ["expediente", "expediente"]),
        ("fields", {"expediente": "objeto"}),
        ("quality_rules", []),
        ("reuse_status", "authorized"),
        ("reuse_status", "publico_es_libre"),
    ],
)
def test_metadata_invalida_no_se_acepta(metadata, field, value):
    metadata[field] = value
    with pytest.raises(ValueError):
        Contract.from_dict(metadata)


def test_campos_desconocidos_y_ausentes_rechazados(metadata):
    metadata["token"] = "no permitido"
    with pytest.raises(ValueError):
        Contract.from_dict(metadata)
    del metadata["token"]
    del metadata["edition_id"]
    with pytest.raises(ValueError):
        Contract.from_dict(metadata)


def test_autorizacion_exige_evidencia_y_licencia(metadata):
    metadata.update(
        reuse_status="authorized", reuse_evidence="revision-fixture", license_id="permiso-fixture"
    )
    Contract.from_dict(metadata).require_publication()
    metadata["reuse_status"] = "restricted"
    with pytest.raises(PublicationBlocked):
        Contract.from_dict(metadata).require_publication()


def test_recurso_hash_y_ruta_real_sin_descargar(metadata, tmp_path):
    body = b"fixture financiero"
    (tmp_path / "balances.txt").write_bytes(body)
    metadata.update(resource_path="balances.txt", sha256=hashlib.sha256(body).hexdigest())
    contract = Contract.from_dict(metadata)
    contract.verify_resource(tmp_path)
    (tmp_path / "balances.txt").write_bytes(b"alterado")
    with pytest.raises(ValueError, match="Hash"):
        contract.verify_resource(tmp_path)


def test_recurso_enlace_no_permitido(metadata, tmp_path):
    (tmp_path / "archivo").write_text("fixture")
    (tmp_path / "enlace").symlink_to(tmp_path / "archivo")
    metadata["resource_path"] = "enlace"
    with pytest.raises(ValueError, match="enlace"):
        Contract.from_dict(metadata).verify_resource(tmp_path)


def test_edicion_concilia_manifiesto_y_rechaza_cambio(tmp_path):
    contract = load_contract()
    row = {
        "archivo": contract.resource_path,
        "url_origen": contract.resource_url,
        "sha256": contract.sha256,
        "fecha_descarga": contract.captured_on,
        "fecha_corte": contract.cutoff_on,
    }
    path = tmp_path / "manifest.csv"

    def write():
        with path.open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)

    write()
    verify_manifest(contract, path)
    row["fecha_corte"] = "2026-10-31"
    write()
    with pytest.raises(ValueError, match="Edición"):
        verify_manifest(contract, path)


@pytest.mark.parametrize("value", [0, 0.0, "0.00", -2.5])
def test_cero_y_valor_observado_no_se_imputan(value):
    measure = Measure.parse(value)
    assert measure.status == "observed"
    assert measure.value == Decimal(str(value))
    assert Measure.parse(None).status == "missing"


@pytest.mark.parametrize("status", ["not_reported", "not_applicable"])
def test_ausencia_declarada_requiere_evidencia_y_no_tiene_valor(status):
    with pytest.raises(ValueError):
        Measure.parse(None, status=status)
    with pytest.raises(ValueError):
        Measure.parse(0, status=status, evidence="diccionario edición/campo")
    result = Measure.parse(None, status=status, evidence="diccionario edición/campo")
    assert result.value is None
    assert result.status == status


@pytest.mark.parametrize("value", [True, "NaN", "Infinity", "", "no reportado"])
def test_valores_no_finitos_o_no_numericos_no_se_disfrazan_de_ausentes(value):
    with pytest.raises(ValueError):
        Measure.parse(value)


@pytest.mark.parametrize(
    ("code", "category", "status"),
    [
        ("J61", "TEC", "prefix_only"),
        ("J6201.01", "TEC", "prefix_only"),
        ("J63", "TEC", "prefix_only"),
        ("J5820", "TEC", "prefix_only"),
        ("J58", None, "prefix_only"),
        ("J59", None, "prefix_only"),
        ("J", None, "prefix_only"),
        ("G4711.01", "G", "prefix_only"),
        ("C10", "C", "prefix_only"),
        ("M71", "M", "prefix_only"),
        ("K6512.02", "K", "prefix_only"),
        ("K6430.10", "K", "unresolved"),
        ("K6611.10", "K", "unresolved"),
        ("ZZZZZ.ZZ", None, "invalid"),
        ("", None, "invalid"),
        ("J61basura", None, "invalid"),
    ],
)
def test_clasificacion_por_prefijo_no_inventa_homologacion(code, category, status):
    result = classify(code, institution="SCVS", revision="no_declarada_snapshot_2025")
    assert (result.original, result.normalized) == (code, code.upper())
    assert (result.category, result.status) == (category, status)
    assert result.rule_version == "1.0.0"


def test_normalizacion_no_borra_codigo_original():
    result = classify(" k6430.10 ", institution="SCVS", revision="no_declarada")
    assert result.original == " k6430.10 "
    assert result.normalized == "K6430.10"
    assert result.status == "unresolved"


@pytest.mark.parametrize(
    "case", ["valido", "cero_observado", "patrimonio_negativo", "limite_tolerancia"]
)
def test_balances_validos_del_fixture_existente(balances, case):
    frame = balances.loc[balances.caso.eq(case)].drop(columns="caso")
    validated = validate_frame(frame)
    assert len(validated) == 1


@pytest.mark.parametrize("case", ["descuadrado", "activo_negativo", "activo_ausente"])
def test_balance_invalido_del_fixture_existente(balances, case):
    with pytest.raises(SchemaErrors):
        validate_frame(balances.loc[balances.caso.eq(case)].drop(columns="caso"))


def test_clave_periodo_cuenta_faltante_tipo_y_no_finito(balances):
    valid = balances.loc[balances.caso.eq("valido")].drop(columns="caso")
    invalid_frames = [
        pd.concat([valid, valid]),
        valid.assign(anio=2024),
        valid.drop(columns="efectivo_equivalentes"),
        valid.assign(efectivo_equivalentes="100"),
        valid.assign(efectivo_equivalentes=float("inf")),
        valid.iloc[:0],
    ]
    for invalid in invalid_frames:
        with pytest.raises(ValueError):
            validate_frame(invalid)
    with pytest.raises(ValueError):
        validate_frame(valid, replace(load_contract(), edition_id="otra-edicion"))


def test_plantillas_multifuente_no_se_presentan_como_conectores():
    data = json.loads(
        files("etl.contracts").joinpath("definitions/source_templates_v1.json").read_text()
    )
    assert set(data["sources"]) == SOURCE_IDS
    assert data["status"] == "design_templates_not_integrated_datasets"
    assert data["sources"]["enesem"]["population"] == "survey_sample"


def test_contrato_roundtrip_y_lectura_json(metadata, tmp_path):
    contract = Contract.from_dict(metadata)
    path = tmp_path / "contract.json"
    path.write_text(json.dumps(contract.to_dict()))
    assert Contract.read(path) == contract


def test_cuentas_no_requieren_derivado_de_personal_y_rechazan_metadata_distinta(balances):
    valid = balances.loc[balances.caso.eq("valido")].drop(columns=["caso", "gasto_personal"])
    assert len(validate_frame(valid)) == 1
    for changes in [
        {"currency": None},
        {"source_id": "corporate"},
        {"unit": "miles USD"},
        {"period_start": "2024-01-01"},
        {"sha256": "0" * 64},
    ]:
        with pytest.raises(ValueError):
            validate_frame(valid, replace(load_contract(), **changes))
    with pytest.raises(ValueError):
        validate_frame(valid.assign(ciiu=123))


def test_no_reportado_no_se_deduce_de_ventas_o_cero():
    # El contrato no reproduce la heurística H04 del ranking legado.
    assert Measure.parse(0).status == "observed"
    with pytest.raises(ValueError):
        Measure.parse(None, status="not_reported", evidence="")


def test_ciiu_ausente_se_conserva_sin_inventar_categoria(balances):
    valid = balances.loc[balances.caso.eq("valido")].drop(columns="caso")
    result = validate_frame(valid.assign(ciiu=None))
    assert result.ciiu.isna().all()
    assert "ciiu" in load_contract().nullable_fields
