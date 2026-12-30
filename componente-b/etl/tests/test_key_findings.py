import json

from etl import config
from etl.commands.derived_analytics import key_findings


def test_findings_read_each_figure_from_its_artifact_and_skip_missing_ones(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PLATA", tmp_path)
    folder = tmp_path / "historico/inec/acti"
    folder.mkdir(parents=True)
    acti = {"tablas": {
        "innovadoras_producto_o_proceso": [{"filas": [{"categoria": "X", "valores": [0.4053]}]}],
        "actividades_de_innovacion": [{"filas": [{"categoria": "SOFTWARE", "valores": [0.176]}]}],
    }}  # fmt: skip
    (folder / "2012_2014.json").write_text(json.dumps(acti), encoding="utf-8")
    key_findings()
    result = json.loads((tmp_path / "historico/hallazgos.json").read_text(encoding="utf-8"))
    assert [h["id"] for h in result["hallazgos"]] == ["innovacion"]
    assert (
        result["hallazgos"][0]["cifra"] == "40,5 %" and "17,6 %" in result["hallazgos"][0]["texto"]
    )
    assert {o["grupo"] for o in result["omitidos"]} == {
        "business", "talent", "ai", "presence", "procurement", "trade", "government"}  # fmt: skip
