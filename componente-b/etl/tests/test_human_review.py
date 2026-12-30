import json

from etl.procesamiento.human_review import (
    identity_lot,
    procurement_lot,
    review_tool_html,
    stratified_precision,
    wilson,
)


def test_tool_embeds_both_lots_without_verdicts_and_escapes_script():
    lots = [
        identity_lot([{"expediente": "1", "razon_social": "A </script>"}], seed="s", population=10),
        procurement_lot([{"ocid": "o1", "descripcion": "x"}], seed="s", population=5),
    ]
    html = review_tool_html(lots)
    data = json.loads(html.split("const LOTS=", 1)[1].split("\n", 1)[0])
    assert [lot["id"] for lot in data] == ["identidad", "contratacion"]
    assert "</script" not in html.split("const LOTS=", 1)[1].split("\n", 1)[0]
    assert "auto.hidden=!n.veredicto" in html  # la clasificación se ve después del veredicto


def test_stratified_precision_weights_disjoint_strata_and_skips_undetermined():
    rows = [
        {"estrato": "grupo:A", "tamano_del_estrato": "900", "v": v} for v in ["si"] * 9 + ["no"]
    ]
    rows += [{"estrato": "grupo:B", "tamano_del_estrato": "100", "v": v} for v in ["no"] * 10]
    rows += [{"estrato": "grupo:B", "tamano_del_estrato": "100", "v": "no_determinable"}]
    rows += [{"estrato": "bandera:x", "tamano_del_estrato": "50", "v": "si"}]
    result = stratified_precision(rows, "v", {"si"}, {"si", "no"}, "grupo:")
    assert result["estimacion"] == 0.81  # 0,9·0,9 + 0,1·0
    assert result["poblacion_cubierta"] == 1000 and result["revisados"] == 20
    assert result["ic95"][0] < 0.81 < result["ic95"][1]
    assert wilson(0, 0) is None and wilson(10, 10)[1] < 1.0
