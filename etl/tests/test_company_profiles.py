import json
import time
import urllib.error
import urllib.request
from email.message import Message
from types import SimpleNamespace

import pytest

from etl.fuentes import company_profiles as capture
from etl.procesamiento import company_profiles as extract


def _no_crawl_delay_robots():
    return SimpleNamespace(crawl_delay=lambda agent: None, can_fetch=lambda agent, url: True)


RAZON_SOCIAL = "PROCESADORA NACIONAL DE ALIMENTOS C.A. PRONACA"
RUC = "1790319857001"


def test_extract_contacts_and_logo_from_explicit_links():
    fields = extract.extract_fields(
        b'<img class="logo" src="/marca.svg"><a href="mailto:info@empresa.ec">Contacto</a>'
        b'<a href="tel:+59322222222">Llamar</a>',
        page_url="https://empresa.ec/",
    )
    assert fields.logo.value == "https://empresa.ec/marca.svg"
    assert fields.correo_corporativo.value == "info@empresa.ec"
    assert fields.telefono.value == "+59322222222"
    assert fields.correo_corporativo.source == "contact_link"


def test_navigation_is_not_a_description_or_preserved_as_valid_evidence():
    fields = extract.extract_fields(
        b'<title>Empresa -- Servicios</title><meta name="description" '
        b'content="Toggle menu Nuestros servicios Nuestros Equipos Nuestro Clientes">',
        page_url="https://empresa.ec/",
    )
    assert fields.descripcion.value is None
    previous = dict(
        ruc_referencia=RUC,
        dominio="empresa.ec",
        descripcion="Alternar men\u00fa Nuestros servicios",
    )
    merged = extract.merge_previous_profile(
        dict(ruc_referencia=RUC, dominio="empresa.ec", descripcion=None, paginas_usadas=[]),
        previous,
    )
    assert merged["descripcion"] is None


def test_default_storefront_title_is_not_a_company_name():
    assert (
        extract.extract_fields(
            b"<title>Ecommerce</title>", page_url="https://empresa.ec/"
        ).nombre_comercial.value
        is None
    )


def test_extraction_records_field_page_and_capture_date(tmp_path):
    path = tmp_path / "page.html"
    path.write_text('<title>Empresa</title><a href="mailto:info@empresa.ec">Contacto</a>')
    result = extract.consolidate_profile(
        1,
        RUC,
        "Empresa",
        "empresa.ec",
        [
            {
                "path": str(path),
                "status": 200,
                "url": "https://empresa.ec/",
                "sha256": extract.sha256_bytes(path.read_bytes()),
                "fecha_captura": "2026-12-20T00:00:00+00:00",
            }
        ],
    )
    assert result["correo_corporativo"] == "info@empresa.ec"
    assert "correo_corporativo" in result["paginas_usadas"][0]["campos"]
    assert result["paginas_usadas"][0]["fecha_captura"] == "2026-12-20T00:00:00+00:00"


def test_extraction_rejects_modified_capture(tmp_path):
    import pytest

    path = tmp_path / "page.html"
    path.write_bytes(b"<title>Alterado</title>")
    with pytest.raises(ValueError, match="SHA-256"):
        extract.consolidate_profile(
            1,
            RUC,
            "Empresa",
            "empresa.ec",
            [
                {
                    "path": str(path),
                    "url": "https://empresa.ec/",
                    "status": 200,
                    "sha256": "0" * 64,
                }
            ],
        )


def test_lazy_logo_alone_is_publishable_without_inventing_text(tmp_path):
    path = tmp_path / "page.html"
    path.write_bytes(
        b'<img class="custom-logo lazyload" src="data:image/svg+xml;base64,eA==" '
        b'data-src="https://empresa.ec/logo.png">'
    )
    result = extract.consolidate_profile(
        1,
        RUC,
        "Empresa",
        "empresa.ec",
        [
            {
                "status": 200,
                "path": str(path),
                "url": "https://empresa.ec/",
                "sha256": extract.sha256_bytes(path.read_bytes()),
            }
        ],
    )
    assert result["logo"] == "https://empresa.ec/logo.png"
    assert result["estado_verificacion"] == "parcial"
    assert result["nombre_comercial"] is None and result["descripcion"] is None


SOURCES = {"pronaca.com.ec": "https://fuente.ec/"}


def test_reuse_handles_http_200_without_an_html_path(tmp_path, monkeypatch):
    import csv
    import json
    from datetime import UTC, datetime

    from etl.commands.company_profiles import historico_capturar_perfiles

    folder = tmp_path / "capturas"
    folder.mkdir()
    path = folder / "home.html"
    path.write_bytes(b"<title>Empresa</title>")
    page = dict(
        url="https://empresa.ec/",
        status=200,
        path=str(path),
        sha256=extract.sha256_bytes(path.read_bytes()),
        fecha_captura=datetime.now(UTC).isoformat(),
    )
    previous = dict(
        expediente=1,
        ruc_referencia=RUC,
        nombre="Empresa",
        dominio="empresa.ec",
        estrategia=capture.CRAWL_STRATEGY,
        paginas=[
            page,
            {"url": "https://empresa.ec/documento", "status": 200, "error": "respuesta_no_html"},
        ],
    )
    (folder / "manifiesto.json").write_text(json.dumps([previous]))
    row = dict(
        expediente=1,
        ruc_referencia=RUC,
        nombre="Empresa",
        dominio_descubierto="empresa.ec",
        estado_descubrimiento="verificado",
        portada=json.dumps(page),
        evidencia="ruc_en_pagina",
    )
    source = tmp_path / "dominios.csv"
    with source.open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    seen = []

    def fetch(targets, destination):
        seen.append(len(targets))
        return [previous] if targets else []

    monkeypatch.setattr(capture, "capture_pilot", fetch)
    historico_capturar_perfiles(source, folder, reuse_partial=True)
    assert seen == [0]
    assert len(json.loads((folder / "manifiesto.json").read_text())[0]["paginas"]) == 2
    historico_capturar_perfiles(source, folder, reuse_partial=False)
    assert seen == [0, 1]


def test_only_documented_domains_are_candidates():
    row = dict(
        ruc_referencia=RUC,
        sitio_web="https://pronaca.com.ec/",
        fuente="https://fuente.ec/",
        captura_permitida="si",
    )
    assert capture.domain_sources([row, row]) == {RUC: SOURCES}
    assert not capture.domain_sources([{**row, "captura_permitida": "no"}])
    assert not capture.domain_sources([{**row, "sitio_web": "https://127.0.0.1/"}])


def test_missing_domain_does_not_trigger_network():
    result = capture.discover_and_validate_domain(RAZON_SOCIAL, RUC, capture.DomainThrottle(), {})
    assert result["intentos"] == [] and result["dominio"] is None


def test_classify_domain_evidence_ruc_is_the_strongest_signal():
    estado, evidencia = capture.classify_domain_evidence(
        RAZON_SOCIAL, RUC, f"Bienvenido a PRONACA, RUC {RUC}, lider en alimentos"
    )
    assert (estado, evidencia) == ("verificado", "ruc_en_pagina")


def test_other_explicit_ruc_overrules_a_matching_brand(monkeypatch):
    monkeypatch.setattr(capture, "read_robots", lambda _domain: _no_crawl_delay_robots())
    monkeypatch.setattr(
        capture, "fetch", lambda _url: (200, b"<p>PRONACA RUC: 0993060577001</p>", "text/html")
    )
    result = capture.discover_and_validate_domain(
        RAZON_SOCIAL,
        RUC,
        capture.DomainThrottle(min_interval=0),
        SOURCES,
        official_trade_name="PRONACA",
    )
    assert result["estado"] == "ambiguo"
    assert result["evidencia"].startswith("ruc_distinto_en_pagina:")


def test_classify_domain_evidence_trade_name_without_ruc_is_also_verified():
    estado, evidencia = capture.classify_domain_evidence(
        RAZON_SOCIAL, RUC, "PRONACA es una empresa ecuatoriana de alimentos"
    )
    assert (estado, evidencia) == ("verificado", "nombre_comercial_en_pagina")


def test_classify_domain_evidence_partial_token_is_ambiguous():
    estado, evidencia = capture.classify_domain_evidence(
        RAZON_SOCIAL, RUC, "Empresa dedicada a procesar alimentos variados en Sudamerica"
    )
    assert estado == "ambiguo"


def test_classify_domain_evidence_unrelated_page_is_not_found():
    estado, evidencia = capture.classify_domain_evidence(RAZON_SOCIAL, RUC, "Pagina sin relacion")
    assert (estado, evidencia) == ("no_encontrado", "sin_coincidencia")


def test_classify_domain_evidence_never_fabricates_from_empty_page():
    assert capture.classify_domain_evidence(RAZON_SOCIAL, RUC, "") == (
        "no_encontrado",
        "sin_contenido",
    )


def test_official_registry_name_is_distinguished_as_identity_evidence(monkeypatch):
    monkeypatch.setattr(capture, "read_robots", lambda _domain: _no_crawl_delay_robots())
    monkeypatch.setattr(
        capture,
        "fetch",
        lambda _url: (200, b"<html><body>Marca comercial oficial</body></html>", "text/html"),
    )
    result = capture.discover_and_validate_domain(
        "Sociedad Ejemplo S.A.",
        "1790000000001",
        capture.DomainThrottle(min_interval=0),
        {"empresa.ec": "https://directorio.oficial.ec/empresa"},
        official_trade_name="Marca Comercial Oficial",
    )
    assert result["estado"] == "verificado"
    assert result["evidencia"].startswith("nombre_comercial_sri_en_pagina|")


