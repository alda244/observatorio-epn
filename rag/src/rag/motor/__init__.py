"""Motor RAG: recuperación híbrida, salvaguardas, generación con cita y traza.

Flujo de ``Motor.responder``:

1. Recuperación densa (coseno sobre embeddings), léxica (BM25 sobre el texto)
   y por nombre (BM25 sobre la razón social), fusionadas con *Reciprocal Rank
   Fusion*. Filtros por metadatos: explícitos o implícitos (una ciudad o
   provincia del corpus mencionada en la pregunta).
2. Salvaguardas de respaldo: se responde solo si el mejor coseno supera
   ``umbral_fuerte``, o si supera ``umbral_similitud`` y además algún
   término de la pregunta aparece en los fragmentos recuperados. Además, si
   la pregunta pide un campo concreto (misión, contacto, directivos,
   certificaciones...) y ningún fragmento lo contiene, tampoco se responde.
   En ambos casos la respuesta es "no hay dato publicado".
3. Generación: con LLM configurado, se le entrega solo el contexto numerado y
   se exige citar ``[n]``; si la respuesta no cita o cita fuera de rango, se
   descarta y se usa la respuesta extractiva. Sin LLM, la respuesta es
   extractiva (lista de fichas con su cita).
4. Cifras: se toman de la API de B (nunca del texto indexado) y llevan su
   propia cita al ranking de la SCVS, numerada después de los fragmentos (H29),
   con la advertencia de calidad del dato de empleados cuando corresponde.
5. Traza: cada respuesta se registra en ``asistente.traza`` (pgvector) o en
   ``trazas.jsonl`` (archivos), con los tokens del LLM cuando los hay.
"""

from __future__ import annotations

import json
import math
import re
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

import numpy as np

from rag.cliente_b import ANIO_RANKING, ClienteB, crear_cliente_b
from rag.config import Config
from rag.indice import Embedder, Fragmento, crear_almacen, crear_embedder
from rag.motor import datos

REINTENTOS_LLM = 3
ESPERA_LLM = 5.0  # segundos antes del primer reintento; se duplica en cada uno
SIN_DATO = "No hay dato publicado en las fuentes del Observatorio para responder esa pregunta."
# "Vender" solo pide una cifra en pasado o con "cuánto": "¿quién vende vehículos?"
# pregunta por la actividad (H52).
RE_CIFRAS = re.compile(r"vendi[oó]|vendieron|cu[aá]nt[oa]s?\b.*\bvend|\bventas\b|factur|ingres|utilidad|ganan"
                       r"|patrimonio|activo|emplead|trabajador", re.I)
RE_EMPLEADOS = re.compile(r"emplead|trabajador|personal", re.I)
# Campos que la pregunta puede pedir y las señales que debe tener el texto recuperado.
CAMPOS = {
    "misión, visión o valores": (r"\bmisi[oó]n|\bvisi[oó]n|\bvalores corporativos", r"\bmisi[oó]n\b|\bvisi[oó]n\b|\bvalores\b"),
    "historia": (r"\bhistoria\b|\bfundad|\bcu[aá]ndo se cre", r"\bhistoria\b|\bfundad|\bfundaci[oó]n\b"),
    "directivos": (r"\bgerente|\bpresidente|\bdirector|\brepresentante legal|\bdue[ñn]o", r"\bgerente|\bpresidente|\bdirector\b"),
    "contacto": (r"tel[eé]fono|\bcorreo|e-?mail|\bcontacto|whatsapp|p[aá]gina web|sitio web", r"\btel[eé]fono|\bcorreo|@|https?://(?!appscvsmovil)"),
    "certificaciones o premios": (r"certific|\bpremio|\biso\b|reconocimiento", r"\bcertific|\bpremio|\biso\b|\breconocimiento"),
    "productos y servicios": (r"\bproductos\b|\bcat[aá]logo|\bprecio", r"producto|cat[aá]logo|servicio"),
}
STOP = set(
    "a al de del el la las los lo un una unos unas y o en por para con sin que qué cual cuál "
    "cuales cuáles es son hay se su sus como cómo donde dónde quien quién quienes me mi "
    "empresa empresas compañía compañías".split()
)


