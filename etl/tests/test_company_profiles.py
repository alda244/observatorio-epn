import time
import urllib.error
from types import SimpleNamespace

from etl.fuentes import company_profiles as capture
from etl.procesamiento import company_profiles as extract


def _no_crawl_delay_robots():
    return SimpleNamespace(crawl_delay=lambda agent: None)


def test_select_pilot_universe_binds_year_and_limit():
    calls = []

    class FakeResult:
        def mappings(self):
            return self

        def all(self):
            return [
                {
                    "categoria_referencia": "TEC",
                    "expediente": 1,
                    "nombre": "Empresa Uno",
                    "ruc_referencia": "1790000000001",
                    "ventas": 100.0,
                }
            ]

    class FakeConnection:
        def execute(self, statement, params):
            calls.append(params)
            return FakeResult()

    rows = capture.select_pilot_universe(FakeConnection(), anio=2025, per_category=10)
    assert calls == [{"anio": 2025, "n": 10}]
    assert rows[0]["categoria_referencia"] == "TEC"


def test_domain_throttle_waits_at_least_the_minimum_interval(monkeypatch):
    clock = [0.0]
    slept = []
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))

    throttle = capture.DomainThrottle(min_interval=3.0)
    throttle.wait("empresa.ec", None)
    clock[0] = 1.0
    throttle.wait("empresa.ec", None)
    assert slept == [2.0]


def test_domain_throttle_respects_a_longer_declared_crawl_delay(monkeypatch):
    clock = [0.0]
    slept = []
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))

    throttle = capture.DomainThrottle(min_interval=3.0)
    throttle.wait("lento.ec", 10.0)
    clock[0] = 1.0
    throttle.wait("lento.ec", 10.0)
    assert slept == [9.0]


def test_discover_pages_filters_by_hints_and_robots_disallow():
    class FakeRobots:
        def can_fetch(self, agent, url):
            return "privado" not in url

    monkeypatch_sitemap = [
        "https://empresa.ec/nosotros",
        "https://empresa.ec/privado/admin",
        "https://empresa.ec/blog/post-1",
        "https://empresa.ec/productos",
    ]
    import etl.fuentes.company_profiles as module

    original = module._sitemap_locations
    module._sitemap_locations = lambda domain, parser: monkeypatch_sitemap
    try:
        pages = capture.discover_pages("empresa.ec", FakeRobots())
    finally:
        module._sitemap_locations = original
    assert pages[0] == "https://empresa.ec/"
    assert "https://empresa.ec/privado/admin" not in pages
    assert "https://empresa.ec/nosotros" in pages
    assert "https://empresa.ec/productos" in pages
    assert "https://empresa.ec/blog/post-1" not in pages


def test_capture_domain_reuses_identical_content_by_hash(tmp_path, monkeypatch):
    html = b"<html><body>hola</body></html>"
    calls = {"fetch": 0}

    def fake_fetch(url):
        calls["fetch"] += 1
        return 200, html, "text/html"

    monkeypatch.setattr(capture, "fetch", fake_fetch)
    monkeypatch.setattr(capture, "read_robots", lambda domain: _no_crawl_delay_robots())
    monkeypatch.setattr(
        capture,
        "discover_pages",
        lambda domain, parser: ["https://empresa.ec/", "https://empresa.ec/nosotros"],
    )
    target = capture.VerifiedDomain(1, "1790000000001", "Empresa Uno", "empresa.ec")
    throttle = capture.DomainThrottle(min_interval=0.0)
    result = capture.capture_domain(target, tmp_path, throttle)
    pages = result["paginas"]
    assert len(pages) == 2
    assert pages[0]["reused"] is False
    assert pages[1]["reused"] is True
    assert pages[0]["sha256"] == pages[1]["sha256"]
    assert len(list(tmp_path.glob("empresa.ec/*.html"))) == 1


