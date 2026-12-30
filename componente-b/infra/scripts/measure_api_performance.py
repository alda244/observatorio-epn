"""Mide latencia y rendimiento del API local, en frío y en caliente con carga mixta.

Solo lectura: hace solicitudes GET a endpoints públicos. `--frio` reinicia el contenedor `api`
(vacía sus cachés en memoria, no la caché de PostgreSQL). Durante la carga muestrea CPU y memoria
con `docker stats`. Escribe un JSON con mediana, p95, p99, máximo, solicitudes por segundo
y errores.

    uv run --no-sync python infra/scripts/measure_api_performance.py --frio --destino salida.json
"""

import argparse
import json
import random
import statistics
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8001"
SECTORS = ("TEC", "G", "C", "M", "K")


def _get(path: str, timeout: float = 60) -> tuple[int, float]:
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as response:  # noqa: S310
            response.read()
            code = response.status
    except urllib.error.HTTPError as error:
        code = error.code
    except OSError:
        code = 0
    return code, (time.perf_counter() - start) * 1000


def _companies(per_sector: int) -> list[int]:
    ids = []
    for sector in SECTORS:
        path = f"/v1/empresas/ranking-publico?indicador=ventas&sector={sector}&limit=100"
        with urllib.request.urlopen(BASE + path, timeout=60) as response:  # noqa: S310
            rows = json.load(response)["datos"]
        # Empresas grandes y pequeñas de cada sector, no solo las primeras del ranking.
        ids += [r["expediente"] for r in random.Random(sector).sample(rows, per_sector)]
    return ids


