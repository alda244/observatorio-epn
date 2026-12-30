"""Comprobación de humo de un despliegue del portal y el API (solo solicitudes GET).

Sirve para el entorno local y para el futuro despliegue en servidores EPN:

    uv run --no-sync python infra/scripts/check_deployment.py --base-url https://<host-epn>

Comprueba versión del contrato, portal y cabeceras de seguridad, endpoints públicos, denegación
de los privados sin token, licencia en los datos abiertos servidos y HTTPS. No usa credenciales.
"""

import argparse
import json
import time
import urllib.error
import urllib.request

PUBLIC = [
    "/v1/empresas?limit=1",
    "/v1/empresas/resumen-sectorial",
    "/v1/empresas/ranking-publico?indicador=ventas&limit=1",
    "/v1/empresas/sectores/C/evolucion",
    "/v1/contexto/tic",
    "/v1/contexto/tic/serie?dimension=total",
    "/v1/contexto/proyecciones",
    "/v1/calidad",
    "/v1/estado-datos",
    "/v1/empresas/ecosistema-tecnologico",
    "/v1/contexto/tic/hogares-personas?indicador=hogares_internet&anio=2025",
    "/v1/contexto/tic/ciudades-inteligentes?anio=2025",
    "/v1/contexto/contratacion-tecnologica",
    "/v1/contexto/innovacion/patentes",
    "/v1/contexto/economia-digital",
    "/v1/empresas/cobertura-web",
    "/v1/contexto/comercio-exterior",
    "/v1/contexto/ventas-sri",
    "/v1/datos-abiertos",
]
PRIVATE = ["/v1/privado/gold/datasets", "/v1/privado/empresas/ranking"]
HEADERS = ("X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options")


def _lower(headers) -> dict:
    return {k.lower(): v for k, v in headers.items()}


def _get(base: str, path: str):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(base + path, timeout=30) as response:  # noqa: S310
            body = response.read()
            return response.status, _lower(response.headers), body, time.perf_counter() - start
    except urllib.error.HTTPError as error:
        return error.code, _lower(error.headers), b"", time.perf_counter() - start


def check(base: str, expected_version: str | None) -> dict:
    results = []

    def record(name, ok, detail):
        results.append({"comprobacion": name, "ok": bool(ok), "detalle": detail})

    status, _, body, _ = _get(base, "/openapi.json")
    version = json.loads(body)["info"]["version"] if status == 200 else None
    matches = not expected_version or version == expected_version
    record("contrato_openapi", status == 200 and matches, {"codigo": status, "version": version})
    status, headers, _, elapsed = _get(base, "/portal")
    record("portal", status == 200 and "content-security-policy" in headers,
           {"codigo": status, "ms": round(elapsed * 1000)})  # fmt: skip
    record("cabeceras_seguridad", all(h.lower() in headers for h in HEADERS),
           {h: headers.get(h.lower()) for h in HEADERS})  # fmt: skip
    for path in PUBLIC:
        status, _, body, elapsed = _get(base, path)
        detail = {"codigo": status, "ms": round(elapsed * 1000)}
        if path.startswith("/v1/contexto") and status == 200:
            detail["licencia"] = json.loads(body).get("licencia")
        record(f"publico {path}", status == 200, detail)
    for path in PRIVATE:
        status, _, _, _ = _get(base, path)
        record(f"privado sin token {path}", status == 401, {"codigo": status})
    record("https", base.startswith("https://"), {"base": base})
    return {
        "base": base,
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "aprobadas": sum(r["ok"] for r in results),
        "total": len(results),
        "resultados": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--version", help="Versión esperada del contrato, por ejemplo 1.26.0")
    args = parser.parse_args()
    report = check(args.base_url.rstrip("/"), args.version)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    failed = [r for r in report["resultados"] if not r["ok"] and r["comprobacion"] != "https"]
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
