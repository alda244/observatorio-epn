"""Verificación de las referencias inmutables de publicaciones."""

import hashlib

from etl.storage import ObjectInfo


def sha(body):
    return hashlib.sha256(body).hexdigest()


def read_checked(store, info):
    expected = ObjectInfo(**info)
    if store.stat(expected.area, expected.key) != expected:
        raise ValueError("Objeto alterado respecto a su hash registrado")
    with store.open(expected.area, expected.key) as stream:
        body = stream.read()
    if sha(body) != expected.sha256:
        raise ValueError("Objeto cambió durante lectura")
    return body
