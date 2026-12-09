"""Validación de artefactos dbt y referencias inmutables de releases."""

import hashlib
import json

from sqlalchemy import text

from etl.storage import ObjectInfo


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def validate_artifacts(manifest_bytes, results_bytes):
    graph, run = json.loads(manifest_bytes), json.loads(results_bytes)
    invocation = graph["metadata"]["invocation_id"]
    if not invocation or invocation != run["metadata"]["invocation_id"]:
        raise ValueError("Artefactos de distinta invocación")
    nodes = {k: n for k, n in graph["nodes"].items() if n["resource_type"] in {"model", "test"}}
    results = run["results"]
    ids = [r["unique_id"] for r in results]
    if len(set(ids)) != len(ids) or set(ids) != set(nodes):
        raise ValueError("Build incompleto: faltan modelos o tests")
    if not nodes or not any(n["resource_type"] == "test" for n in nodes.values()):
        raise ValueError("Build sin pruebas")
    for result in results:
        expected = "pass" if nodes[result["unique_id"]]["resource_type"] == "test" else "success"
        if result["status"] != expected:
            raise ValueError("Build negativo o no aprobado")
    return graph, invocation


def object_dict(info):
    return {"area": info.area, "key": info.key, "size": info.size, "sha256": info.sha256}


def read_checked(store, info):
    expected = ObjectInfo(**info)
    if store.stat(expected.area, expected.key) != expected:
        raise ValueError("Objeto alterado respecto a su hash registrado")
    with store.open(expected.area, expected.key) as stream:
        body = stream.read()
    if sha(body) != expected.sha256:
        raise ValueError("Objeto cambió durante lectura")
    return body


def register_object(c, info):
    c.execute(
        text("""INSERT INTO public.control_resource(area,object_key,sha256,bytes)
      VALUES(:area,:key,:sha,:size) ON CONFLICT(area,object_key) DO NOTHING"""),
        dict(area=info.area, key=info.key, sha=info.sha256, size=info.size),
    )
    resource = (
        c.execute(
            text("SELECT * FROM public.control_resource WHERE area=:area AND object_key=:key"),
            dict(area=info.area, key=info.key),
        )
        .mappings()
        .one()
    )
    if (resource["sha256"], resource["bytes"]) != (info.sha256, info.size):
        raise ValueError("Referencia SQL incompatible con objeto")
    return str(resource["id"])
