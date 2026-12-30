from fastapi.testclient import TestClient

from api.main import app
from api.repositories import provenance


def test_portal_uses_same_origin_public_api():
    result = TestClient(app).get("/portal")
    assert result.status_code == 200
    assert "fetch('/v1/empresas'" in result.text
    assert "API_PRIVATE_TOKEN" not in result.text


def test_manifest_supports_current_ranking_path_and_excludes_older_editions(tmp_path, monkeypatch):
    path = tmp_path / "MANIFEST.csv"
    path.write_text(
        "archivo,url_origen,fecha_corte\n"
        "scvs/rankings/2025/ranking_2025.xlsx,https://example.ec/a,2026-10-22\n"
        "2012/ranking_2012.xlsx,https://example.ec/b,2026-10-22\n"
        "scvs/rankings/historico_pre2012/2011/ranking_2011.xlsx,https://example.ec/c,2026-10-22\n"
    )
    monkeypatch.setattr(provenance, "ranking_manifest", lambda: path)
    assert set(provenance.ranking_sources()) == {2012, 2025}