def test_capture_domain_records_fetch_errors_without_raising(tmp_path, monkeypatch):
    def fail(url):
        raise urllib.error.URLError("sin conexion")

    monkeypatch.setattr(capture, "fetch", fail)
    monkeypatch.setattr(capture, "read_robots", lambda domain: _no_crawl_delay_robots())
    monkeypatch.setattr(capture, "discover_pages", lambda domain, parser: ["https://empresa.ec/"])
    target = capture.VerifiedDomain(1, "1790000000001", "Empresa Uno", "empresa.ec")
    result = capture.capture_domain(target, tmp_path, capture.DomainThrottle(min_interval=0.0))
    assert result["paginas"][0]["status"] is None
    assert "sin conexion" in result["paginas"][0]["error"]


ORGANIZATION_HTML = b"""
<html><head>
<title>Pagina generica</title>
<meta name="description" content="descripcion de meta, no debe ganar">
<script type="application/ld+json">
{"@type": "Organization", "name": "Empresa Uno S.A.", "description": "Fabricamos cosas.",
 "logo": {"url": "https://empresa.ec/logo.png"}, "url": "https://empresa.ec",
 "address": {"addressLocality": "Quito", "addressRegion": "Pichincha"}}
</script>
</head><body>
<h2>Mision</h2>
<p>Servir a nuestros clientes con calidad y compromiso ecuatoriano.</p>
<h2>Vision</h2>
<p>Ser la empresa lider del sector en diez anios.</p>
</body></html>
"""


def test_extract_fields_prefers_json_ld_over_meta_and_fills_sections():
    fields = extract.extract_fields(ORGANIZATION_HTML, page_url="https://empresa.ec/")
    assert fields.nombre_comercial.value == "Empresa Uno S.A."
    assert fields.nombre_comercial.source == "json_ld"
    assert fields.descripcion.value == "Fabricamos cosas."
    assert fields.logo.value == "https://empresa.ec/logo.png"
    assert fields.ubicacion.value == "Quito, Pichincha"
    assert "calidad" in fields.mision.value
    assert fields.mision.source == "heading_section"
    assert "lider" in fields.vision.value
    assert fields.productos.value is None
    assert fields.servicios.value is None


def test_extract_fields_never_fabricates_missing_sections():
    html = b"<html><head><title>Solo titulo</title></head><body>Sin secciones utiles.</body></html>"
    fields = extract.extract_fields(html, page_url="https://empresa.ec/")
    assert fields.nombre_comercial.value == "Solo titulo"
    assert fields.nombre_comercial.source == "meta"
    assert fields.mision.value is None
    assert fields.descripcion.value is None


def test_consolidate_profile_merges_pages_and_reports_verification_status(tmp_path):
    page_a = tmp_path / "a.html"
    page_a.write_bytes(ORGANIZATION_HTML)
    page_b = tmp_path / "b.html"
    page_b.write_bytes(
        b"<html><body><h2>Productos</h2><p>Tornillos y pernos industriales.</p></body></html>"
    )
    captures = [
        {"url": "https://empresa.ec/", "status": 200, "path": str(page_a), "sha256": "a"},
        {"url": "https://empresa.ec/productos", "status": 200, "path": str(page_b), "sha256": "b"},
        {"url": "https://empresa.ec/caida", "status": None, "path": None, "sha256": None},
    ]
    record = extract.consolidate_profile(1, "1790000000001", "Empresa Uno", "empresa.ec", captures)
    assert record["nombre_comercial"] == "Empresa Uno S.A."
    assert record["productos"] and "Tornillos" in record["productos"]
    assert record["servicios"] is None
    assert record["estado_verificacion"] == "parcial"
    assert isinstance(record["content_sha256"], str) and len(record["content_sha256"]) == 64


def test_consolidate_profile_reports_sin_evidencia_when_nothing_matches(tmp_path):
    page = tmp_path / "vacio.html"
    page.write_bytes(b"<html><body>Pagina sin nada util.</body></html>")
    captures = [{"url": "https://empresa.ec/", "status": 200, "path": str(page), "sha256": "x"}]
    record = extract.consolidate_profile(1, "1790000000001", "Empresa Uno", "empresa.ec", captures)
    assert record["estado_verificacion"] == "sin_evidencia"
    assert record["paginas_usadas"] == []
