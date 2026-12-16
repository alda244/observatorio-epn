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

    result = registros.company_records(20, "sri")

    assert result["cobertura"] == "catastro_nacional_cohorte"
    assert result["datos"] == [{"ruc": "1790000000002"}]
    assert result["cobertura_temporal"] == {"desde": "2020-01-01", "hasta": "2026-01-01"}
    assert result["registros_cohorte"] == 75
    assert calls["params"] == {"expediente": 20, "fuente": "sri"}
    assert "LIMIT 1000" in calls["sql"]
    assert calls["disposed"]
