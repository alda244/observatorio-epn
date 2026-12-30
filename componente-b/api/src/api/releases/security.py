import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


class ReleaseError(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def secret(name):
    from api.config import setting

    path = setting(name + "_FILE")

    value = Path(path).read_text().strip() if path else setting(name, "")
    if len(value) < 32:
        raise ReleaseError(503, "Servicio de releases no configurado")
    return value


bearer = HTTPBearer(auto_error=False, scheme_name="PrivateReleaseReader")


def public_access() -> Literal["public"]:
    return "public"


def private_access(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Literal["private"]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise ReleaseError(401, "Credencial privada requerida")
    if not hmac.compare_digest(
        credentials.credentials.encode(), secret("API_PRIVATE_TOKEN").encode()
    ):
        raise ReleaseError(401, "Credencial privada inválida")
    return "private"


def restrict_dataset(access, dataset):
    if access == "private":
        allowed = os.getenv(
            "API_PRIVATE_DATASETS", "scvs.financial.cohort,scvs.history.bi,scvs.history.ranking"
        ).split(",")
        if dataset not in allowed:
            raise ReleaseError(404, "Dataset no encontrado")


def encode_cursor(data):
    body = (
        base64.urlsafe_b64encode(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
    )
    signature = hmac.new(
        secret("API_CURSOR_SECRET").encode(), body.encode(), hashlib.sha256
    ).hexdigest()
    return body + "." + signature


def decode_cursor(value):
    try:
        body, signature = value.split(".")
        expected = hmac.new(
            secret("API_CURSOR_SECRET").encode(), body.encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature.encode(), expected.encode()):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("after"), (int, str))
            or (isinstance(data["after"], int) and data["after"] < 0)
        ):
            raise ValueError
        return data
    except (ValueError, KeyError, UnicodeError, json.JSONDecodeError):
        raise ReleaseError(400, "Cursor inválido") from None
