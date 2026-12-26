import json

from etl.fuentes.gobec_procedures import (
    fetch_all,
    indicators,
    match_cantons,
    minimize_institution,
    minimize_procedure,
    read_snapshot,
    snapshot_diff,
    write_snapshot,
)

RAW = {
    "tramite_id": "7", "codigo": "GADM-1", "nombre": "Permiso", "url": "https://www.gob.ec/x",
    "institucion_id": "212", "tramite_enlinea_url": "https://servicios.example/login",
    "tramite_enlinea_completo": "No", "costo": "Sí", "formularios": "1",
    "requisitos_obligatorios": "<ol><li>Cédula</li><li>Pago</li></ol>",
    "procedimiento": "<p>&lt;li&gt;Ingresar&lt;li&gt;Firmar</p>",
    "horario": "<p>Trámite en línea habilitado las 24 horas</p>",
    "contacto_nombre": "Persona", "contacto_telefono": "02 000", "contacto_correo": "a@b.ec",
    "modificado": '<time datetime="2026-12-23T16:00:23-05:00">x</time>',
}  # fmt: skip


def test_minimized_procedure_drops_contacts_and_counts_items():
    record = minimize_procedure(RAW)
    assert not any(k.startswith("contacto") for k in record)
    assert record["enlace_en_linea"] and not record["completo_en_linea"] and record["costo"]
    assert (record["requisitos"], record["pasos"]) == (2, 2)
    assert record["atencion_24_horas"] and record["modificado"] == "2026-12-23"


def test_fetch_stops_at_first_empty_page_and_snapshot_round_trips(tmp_path, monkeypatch):
    monkeypatch.setattr("etl.fuentes.gobec_procedures.time.sleep", lambda _: None)
    pages = {0: [RAW, RAW | {"tramite_id": "8"}], 1: [RAW | {"tramite_id": "9"}], 2: []}
    calls = []

    def get(url):
        calls.append(url)
        return json.dumps(pages[int(url.rsplit("=", 1)[1])]).encode()

    records, count = fetch_all("tramites", get, minimize_procedure)
    assert count == 2 and len(records) == 3 and calls[-1].endswith("page=2")
    institutions = [
        minimize_institution(
            {
                "institucion_id": "212",
                "tipo": "Municipal",
                "institucion": "GAD Municipal del Cantón Quito",
            }
        )
    ]
    summary = write_snapshot(tmp_path, records, institutions)
    again = write_snapshot(tmp_path / "otra", records[::-1], institutions)
    assert summary["tramites"]["sha256_contenido"] == again["tramites"]["sha256_contenido"]
    assert read_snapshot(tmp_path, "tramites") == sorted(records, key=lambda r: int(r[
        "tramite_id"]))  # fmt: skip
    diff = snapshot_diff(records[:2], [records[0] | {"costo": False}, records[2]])
    assert diff == {"altas": 1, "bajas": 1, "modificados": 1}


def test_indicators_by_institution_type_and_canton_matching():
    procedures = [
        minimize_procedure(RAW),
        minimize_procedure(
            RAW
            | {"tramite_id": "8", "tramite_enlinea_url": "", "costo": "No", "institucion_id": "1"}
        ),
    ]
    institutions = [
        minimize_institution({"institucion_id": "212", "tipo": "Municipal",
                              "institucion": "GAD MUNICIPAL DEL CANTÓN SAN JACINTO DE YAGUACHI"}),
        minimize_institution({"institucion_id": "1", "tipo": "Ejecutiva",
                              "institucion": "Ministerio", "publicado": "Sí"}),
    ]  # fmt: skip
    result = indicators(procedures, institutions)
    assert result["nacional"]["con_enlace_en_linea"] == 0.5
    assert result["por_tipo_institucion"]["Municipal"]["con_costo"] == 1.0
    assert result["instituciones"]["publicadas"] == 1
    cantons = {"0920": "San Jacinto De Yaguachi", "0901": "Guayaquil", "0921": "Jacinto"}
    assert match_cantons(institutions, cantons) == {"212": "0920"}  # el nombre más largo gana
    tails = [
        minimize_institution({"institucion_id": "3", "tipo": "Municipal",
                              "institucion": "GAD Municipal del Cantón Pangui"}),
        minimize_institution({"institucion_id": "4", "tipo": "Municipal",
                              "institucion": "GAD Municipal del Cantón Olmedo"}),
    ]  # fmt: skip
    names = {"1906": "El Pangui", "1109": "Olmedo - Loja", "1311": "Olmedo - Manabi"}
    assert match_cantons(tails, names) == {"3": "1906"}  # Olmedo es ambiguo: no se asocia