# Partes de la razón social que no identifican a la empresa.
SIGLAS_SOCIETARIAS = set(
    "sa cia ltda cl ca sas sociedad anonima anónima compania compañía corporacion corporación "
    "ecuador del grupo industrial comercial".split()
)


def _sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def palabras(texto: str) -> list[str]:
    """Palabras con contenido, en minúsculas y sin tildes. Sin lematizar: la
    lematización (Snowball) une "publicidad" con "publicación" y empeoró siete
    preguntas de referencia (H48)."""
    return [p for p in re.findall(r"\w+", _sin_tildes(texto.lower())) if p not in STOP and len(p) > 1]


tokens = palabras  # términos de BM25


class BM25:
    def __init__(self, textos: list[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(t)) for t in textos]
        self.largos = np.array([sum(d.values()) for d in self.docs], dtype=np.float32)
        self.prom = float(self.largos.mean()) if len(self.docs) else 0.0
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def puntuar(self, consulta: str) -> np.ndarray:
        q = tokens(consulta)
        s = np.zeros(len(self.docs), dtype=np.float32)
        for i, d in enumerate(self.docs):
            norm = self.k1 * (1 - self.b + self.b * self.largos[i] / (self.prom or 1))
            for t in q:
                tf = d.get(t)
                if tf:
                    s[i] += self.idf[t] * tf * (self.k1 + 1) / (tf + norm)
        return s


@dataclass
class Resultado:
    fragmento: Fragmento
    coseno: float
    bm25: float
    rrf: float


@dataclass
class Respuesta:
    traza_id: str
    pregunta: str
    respuesta: str
    modo: str  # llm | extractivo | datos | rechazo
    citas: list[dict] = field(default_factory=list)
    cifras: list[dict] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)
    latencia_ms: int = 0
    tokens_entrada: int | None = None
    tokens_salida: int | None = None
    # Interpretación de una consulta de datos (conteo o serie), para la traza y la evaluación.
    consulta: dict = field(default_factory=dict)


def _empresa_nombrada(pregunta: str, resultados: list[Resultado]) -> str | None:
    """Expediente de la primera empresa recuperada si la pregunta la nombra."""
    if not resultados:
        return None
    primera = resultados[0].fragmento
    exp = primera.metadatos.get("expediente")
    nombre = set(palabras(primera.titulo)) - SIGLAS_SOCIETARIAS
    return exp if exp and nombre & set(palabras(pregunta)) else None


def _resumen(texto: str, largo: int = 160) -> str:
    """Una línea para la respuesta extractiva: la actividad CIIU en las fichas de
    identificación; el lema o la descripción en las del Company Profile."""
    lineas = texto.splitlines()
    for prefijo in ("Actividad principal", "Lema:", "Descripción:", "Productos y servicios:"):
        ln = next((x for x in lineas if x.startswith(prefijo)), "")
        if ln:
            t = ln.split(": ", 1)[-1].rstrip(".…")
            break
    else:
        t = " ".join(lineas[1:] or lineas)
    if len(t) > largo:
        t = t[:largo].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t


def encabezado(f: Fragmento) -> str:
    """Título del fragmento en el contexto del LLM, con el domicilio registrado en la SCVS.

    H49: la ficha de Favorita dice "supermercados" pero su dirección es "vía
    Cotogchoa"; sin el domicilio, el LLM no puede afirmar que está en Quito.
    """
    lugar = [str(f.metadatos.get(k, "")).title() for k in ("ciudad", "provincia") if f.metadatos.get(k)]
    lugar = list(dict.fromkeys(lugar))
    return f"{f.titulo} (domicilio SCVS: {', '.join(lugar)})" if lugar else f.titulo