def test_official_registry_attributes_are_keyed_only_by_exact_ruc():
    from etl.fuentes.company_profiles import official_registry_attributes

    class Result:
        def mappings(self):
            return self

        def all(self):
            return [
                {
                    "ruc": RUC,
                    "nombre_comercial": "PRONACA",
                    "actividad_economica": "ALIMENTOS",
                    "estado_contribuyente": "ACTIVO",
                    "establecimientos": 7,
                }
            ]

    class Connection:
        def execute(self, statement, params):
            assert "fuente='sri' AND ruc = ANY" in str(statement)
            assert params == {"rucs": [RUC]}
            return Result()

    assert official_registry_attributes(Connection(), [RUC]) == {
        RUC: {
            "ruc": RUC,
            "nombre_comercial": "PRONACA",
            "actividad_economica": "ALIMENTOS",
            "estado_contribuyente": "ACTIVO",
            "establecimientos": 7,
        }
    }


def test_redirect_handler_only_allows_same_host_https_redirects():
    handler = capture.SafeRedirect("empresa.ec")
    request = urllib.request.Request("https://empresa.ec/")
    assert handler.redirect_request(
        request, None, 301, "Moved", Message(), "https://empresa.ec/home"
    )
    assert handler.redirect_request(
        request, None, 301, "Moved", Message(), "https://www.empresa.ec/home"
    )
    assert (
        handler.redirect_request(request, None, 301, "Moved", Message(), "http://empresa.ec/")
        is None
    )
    assert (
        handler.redirect_request(request, None, 301, "Moved", Message(), "https://otro.ec/") is None
    )
    assert (
        handler.redirect_request(request, None, 301, "Moved", Message(), "https://empresa.ec:8443/")
        is None
    )


def test_fetch_retries_temporary_errors(monkeypatch):
    calls = []
    error = urllib.error.HTTPError("https://empresa.ec/", 503, "temporal", Message(), None)

    class Response:
        status = 200
        headers = {"Content-Type": "text/html"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, size):
            return b"ok"

    class Opener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise error
            return Response()

    monkeypatch.setattr(capture.urllib.request, "build_opener", lambda *handlers: Opener())
    monkeypatch.setattr(capture.time, "sleep", lambda delay: None)
    assert capture.fetch("https://empresa.ec/") == (200, b"ok", "text/html")
    assert len(calls) == 2


def test_discover_and_validate_domain_stops_at_first_verified_candidate(monkeypatch):
    seen_domains = []

    def fake_fetch(url):
        seen_domains.append(url)
        if url == "https://pronaca.com.ec/":
            return 200, f"PRONACA RUC {RUC}".encode(), "text/html"
        return 200, b"nada que ver aqui", "text/html"

    monkeypatch.setattr(capture, "fetch", fake_fetch)
    monkeypatch.setattr(capture, "read_robots", lambda domain: _no_crawl_delay_robots())
    result = capture.discover_and_validate_domain(
        RAZON_SOCIAL, RUC, capture.DomainThrottle(0.0), SOURCES
    )
    assert result["dominio"] == "pronaca.com.ec"
    assert result["estado"] == "verificado"
    assert seen_domains == ["https://pronaca.com.ec/"]


def test_discover_and_validate_domain_reports_no_encontrado_when_nothing_matches(monkeypatch):
    monkeypatch.setattr(capture, "fetch", lambda url: (200, b"nada que ver", "text/html"))
    monkeypatch.setattr(capture, "read_robots", lambda domain: _no_crawl_delay_robots())
    result = capture.discover_and_validate_domain(
        RAZON_SOCIAL, RUC, capture.DomainThrottle(0.0), SOURCES
    )
    assert result["estado"] == "no_encontrado"
    assert len(result["intentos"]) == len(SOURCES)


def test_discover_and_validate_domain_never_invents_a_domain_when_all_fail(monkeypatch):
    monkeypatch.setattr(
        capture, "fetch", lambda url: (_ for _ in ()).throw(urllib.error.URLError("x"))
    )
    monkeypatch.setattr(capture, "read_robots", lambda domain: _no_crawl_delay_robots())
    result = capture.discover_and_validate_domain(
        RAZON_SOCIAL, RUC, capture.DomainThrottle(0.0), SOURCES
    )
    assert result["dominio"] is None
    assert result["estado"] == "no_encontrado"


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


def test_domain_throttle_caps_a_misdeclared_crawl_delay(monkeypatch):
    """A robots.txt declaring Crawl-delay: 86400 must never stall the whole run."""
    clock = [0.0]
    slept = []
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))

    throttle = capture.DomainThrottle(min_interval=3.0, max_interval=10.0)
    throttle.wait("malconfigurado.ec", 86400.0)
    clock[0] = 1.0
    throttle.wait("malconfigurado.ec", 86400.0)
    assert slept == [9.0]


def test_read_robots_uses_our_bounded_fetch_not_the_unbounded_stdlib_one(monkeypatch):
    """RobotFileParser.read() has no timeout of its own; a slow server could hang forever."""
    monkeypatch.setattr(
        capture, "fetch", lambda url: (200, b"User-agent: *\nDisallow: /privado\n", "text/plain")
    )
    parser = capture.read_robots("empresa.ec")
    assert parser.can_fetch(capture.USER_AGENT, "https://empresa.ec/") is True
    assert parser.can_fetch(capture.USER_AGENT, "https://empresa.ec/privado") is False


def test_read_robots_never_hangs_on_a_fetch_error():
    def fail(url):
        raise urllib.error.URLError("timeout")

    import etl.fuentes.company_profiles as module

    original = module.fetch
    module.fetch = fail
    try:
        parser = capture.read_robots("caido.ec")
    finally:
        module.fetch = original
    assert parser.can_fetch(capture.USER_AGENT, "https://caido.ec/") is False


