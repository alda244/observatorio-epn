"""Configuración del Componente A, leída de variables de entorno.

Toda decisión que cambia entre el prototipo y producción vive aquí, para que
cambiar de modelo o de proveedor sea cambiar una variable y no el código
(ADR 0004).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[3]


def cargar_env(ruta: Path = RAIZ_REPO / "rag/.env") -> None:
    """Carga ``clave=valor`` de ``rag/.env`` sin pisar variables ya definidas.

    El archivo está en ``.gitignore``: las claves de los proveedores nunca
    entran al repositorio. La plantilla es ``rag/.env.example``.
    """
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valor = valor.strip().strip('"').strip("'")
        if valor:
            os.environ.setdefault(clave.strip(), valor)


def _env(nombre: str, defecto: str) -> str:
    return os.environ.get(nombre, defecto)


@dataclass(frozen=True)
class Config:
    # Empresas para el cliente de archivo: piloto_500.csv, que generó la selección
    # del universo; coincide con el piloto de la base de B (500 empresas, ventas 2025).
    fuente_empresas: Path = field(
        default_factory=lambda: Path(
            _env("RAG_FUENTE_EMPRESAS", str(RAIZ_REPO / "etl/datos/universo/2025/piloto_500.csv"))
        )
    )
    # Fichas del Company Profile que publica B (las usa el cliente de archivo).
    fichas: Path = field(
        default_factory=lambda: Path(_env("RAG_FICHAS", str(RAIZ_REPO / "etl/seed/profiles.csv")))
    )
    # Cliente de B: "archivo" (archivos del repositorio, sin red; desarrollo y CI)
    # o "http" (API de B).
    fuente_b: str = field(default_factory=lambda: _env("RAG_FUENTE_B", "archivo"))
    api_b_url: str = field(default_factory=lambda: _env("RAG_API_B", "http://127.0.0.1:8001"))
    catalogo_ciiu: Path = field(
        default_factory=lambda: Path(
            _env("RAG_CATALOGO_CIIU", str(RAIZ_REPO / "etl/datos/crudo/2025/bi_ciiu.csv"))
        )
    )
    documentos: Path = field(
        default_factory=lambda: Path(_env("RAG_DOCUMENTOS", str(RAIZ_REPO / "rag/datos/documentos")))
    )
    indice: Path = field(
        default_factory=lambda: Path(_env("RAG_INDICE", str(RAIZ_REPO / "rag/datos/indice")))
    )
    # Almacén del índice: "archivos" (desarrollo) o "pgvector" (esquema asistente).
    almacen: str = field(default_factory=lambda: _env("RAG_ALMACEN", "archivos"))
    pg_dsn: str = field(default_factory=lambda: _env("RAG_PG_DSN", ""))
    trazas: Path = field(
        default_factory=lambda: Path(_env("RAG_TRAZAS", str(RAIZ_REPO / "rag/datos/trazas.jsonl")))
    )
    # Embeddings: "hash" es determinista y sin descargas (pruebas); cualquier
    # otro valor es un modelo de sentence-transformers.
    modelo_embeddings: str = field(
        default_factory=lambda: _env(
            "RAG_EMBEDDINGS", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        )
    )
    palabras_por_fragmento: int = field(
        default_factory=lambda: int(_env("RAG_PALABRAS_FRAGMENTO", "350"))
    )
    solape_palabras: int = field(default_factory=lambda: int(_env("RAG_SOLAPE", "50")))
    top_k: int = field(default_factory=lambda: int(_env("RAG_TOP_K", "5")))
    # Salvaguarda de respaldo (calibrada con rag/evaluacion para el modelo del
    # prototipo; se recalibra con BGE-M3):
    # - umbral_similitud: coseno mínimo si hay coincidencia léxica;
    # - umbral_fuerte: coseno que basta sin coincidencia léxica.
    umbral_similitud: float = field(
        default_factory=lambda: float(_env("RAG_UMBRAL_SIMILITUD", "0.30"))
    )
    umbral_fuerte: float = field(default_factory=lambda: float(_env("RAG_UMBRAL_FUERTE", "0.65")))
    # - umbral_perfil: coseno mínimo para que un fragmento del Company Profile
    #   (texto publicitario de la web) respalde una respuesta (H16). Depende de la
    #   escala del embedding, como los otros dos: 0,50 con BGE-M3. Vacío, es
    #   umbral_similitud (sin exigencia adicional).
    umbral_perfil: float | None = field(
        default_factory=lambda: float(t) if (t := _env("RAG_UMBRAL_PERFIL", "")) else None
    )
    # LLM opcional, compatible con la API de OpenAI (Bedrock, OpenAI, Gemini, Ollama).
    llm_base_url: str = field(default_factory=lambda: _env("RAG_LLM_BASE_URL", ""))
    llm_modelo: str = field(default_factory=lambda: _env("RAG_LLM_MODELO", ""))
    # La clave va en RAG_LLM_API_KEY o en la variable que nombra RAG_LLM_CLAVE_ENV
    # (por ejemplo OPENAI_API_KEY), para no escribir la misma clave dos veces.
    llm_api_key: str = field(
        default_factory=lambda: _env("RAG_LLM_API_KEY", "") or _env(_env("RAG_LLM_CLAVE_ENV", "") or "-", "")
    )
    # Segundos por llamada; un modelo local en CPU necesita más.
    llm_timeout: float = field(default_factory=lambda: float(_env("RAG_LLM_TIMEOUT", "60")))
    # Vacía, se omite: GPT-6 Luna (ADR 0009) solo acepta la de defecto y responde HTTP 400 a
    # cualquier otra. Los modelos que la aceptan usan 0, para respuestas reproducibles.
    llm_temperatura: float | None = field(
        default_factory=lambda: float(t) if (t := _env("RAG_LLM_TEMPERATURA", "")) else None
    )

    @property
    def llm_activo(self) -> bool:
        return bool(self.llm_base_url and self.llm_modelo)

    def sin_llm(self) -> Config:
        """Copia sin LLM, para medir o reconstruir solo la recuperación."""
        return replace(self, llm_base_url="", llm_modelo="", llm_api_key="")
