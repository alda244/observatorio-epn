"""Grabación y reproducción de respuestas web para comprobar el determinismo del pipeline.

`ETL_WEB_CACHE_MODE=record` guarda cada respuesta (o error) de `fetch` bajo `ETL_WEB_CACHE_DIR`.
Con `replay` el pipeline se alimenta solo de esas grabaciones y no usa la red, de modo que cualquier
diferencia entre dos corridas reproducidas es un defecto interno y no una variación del sitio."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import ssl
import urllib.error
from pathlib import Path

MODE = "ETL_WEB_CACHE_MODE"
FOLDER = "ETL_WEB_CACHE_DIR"


class MissingRecording(OSError):
    """En reproducción se pidió una URL que no se grabó."""


def mode() -> str | None:
    value = os.environ.get(MODE, "")
    return value if value in {"record", "replay"} and os.environ.get(FOLDER) else None


def _paths(url: str) -> tuple[Path, Path]:
    key = hashlib.sha256(url.encode()).hexdigest()
    base = Path(os.environ[FOLDER])
    return base / f"{key}.json", base / f"{key}.body"


def record(url: str, *, result=None, error: BaseException | None = None, kind: str = "") -> None:
    meta_path, body_path = _paths(url)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta: dict = {"url": url}
    if error is not None:
        meta["error"] = {
            "tipo": type(error).__name__,
            "codigo": getattr(error, "code", None),
            "ubicacion": (getattr(error, "headers", None) or {}).get("Location")
            if hasattr(error, "headers")
            else None,
            "causa": kind,
            "mensaje": str(error)[:300],
        }
    else:
        status, body, content_type = result
        meta["respuesta"] = {
            "estado": status,
            "tipo_contenido": content_type,
            "sha256": hashlib.sha256(body).hexdigest(),
        }
        body_path.write_bytes(body)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def _rebuild(error: dict) -> BaseException:
    kind, message = error["causa"], error["mensaje"]
    if error["tipo"] == "HTTPError":
        headers = {"Location": error["ubicacion"]} if error.get("ubicacion") else {}
        from email.message import Message

        message_headers = Message()
        for name, value in headers.items():
            message_headers[name] = value
        return urllib.error.HTTPError("", error["codigo"], message, message_headers, None)
    reasons = {
        "dns_no_resuelve": socket.gaierror(-2, message),
        "conexion_rechazada": ConnectionRefusedError(message),
        "timeout": TimeoutError(message),
    }
    if kind in {"ssl_nombre_distinto", "ssl_certificado"}:
        reason = ssl.SSLCertVerificationError(1, message)
        reason.verify_message = "Hostname mismatch" if kind == "ssl_nombre_distinto" else message
        return urllib.error.URLError(reason)
    if kind == "ssl_otro":
        return urllib.error.URLError(ssl.SSLError(message))
    if error["tipo"] == "ValueError":
        return ValueError(message)
    return urllib.error.URLError(reasons.get(kind, OSError(message)))


def replay(url: str) -> tuple[int, bytes, str]:
    meta_path, body_path = _paths(url)
    if not meta_path.is_file():
        raise MissingRecording(f"Sin grabación para {url}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if "error" in meta:
        raise _rebuild(meta["error"])
    answer = meta["respuesta"]
    body = body_path.read_bytes()
    if hashlib.sha256(body).hexdigest() != answer["sha256"]:
        raise ValueError(f"Grabación alterada para {url}")
    return answer["estado"], body, answer["tipo_contenido"]
