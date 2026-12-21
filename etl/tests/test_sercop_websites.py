import csv
import io
import json
import urllib.error
from email.message import Message
from zipfile import ZipFile

import pytest

from etl.fuentes import company_profiles as capture
from etl.fuentes import sercop_websites as web

RUC = "1790319857001"
OTHER = "0991327371001"


def test_malformed_declared_url_does_not_abort_a_bulk_package():
    for value in ("https://empresa.ec:invalido/", 123, {"url": "https://empresa.ec"}):
        assert web.normalize_declared_url(value) is None


def test_bulk_host_at_exact_half_frequency_remains_ambiguous():
    assert web.dominant_hosts({2025: {"a.ec": 4, "b.ec": 2}})[0] == ["a.ec", "b.ec"]


def test_missing_bulk_package_downloads_atomically_and_then_reuses(tmp_path, monkeypatch):
    content = io.BytesIO()
    with ZipFile(content, "w") as archive:
        archive.writestr("releases_2025.json", "[]")
    calls = []

    def download(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(content.getvalue())

    monkeypatch.setattr(web.urllib.request, "urlopen", download)
    paths = web.ensure_json_packages([2025], tmp_path)
    assert paths[0].is_file()
    assert web.ensure_json_packages([2025], tmp_path) == paths
    assert len(calls) == 1
    assert not paths[0].with_suffix(".part").exists()


def test_invalid_bulk_download_never_becomes_a_source(tmp_path, monkeypatch):
    monkeypatch.setattr(
        web.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(b"<html>error</html>")
    )
    from zipfile import BadZipFile

    with pytest.raises(BadZipFile):
        web.ensure_json_packages([2025], tmp_path)
    assert not (tmp_path / "releases_2025.zip").exists()


def _package(path, year, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["ocid", "release_id", "award_id", "id", "name"])
    writer.writerows(rows)
    with ZipFile(path, "w") as archive:
        archive.writestr(f"suppliers_{year}.csv", buffer.getvalue())


def test_processes_prefer_recent_years_and_ignore_other_companies(tmp_path):
    _package(tmp_path / "releases_2024.zip", 2024, [["o24", "r", "a", f"EC-RUC-{RUC}-7", "X"]])
    _package(
        tmp_path / "releases_2025.zip",
        2025,
        [
            ["o25", "r", "a", f"EC-RUC-{RUC}-7", "X"],
            ["o25", "r", "a", f"EC-RUC-{RUC}-7", "X"],
            ["ox", "r", "a", f"EC-RUC-{OTHER}-1", "Y"],
        ],
    )
    found = web.supplier_processes(sorted(tmp_path.glob("releases_*.zip")), {RUC})
    assert found == {RUC: ["o25", "o24"]}


@pytest.mark.parametrize(
    ("value", "host"),
    [
        ("http://WWW.Pronaca.com/inicio", "www.pronaca.com"),
        ("pronaca.com.ec", "pronaca.com.ec"),
        ("https://facebook.com/pronaca", None),
        ("https://m.facebook.com/pronaca", None),
        ("ventas@pronaca.com", None),
        ("http://127.0.0.1", None),
        ("http://pronaca.com:8080", None),
        ("", None),
    ],
)
def test_declared_urls_keep_only_company_hosts(value, host):
    assert web.normalize_declared_url(value) == host


def _record(ruc, url):
    party = {"identifier": {"id": f"EC-RUC-{ruc}-3"}, "contactPoint": {"url": url}}
    return {"releases": [{"parties": [party, {"identifier": {"id": "EC-RUC-9-1"}}]}]}


def test_harvest_resumes_without_repeating_requests_and_stops_after_a_hit(tmp_path):
    cache = tmp_path / "cache.jsonl"
    calls = []

    def fetcher(ocid):
        calls.append(ocid)
        return _record(RUC, "http://pronaca.com") if ocid == "o24" else _record(RUC, "")

    processes = {RUC: ["o25", "o24", "o23"]}
    first = web.harvest(processes, cache, max_requests=1, fetcher=fetcher, sleep=lambda s: None)
    assert first["detenido_por"] == "limite_de_solicitudes" and first["empresas_pendientes"] == 1
    second = web.harvest(processes, cache, max_requests=10, fetcher=fetcher, sleep=lambda s: None)
    assert calls == ["o25", "o24"]
    assert second["empresas_con_url"] == 1 and second["empresas_pendientes"] == 0
    third = web.harvest(processes, cache, max_requests=10, fetcher=fetcher, sleep=lambda s: None)
    assert calls == ["o25", "o24"] and third["solicitudes"] == 0


def test_errors_are_not_cached_and_throttling_stops_the_run(tmp_path):
    cache = tmp_path / "cache.jsonl"

    def failing(ocid):
        raise urllib.error.URLError("sin red")

    summary = web.harvest({RUC: ["o1"]}, cache, max_requests=5, fetcher=failing, sleep=lambda s: 0)
    assert summary["errores"] == 1 and not cache.read_text()

    def limited(ocid):
        raise web.RateLimited(ocid)

    summary = web.harvest({RUC: ["o1"]}, cache, max_requests=5, fetcher=limited, sleep=lambda s: 0)
    assert summary["detenido_por"] == "limitado_por_origen" and not cache.read_text()


def test_fetch_record_honors_retry_after(monkeypatch):
    headers = Message()
    headers["Retry-After"] = "30"
    responses = [
        urllib.error.HTTPError("u", 429, "Too Many", headers, None),
        io.BytesIO(json.dumps({"releases": []}).encode()),
    ]

    def opener(request, timeout):
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        item.__enter__ = lambda self=item: self
        item.__exit__ = lambda *args: None
        return item

    waits = []
    monkeypatch.setattr(web.urllib.request, "urlopen", opener)
    assert web.fetch_record("o1", sleep=waits.append) == {"releases": []}
    assert waits == [30.0]


def test_source_rows_skip_hosts_documented_in_the_seed_and_feed_domain_sources(tmp_path):
    cache = tmp_path / "cache.jsonl"
    cache.write_text(
        "\n".join(
            json.dumps(r)
            for r in [
                dict(ruc=RUC, ocid="o1", estado="con_url", urls=["http://www.pronaca.com"]),
                dict(ruc=RUC, ocid="o2", estado="con_url", urls=["https://nueva.com.ec"]),
                dict(ruc=OTHER, ocid="o3", estado="sin_url", urls=[]),
            ]
        )
    )
    companies = [dict(expediente="7154", ruc_referencia=RUC)]
    seed = [dict(ruc_referencia=RUC, web_declarada="https://pronaca.com/")]
    rows = web.source_rows(companies, cache, seed)
    assert [r["web_declarada"] for r in rows] == ["https://nueva.com.ec/"]
    assert set(rows[0]) == set(web.SOURCE_FIELDS)
    assert capture.domain_sources(rows) == {RUC: {"nueva.com.ec": rows[0]["fuente"]}}


def test_provider_declared_sources_do_not_force_manual_review():
    cache_rows = [dict(ruc=RUC, ocid="o1", estado="con_url", urls=["https://nueva.com.ec"])]
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        cache = Path(folder) / "cache.jsonl"
        cache.write_text("\n".join(json.dumps(r) for r in cache_rows))
        rows = web.source_rows([dict(expediente="7154", ruc_referencia=RUC)], cache)
    assert rows[0]["revision"] == "declarada_por_proveedor"


def _json_package(path, year, parties_by_release):
    lines = ["["]
    for parties in parties_by_release:
        package = {"releases": [{"parties": parties}]}
        lines.append(json.dumps(package) + ",")
    lines.append("]")
    with ZipFile(path, "w") as archive:
        archive.writestr(f"releases_{year}.json", "\n".join(lines))


def _party(ruc, url):
    party = {"identifier": {"id": f"EC-RUC-{ruc}-1"}, "roles": ["supplier"]}
    return party | ({"contactPoint": {"url": url}} if url else {})


def test_bulk_packages_pick_the_dominant_declared_host(tmp_path):
    _json_package(
        tmp_path / "releases_2024.zip",
        2024,
        [[_party(RUC, "http://www.pronaca.com")], [_party(OTHER, "http://otra.com")]],
    )
    _json_package(
        tmp_path / "releases_2025.zip",
        2025,
        [
            [_party(RUC, "https://pronaca.com/")],
            [_party(RUC, "http://pronaca.com")],
            [_party(RUC, "http://rara.com")],
            [_party(RUC, None)],
        ],
    )
    found = web.bulk_declared_urls(sorted(tmp_path.glob("releases_*.zip")), {RUC})
    assert set(found) == {RUC} and set(found[RUC]) == {2024, 2025}
    assert web.dominant_hosts(found[RUC]) == (["pronaca.com"], 4)
    tied = {2025: {"a.com": 2, "b.com": 2}}
    assert web.dominant_hosts(tied)[0] == ["a.com", "b.com"]


def test_bulk_rows_feed_sources_and_skip_api_requests(tmp_path):
    cache = tmp_path / "cache.jsonl"
    found = {RUC: {2025: {"pronaca.com": 3}}}
    assert web.record_bulk(found, cache) == 1
    assert web.record_bulk(found, cache) == 0
    calls = []
    summary = web.harvest(
        {RUC: ["o1"]}, cache, max_requests=5, fetcher=lambda o: calls.append(o), sleep=lambda s: 0
    )
    assert not calls and summary["empresas_pendientes"] == 0
    rows = web.source_rows([dict(expediente="7154", ruc_referencia=RUC)], cache)
    assert rows[0]["web_declarada"] == "https://pronaca.com/"
    assert rows[0]["fuente"].endswith("year=2025&month=0&method=all")


def test_scheme_typos_keep_the_declared_host():
    assert web.normalize_declared_url("htpp://www.antel.net.ec") == "www.antel.net.ec"
    assert web.normalize_declared_url("htttps://empresa.com.ec/") == "empresa.com.ec"
    assert web.normalize_declared_url("ftp://empresa.com.ec") is None
