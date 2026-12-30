from etl.procesamiento.technology_adoption import evidences, merge


def test_levels_depend_on_the_verb_before_the_term():
    offered = evidences("Ofrecemos soluciones de inteligencia artificial para bancos", "u1")
    used = evidences("Para atenderte mejor utilizamos un chatbot en nuestra web", "u2")
    mention = evidences("La inteligencia artificial cambiará el comercio", "u3")
    assert offered[0]["nivel"] == "ofrece" and used[0]["nivel"] == "declara_usar"
    assert mention[0]["nivel"] == "menciona" and mention[0]["confianza"] == "baja"
    merged = merge(mention + offered, offers_by_activity=True)
    assert merged == [offered[0] | {"confianza": "alta"}]