def test_discover_pages_filters_by_hints_and_robots_disallow():
    class FakeRobots:
        def can_fetch(self, agent, url):
            return "privado" not in url

    monkeypatch_sitemap = [
        "https://empresa.ec/nosotros",
        "https://empresa.ec/privado/admin",
        "https://externo.ec/productos",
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
    assert "https://externo.ec/productos" not in pages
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
    assert "https://externo.ec/productos" not in pages
    assert pages[0]["reused"] is False
    assert pages[1]["reused"] is True
    assert "https://externo.ec/productos" not in pages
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
{"@type": "Organization", "name": "Empresa Uno S.A.",
 "description": "Fabricamos envases plasticos para la industria.",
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
    assert fields.descripcion.value == "Fabricamos envases plasticos para la industria."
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


def test_extract_fields_reads_social_logo_and_multiline_sections():
    html = """<html><head><meta property='og:image' content='/marca.png'></head><body>
    <h2>Misión</h2><p>Producimos alimentos con calidad para el Ecuador entero.</p>
    <p>Trabajamos de forma responsable y sostenible cada día.</p></body></html>""".encode()
    fields = extract.extract_fields(html, page_url="https://empresa.ec/nosotros")
    assert fields.logo.value == "https://empresa.ec/marca.png"
    assert "responsable" in fields.mision.value


def test_consolidate_profile_merges_pages_and_reports_verification_status(tmp_path):
    page_a = tmp_path / "a.html"
    page_a.write_bytes(ORGANIZATION_HTML)
    page_b = tmp_path / "b.html"
    page_b.write_bytes(
        b"<html><body><h2>Productos</h2><p>Tornillos y pernos industriales.</p></body></html>"
    )
    captures = [
        {
            "url": "https://empresa.ec/",
            "status": 200,
            "path": str(page_a),
            "sha256": extract.sha256_bytes(page_a.read_bytes()),
        },
        {
            "url": "https://empresa.ec/productos",
            "status": 200,
            "path": str(page_b),
            "sha256": extract.sha256_bytes(page_b.read_bytes()),
        },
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
    captures = [
        {
            "url": "https://empresa.ec/",
            "status": 200,
            "path": str(page),
            "sha256": extract.sha256_bytes(page.read_bytes()),
        }
    ]
    record = extract.consolidate_profile(1, "1790000000001", "Empresa Uno", "empresa.ec", captures)
    assert record["estado_verificacion"] == "sin_evidencia"
    assert record["paginas_usadas"][0]["campos"] == []


def test_robots_status_follows_rfc_9309_and_separates_failures_from_explicit_blocks(monkeypatch):
    def serve(status, body=b""):
        def fake(url):
            if status == 200:
                return 200, body, "text/plain"
            raise urllib.error.HTTPError(url, status, "x", {}, None)

        monkeypatch.setattr(capture, "fetch", fake)
        return capture.read_robots("empresa.ec")

    home = "https://empresa.ec/"
    for status in (403, 404, 410):  # 4xx: robots.txt no disponible, sin restricciones
        assert serve(status).can_fetch(capture.USER_AGENT, home)
    for status in (429, 500, 503):  # 5xx/429: se asume bloqueo, pero como falla y no como Disallow
        parser = serve(status)
        assert not parser.can_fetch(capture.USER_AGENT, home)
        assert parser.failure == f"robots_http_{status}"
    explicit = serve(200, b"User-agent: *\nDisallow: /\n")
    assert not explicit.can_fetch(capture.USER_AGENT, home) and explicit.failure is None
    slow = serve(200, b"User-agent: *\nCrawl-delay: 45\n")
    assert slow.can_fetch(capture.USER_AGENT, home) and capture.robots_delay(slow) == 45.0
    too_slow = serve(200, b"User-agent: *\nCrawl-delay: 300\n")
    assert not too_slow.can_fetch(capture.USER_AGENT, home)


def test_profile_rejects_fragmentary_sections_and_icons():
    fields = extract.extract_fields(
        b'<link rel="icon" href="favicon.png"><p>Empresa visionaria que ofrece '
        b"productos saludables para toda la familia.</p>",
        page_url="https://empresa.ec/",
    )
    assert fields.vision.value is fields.productos.value is fields.logo.value is None


def test_evaluate_quality_reports_coverage_without_claiming_precision():
    result = extract.evaluate_quality(
        [
            {"estado_descubrimiento": "verificado", "evidencia": "marca|source"},
            {"estado_descubrimiento": "ambiguo", "evidencia": "token|source"},
            {"estado_descubrimiento": "no_encontrado", "evidencia": "bloqueado_por_robots"},
        ],
        [{"paginas": [{"status": 200}, {"status": 403}]}],
        [{"estado_verificacion": "parcial", "nombre_comercial": "Marca", "descripcion": None}],
    )
    assert result["universo"] == 3
    assert result["dominios"] == {"verificado": 1, "ambiguo": 1, "no_encontrado": 1}
    assert result["motivos_no_verificados"] == {"token": 1, "bloqueado_por_robots": 1}
    assert result["capturas_http"] == {"200": 1, "403": 1}
    assert result["perfiles"]["campos_con_evidencia"]["nombre_comercial"] == 1
    assert result["validacion_identidad"]["precision_independiente"] is None


def test_sri_hosts_are_candidates_without_inventing_a_domain(tmp_path):
    companies = [
        {"ruc_referencia": "1", "nombre_comercial_sri": "WWW.MARCA.COM.EC"},
        {"ruc_referencia": "2", "nombre_comercial_sri": "MARCA"},
        {"ruc_referencia": "3", "nombre_comercial_sri": "contacto@empresa.ec"},
    ]
    assert capture.declared_domains(companies, tmp_path / "missing.xlsx") == {
        "1": {"marca.com.ec": "sri_nombre_comercial"}
    }


def test_social_banner_is_not_a_logo():
    page = b'<meta property="og:image" content="/banner.webp">'
    assert extract.extract_fields(page, page_url="https://empresa.ec/").logo.value is None


def test_domain_ownership_is_checked_across_batches():
    sources = {"1": {"empresa.ec": "a"}, "2": {"empresa.ec": "b"}}
    result = capture.discover_pilot_domains([{"ruc_referencia": "1"}], sources)
    assert result[0]["estado"] == "ambiguo"
    assert result[0]["intentos"] == []


def test_section_stops_at_footer():
    page = b"<h2>Productos</h2><p>AB PACO Footer Suscribete y recibe</p>"
    assert extract.extract_fields(page, page_url="https://empresa.ec/").productos.value is None


def test_domain_shared_with_a_company_outside_the_batch_is_ambiguous(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("No debe consultar la red")

    monkeypatch.setattr(capture, "discover_and_validate_domain", no_network)
    company = dict(expediente="1", ruc_referencia=RUC, nombre=RAZON_SOCIAL)
    batch_sources = {RUC: {"pronaca.com.ec": "https://fuente.ec/"}}
    cohort_sources = {**batch_sources, "0991327371001": {"pronaca.com.ec": "https://otra.ec/"}}
    result = capture.discover_pilot_domains([company], batch_sources, shared_sources=cohort_sources)
    assert result[0]["estado"] == "ambiguo" and result[0]["evidencia"] == "dominio_compartido"


def test_shared_domain_www_alias_is_also_ambiguous():
    result = capture.discover_pilot_domains(
        [{"ruc_referencia": RUC, "nombre": RAZON_SOCIAL}],
        {RUC: {"www.empresa.ec": "https://fuente.ec/"}},
        shared_sources={RUC: {"www.empresa.ec": "x"}, "otro": {"empresa.ec": "y"}},
    )
    assert result[0]["evidencia"] == "dominio_compartido"


def test_incomplete_capture_preserves_fields_and_original_page_evidence():
    previous = dict(
        ruc_referencia=RUC,
        dominio="empresa.ec",
        mision="Servir a nuestros clientes con calidad.",
        mision_fuente="heading_section",
        paginas_usadas=[{"url": "old", "sha256": "a"}],
    )
    current = dict(
        ruc_referencia=RUC,
        dominio="empresa.ec",
        mision=None,
        paginas_usadas=[{"url": "new", "sha256": "b"}],
    )
    merged = extract.merge_previous_profile(current, previous)
    assert merged["mision"] == previous["mision"]
    assert merged["mision_fuente"] == "heading_section"
    assert len(merged["paginas_usadas"]) == 2
    assert (
        extract.merge_previous_profile(current, {**previous, "dominio": "otro.ec"})["mision"]
        is None
    )


def test_quality_category_denominators_include_missing_profiles():
    report = extract.evaluate_quality(
        [
            {
                "expediente": "1",
                "categoria_referencia": "TEC",
                "estado_descubrimiento": "verificado",
            },
            {"expediente": "2", "categoria_referencia": "TEC", "estado_descubrimiento": "ambiguo"},
        ],
        [],
        [{"expediente": 1, "logo": "https://empresa.ec/logo.png"}],
    )
    logo = report["por_categoria"]["TEC"]["campos"]["logo"]
    assert logo == dict(
        con_evidencia=1, denominador_cohorte=2, denominador_perfiles=1, precision_independiente=None
    )


def test_artifact_revisions_keep_both_contents(tmp_path):
    from etl.commands.company_profiles import retain_artifact

    artifact = tmp_path / "universo.csv"
    artifact.write_text("antes")
    retain_artifact(artifact)
    artifact.write_text("después")
    retain_artifact(artifact)
    versions = [
        p.read_text()
        for p in (tmp_path / "historial/universo.csv").iterdir()
        if p.name != "eventos.jsonl"
    ]
    assert sorted(versions) == ["antes", "después"]


def test_discovery_publication_isolated_sql_rollback():
    import os

    import pytest
    from sqlalchemy import create_engine, text

    from etl.config import database_url

    if os.getenv("PROFILE_SQL_TESTS") != "1":
        pytest.skip("Opt-in pg_temp integration")
    engine = create_engine(database_url())
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                text(
                    "CREATE TEMP TABLE perfil_empresa (LIKE public.perfil_empresa "
                    "INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES) ON COMMIT DROP"
                )
            )

            class Isolated:
                def execute(self, statement, params):
                    return connection.execute(
                        text(
                            str(statement).replace(
                                "public.perfil_empresa", "pg_temp.perfil_empresa"
                            )
                        ),
                        params,
                    )

            row = dict(
                expediente=732775,
                ruc_referencia="1191790908001",
                dominio="empresa.ec",
                estado="verificado",
                evidencia="nombre_comercial_sri_en_pagina|fuente",
            )
            capture.publish_discovery(Isolated(), [row])
            record = (
                connection.execute(text("SELECT * FROM pg_temp.perfil_empresa")).mappings().one()
            )
            assert record["estado_descubrimiento"] == "verificado"
            assert record["estado_verificacion"] == "sin_evidencia"
            assert record["capturado_en"] is not None
            connection.execute(
                text(
                    "UPDATE pg_temp.perfil_empresa SET mision='Texto válido', "
                    "mision_fuente='heading_section'"
                )
            )
            capture.publish_discovery(
                Isolated(),
                [
                    {
                        **row,
                        "estado": "pendiente_revision",
                        "dominio": None,
                        "evidencia": "error:timeout",
                    }
                ],
            )
            record = (
                connection.execute(text("SELECT * FROM pg_temp.perfil_empresa")).mappings().one()
            )
            assert record["mision"] == "Texto válido"
            assert record["dominio"] == "empresa.ec"
            assert record["estado_descubrimiento"] == "pendiente_revision"
            capture.publish_discovery(Isolated(), [{**row, "dominio": "nuevo.ec"}])
            record = (
                connection.execute(text("SELECT * FROM pg_temp.perfil_empresa")).mappings().one()
            )
            assert record["dominio"] == "empresa.ec"
            assert record["estado_descubrimiento"] == "pendiente_revision"
        finally:
            transaction.rollback()
    engine.dispose()


def test_profile_loader_preserves_values_in_sql_and_rolls_back(tmp_path, monkeypatch):
    import json
    import os
    from contextlib import contextmanager

    import pytest
    import sqlalchemy
    from sqlalchemy import text

    from etl.commands.company_profiles import historico_cargar_perfiles
    from etl.config import database_url

    if os.getenv("PROFILE_SQL_TESTS") != "1":
        pytest.skip("Opt-in pg_temp integration")
    engine = sqlalchemy.create_engine(database_url())
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                text(
                    "CREATE TEMP TABLE perfil_empresa (LIKE public.perfil_empresa "
                    "INCLUDING DEFAULTS INCLUDING CONSTRAINTS INCLUDING INDEXES) ON COMMIT DROP"
                )
            )

            class Isolated:
                @contextmanager
                def begin(self):
                    yield self

                def execute(self, statement, params):
                    return connection.execute(
                        text(
                            str(statement).replace(
                                "public.perfil_empresa", "pg_temp.perfil_empresa"
                            )
                        ),
                        params,
                    )

                def dispose(self):
                    pass

            monkeypatch.setattr(sqlalchemy, "create_engine", lambda *a, **kw: Isolated())
            html = tmp_path / "page.html"
            html.write_text(
                "<title>Empresa</title><h2>Misión</h2>"
                "<p>Servir a todas nuestras empresas clientes.</p>"
            )
            record = extract.consolidate_profile(
                1,
                RUC,
                "Empresa",
                "empresa.ec",
                [
                    {
                        "status": 200,
                        "path": str(html),
                        "url": "https://empresa.ec/",
                        "sha256": extract.sha256_bytes(html.read_bytes()),
                    }
                ],
            )
            record.update(
                estado_descubrimiento="verificado", evidencia_descubrimiento="ruc_en_pagina"
            )
            profiles = tmp_path / "perfiles.json"
            profiles.write_text(json.dumps([record]))
            historico_cargar_perfiles(profiles)
            first = dict(
                connection.execute(text("SELECT * FROM pg_temp.perfil_empresa")).mappings().one()
            )
            record.update(mision=None, mision_fuente=None, content_sha256="changed")
            profiles.write_text(json.dumps([record]))
            historico_cargar_perfiles(profiles)
            second = dict(
                connection.execute(text("SELECT * FROM pg_temp.perfil_empresa")).mappings().one()
            )
            assert second["mision"] == first["mision"]
            assert second["mision_fuente"] == first["mision_fuente"]
            assert second["content_sha256"] == first["content_sha256"]
            assert second["actualizado_en"] == first["actualizado_en"]
            assert (
                json.loads((tmp_path / "perfiles_publicados.json").read_text())[0]["mision"]
                == first["mision"]
            )
        finally:
            transaction.rollback()
    engine.dispose()


HOME = """<html><body>
<a href="/nosotros">Quiénes somos</a><a href="/mision-vision">Misión y visión</a>
<a href="/productos">Productos</a><a href="/servicios/">Servicios</a>
<a href="/contacto">Contáctanos</a><a href="/tienda/carrito">Carrito</a>
<a href="/blog/noticias">Noticias</a><a href="/productos/lavadora-x200">Lavadora</a>
<a href="https://otro.com/nosotros">Nosotros</a><a href="/catalogo.pdf">Catálogo</a>
<a href="/nosotros?page=2">Más</a><a href="/historia">Nuestra historia</a>
</body></html>"""


def test_interior_links_are_real_same_host_one_per_category_and_skip_shops_and_news():
    from etl.procesamiento.company_profiles import extract_links

    links = extract_links(HOME.encode(), page_url="https://empresa.ec/")
    chosen = capture.select_interior_links(
        links,
        "empresa.ec",
        categories=capture._INTERIOR_CATEGORIES,
        exclude={"https://empresa.ec/"},
        limit=8,
    )
    urls = dict((c, u) for u, c in chosen)
    assert urls == {
        "nosotros": "https://empresa.ec/nosotros",
        "historia": "https://empresa.ec/historia",
        "mision_vision": "https://empresa.ec/mision-vision",
        "productos": "https://empresa.ec/productos",
        "servicios": "https://empresa.ec/servicios/",
        "contacto": "https://empresa.ec/contacto",
    }
    assert all("tienda" not in u and "blog" not in u and "otro.com" not in u for u in urls.values())
    limited = capture.select_interior_links(
        links, "empresa.ec", categories=capture._INTERIOR_CATEGORIES, exclude=set(), limit=2
    )
    assert [c for _, c in limited] == ["nosotros", "historia"]


def test_crawl_respects_depth_budget_robots_and_records_provenance(tmp_path, monkeypatch):
    pages = {
        "https://empresa.ec/nosotros": '<a href="/nosotros/valores">Valores</a>'
        '<a href="/nosotros/equipo/a/b">x</a><h2>Historia</h2>',
        "https://empresa.ec/productos": "<p>p</p>",
        "https://empresa.ec/contacto": "<p>c</p>",
        "https://empresa.ec/nosotros/valores": "<p>v</p>",
    }
    fetched = []

    def fake_fetch(url):
        fetched.append(url)
        return 200, pages[url].encode(), "text/html"

    monkeypatch.setattr(capture, "fetch", fake_fetch)
    robots = SimpleNamespace(
        crawl_delay=lambda a: None, can_fetch=lambda a, u: not u.endswith("/servicios")
    )
    home = b'<a href="/nosotros">Nosotros</a><a href="/productos">Productos</a>' + (
        b'<a href="/servicios">Servicios</a><a href="/contacto">Contacto</a>'
    )
    result = capture.crawl_interior(
        "empresa.ec",
        "https://empresa.ec/",
        home,
        robots,
        tmp_path,
        capture.DomainThrottle(min_interval=0),
        None,
        max_pages=5,
    )
    assert fetched == [
        "https://empresa.ec/nosotros",
        "https://empresa.ec/productos",
        "https://empresa.ec/contacto",
        "https://empresa.ec/nosotros/valores",
    ]
    assert [(p["categoria"], p["profundidad"]) for p in result] == [
        ("nosotros", 1),
        ("productos", 1),
        ("contacto", 1),
        ("mision_vision", 2),
    ]
    assert all(p["sha256"] and p["fecha_captura"] and p["url"] for p in result)
    assert result[-1]["origen"] == "https://empresa.ec/nosotros"
    capped = capture.crawl_interior(
        "empresa.ec",
        "https://empresa.ec/",
        home,
        robots,
        tmp_path,
        capture.DomainThrottle(min_interval=0),
        None,
        max_pages=3,
    )
    assert len(capped) == 2


def test_history_and_values_sections_are_extracted_with_provenance():
    html = (
        "<html><body><h2>Nuestra historia</h2><p>Fundada en 1985 en Quito por tres socios que "
        "iniciaron la fabricación de envases plásticos.</p><h2>Nuestros valores</h2>"
        "<p>Honestidad, responsabilidad, servicio al cliente y mejora continua.</p>"
        "</body></html>"
    ).encode()
    fields = extract.extract_fields(html, page_url="https://empresa.ec/nosotros")
    assert fields.historia.value.startswith("Fundada en 1985")
    assert fields.historia.source == "heading_section"
    assert fields.valores.value.startswith("Honestidad")


def _page(text, links=""):
    return f"<html><body>{links}<p>{text}</p></body></html>".encode()


def _discover(monkeypatch, pages, redirects=None, **kwargs):
    """Descubre con un sitio simulado: `pages` mapea URL a HTML y `redirects` URL a Location."""
    redirects = redirects or {}
    robots = SimpleNamespace(crawl_delay=lambda agent: None, can_fetch=lambda agent, url: True)
    fetched = []

    def fake_fetch(url):
        fetched.append(url)
        if url in redirects:
            headers = Message()
            headers["Location"] = redirects[url]
            raise urllib.error.HTTPError(url, 301, "Moved", headers, None)
        return 200, pages[url], "text/html; charset=utf-8"

    monkeypatch.setattr(capture, "read_robots", lambda domain: robots)
    monkeypatch.setattr(capture, "fetch", fake_fetch)
    result = capture.discover_and_validate_domain(
        RAZON_SOCIAL,
        RUC,
        capture.DomainThrottle(min_interval=0),
        {"pronaca.com.ec": "https://fuente.ec/"},
        **kwargs,
    )
    return result, fetched


def test_identity_is_recovered_from_a_legal_page_linked_by_the_home(monkeypatch):
    links = '<a href="/contacto">Contáctanos</a><a href="/terminos-y-condiciones">Términos</a>'
    pages = {
        "https://pronaca.com.ec/": _page("Bienvenidos, alimentos de calidad", links),
        "https://pronaca.com.ec/contacto": _page("Escríbanos"),
        "https://pronaca.com.ec/terminos-y-condiciones": _page(f"Razón social con RUC {RUC}"),
    }
    result, fetched = _discover(monkeypatch, pages)
    assert result["estado"] == "verificado"
    assert result["evidencia"].startswith("ruc_en_pagina_interior:legal|")
    assert fetched.count("https://pronaca.com.ec/") == 1 and len(fetched) <= 3


def test_a_contradicting_ruc_on_an_interior_page_keeps_the_company_ambiguous(monkeypatch):
    pages = {
        "https://pronaca.com.ec/": _page("Bienvenidos", '<a href="/contacto">Contacto</a>'),
        "https://pronaca.com.ec/contacto": _page("RUC: 0991327371001"),
    }
    result, _ = _discover(monkeypatch, pages)
    assert result["estado"] == "ambiguo"
    assert result["evidencia"].startswith("ruc_distinto_en_pagina:0991327371001")


def test_cross_site_redirect_is_followed_once_and_must_verify_identity(monkeypatch):
    pages = {"https://nuevo.com.ec/": _page(f"PROCESADORA NACIONAL DE ALIMENTOS RUC {RUC}")}
    result, _ = _discover(
        monkeypatch, pages, redirects={"https://pronaca.com.ec/": "https://nuevo.com.ec/inicio"}
    )
    assert result["dominio"] == "nuevo.com.ec" and result["estado"] == "verificado"
    assert "redirigido_desde:pronaca.com.ec" in result["evidencia"]
    social, _ = _discover(
        monkeypatch, {}, redirects={"https://pronaca.com.ec/": "https://facebook.com/pronaca"}
    )
    assert social["estado"] == "no_encontrado" and social["dominio"] is None
    loop, fetched = _discover(
        monkeypatch,
        {},
        redirects={
            "https://pronaca.com.ec/": "https://a.com.ec/",
            "https://a.com.ec/": "https://b.com.ec/",
        },
    )
    assert loop["estado"] == "no_encontrado" and "https://b.com.ec/" not in fetched


def _row(expediente, estado, evidencia, categoria="G"):
    return dict(
        expediente=str(expediente),
        estado_descubrimiento=estado,
        evidencia=evidencia,
        categoria_referencia=categoria,
        ruc_referencia=f"{expediente:013d}",
        nombre=f"EMPRESA {expediente}",
    )


def test_absence_causes_are_grouped_with_their_recoverability():
    groups = {
        "sin_fuente_documentada": ("sin_fuente_documentada", "requiere_nueva_fuente"),
        "token_parcial_en_pagina:ASSA|https://x": (
            "identidad_parcial",
            "recuperable_con_paginas_interiores",
        ),
        "error:HTTP Error 301: Moved Permanently": (
            "redireccion_entre_sitios",
            "recuperable_con_redireccion_controlada",
        ),
        "error:HTTP Error 500: Internal Server Error": ("error_de_acceso", "reintentable"),
        "bloqueado_por_robots": ("bloqueado_por_robots", "no_recuperable_por_politica"),
        "ruc_distinto_en_pagina:0991327371001|x": (
            "ruc_contradictorio",
            "no_recuperable_sin_revision",
        ),
    }
    for evidence, expected in groups.items():
        assert extract.cause_group(_row(1, "no_encontrado", evidence)) == expected
    assert extract.cause_group(_row(1, "verificado", "ruc_en_pagina|x")) == (
        "verificado",
        "no_aplica",
    )


def test_coverage_audit_counts_by_division_and_cause():
    rows = [
        _row(1, "verificado", "ruc_en_pagina|x"),
        _row(2, "no_encontrado", "sin_fuente_documentada"),
        _row(3, "no_encontrado", "sin_fuente_documentada"),
        _row(4, "ambiguo", "token_parcial_en_pagina:A|x"),
    ]
    audit = extract.coverage_audit(rows, {"1": "G46", "2": "G46", "3": "J62", "4": "J62"})
    assert audit["por_division_ciiu"]["G46"]["porcentaje_verificado"] == 50.0
    assert audit["por_division_ciiu"]["J62"]["causas"] == {
        "sin_fuente_documentada": 1,
        "identidad_parcial": 1,
    }
    assert sum(c["empresas"] for c in audit["causas_de_ausencia"]) == 3


def test_identity_sample_has_known_probabilities_census_of_small_strata_and_weighted_scoring():
    rows = [
        _row(i, "verificado", "nombre_comercial_sri_en_pagina|x", "G" if i % 2 else "TEC")
        for i in range(1, 61)
    ] + [_row(100 + i, "verificado", "ruc_en_pagina|x", "G") for i in range(3)]
    levels = {
        str(r["expediente"]): {"nivel": "autoidentificada" if r["expediente"] != "7" else "x"}
        for r in rows
    }
    levels["7"]["nivel"] = "solo_mencion"
    first = extract.identity_sample(rows, size=20, seed="s1", levels=levels)
    assert first == extract.identity_sample(list(reversed(rows)), size=20, seed="s1", levels=levels)
    assert first != extract.identity_sample(rows, size=20, seed="s2", levels=levels)
    strata = {r["estrato"]: r for r in first}
    assert set(strata) == {
        "nombre_comercial_sri|autoidentificada",
        "nombre_comercial_sri|solo_mencion",
        "ruc|autoidentificada",
    }
    assert strata["nombre_comercial_sri|solo_mencion"]["probabilidad_de_seleccion"] == 1.0
    assert strata["ruc|autoidentificada"]["casos_en_la_muestra"] == 3  # censo del estrato pequeño
    big = strata["nombre_comercial_sri|autoidentificada"]
    assert big["tamano_del_estrato"] == 59
    assert big["peso"] == round(59 / big["casos_en_la_muestra"], 6)

    census = [r for r in first if r["estrato"] != "nombre_comercial_sri|autoidentificada"]
    big_rows = [r for r in first if r["estrato"] == "nombre_comercial_sri|autoidentificada"]
    annotations = [
        dict(expediente=r["expediente"], revisor="Ana", veredicto="correcto") for r in census
    ]
    annotations += [
        dict(expediente=r["expediente"], revisor="Ana", veredicto="correcto") for r in big_rows[:-2]
    ]
    annotations += [
        dict(expediente=big_rows[-2]["expediente"], revisor="Ana", veredicto="incorrecto"),
        dict(expediente=big_rows[-1]["expediente"], revisor="automatico", veredicto="correcto"),
        dict(expediente=census[0]["expediente"], revisor="Ana", veredicto="quizas"),
    ]
    score = extract.score_identity_annotations(first, annotations)
    assert score["sin_resolver"] == 2 and score["veredictos"]["incorrecto"] == 1
    assert 0.9 < score["precision_estratificada"] < 1.0
    low, high = score["intervalo_95"]
    assert low <= score["precision_estratificada"] <= high
    empty = extract.score_identity_annotations(first, [])
    assert empty["precision_estratificada"] is None and empty["sin_resolver"] == len(first)


def test_identity_corroboration_counts_own_ruc_name_and_contradicting_rucs(tmp_path):
    def page(name, body):
        path = tmp_path / name
        path.write_text(body)
        return dict(url="https://e.ec/" + name, status=200, path=str(path))

    rows = [
        {**_row(1, "verificado", "nombre_comercial_sri_en_pagina|x"), "nombre": RAZON_SOCIAL},
        {**_row(2, "verificado", "ruc_en_pagina|x"), "nombre": "OTRA EMPRESA SA"},
        _row(3, "no_encontrado", "sin_coincidencia"),
    ]
    rows[0]["ruc_referencia"] = RUC
    captures = [
        dict(
            expediente=1,
            paginas=[page("a", f"contacto RUC {RUC}"), page("b", "RUC: 0991327371001")],
        ),
        dict(expediente=2, paginas=[page("c", "sin datos")]),
    ]
    result = extract.identity_corroboration(rows, captures)
    assert result["total"]["verificadas"] == 2 and result["total"]["ruc_propio_en_paginas"] == 1
    assert result["por_mecanismo"]["nombre_comercial_sri"]["ruc_distinto_en_paginas"] == 1


def test_interior_links_with_accents_are_percent_encoded_and_fetch_errors_are_contained(
    monkeypatch, tmp_path
):
    links = [
        ("https://empresa.ec/contáctanos", "Contáctanos"),
        ("https://empresa.ec/qué somos", "Nosotros"),
    ]
    chosen = capture.select_interior_links(
        links, "empresa.ec", categories=capture._INTERIOR_CATEGORIES, exclude=set(), limit=4
    )
    assert chosen and all(url.isascii() for url, _ in chosen)
    assert capture.ascii_url("https://empresa.ec/misión y visión") == (
        "https://empresa.ec/misi%C3%B3n%20y%20visi%C3%B3n"
    )

    def boom(url):
        raise UnicodeEncodeError("ascii", "á", 0, 1, "fixture")

    monkeypatch.setattr(capture, "fetch", boom)
    page = capture._capture_page(tmp_path, "empresa.ec", "https://empresa.ec/x", None, None)
    assert page["status"] is None and "fixture" in page["error"]


def test_malformed_hrefs_are_ignored_instead_of_stopping_the_run():
    from etl.procesamiento.company_profiles import extract_links

    html = (
        b'<a href="https://[extra_menu_list title=Routers link=url:https%3A%2F%2Fx.com]">Rutas</a>'
        b'<a href="/nosotros">Nosotros</a>'
    )
    assert extract_links(html, page_url="https://empresa.ec/") == [
        ("https://empresa.ec/nosotros", "Nosotros")
    ]


def test_an_unexpected_error_in_one_company_is_recorded_and_the_others_continue(monkeypatch):
    def flaky(razon_social, ruc, throttle, candidates, **kwargs):
        if ruc == "9999999999999":
            raise RuntimeError("html inesperado")
        return dict(dominio=None, estado="no_encontrado", evidencia="sin_coincidencia", intentos=[])

    monkeypatch.setattr(capture, "discover_and_validate_domain", flaky)
    companies = [
        dict(expediente="1", ruc_referencia="9999999999999", nombre="A"),
        dict(expediente="2", ruc_referencia=RUC, nombre="B"),
    ]
    sources = {
        c["ruc_referencia"]: {f"sitio{i}.ec": "https://f.ec/"} for i, c in enumerate(companies)
    }
    result = capture.discover_pilot_domains(companies, sources)
    assert result[0]["evidencia"].startswith("error:inesperado:RuntimeError:html inesperado")
    assert result[1]["evidencia"] == "sin_coincidencia"
    assert extract.cause_group({**result[0], "estado_descubrimiento": "no_encontrado"}) == (
        "error_de_acceso",
        "reintentable",
    )


def test_a_failing_interior_crawl_keeps_the_home_page_and_records_the_reason(monkeypatch, tmp_path):
    def broken(*args, **kwargs):
        raise ValueError("enlace roto")

    monkeypatch.setattr(capture, "crawl_interior", broken)
    monkeypatch.setattr(
        capture,
        "read_robots",
        lambda d: SimpleNamespace(crawl_delay=lambda a: None, can_fetch=lambda a, u: True),
    )
    home = tmp_path / "empresa.ec"
    home.mkdir()
    body = b"<html>inicio</html>"
    digest = capture.sha256_bytes(body)
    (home / f"{digest}.html").write_bytes(body)
    portada = dict(
        url="https://empresa.ec/", status=200, sha256=digest, path=str(home / f"{digest}.html")
    )
    target = capture.VerifiedDomain(1, RUC, RAZON_SOCIAL, "empresa.ec", portada)
    result = capture.capture_domain(target, tmp_path, capture.DomainThrottle(min_interval=0))
    assert result["paginas"][0] == portada
    assert result["paginas"][1]["error"].startswith("rastreo_interior:ValueError:enlace roto")


def test_footer_and_legal_text_is_not_taken_as_a_corporate_section_or_retained_from_before():
    html = (
        "<html><body><h2>Valores</h2><p>Banaplast S.A ©2017 Copyright Todos los derechos "
        "reservados English / Español</p><h2>Misión</h2><p>Garantizar la protección de la fruta "
        "de banano con fundas de calidad.</p></body></html>"
    ).encode()
    fields = extract.extract_fields(html, page_url="https://empresa.ec/")
    assert fields.valores.value is None
    assert fields.mision.value.startswith("Garantizar")
    previous = dict(
        ruc_referencia=RUC,
        dominio="empresa.ec",
        valores="Planta de producción ©2017 Copyright Todos los derechos reservados",
        valores_fuente="heading_section",
        vision="Ser líderes regionales en envases plásticos sostenibles.",
        vision_fuente="heading_section",
        paginas_usadas=[],
    )
    current = dict(
        ruc_referencia=RUC, dominio="empresa.ec", valores=None, vision=None, paginas_usadas=[]
    )
    merged = extract.merge_previous_profile(current, previous)
    assert not merged.get("valores")
    assert merged["vision"].startswith("Ser líderes")


def test_a_dedicated_page_wins_over_the_first_page_that_mentions_the_field(tmp_path):
    def capture_page(name, category, body):
        data = body.encode()
        path = tmp_path / name
        path.write_bytes(data)
        return dict(
            url=f"https://empresa.ec/{name}",
            status=200,
            path=str(path),
            sha256=extract.sha256_bytes(data),
            fecha_captura="2026-12-21T00:00:00+00:00",
            categoria=category,
        )

    home = capture_page(
        "inicio",
        None,
        "<h2>Valores</h2><p>Planta de producción Banaplast sociedad anónima Ecuador</p>",
    )
    values = capture_page(
        "valores",
        "mision_vision",
        "<h2>Nuestros valores</h2><p>Respeto, credibilidad, trabajo en equipo y liderazgo.</p>",
    )
    profile = extract.consolidate_profile(1, RUC, "EMPRESA", "empresa.ec", [home, values])
    assert profile["valores"].startswith("Respeto")
    used = {page["url"].rsplit("/", 1)[1]: page["campos"] for page in profile["paginas_usadas"]}
    assert used["valores"] == ["valores"] and "valores" not in used["inicio"]
    # sin categorías (capturas antiguas) se conserva el orden original
    old_home = {**home, "categoria": None}
    old_values = {**values, "categoria": None}
    fallback = extract.consolidate_profile(1, RUC, "EMPRESA", "empresa.ec", [old_home, old_values])
    assert fallback["valores"].startswith("Planta")


def _site(monkeypatch, pages, *, dead=(), robots=None):
    """Sitio simulado: `dead` hosts fallan con DNS; `robots` mapea host a (estado, cuerpo)."""
    import socket

    robots = robots or {}
    fetched = []

    def fake_fetch(url):
        fetched.append(url)
        host = url.split("/")[2]
        if host in dead:
            raise urllib.error.URLError(socket.gaierror(-2, "Name or service not known"))
        if url.endswith("/robots.txt"):
            status, body = robots.get(host, (404, b""))
            if status == 200:
                return 200, body, "text/plain"
            raise urllib.error.HTTPError(url, status, "x", {}, None)
        return 200, pages[url], "text/html"

    monkeypatch.setattr(capture, "fetch", fake_fetch)
    return fetched


def _probe(candidates, **kwargs):
    return capture.discover_and_validate_domain(
        RAZON_SOCIAL, RUC, capture.DomainThrottle(min_interval=0), candidates, **kwargs
    )


def test_unreachable_declared_host_is_retried_once_with_or_without_www(monkeypatch):
    pages = {"https://pronaca.com.ec/": _page(f"PROCESADORA NACIONAL DE ALIMENTOS RUC {RUC}")}
    fetched = _site(monkeypatch, pages, dead={"www.pronaca.com.ec"})
    result = _probe({"www.pronaca.com.ec": "https://fuente.ec/"})
    assert result["estado"] == "verificado" and result["dominio"] == "pronaca.com.ec"
    assert "variante_www_desde:www.pronaca.com.ec" in result["evidencia"]
    both_dead = _site(monkeypatch, {}, dead={"www.x.ec", "x.ec"})
    again = _probe({"www.x.ec": "https://fuente.ec/"})
    assert again["estado"] == "no_encontrado" and both_dead.count("https://x.ec/robots.txt") == 1
    assert fetched[0].startswith("https://www.pronaca.com.ec")


def test_robots_failure_is_reported_as_unavailable_not_as_a_block(monkeypatch):
    _site(monkeypatch, {}, robots={"pronaca.ec": (503, b"")})
    result = _probe({"pronaca.ec": "https://fuente.ec/"})
    assert result["evidencia"] == "robots_no_disponible:robots_http_503"
    _site(monkeypatch, {}, robots={"pronaca.ec": (200, b"User-agent: *\nDisallow: /\n")})
    assert _probe({"pronaca.ec": "https://fuente.ec/"})["evidencia"] == "bloqueado_por_robots"
    assert extract.cause_group(
        {"estado_descubrimiento": "pendiente_revision", "evidencia": result["evidencia"]}
    ) == ("robots_no_accesible", "reintentable")


def test_several_declared_domains_are_each_verified_and_only_one_may_win(monkeypatch):
    ok = _page(f"RUC {RUC} PROCESADORA NACIONAL DE ALIMENTOS")
    other = _page("Bienvenidos")
    pages = {
        "https://a.ec/": ok,
        "https://b.ec/": other,
        "https://c.ec/": ok,
    }
    _site(monkeypatch, pages)
    one = _probe({"a.ec": "https://f1.ec/", "b.ec": "https://f2.ec/"})
    assert one["estado"] == "verificado" and one["dominio"] == "a.ec"
    assert one["evidencia"].endswith("|candidatos_descartados:1")
    two = _probe({"a.ec": "https://f1.ec/", "c.ec": "https://f3.ec/"})
    assert two["estado"] == "ambiguo" and two["evidencia"] == "varios_dominios_verificados"
    none = _probe({"b.ec": "https://f2.ec/", "www.b.ec": "https://f4.ec/"})
    assert none["estado"] == "no_encontrado" and none["dominio"] is None
    many = _probe({f"d{i}.ec": "https://f.ec/" for i in range(4)})
    assert many["evidencia"] == "varios_dominios" and many["intentos"] == []


def test_distinctive_name_needs_every_token_and_the_page_naming_itself(monkeypatch):
    def page(title, text):
        return (
            f"<html><head><title>{title}</title></head><body><p>{text}</p></body></html>".encode()
        )

    def judged(name, html, host):
        _site(monkeypatch, {f"https://{host}/": html})
        return capture.discover_and_validate_domain(
            name, "1790000000001", capture.DomainThrottle(min_interval=0), {host: "https://f.ec/"}
        )

    unique = judged("NOVOPAN DEL ECUADOR SA", page("Novopan | Inicio", "tableros"), "novopan.ec")
    assert unique["estado"] == "verificado"
    assert unique["evidencia"].startswith("nombre_distintivo_en_titulo|")
    mention = judged("NOVOPAN DEL ECUADOR SA", page("Maderas", "proveedor novopan"), "otro.ec")
    assert mention["estado"] == "ambiguo"
    multi = judged(
        "CONSERVAS ISABEL ECUATORIANA SA",
        page("Isabel", "conservas de atún isabel"),
        "isabel.ec",
    )
    assert multi["evidencia"].startswith("todos_los_tokens_en_pagina|")
    missing = judged(
        "CONSERVAS ISABEL ECUATORIANA SA", page("Isabel", "atún en lata"), "isabel2.ec"
    )
    assert missing["estado"] == "ambiguo"


def test_capture_errors_are_counted_by_domain_and_kind_even_when_the_run_succeeds():
    captures = [
        dict(
            expediente=1,
            ruc_referencia=RUC,
            dominio="a.ec",
            paginas=[
                dict(url="https://a.ec/", status=200, sha256="x"),
                dict(url="https://a.ec/nosotros", status=None, error="<urlopen error timed out>"),
                dict(url="https://a.ec/x", status=404, error="respuesta_no_html"),
            ],
        ),
        dict(
            expediente=2,
            ruc_referencia="0991327371001",
            dominio="b.ec",
            paginas=[dict(url="https://b.ec/", status=None, error="rastreo_interior:ValueError:x")],
        ),
    ]
    ledger = extract.capture_errors(captures)
    assert (ledger["paginas"], ledger["paginas_200"], ledger["paginas_con_error"]) == (4, 1, 3)
    assert ledger["dominios_con_error"] == 2 and ledger["dominios_sin_ninguna_pagina_200"] == 1
    assert ledger["errores_por_tipo"] == {"red": 1, "http_404": 1, "rastreo_interior": 1}
    assert [r["expediente"] for r in ledger["filas"]] == [1, 1, 2]


def _run(state="verificado", domain="a.ec", sha="h1", value="Empresa", date="2026-12-21"):
    ruc = RUC
    discovery = [
        dict(
            ruc_referencia=ruc,
            estado_descubrimiento=state,
            dominio_descubierto=domain,
            evidencia="ruc_en_pagina|x",
            portada=json.dumps({"sha256": sha, "fecha_captura": date}),
        )
    ]
    captures = [
        dict(
            ruc_referencia=ruc,
            dominio=domain,
            paginas=[dict(url=f"https://{domain}/", status=200, sha256=sha, fecha_captura=date)],
        )
    ]
    profiles = [
        dict(ruc_referencia=ruc, nombre_comercial=value, capturado_en=date, content_sha256=date)
    ]
    return extract.run_snapshot(discovery, captures, profiles)


def test_run_comparison_ignores_dates_and_classifies_differences_by_origin():
    first, same = _run(date="2026-12-21"), _run(date="2026-12-22")
    identical = extract.compare_runs(first, same)
    assert (
        identical["identicas"]
        and identical["huellas_normalizadas"]["perfiles"][0]
        == (identical["huellas_normalizadas"]["perfiles"][1])
    )
    changed = _run(sha="h2", value="Otra")
    recorded_a = {"https://a.ec/": (200, "h1"), "https://a.ec/robots.txt": (404, "x")}
    recorded_b = {"https://a.ec/": (200, "h2"), "https://a.ec/robots.txt": (404, "x")}
    external = extract.compare_runs(first, changed, recorded_a, recorded_b)
    assert external["por_origen"] == {"externa": 3} and external["por_nivel"]["perfiles"] == 1
    internal = extract.compare_runs(first, changed, recorded_a, recorded_a)
    assert internal["por_origen"] == {"interna": 3}
    assert extract.compare_runs(first, changed)["por_origen"] == {"sin_grabacion": 3}


def test_recording_replays_responses_and_errors_without_network(tmp_path, monkeypatch):
    import socket

    from etl.fuentes import web_cache

    monkeypatch.setenv(web_cache.FOLDER, str(tmp_path))
    monkeypatch.setenv(web_cache.MODE, "record")
    calls = []

    def live(url):
        calls.append(url)
        if url.endswith("/muerto"):
            raise urllib.error.URLError(socket.gaierror(-2, "no resuelve"))
        if url.endswith("/redirige"):
            headers = Message()
            headers["Location"] = "https://otro.ec/"
            raise urllib.error.HTTPError(url, 301, "Moved", headers, None)
        return 200, b"<html>hola</html>", "text/html"

    monkeypatch.setattr(capture, "_fetch_live", live)
    assert capture.fetch("https://a.ec/") == (200, b"<html>hola</html>", "text/html")
    for path in ("/muerto", "/redirige"):
        with pytest.raises((urllib.error.URLError, urllib.error.HTTPError)):
            capture.fetch("https://a.ec" + path)
    monkeypatch.setenv(web_cache.MODE, "replay")
    monkeypatch.setattr(capture, "_fetch_live", lambda url: pytest.fail("no debe usar la red"))
    assert capture.fetch("https://a.ec/") == (200, b"<html>hola</html>", "text/html")
    with pytest.raises(urllib.error.URLError) as dead:
        capture.fetch("https://a.ec/muerto")
    assert capture.network_error_kind(dead.value) == "dns_no_resuelve"
    with pytest.raises(urllib.error.HTTPError) as moved:
        capture.fetch("https://a.ec/redirige")
    assert moved.value.code == 301 and capture._redirect_target(moved.value, "a.ec") == "otro.ec"
    with pytest.raises(web_cache.MissingRecording):
        capture.fetch("https://a.ec/nunca")
    assert len(calls) == 3


def test_deeper_crawl_follows_two_links_per_category_any_interior_page_and_the_sitemap(
    tmp_path, monkeypatch
):
    pages = {
        "https://empresa.ec/productos": '<a href="/productos/linea-a">Línea A</a>',
        "https://empresa.ec/productos/linea-a": "<p>a</p>",
        "https://empresa.ec/empresa": '<a href="/empresa/mision-y-vision">Misión y visión</a>',
        "https://empresa.ec/empresa/mision-y-vision": "<p>m</p>",
        "https://empresa.ec/quienes-somos": "<p>q</p>",
        "https://empresa.ec/servicios/consultoria": "<p>s</p>",
    }
    fetched = []

    def fake_fetch(url):
        fetched.append(url)
        return 200, pages[url].encode(), "text/html"

    monkeypatch.setattr(capture, "fetch", fake_fetch)
    monkeypatch.setattr(
        capture,
        "discover_pages",
        lambda domain, parser: ["https://empresa.ec/", "https://empresa.ec/servicios/consultoria"],
    )
    robots = SimpleNamespace(crawl_delay=lambda a: None, can_fetch=lambda a, u: True)
    home = (
        b'<a href="/productos">Productos</a><a href="/empresa">La empresa</a>'
        b'<a href="/quienes-somos">Quienes somos</a>'
    )
    result = capture.crawl_interior(
        "empresa.ec",
        "https://empresa.ec/",
        home,
        robots,
        tmp_path,
        capture.DomainThrottle(min_interval=0),
        None,
    )
    by_category = {(p["categoria"], p["profundidad"]) for p in result}
    assert ("nosotros", 1) in by_category  # dos enlaces de la misma categoría
    assert sum(p["categoria"] == "nosotros" for p in result) == 2
    assert ("mision_vision", 2) in by_category  # hallada dentro de una página interior
    assert any(p["origen"] == "sitemap" and p["categoria"] == "servicios" for p in result)
    assert "https://empresa.ec/servicios" not in fetched  # nunca se adivina una ruta
    assert len(set(fetched)) == len(fetched)


def test_official_trade_name_is_preferred_over_the_intermediate_name_evidence(monkeypatch):
    html = b"<html><head><title>Novopan</title></head><body><p>Novopan tableros</p></body></html>"
    _site(monkeypatch, {"https://novopan.ec/": html})
    result = capture.discover_and_validate_domain(
        "NOVOPAN DEL ECUADOR SA",
        "1790000000001",
        capture.DomainThrottle(min_interval=0),
        {"novopan.ec": "https://f.ec/"},
        official_trade_name="NOVOPAN",
    )
    assert result["estado"] == "verificado"
    assert result["evidencia"].startswith("nombre_comercial_sri_en_pagina|")


def test_offline_relabel_prefers_the_sri_trade_name_and_never_verifies_new_companies():
    body = b"<html><title>Quifatex</title><body>QUIFATEX S.A. distribuidora</body></html>"
    weak = "nombre_distintivo_en_titulo|https://fuente.ec/x"
    assert (
        capture.preferred_identity_evidence(weak, body, "QUIFATEX S.A.")
        == "nombre_comercial_sri_en_pagina|https://fuente.ec/x"
    )
    assert capture.preferred_identity_evidence(weak, body, "OTRA MARCA") is None
    assert capture.preferred_identity_evidence("ruc_en_pagina|x", body, "QUIFATEX S.A.") is None
    assert capture.preferred_identity_evidence(weak, body, "AB") is None  # nombre demasiado corto


def test_discovery_diff_separates_state_domain_and_label_changes():
    def row(exp, state, domain, evidence, ruc="1790000000001"):
        return dict(
            expediente=str(exp),
            ruc_referencia=ruc,
            estado_descubrimiento=state,
            dominio_descubierto=domain,
            evidencia=evidence,
        )

    before = [
        row(1, "verificado", "a.ec", "nombre_distintivo_en_titulo|s"),
        row(2, "ambiguo", "", "token_parcial_en_pagina:X|s"),
        row(3, "verificado", "c.ec", "ruc_en_pagina|s"),
        row(4, "verificado", "d.ec", "ruc_en_pagina|s"),
    ]
    after = [
        row(1, "verificado", "a.ec", "nombre_comercial_sri_en_pagina|s"),
        row(2, "verificado", "b.ec", "ruc_en_pagina|s"),
        row(3, "verificado", "c.ec", "ruc_en_pagina|s"),
        row(5, "verificado", "e.ec", "ruc_en_pagina|s"),
    ]
    diff = extract.discovery_diff(before, after)
    assert diff["verificadas"] == {"a": 3, "b": 4, "ganadas": 2, "perdidas": 1}
    assert diff["cambios_de_mecanismo"] == {
        "nombre_distintivo_en_titulo->nombre_comercial_sri_en_pagina": 1
    }
    assert diff["transiciones_de_estado"] == {"ambiguo->verificado": 1}
    assert diff["solo_en_a"] == ["4"] and diff["solo_en_b"] == ["5"]
    assert diff["por_tipo"] == {"mecanismo": 1, "estado": 1, "dominio": 1}


def test_discovery_batches_are_keyed_by_the_code_that_decides_them(monkeypatch, tmp_path):
    from etl.commands import company_profiles as commands
    from etl.fuentes import company_profiles as discovery

    first = commands.discovery_code_fingerprint()
    assert len(first) == 64 and first == commands.discovery_code_fingerprint()
    changed = tmp_path / "discovery.py"
    changed.write_text("# reglas nuevas\n")
    monkeypatch.setattr(discovery, "__file__", str(changed))
    assert commands.discovery_code_fingerprint() != first


def test_automatic_identity_class_covers_each_category_without_deciding_groups():
    def signals(ruc=(), name=(), others=()):
        return dict(ruc_en_paginas=list(ruc), razon_social_en_paginas=list(name),
                    otros_ruc_en_paginas=list(others))  # fmt: skip

    classify = extract.automatic_identity_class
    assert classify(signals(others=["1"]), "nombre_comercial_sri", 1, True)[0] == (
        "identidad_contradictoria"
    )
    assert classify(signals(ruc=["u"]), "ruc", 1, False)[0] == "identidad_juridica_confirmada"
    # evidencia decisiva del descubrimiento en una página de contacto no conservada
    assert classify(signals(), "razon_social", 1, False)[0] == "identidad_juridica_confirmada"
    assert classify(signals(), "nombre_comercial_sri", 3, True)[0] == "dominio_compartido"
    assert classify(signals(), "nombre_comercial_sri", 1, True)[0] == "marca_comercial"
    assert classify(signals(), "nombre_distintivo_en_titulo", 1, False)[0] == (
        "evidencia_insuficiente"
    )
    assert "compraspublicas" not in extract.declared_by(
        "https://datosabiertos.compraspublicas.gob.ec/x"
    )
    assert extract.declared_by("").startswith("Sin fuente")


def test_precision_counts_brands_only_in_the_broad_estimate():
    sample = [dict(expediente=str(i), estrato="s", tamano_del_estrato=100) for i in range(10)]
    verdicts = ["correcto"] * 6 + ["marca_comercial"] * 2 + ["grupo_empresarial", "no_determinable"]
    annotations = [
        dict(expediente=str(i), revisor="Ana", veredicto=v) for i, v in enumerate(verdicts)
    ]
    score = extract.score_identity_annotations(sample, annotations)
    assert score["precision_estratificada"] == round(6 / 9, 4)
    assert score["precision_amplia_estratificada"] == round(8 / 9, 4)
    assert score["anotadas_validas"] == 10 and score["sin_resolver"] == 0


def test_a_cohort_ruc_without_the_own_ruc_contradicts_identity_but_suppliers_do_not():
    cohort = {"1791354613001", "1792288312001"}
    rule = extract.contradicting_cohort_ruc
    assert rule({"otros_ruc_en_paginas": ["1792288312001"]}, cohort) == "1792288312001"
    assert rule({"otros_ruc_en_paginas": ["0990000000001"]}, cohort) is None  # proveedor
    assert (
        rule({"ruc_en_paginas": ["u"], "otros_ruc_en_paginas": ["1792288312001"]}, cohort) is None
    )


def test_template_text_menus_and_fragments_are_not_corporate_content():
    rule = extract.rejected_text
    assert rule("descripcion", "This is the homepage of the website") == "texto_de_plantilla"
    assert rule("mision", "You are currently here!") == "texto_de_plantilla"
    nav = "Nuestra Empresa Nuestra Misión y Visión Certificaciones Política Integrada Contacto"
    assert rule("descripcion", nav) == "menu_de_navegacion"
    assert rule("vision", "Ser líderes") == "fragmento"
    real = (
        "Ser la empresa líder en tableros de madera del Ecuador. Servicios y productos de calidad."
    )
    assert rule("vision", real) is None
    assert rule("productos", "Tableros") is None  # productos admite listas cortas
    assert rule("logo", "https://x.ec/logo.png") is None


def test_extraction_uses_the_current_discovery_not_the_state_copied_at_capture(tmp_path):
    import csv as csv_module

    from typer.testing import CliRunner

    from etl.cli import app

    page = tmp_path / "p.html"
    page.write_bytes(b"<html><title>Uno</title><p>Fabricamos envases para la industria local.</p>")
    captures = [
        dict(expediente=n, ruc_referencia=f"179000000{n}001", nombre="Empresa", dominio=f"{n}.ec",
             estado_descubrimiento="verificado", evidencia_descubrimiento="antigua|s",
             paginas=[dict(url=f"https://{n}.ec/", status=200, path=str(page),
                           sha256=extract.sha256_bytes(page.read_bytes()))])
        for n in (1, 2, 3)
    ]  # fmt: skip
    (tmp_path / "capturas").mkdir()
    manifest = tmp_path / "capturas" / "manifiesto.json"
    manifest.write_text(json.dumps(captures))
    with (tmp_path / "universo_con_dominios.csv").open("w", newline="") as stream:
        writer = csv_module.DictWriter(
            stream,
            fieldnames=["expediente", "estado_descubrimiento", "evidencia", "dominio_descubierto"],
        )
        writer.writeheader()
        writer.writerow(dict(expediente=1, estado_descubrimiento="verificado",
                             evidencia="nueva|s", dominio_descubierto="1.ec"))  # fmt: skip
        writer.writerow(dict(expediente=2, estado_descubrimiento="ambiguo",
                             evidencia="ruc_distinto|s", dominio_descubierto="2.ec"))  # fmt: skip
        writer.writerow(dict(expediente=3, estado_descubrimiento="verificado",
                             evidencia="x|s", dominio_descubierto="otro.ec"))  # fmt: skip
    out = tmp_path / "perfiles.json"
    result = CliRunner().invoke(
        app, ["historico", "extraer-perfiles", "--manifiesto", str(manifest), "--destino", str(out)]
    )
    assert result.exit_code == 0, result.output
    profiles = json.loads(out.read_text())
    assert [(p["expediente"], p["evidencia_descubrimiento"]) for p in profiles] == [(1, "nueva|s")]


def test_semantic_audit_flags_promotions_markup_templates_and_equal_mission_vision():
    profiles = [
        dict(expediente=1, descripcion="Envío gratis en compras con 20% de descuento hoy mismo",
             mision="Servir con calidad a todos", vision="Servir con calidad a todos"),
        dict(expediente=2, descripcion="Bienvenidos a nuestra empresa familiar del Ecuador",
             productos="<div>Tableros</div>"),
        dict(expediente=3, descripcion="Bienvenidos a nuestra empresa familiar del Ecuador"),
    ]  # fmt: skip
    audit = extract.semantic_audit(profiles)["por_campo"]
    assert audit["descripcion"]["publicidad"] == 1
    assert audit["descripcion"]["texto_repetido_en_otra_empresa"] == 2
    assert audit["productos"]["codigo_o_html"] == 1
    assert audit["mision"]["igual_a_vision"] == 1


def test_review_tool_embeds_the_sample_safely_and_hides_automatic_classes_until_a_verdict():
    row = dict(
        razon_social="Empresa <Uno>", ruc_referencia=RUC, nombre_comercial_sri="UNO",
        enlace_del_sitio="https://uno.ec/", dominio="uno.ec",
        paginas_para_revisar="https://uno.ec/ ; https://uno.ec/nosotros",
        como_se_acepto="RUC en la página", fuente_del_dominio="SERCOP",
        enlace_de_la_fuente="javascript:alert(1)", ruc_visible_en_paginas="si",
        razon_social_visible_en_paginas="no", otros_ruc_en_paginas="",
        clasificacion_automatica="identidad_juridica_confirmada", motivo_clasificacion="x",
        estrato="ruc|confirmada_en_pagina", peso="1.0",
    )  # fmt: skip
    html = extract.review_sheet_html([row], seed="s", population=10)
    data = json.loads(html.split("const LOTS=", 1)[1].split("\n", 1)[0])[0]
    assert data["rows"][0]["razon_social"] == "Empresa <Uno>" and data["population"] == 10
    assert "</script" not in html.split("const LOTS=", 1)[1].split("\n", 1)[0]
    # La plantilla escribe texto con textContent, solo enlaza http(s) y oculta la clasificación
    # automática hasta que se registra un veredicto.
    assert "textContent" in html and "^https?:" in html and "auto.hidden=!n.veredicto" in html
    assert "evaluar-perfiles --anotaciones" in html


def test_a_stratum_with_all_correct_cases_still_has_uncertainty():
    sample = [dict(expediente=str(i), estrato="s", tamano_del_estrato=500) for i in range(5)]
    annotations = [dict(expediente=str(i), revisor="Ana", veredicto="correcto") for i in range(5)]
    score = extract.score_identity_annotations(sample, annotations)
    assert score["precision_estratificada"] == 1.0
    low, high = score["intervalo_95"]
    assert low < 0.9 and high == 1.0