def _mix(companies: list[int], seed: int) -> list[tuple[str, str]]:
    rng = random.Random(seed)
    requests = []
    for expediente in companies:
        requests += [
            ("detalle", f"/v1/empresas/{expediente}"),
            ("ficha-ampliada", f"/v1/empresas/{expediente}/ficha-ampliada"),
            ("perfil-corporativo", f"/v1/empresas/{expediente}/perfil-corporativo"),
            ("evolucion-empresa", f"/v1/empresas/{expediente}/evolucion"),
        ]
    for _ in range(len(companies) // 2):
        sector = rng.choice(SECTORS)
        requests += [
            ("empresas", f"/v1/empresas?limit=10&grupo={sector}"),
            (
                "empresas-con-filtros-web",
                f"/v1/empresas?limit=10&grupo={sector}&con_sitio=true&tecnologia=automatizacion",
            ),
            ("cobertura-web", "/v1/empresas/cobertura-web"),
            ("presencia-tecnologica", "/v1/empresas/presencia-tecnologica"),
            ("ranking", f"/v1/empresas/ranking-publico?indicador=margen_neto&sector={sector}"),
            ("evolucion-sector", f"/v1/empresas/sectores/{sector}/evolucion"),
            ("resumen-sectorial", "/v1/empresas/resumen-sectorial"),
            ("resumen-territorial", "/v1/empresas/resumen-territorial"),
            ("estado-datos", "/v1/estado-datos"),
            ("calidad", "/v1/calidad"),
            ("tic-serie", "/v1/contexto/tic/serie"),
        ]
    rng.shuffle(requests)
    return requests


def _summary(values: list[float]) -> dict:
    ordered = sorted(values)

    def pct(p):
        return round(ordered[min(len(ordered) - 1, int(p * len(ordered)))])

    return {
        "n": len(ordered),
        "mediana": round(statistics.median(ordered)),
        "p95": pct(0.95),
        "p99": pct(0.99),
        "max": round(ordered[-1]),
    }


def _stats_sampler(stop: threading.Event, samples: list) -> None:
    while not stop.is_set():
        done = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in done.stdout.splitlines():
            row = json.loads(line)
            if row["Name"].endswith(("-api-1", "-db-1")):
                samples.append(
                    {
                        "servicio": row["Name"].rsplit("-", 2)[-2],
                        "cpu": float(row["CPUPerc"].rstrip("%")),
                        "memoria": row["MemUsage"].split(" / ")[0],
                    }
                )


def _load(requests: list[tuple[str, str]], readers: int) -> dict:
    stop, samples = threading.Event(), []
    sampler = threading.Thread(target=_stats_sampler, args=(stop, samples), daemon=True)
    sampler.start()
    start = time.perf_counter()
    with ThreadPoolExecutor(readers) as pool:
        results = list(pool.map(lambda item: (item[0], *_get(item[1])), requests))
    elapsed = time.perf_counter() - start
    stop.set()
    sampler.join(timeout=10)
    by_name: dict[str, list[float]] = {}
    for name, _code, ms in results:
        by_name.setdefault(name, []).append(ms)
    # Un 404 de perfil corporativo es la respuesta esperada para una empresa sin sitio verificado.
    expected = {("perfil-corporativo", 404)}
    errors = sum(1 for name, code, _ms in results if code != 200 and (name, code) not in expected)
    without_profile = sum(1 for name, code, _ms in results if (name, code) in expected)
    resources = {}
    for service in ("api", "db"):
        cpu = [s["cpu"] for s in samples if s["servicio"] == service]
        if cpu:
            resources[service] = {
                "cpu_max_pct": max(cpu),
                "cpu_media_pct": round(statistics.mean(cpu), 1),
                "memoria_ultima": next(
                    s["memoria"] for s in reversed(samples) if s["servicio"] == service
                ),
            }
    return {
        **{name: _summary(values) for name, values in sorted(by_name.items())},
        "_global": {
            "solicitudes": len(results),
            "errores": errors,
            "perfiles_404_esperados": without_profile,
            "solicitudes_por_segundo": round(len(results) / elapsed, 1),
            **{k: v for k, v in _summary([r[2] for r in results]).items() if k != "n"},
        },
        "_recursos": resources,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frio", action="store_true", help="Reinicia el contenedor api antes")
    parser.add_argument("--lectores", default="4,8,16")
    parser.add_argument("--empresas-por-sector", type=int, default=6)
    parser.add_argument("--destino", type=Path)
    args = parser.parse_args()
    report: dict = {}
    companies = _companies(args.empresas_por_sector)
    if args.frio:
        subprocess.run(["docker", "compose", "restart", "api"], cwd=ROOT, check=True)
        for _ in range(60):
            if _get("/openapi.json", timeout=5)[0] == 200:
                break
            time.sleep(1)
        cold = {}
        for name, path in [
            ("estado-datos", "/v1/estado-datos"),
            ("resumen-sectorial", "/v1/empresas/resumen-sectorial"),
            ("resumen-territorial", "/v1/empresas/resumen-territorial"),
            ("calidad", "/v1/calidad"),
            ("tic-serie", "/v1/contexto/tic/serie"),
            ("ranking", "/v1/empresas/ranking-publico?indicador=margen_neto&sector=C"),
            ("evolucion-sector", "/v1/empresas/sectores/C/evolucion"),
            ("ficha-ampliada", f"/v1/empresas/{companies[0]}/ficha-ampliada"),
            ("evolucion-empresa", f"/v1/empresas/{companies[0]}/evolucion"),
        ]:
            first, second = _get(path), _get(path)
            cold[name] = {
                "frio_ms": round(first[1]),
                "caliente_ms": round(second[1]),
                "codigo": first[0],
            }
        report["frio_primera_solicitud"] = cold
    requests = _mix(companies, seed=2026)
    for readers in (int(x) for x in args.lectores.split(",")):
        report[f"{readers}_lectores"] = _load(requests, readers)
    report["nota"] = (
        f"Carga mixta de {len(requests)} solicitudes por nivel sobre {len(companies)} empresas "
        "de los cinco sectores; equipo local; la caché de PostgreSQL no se vacía."
    )
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.destino:
        args.destino.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
