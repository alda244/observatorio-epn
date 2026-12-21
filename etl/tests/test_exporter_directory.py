import json
import os
import time

import pytest

from etl.fuentes import exporter_directory as direx

SECTOR_ID = "11111111-2222-3333-4444-555555555555"
INDEX = f'<select name="sector"><option value="{SECTOR_ID}">PL&Aacute;STICOS</option></select>'
PAGE = """
<div class="resultado"><strong>
<p class="razonsocial notranslate">Raz&oacute;n Social: 3M ECUADOR C.A.</p></strong>
<div class="caption"><p><strong>Nombre Comercial:</strong> 3M ECUADOR CA</p>
<p><strong>RUC:</strong> 1790017478001</p><p>EXPORTADOR</p>
<p><a href="http://www.3m.com/ec" target="_blank">www.3m.com/ec</a></p>
<p><strong>Telf.:</strong>+593-04-3721800</p></div></div>
<div class="resultado"><strong>
<p class="razonsocial">Raz&oacute;n Social: ADHEPLAST S.A.</p></strong>
<p><strong>Nombre Comercial:</strong> ADHEPLAST S.A.</p><p><strong>RUC:</strong> 0190099725001</p>
<p><a href="http://ND" target="_blank">ND</a></p>
<p><strong>Telf.:</strong>+593-07-2887070</p></div>
<div class="resultado"><p>sin datos de empresa</p></div>
"""


def test_results_are_parsed_without_inventing_missing_fields():
    rows = direx.parse_results(PAGE, "PLASTICOS")
    assert [r["ruc"] for r in rows] == ["1790017478001", "0190099725001"]
    assert rows[0]["webs"] == ["http://www.3m.com/ec"] and rows[0]["telefono"] == "+593-04-3721800"
    assert rows[0]["nombre_comercial"] == "3M ECUADOR CA"
    assert direx.list_sectors(INDEX) == {"PLÁSTICOS": SECTOR_ID}


def test_source_rows_keep_only_cohort_companies_valid_hosts_and_skip_documented_ones(tmp_path):
    listing = tmp_path / "direx_20261221.json"
    entries = [r | {"sector_id": SECTOR_ID} for r in direx.parse_results(PAGE, "PLASTICOS")] + [
        {
            "ruc": "0991327371001",
            "razon_social": "OTRA",
            "nombre_comercial": "",
            "webs": ["http://fuera.com"],
            "telefono": "",
            "sector": "X",
            "sector_id": SECTOR_ID,
        }
    ]
    listing.write_text(json.dumps({"filas": entries}))
    companies = [
        dict(expediente="1", ruc_referencia="1790017478001"),
        dict(expediente="2", ruc_referencia="0190099725001"),
    ]
    rows = direx.source_rows(companies, listing)
    assert [r["web_declarada"] for r in rows] == ["https://www.3m.com/ec".rsplit("/ec", 1)[0] + "/"]
    assert rows[0]["revision"] == "declarada_por_proveedor"
    assert rows[0]["tipo_fuente"] == "directorio_exportadores"
    assert (
        direx.source_rows(
            companies,
            listing,
            [dict(ruc_referencia="1790017478001", web_declarada="https://3m.com/")],
        )
        == []
    )


def test_download_reuses_a_recent_listing_and_stores_its_hash(tmp_path, monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        return INDEX if url.endswith("Index") else PAGE

    monkeypatch.setattr(direx, "_get", fake_get)
    first = direx.download_directory(tmp_path, sleep=lambda s: None)
    assert first.with_suffix(".sha256").read_text().strip()
    assert len(json.loads(first.read_text())["filas"]) == 2
    assert direx.download_directory(tmp_path, sleep=lambda s: None) == first
    assert len(calls) == 2
    old = time.time() - 9 * 86400
    os.utime(first, (old, old))
    direx.download_directory(tmp_path, sleep=lambda s: None)
    assert len(calls) == 4


def test_a_changed_form_is_reported_not_guessed():
    with pytest.raises(ValueError):
        direx.list_sectors("<html></html>")


def test_exporter_directory_candidates_survive_the_https_source_rule_only_for_that_source():
    from etl.fuentes import company_profiles as capture

    base = dict(
        ruc_referencia="1790017478001",
        captura_permitida="si",
        web_declarada="https://www.3m.com/",
    )
    http_source = direx.BASE_URL + "SearchResults?sector=x&query="
    accepted = capture.domain_sources(
        [{**base, "fuente": http_source, "tipo_fuente": "directorio_exportadores"}]
    )
    assert accepted == {"1790017478001": {"www.3m.com": http_source}}
    assert not capture.domain_sources(
        [{**base, "fuente": http_source, "tipo_fuente": "contratacion_publica"}]
    )
    assert not capture.domain_sources(
        [
            {
                **base,
                "fuente": "http://otro.ec/DIREX/",
                "tipo_fuente": "directorio_exportadores",
            }
        ]
    )
