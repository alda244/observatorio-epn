"""Pruebas del prototipo con embeddings deterministas (sin descargar modelos).

Los datos de prueba son 9 filas reales del piloto (``tests/datos/empresas.csv``)
y el catálogo CIIU oficial.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rag.cliente_b import ClienteBArchivo
from rag.config import RAIZ_REPO, Config
from rag.indice import EmbedderHash, fragmentar
from rag.ingesta import (
    Documento,
    cargar_catalogo_ciiu,
    ficha_identificacion,
    leer_documento_markdown,
    normalizar,
)
from rag.motor import SIN_DATO, Motor
from rag.pipeline import ingerir

DATOS = Path(__file__).parent / "datos"
CIIU = RAIZ_REPO / "etl/datos/crudo/2025/bi_ciiu.csv"


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    docs = tmp_path / "documentos"
    docs.mkdir()
    (docs / "reporte-demo.md").write_text(
        "---\ntitulo: Reporte de prueba del Observatorio\nfuente_url: https://observatorio.epn.edu.ec/demo\n"
        "fuente_tipo: reporte_observatorio\nfecha: 2026-11-09\n---\n"
        "Documento sintético de prueba: la adopción de computación en la nube en empresas medianas.",
        encoding="utf-8",
    )
    return Config(
        fuente_empresas=DATOS / "empresas.csv",
        fichas=tmp_path / "sin_fichas.csv",  # las fichas se prueban en test_cliente_b.py
        catalogo_ciiu=CIIU,
        documentos=docs,
        indice=tmp_path / "indice",
        trazas=tmp_path / "trazas.jsonl",
        modelo_embeddings="hash-512",
        umbral_similitud=0.05,
        umbral_fuerte=0.95,
    )


def test_normalizar_quita_control_y_espacios():
    assert normalizar("a\u0000  b\n\n\n\nc") == "a b\n\nc"


def test_ficha_no_contiene_cifras():
    """Salvaguarda: las cifras nunca entran al texto indexado."""
    ciiu = cargar_catalogo_ciiu(CIIU)
    tuti = ClienteBArchivo(DATOS / "empresas.csv").empresa("721037")
    doc = ficha_identificacion(tuti, ciiu)
    assert "TIENDAS TUTI" in doc.texto
    assert "1008" not in doc.texto.replace(".", "") and "empleados" not in doc.texto.lower()
    assert doc.origen == "derivado" and doc.fuente_tipo == "scvs_ranking"


def test_fragmentar_con_solape():
    doc = Documento("d", "t", " ".join(f"p{i}" for i in range(100)), "u", "x", "2026-01-01")
    frs = fragmentar(doc, palabras=40, solape=10)
    assert [len(f.texto.split()) for f in frs] == [40, 40, 40]
    assert frs[1].texto.split()[0] == "p30"
    assert all(f.sha256_doc == doc.sha256 for f in frs)


def test_documento_markdown_exige_metadatos(tmp_path: Path):
    p = tmp_path / "x.md"
    p.write_text("---\ntitulo: X\n---\ntexto", encoding="utf-8")
    with pytest.raises(ValueError, match="faltan metadatos"):
        leer_documento_markdown(p)


def test_ingesta_idempotente(cfg: Config):
    r1 = ingerir(cfg)
    assert (r1.documentos_fuente, r1.nuevos, r1.fragmentos_totales) == (10, 10, 10)
    r2 = ingerir(cfg)
    assert (r2.nuevos, r2.actualizados, r2.sin_cambios, r2.fragmentos_indexados) == (0, 0, 10, 0)
    # Un documento que cambia se reindexa; uno que desaparece se elimina.
    md = cfg.documentos / "reporte-demo.md"
    md.write_text(md.read_text(encoding="utf-8") + " Texto agregado.", encoding="utf-8")
    assert ingerir(cfg).actualizados == 1
    md.unlink()
    r4 = ingerir(cfg)
    assert (r4.eliminados, r4.fragmentos_totales) == (1, 9)
    assert len((cfg.indice / "corridas.jsonl").read_text(encoding="utf-8").splitlines()) == 4


def test_consulta_por_nombre_cita_y_traza(cfg: Config):
    ingerir(cfg)
    r = Motor(cfg, embedder=EmbedderHash(512)).responder("¿A qué se dedica Telconet?")
    assert r.modo == "extractivo"
    assert r.citas[0]["titulo"] == "TELCONET S.A."
    assert "[1]" in r.respuesta
    traza = json.loads(cfg.trazas.read_text(encoding="utf-8").splitlines()[-1])
    assert traza["traza_id"] == r.traza_id and traza["recuperados"][0]["frag_id"] == "empresa:72951#0"


def test_cifras_desde_b_con_alerta_de_empleados(cfg: Config):
    ingerir(cfg)
    r = Motor(cfg, embedder=EmbedderHash(512)).responder("¿Cuánto vendió Tiendas Tuti y cuántos empleados tiene?")
    tuti = next(c for c in r.cifras if c["expediente"] == "721037")
    assert tuti["empleados_declarados"] == 8 and tuti["fuente"].startswith("API de B")
    assert any("inconsistente" in a for a in r.advertencias)


def test_cifra_cita_la_scvs_y_no_la_ficha(cfg: Config, monkeypatch: pytest.MonkeyPatch):
    """H29: la cifra lleva su propia cita al ranking, numerada después de los fragmentos."""
    from rag.motor import contexto_llm

    ingerir(cfg)
    cfg_llm = Config(**{**cfg.__dict__, "llm_base_url": "http://llm.invalido", "llm_modelo": "m"})
    motor = Motor(cfg_llm, embedder=EmbedderHash(512))
    pregunta = "¿Cuánto vendió Tiendas Tuti?"
    contextos = []

    def llm(preg, resultados, cifras):
        contextos.append(contexto_llm(resultados, cifras))
        n = next(c["n"] for c in cifras if c["expediente"] == "721037")
        return f"Tiendas Tuti vendió USD 1.008.144.377,94 en 2025 [{n}].", {}

    monkeypatch.setattr(motor, "_llm", llm)
    r = motor.responder(pregunta)
    assert r.modo == "llm"  # citar una cifra, más allá de los fragmentos, es válido
    assert [c["n"] for c in r.citas] == list(range(1, len(r.citas) + 1))
    tuti = next(c for c in r.cifras if c["expediente"] == "721037")
    cita = r.citas[tuti["n"] - 1]
    assert (cita["fuente_tipo"], cita["frag_id"], cita["origen"]) == ("scvs_ranking", "scvs:721037:2025", "literal")
    assert cita["fuente_url"].startswith("https://appscvsmovil.supercias.gob.ec/")
    assert r.citas[tuti["n_ficha"] - 1]["frag_id"].startswith("empresa:721037")
    assert f"[{tuti['n']}] {tuti['nombre']}: ventas 2025 USD" in contextos[0][-1]
    # Un número que no existe sigue descartándose, y la extractiva cita la cifra aparte.
    monkeypatch.setattr(motor, "_llm", lambda *a: (f"Vendió mucho [{len(r.citas) + 1}].", {}))
    extractiva = motor.responder(pregunta)
    assert extractiva.modo == "extractivo"
    assert f"Ventas 2025: USD 1.008.144.377,94 [{tuti['n']}]" in extractiva.respuesta


def test_ragas_reconstruye_el_contexto_del_llm(cfg: Config):
    """El juez recibe el mismo contexto que el LLM, con las cifras y sus números de cita."""
    from rag.motor import contexto_llm
    from rag.ragas_llm import _contexto

    ingerir(cfg)
    motor = Motor(cfg, embedder=EmbedderHash(512))
    pregunta = "¿Cuánto vendió Tiendas Tuti?"
    resultados = motor.recuperar(pregunta)
    cifras, _, _ = motor._cifras(pregunta, resultados)
    assert cifras and _contexto(motor, pregunta) == contexto_llm(resultados, cifras)


@pytest.mark.parametrize(("pregunta", "pide"), [
    ("¿Quién vende vehículos?", False), ("Empresas que venden medicinas", False),
    ("¿Cuánto vende Pronaca?", True), ("¿Quién vendió más?", True), ("Ventas de Otecel", True),
    ("¿Cuántos empleados tiene El Rosado?", True),
])
def test_vender_como_actividad_no_pide_cifras(pregunta: str, pide: bool):
    """H52: "quién vende X" pregunta por la actividad, no por las ventas."""
    from rag.motor import RE_CIFRAS

    assert bool(RE_CIFRAS.search(pregunta)) is pide


def test_configuracion_del_llm_elegido(monkeypatch: pytest.MonkeyPatch):
    """ADR 0009: sin temperatura por defecto y con la clave de la variable indicada."""
    for v in ("RAG_LLM_TEMPERATURA", "RAG_LLM_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("RAG_LLM_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("RAG_LLM_MODELO", "gpt-6-luna")
    monkeypatch.setenv("RAG_LLM_CLAVE_ENV", "OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "clave-de-prueba")
    c = Config()
    assert (c.llm_activo, c.llm_temperatura, c.llm_api_key) == (True, None, "clave-de-prueba")
    assert not c.sin_llm().llm_activo and c.sin_llm().llm_api_key == ""


def test_filtro_implicito_por_ciudad(cfg: Config):
    ingerir(cfg)
    r = Motor(cfg, embedder=EmbedderHash(512)).responder("empresas de tecnología en Ambato")
    assert r.citas and all(c["frag_id"] in {"empresa:37947#0", "empresa:309569#0"} for c in r.citas)


def test_rechazo_sin_respaldo(cfg: Config):
    ingerir(cfg)
    r = Motor(cfg, embedder=EmbedderHash(512)).responder("zzzz qqqq")
    assert r.modo == "rechazo" and r.respuesta == SIN_DATO and not r.citas


def test_llm_sin_citas_se_descarta(cfg: Config, monkeypatch: pytest.MonkeyPatch):
    ingerir(cfg)
    cfg_llm = Config(**{**cfg.__dict__, "llm_base_url": "http://llm.invalido", "llm_modelo": "m"})
    motor = Motor(cfg_llm, embedder=EmbedderHash(512))
    monkeypatch.setattr(motor, "_llm", lambda *a: ("Telconet es una empresa enorme.", {}))
    r = motor.responder("¿Qué hace Telconet?")
    assert r.modo == "extractivo" and any("sin citas" in a for a in r.advertencias)
    monkeypatch.setattr(motor, "_llm", lambda *a: ("Telconet ofrece telecomunicaciones [1].", {"prompt_tokens": 900, "completion_tokens": 40}))
    r = motor.responder("¿Qué hace Telconet?")
    assert (r.modo, r.tokens_entrada, r.tokens_salida) == ("llm", 900, 40)


def test_llm_texto_tras_rechazo_se_descarta(cfg: Config, monkeypatch: pytest.MonkeyPatch):
    """H39: si el LLM empieza con la frase de rechazo, el resto no llega al usuario."""
    ingerir(cfg)
    cfg_llm = Config(**{**cfg.__dict__, "llm_base_url": "http://llm.invalido", "llm_modelo": "m"})
    motor = Motor(cfg_llm, embedder=EmbedderHash(512))
    monkeypatch.setattr(motor, "_llm", lambda *a: (SIN_DATO + "\n\nLo único relacionado es una dieta [1].", {}))
    r = motor.responder("¿Qué hace Telconet?")
    assert r.respuesta == SIN_DATO
    assert "texto del LLM posterior al rechazo descartado" in r.advertencias


def test_campo_sin_respaldo_se_rechaza(cfg: Config):
    """Si se pide la misión o el teléfono y ninguna fuente los tiene, no se responde con la ficha."""
    ingerir(cfg)
    motor = Motor(cfg, embedder=EmbedderHash(512))
    for pregunta in ("¿Cuál es la misión de Telconet?", "¿Cuál es el teléfono de Telconet?"):
        r = motor.responder(pregunta)
        assert r.modo == "rechazo" and r.respuesta == SIN_DATO
        assert "ninguna fuente" in r.advertencias[0]


def test_campo_con_respaldo_se_responde(cfg: Config):
    (cfg.documentos / "telconet-mision.md").write_text(
        "---\ntitulo: TELCONET S.A.\nfuente_url: https://www.telconet.net/nosotros\n"
        "fuente_tipo: web_oficial\nfecha: 2026-11-18\nexpediente: 72951\n---\n"
        "Misión de Telconet: conectar al Ecuador con servicios de telecomunicaciones.",
        encoding="utf-8",
    )
    ingerir(cfg)
    r = Motor(cfg, embedder=EmbedderHash(512)).responder("¿Cuál es la misión de Telconet?")
    assert r.modo == "extractivo"
    assert any(c["fuente_url"] == "https://www.telconet.net/nosotros" for c in r.citas)


def test_lugar_filtrado_sale_de_la_consulta_lexica(cfg: Config):
    """H14: el lugar que ya es filtro no debe dominar BM25; si es lo único, queda la pregunta."""
    ingerir(cfg)
    motor = Motor(cfg, embedder=EmbedderHash(512))
    assert motor.filtros_implicitos("Supermercados en Quito") == {"ciudad": "QUITO"}
    assert motor.sin_lugar("Supermercados en Quito") == "supermercados"
    assert motor.sin_lugar("empresas en Quito") == "empresas en Quito"
    assert motor.sin_lugar("¿Qué hace Telconet?") == "¿Qué hace Telconet?"


def test_lugar_filtrado_sigue_contando_como_apoyo_lexico(cfg: Config):
    """P37: sin el lugar en BM25, la ficha en ese lugar sigue respaldando la respuesta."""
    ingerir(cfg)
    r = Motor(cfg, embedder=EmbedderHash(512)).responder("tecnología en Ambato")
    assert r.modo == "extractivo" and r.citas


def test_perfil_bajo_umbral_no_respalda(cfg: Config):
    """H16: un fragmento del Company Profile bajo umbral_perfil no basta para responder."""
    from rag.indice import Fragmento
    from rag.motor import Resultado

    ingerir(cfg)

    def res(fuente_tipo: str, coseno: float) -> Resultado:
        f = Fragmento("x#0", "x", 0, "X", "texto", "u", fuente_tipo, "2026-01-01", "literal", "h", {})
        return Resultado(f, coseno, 1.0, 0.1)

    # Sin umbral_perfil (por defecto), la ficha cuenta como cualquier fragmento.
    assert Motor(cfg, embedder=EmbedderHash(512))._coseno_respaldo(res("company_profile", 0.456)) == 0.456
    motor = Motor(Config(**{**cfg.__dict__, "umbral_perfil": 0.50}), embedder=EmbedderHash(512))
    assert motor._coseno_respaldo(res("company_profile", 0.456)) == 0.0
    assert motor._coseno_respaldo(res("company_profile", 0.55)) == 0.55
    assert motor._coseno_respaldo(res("scvs_ranking", 0.456)) == 0.456


def test_contexto_del_llm_lleva_el_domicilio_scvs(cfg: Config):
    """H49: el LLM recibe la ciudad de cada fragmento, aunque el texto no la diga."""
    from rag.motor import contexto_llm

    ingerir(cfg)
    motor = Motor(cfg, embedder=EmbedderHash(512))
    resultados = motor.recuperar("¿Qué hace Telconet?")
    bloque = contexto_llm(resultados, [])[0]
    assert bloque.startswith("[1] TELCONET S.A. (domicilio SCVS: Guayaquil, Guayas)")
