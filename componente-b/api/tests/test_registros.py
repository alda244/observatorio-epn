from api.routers import registros


def test_company_records_reads_only_requested_expediente_and_source(monkeypatch):
    calls = {}

    class Result:
        def mappings(self):
            return self

        def all(self):
            return [
                {
                    "datos": {"ruc": "1790000000002"},
                    "cobertura": "catastro_nacional_cohorte",
                    "cobertura_desde": "2020-01-01",
                    "cobertura_hasta": "2026-01-01",
                    "registros_cohorte": 75,
                    "registros_empresa": 1,
                }
            ]

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, statement, params):
            calls["sql"] = str(statement)
            calls["params"] = params
            return Result()

    class Engine:
        def connect(self):
            return Connection()

        def dispose(self):
            calls["disposed"] = True

    monkeypatch.setattr(registros, "create_engine", lambda *_args, **_kwargs: Engine())
    monkeypatch.setattr(registros, "database_url", lambda: "postgresql://test")

    result = registros.company_records(20, "sri", limite=100, desplazamiento=0)

    assert result["cobertura"] == "catastro_nacional_cohorte"
    assert result["datos"] == [{"ruc": "1790000000002"}]
    assert result["cobertura_temporal"] == {
        "desde": "2020-01-01",
        "hasta": "2026-01-01",
        "base": "fecha_inicio_actividades",
    }
    assert result["registros_cohorte"] == 75
    assert calls["params"] == {
        "expediente": 20,
        "fuente": "sri",
        "limite": 100,
        "desplazamiento": 0,
    }
    assert "LIMIT :limite OFFSET :desplazamiento" in calls["sql"]
    assert result["paginacion"] == {
        "limite": 100,
        "desplazamiento": 0,
        "total": 1,
        "siguiente_desplazamiento": None,
    }
    assert not result["truncado"]
    assert calls["disposed"]


def test_company_records_pagination_reports_next_offset(monkeypatch):
    class Result:
        def mappings(self):
            return self

        def all(self):
            return [
                {
                    "datos": {"ruc": "1790000000002"},
                    "cobertura": "catastro_nacional_cohorte",
                    "cobertura_desde": "2020-01-01",
                    "cobertura_hasta": "2026-01-01",
                    "registros_cohorte": 75,
                    "registros_empresa": 2500,
                }
            ]

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, *_args, **_kwargs):
            return Result()

    class Engine:
        def connect(self):
            return Connection()

        def dispose(self):
            pass

    monkeypatch.setattr(registros, "create_engine", lambda *_args, **_kwargs: Engine())
    monkeypatch.setattr(registros, "database_url", lambda: "postgresql://test")

    result = registros.company_records(20, "sercop", limite=1, desplazamiento=1000)

    assert result["truncado"]
    assert result["paginacion"]["total"] == 2500
    assert result["paginacion"]["siguiente_desplazamiento"] == 1001