def contexto_llm(resultados: list[Resultado], cifras: list[dict]) -> list[str]:
    """Bloques numerados que recibe el LLM: un fragmento por cita y, si hay, las cifras de B."""
    bloques = [f"[{n}] {encabezado(r.fragmento)}\n{r.fragmento.texto}" for n, r in enumerate(resultados, 1)]
    if cifras:
        bloques.append("Cifras oficiales de la SCVS (cada cifra se cita con el número de su línea):\n" + "\n".join(
            f"[{c['n']}] {c['nombre']}: ventas {c['anio']} {_usd(c['ventas_2025'])}"
            + (f", empleados declarados {c['empleados_declarados']}" if "empleados_declarados" in c else "")
            for c in cifras
        ))
    return bloques


def _usd(v: float) -> str:
    return f"USD {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


class Motor:
    def __init__(self, cfg: Config, embedder: Embedder | None = None, cliente_b: ClienteB | None = None) -> None:
        self.cfg = cfg
        self.almacen = crear_almacen(cfg)
        frag, vec = self.almacen.todo()
        if not frag:
            raise RuntimeError("El índice está vacío; ejecute primero la ingesta.")
        # Orden fijo para que los empates se resuelvan igual en cualquier almacén.
        orden = sorted(range(len(frag)), key=lambda i: (frag[i].doc_id, frag[i].orden))
        self.frag, self.vec = [frag[i] for i in orden], vec[orden]
        self.embedder = embedder or crear_embedder(cfg.modelo_embeddings)
        self.bm25 = BM25([f"{f.titulo} {f.texto}" for f in self.frag])
        self.bm25_nombre = BM25([f.titulo for f in self.frag])
        self.cliente_b = cliente_b or crear_cliente_b(cfg)
        self.lugares = self._lugares()

    def _lugares(self) -> dict[str, tuple[str, str]]:
        """Nombre normalizado de ciudad/provincia -> (clave de metadato, valor)."""
        out: dict[str, tuple[str, str]] = {}
        for clave in ("provincia", "ciudad"):  # ciudad sobrescribe si coincide
            for f in self.frag:
                v = str(f.metadatos.get(clave, "")).strip()
                if len(v) > 3 and "(" not in v:
                    out[" ".join(palabras(v))] = (clave, v)
        return out

    def _lugar_en(self, pregunta: str) -> tuple[str, str, str] | None:
        """(nombre normalizado, clave, valor) del lugar más largo que nombra la pregunta."""
        q = " " + " ".join(palabras(pregunta)) + " "
        hallados = [(n, cv) for n, cv in self.lugares.items() if n and f" {n} " in q]
        if not hallados:
            return None
        n, (clave, valor) = max(hallados, key=lambda x: len(x[0]))
        return n, clave, valor

    def filtros_implicitos(self, pregunta: str) -> dict:
        lugar = self._lugar_en(pregunta)
        return {lugar[1]: lugar[2]} if lugar else {}

    def sin_lugar(self, pregunta: str) -> str:
        """La pregunta sin el lugar que ya se aplicó como filtro (H14).

        "Quito" aparece en todas las fichas de Quito: si queda en la consulta,
        domina BM25 y entierra el término que distingue ("supermercados").
        Si la pregunta es solo el lugar ("empresas en Quito"), queda igual.
        """
        lugar = self._lugar_en(pregunta)
        if not lugar:
            return pregunta
        resto = " " + " ".join(palabras(pregunta)) + " "
        resto = resto.replace(f" {lugar[0]} ", " ").strip()
        return resto or pregunta

    # ------------------------------------------------------------ recuperar
    def recuperar(self, pregunta: str, k: int | None = None, filtros: dict | None = None,
                  consulta_lexica: str | None = None) -> list[Resultado]:
        """``consulta_lexica`` reemplaza a la pregunta en el orden de BM25 (la pregunta sin el
        lugar filtrado). ``Resultado.bm25`` sigue siendo el puntaje de la pregunta completa:
        que la ficha esté en el lugar pedido es coincidencia léxica válida para el respaldo."""
        k = k or self.cfg.top_k
        mask = np.ones(len(self.frag), dtype=bool)
        for clave, valor in (filtros or {}).items():
            v = _sin_tildes(str(valor).upper())
            mask &= np.array([_sin_tildes(str(f.metadatos.get(clave, "")).upper()) == v for f in self.frag])
        if not mask.any():
            return []
        q = self.embedder.codificar([pregunta])[0]
        cos = self.vec @ q
        lex_completa = self.bm25.puntuar(pregunta)
        lex = self.bm25.puntuar(consulta_lexica) if consulta_lexica else lex_completa
        nom = self.bm25_nombre.puntuar(consulta_lexica or pregunta)
        idx = np.flatnonzero(mask)
        rrf: dict[int, float] = {}
        for puntaje, exigir_positivo in ((cos, False), (lex, True), (nom, True)):
            for rango, i in enumerate(idx[np.argsort(-puntaje[idx], kind="stable")][:50]):
                if exigir_positivo and puntaje[i] <= 0:
                    break
                rrf[int(i)] = rrf.get(int(i), 0) + 1 / (60 + rango)
        mejores = sorted(rrf, key=rrf.get, reverse=True)[:k]
        return [Resultado(self.frag[i], float(cos[i]), float(lex_completa[i]), rrf[i]) for i in mejores]

    # ------------------------------------------------------------ responder
    def responder(self, pregunta: str, filtros: dict | None = None) -> Respuesta:
        t0 = time.perf_counter()
        traza_id = uuid.uuid4().hex[:12]
        if datos.es_conteo(pregunta):
            return self._conteo(pregunta, traza_id, t0)
        consulta_lexica = None
        if filtros is None:
            implicitos = self.filtros_implicitos(pregunta)
            if implicitos and self.recuperar(pregunta, k=1, filtros=implicitos):
                filtros = implicitos
                consulta_lexica = self.sin_lugar(pregunta)
        resultados = self.recuperar(pregunta, filtros=filtros, consulta_lexica=consulta_lexica)
        if datos.es_serie(pregunta) and (exp := _empresa_nombrada(pregunta, resultados)):
            return self._serie(pregunta, exp, resultados, traza_id, t0)
        mejor = max((self._coseno_respaldo(r) for r in resultados), default=0.0)
        apoyo_lexico = any(r.bm25 > 0 for r in resultados)
        respaldada = mejor >= self.cfg.umbral_fuerte or (mejor >= self.cfg.umbral_similitud and apoyo_lexico)

        campo = self._campo_sin_respaldo(pregunta, resultados)
        if not resultados or not respaldada or campo:
            motivo = (f"la pregunta pide {campo} y ninguna fuente recuperada lo contiene" if campo and respaldada
                      else f"sin respaldo: coseno máximo {mejor:.2f} (fuerte ≥ {self.cfg.umbral_fuerte:.2f}), "
                      f"coincidencia léxica: {'sí' if apoyo_lexico else 'no'}")
            r = Respuesta(traza_id, pregunta, SIN_DATO, "rechazo", advertencias=[motivo])
            return self._cerrar(r, resultados, t0, filtros)

        citas = [
            {
                "n": n,
                "titulo": r.fragmento.titulo,
                "fuente_url": r.fragmento.fuente_url,
                "fuente_tipo": r.fragmento.fuente_tipo,
                "fecha": r.fragmento.fecha,
                "origen": r.fragmento.origen,
                "frag_id": r.fragmento.frag_id,
            }
            for n, r in enumerate(resultados, 1)
        ]
        cifras, citas_cifras, advertencias = self._cifras(pregunta, resultados)
        citas += citas_cifras

        modo, texto = "extractivo", self._extractiva(resultados, cifras)
        uso: dict = {}
        if self.cfg.llm_activo:
            try:
                generado, uso = self._llm(pregunta, resultados, cifras)
                if generado.strip() != SIN_DATO and generado.strip().startswith(SIN_DATO.rstrip(".")):
                    # H39: tras la frase de rechazo, el modelo puede seguir con el texto
                    # que acaba de declarar insuficiente. Solo queda la frase.
                    generado = SIN_DATO
                    advertencias.append("texto del LLM posterior al rechazo descartado")
                if self._citas_validas(generado, len(citas)):
                    modo, texto = "llm", generado
                else:
                    advertencias.append("respuesta del LLM descartada: sin citas válidas")
            except Exception as e:  # noqa: BLE001 - se degrada a extractivo
                codigo = f" {e.code}" if isinstance(e, urllib.error.HTTPError) else ""
                advertencias.append(f"LLM no disponible: {type(e).__name__}{codigo}")

        r = Respuesta(traza_id, pregunta, texto, modo, citas, cifras, advertencias,
                      tokens_entrada=uso.get("prompt_tokens"), tokens_salida=uso.get("completion_tokens"))
        return self._cerrar(r, resultados, t0, filtros)

    def _coseno_respaldo(self, r: Resultado) -> float:
        """Coseno con el que el fragmento cuenta para el respaldo.

        Los fragmentos del Company Profile son texto publicitario que roza temas
        ajenos al Observatorio (H16: la ficha de Farcomed y "bajar de peso", con
        coseno 0,456). Bajo ``umbral_perfil`` no cuentan para el respaldo, aunque
        sigan en el contexto si otra fuente respalda la respuesta.
        """
        umbral = self.cfg.umbral_perfil
        if umbral is not None and r.fragmento.fuente_tipo == "company_profile" and r.coseno < umbral:
            return 0.0
        return r.coseno

    @staticmethod
    def _campo_sin_respaldo(pregunta: str, resultados: list[Resultado]) -> str | None:
        """Nombre del campo pedido que no aparece en ningún fragmento recuperado.

        Si la pregunta nombra a la primera empresa recuperada ("¿cuál es el
        teléfono de Saludsa?"), el campo se busca solo en los fragmentos de esa
        empresa: el teléfono de otra no la respalda.
        """
        if not resultados:
            return None
        exp = _empresa_nombrada(pregunta, resultados)
        if exp:
            resultados = [r for r in resultados if r.fragmento.metadatos.get("expediente") == exp]
        texto = " ".join(r.fragmento.texto for r in resultados)
        for campo, (pide, evidencia) in CAMPOS.items():
            if re.search(pide, pregunta, re.I) and not re.search(evidencia, texto, re.I):
                return campo
        return None

    def _cifras(self, pregunta: str, resultados: list[Resultado]) -> tuple[list[dict], list[dict], list[str]]:
        """Cifras de las empresas recuperadas, su cita al ranking de la SCVS y las advertencias.

        ``n`` es el número de la cita de la cifra, que sigue a los fragmentos, y
        ``n_ficha`` el del fragmento de la empresa. Así una cifra nunca queda
        citada con la web de la empresa (H29).
        """
        if not RE_CIFRAS.search(pregunta):
            return [], [], []
        cifras, citas, adv = [], [], []
        pide_empleados = bool(RE_EMPLEADOS.search(pregunta))
        vistos = set()
        for n_ficha, r in enumerate(resultados, 1):
            exp = r.fragmento.metadatos.get("expediente")
            if not exp or exp in vistos:
                continue
            vistos.add(exp)
            e = self.cliente_b.empresa(exp)
            if not e:
                continue
            n = len(resultados) + len(cifras) + 1
            anio = e.get("anio") or ANIO_RANKING
            c = {"n": n, "n_ficha": n_ficha, "expediente": exp, "nombre": e["nombre"], "anio": anio,
                 "ventas_2025": e["ventas"], "fuente": f"API de B (ranking SCVS {anio})",
                 "fecha_corte": e["fecha_corte"]}
            if pide_empleados:
                c["empleados_declarados"] = int(e["empleados"])
                if e.get("alerta_empleados"):
                    adv.append(
                        f"{e['nombre']}: declara {int(e['empleados'])} empleados con ventas de "
                        f"{_usd(e['ventas'])}; el dato de empleados de la SCVS es inconsistente en este caso."
                    )
            cifras.append(c)
            citas.append({"n": n, "titulo": f"Ranking de compañías SCVS {anio}: {e['nombre']}",
                          "fuente_url": e["fuente_url"], "fuente_tipo": "scvs_ranking",
                          "fecha": e["fecha_corte"], "origen": "literal", "frag_id": f"scvs:{exp}:{anio}"})
        return cifras, citas, adv

    def _extractiva(self, resultados: list[Resultado], cifras: list[dict]) -> str:
        por_ficha = {c["n_ficha"]: c for c in cifras}
        lineas = ["Según las fuentes del Observatorio:"]
        for n, r in enumerate(resultados, 1):
            act = _resumen(r.fragmento.texto)
            ubic = r.fragmento.metadatos.get("ciudad", "")
            linea = f"- {r.fragmento.titulo}: {act}" + (f" ({ubic.title()})" if ubic else "") + f" [{n}]"
            if c := por_ficha.get(n):
                linea += f". Ventas {c['anio']}: {_usd(c['ventas_2025'])}"
                if "empleados_declarados" in c:
                    linea += f"; empleados declarados: {c['empleados_declarados']}"
                linea += f" [{c['n']}]"
            lineas.append(linea)
        return "\n".join(lineas)

    def _llm(self, pregunta: str, resultados: list[Resultado], cifras: list[dict]) -> tuple[str, dict]:
        """Devuelve el texto generado y el uso de tokens que informa el proveedor."""
        contexto = "\n\n".join(contexto_llm(resultados, cifras))
        sistema = (
            "Eres el asistente del Observatorio EPN. Responde en español, solo con la información del "
            "contexto. Cada afirmación lleva su cita [n]. Si el contexto no responde la pregunta, di "
            f"exactamente: \"{SIN_DATO}\". No inventes cifras."
        )
        pedido = {
            "model": self.cfg.llm_modelo,
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": f"Contexto:\n{contexto}\n\nPregunta: {pregunta}"},
            ],
        }
        # Algunos modelos de razonamiento solo aceptan la temperatura por defecto.
        if self.cfg.llm_temperatura is not None:
            pedido["temperature"] = self.cfg.llm_temperatura
        req = urllib.request.Request(
            self.cfg.llm_base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(pedido).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.cfg.llm_api_key}"},
        )
        # Reintento con espera ante el límite de solicitudes (429) o una caída temporal (5xx).
        for intento in range(REINTENTOS_LLM + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.cfg.llm_timeout) as resp:
                    datos = json.loads(resp.read())
                break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503) or intento == REINTENTOS_LLM:
                    raise
                espera = e.headers.get("Retry-After") if e.headers else None
                time.sleep(float(espera) if espera and espera.isdigit() else ESPERA_LLM * 2 ** intento)
        return datos["choices"][0]["message"]["content"].strip(), datos.get("usage") or {}

    @staticmethod
    def _citas_validas(texto: str, n: int) -> bool:
        if texto.strip() == SIN_DATO:
            return True
        citas = {int(x) for x in re.findall(r"\[(\d+)\]", texto)}
        return bool(citas) and all(1 <= c <= n for c in citas)

    def _rechazo_datos(self, pregunta: str, traza_id: str, t0: float, motivo: str, consulta: dict,
                       resultados: list[Resultado] | None = None) -> Respuesta:
        r = Respuesta(traza_id, pregunta, SIN_DATO, "rechazo", advertencias=[motivo], consulta=consulta)
        return self._cerrar(r, resultados or [], t0, consulta.get("filtros"))

    def _conteo(self, pregunta: str, traza_id: str, t0: float) -> Respuesta:
        """CU-08: cuántas empresas del universo cumplen los filtros de la pregunta."""
        filtros, partes = datos.interpretar_conteo(pregunta)
        consulta = {"tipo": "conteo", "filtros": filtros}
        if not hasattr(self.cliente_b, "contar"):
            return self._rechazo_datos(pregunta, traza_id, t0,
                                       "los conteos requieren la API de B (RAG_FUENTE_B=http)", consulta)
        ciudad = self.filtros_implicitos(pregunta).get("ciudad")
        if ciudad and "provincia" not in filtros:
            # El dato existe, pero la API cuenta por provincia: se dice y se orienta.
            prov = next((f.metadatos.get("provincia") for f in self.frag
                         if f.metadatos.get("ciudad") == ciudad and f.metadatos.get("provincia")), None)
            texto = ("El Observatorio cuenta las empresas por provincia, no por ciudad."
                     + (f" {datos.lugar(ciudad)} está en la provincia de {datos.lugar(prov)}: puede "
                        f"preguntar por {datos.lugar(prov)}." if prov else ""))
            r = Respuesta(traza_id, pregunta, texto, "rechazo", consulta=consulta,
                          advertencias=[f"la API de B cuenta por provincia, no por ciudad ({datos.lugar(ciudad)})"])
            return self._cerrar(r, [], t0, filtros)
        n = self.cliente_b.contar(**filtros)
        universo = self.cliente_b.contar()
        proc = self.cliente_b.procedencia_universo()
        desc = " ".join(["empresas", *partes])
        inicio = f"Hay {datos.miles(n)} {desc}" if n else f"No hay {desc}"
        texto = (
            f"{inicio} en el universo del Observatorio [1]. El universo son {datos.miles(universo)} "
            f"empresas de los grupos TEC, G, C, M y K del ranking SCVS {proc['anio']} [2]; "
            "no es el total de empresas del país."
        )
        citas = [
            {"n": 1, "titulo": "Conteo del Observatorio (API de datos abiertos)",
             "fuente_url": self.cliente_b.url_listado(**filtros), "fuente_tipo": "api_observatorio",
             "fecha": proc["fecha_corte"], "origen": "derivado", "frag_id": "api:empresas"},
            {"n": 2, "titulo": f"Ranking de compañías SCVS {proc['anio']}", "fuente_url": proc["fuente_url"],
             "fuente_tipo": "scvs_ranking", "fecha": proc["fecha_corte"], "origen": "literal",
             "frag_id": f"scvs:ranking_{proc['anio']}"},
        ]
        adv = [f"El tamaño de cada empresa es el del ejercicio {proc['anio']}."] if "tamano" in filtros else []
        r = Respuesta(traza_id, pregunta, texto, "datos", citas,
                      cifras=[{"conteo": n, "universo": universo, **filtros}], advertencias=adv,
                      consulta=consulta)
        return self._cerrar(r, [], t0, filtros)

    def _serie(self, pregunta: str, exp: str, resultados: list[Resultado], traza_id: str,
               t0: float) -> Respuesta:
        """CU-09: serie de una cifra de la empresa nombrada, un ejercicio por línea y por cita."""
        e = self.cliente_b.empresa(exp)
        serie = (e or {}).get("cifras")
        consulta: dict = {"tipo": "serie", "expediente": exp}
        if not serie:
            return self._rechazo_datos(pregunta, traza_id, t0,
                                       "las series requieren la API de B (RAG_FUENTE_B=http)", consulta, resultados)
        disponibles = [c["anio"] for c in serie]
        campo, nombre, monetaria, pedidos = datos.interpretar_serie(pregunta, disponibles)
        consulta.update(campo=campo, anios=pedidos)
        adv = []
        pedidos_texto = sorted({int(a) for a in datos.RE_ANIO.findall(pregunta)})
        fuera = [a for a in pedidos_texto if a not in disponibles]
        if fuera:
            adv.append(f"No hay cifras de {', '.join(map(str, fuera))}; la serie disponible va de "
                       f"{disponibles[0]} a {disponibles[-1]}.")
        if not pedidos:
            return self._rechazo_datos(pregunta, traza_id, t0, adv[0] if adv else "sin ejercicios", consulta,
                                       resultados)
        por_anio = {c["anio"]: c for c in serie}
        lineas = [f"{nombre} de {e['nombre']} según los rankings de la SCVS:"]
        citas, valores = [], []
        for n, anio in enumerate(pedidos, 1):
            c = por_anio[anio]
            v = c.get(campo)
            if v is None:
                lineas.append(f"- {anio}: sin cifra publicada [{n}]")
            else:
                lineas.append(f"- {anio}: {datos.usd(v) if monetaria else datos.miles(v)} [{n}]")
                valores.append((anio, v))
            proc = c.get("procedencia") or {}
            citas.append({"n": n, "titulo": f"Ranking de compañías SCVS {anio}",
                          "fuente_url": proc.get("fuente_url", ""), "fuente_tipo": "scvs_ranking",
                          "fecha": proc.get("fecha_corte", ""), "origen": "literal",
                          "frag_id": f"scvs:{exp}:{anio}"})
        huecos = [a for a in range(pedidos[0], pedidos[-1] + 1) if a not in por_anio]
        if huecos:
            lineas.append(f"Sin cifra publicada en el ranking: {', '.join(map(str, huecos))}.")
        if len(valores) >= 2 and valores[0][1] > 0:
            (a0, v0), (a1, v1) = valores[0], valores[-1]
            lineas.append(f"Variación {a0}–{a1}: {datos.porcentaje((v1 / v0 - 1) * 100)} "
                          "(calculada por el Observatorio a partir de las cifras citadas).")
        if campo == "empleados":
            dudosos = [str(a) for a in pedidos if por_anio[a].get("tiene_alerta")]
            if dudosos:
                adv.append(f"El dato de empleados de la SCVS es inconsistente en {', '.join(dudosos)}.")
        r = Respuesta(traza_id, pregunta, "\n".join(lineas), "datos", citas,
                      cifras=[{"anio": a, campo: v} for a, v in valores], advertencias=adv, consulta=consulta)
        return self._cerrar(r, resultados, t0, consulta)

    def _cerrar(self, r: Respuesta, resultados: list[Resultado], t0: float, filtros: dict | None) -> Respuesta:
        r.latencia_ms = int((time.perf_counter() - t0) * 1000)
        traza = {
            "traza_id": r.traza_id,
            "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "pregunta": r.pregunta,
            "filtros": filtros or {},
            "modelo_embeddings": self.cfg.modelo_embeddings,
            "modelo_llm": self.cfg.llm_modelo if self.cfg.llm_activo else None,
            "modo": r.modo,
            "recuperados": [
                {"frag_id": x.fragmento.frag_id, "coseno": round(x.coseno, 4), "bm25": round(x.bm25, 3),
                 "rrf": round(x.rrf, 5)}
                for x in resultados
            ],
            "advertencias": r.advertencias,
            "latencia_ms": r.latencia_ms,
            "tokens_entrada": r.tokens_entrada,
            "tokens_salida": r.tokens_salida,
            "respuesta": r.respuesta,
        }
        if hasattr(self.almacen, "registrar_traza"):
            self.almacen.registrar_traza(traza)
            return r
        self.cfg.trazas.parent.mkdir(parents=True, exist_ok=True)
        with self.cfg.trazas.open("a", encoding="utf-8") as f:
            f.write(json.dumps(traza, ensure_ascii=False) + "\n")
        return r


def a_dict(r: Respuesta) -> dict:
    return asdict(r)
