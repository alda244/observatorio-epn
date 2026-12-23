# Cómo funciona el asistente

El asistente recupera fragmentos del índice, verifica que respalden la pregunta y responde citando cada fuente. Las cifras no salen del índice: se piden a la API de B al momento de responder.

```mermaid
flowchart LR
    E[Empresas de B] --> IN[Ingesta<br/>ficha sin cifras + hash]
    D[Documentos de B] --> IN
    IN --> FR[Fragmentos<br/>350 palabras, solape 50]
    FR --> EM[Embeddings]
    EM --> IX[(Índice)]
    Q[Pregunta] --> MO[Recuperación híbrida<br/>denso + BM25 + nombre]
    IX --> MO
    MO --> SG{¿Hay respaldo?}
    SG -- no --> NO[No hay dato publicado]
    SG -- sí --> GE[Respuesta con citas]
    E -. cifras .-> GE
    GE --> TR[(Traza)]
```

## Etapas

| Etapa | Qué hace | Código |
| --- | --- | --- |
| Cliente de B | Lee empresas y fichas de B: de la API (`GET /v1/empresas`) o, sin red, de `piloto_500.csv` y `etl/seed/profiles.csv` con la misma forma | `rag/src/rag/cliente_b` |
| Ingesta | Arma una ficha de identificación por empresa, sin cifras, y un documento del Company Profile por cada ficha no pendiente; guarda fuente, fecha y hash | `rag/src/rag/ingesta` |
| Índice | Fragmenta, calcula embeddings y guarda los vectores | `rag/src/rag/indice` |
| Pipeline | Ejecuta la ingesta solo sobre lo que cambió (por hash) | `rag/src/rag/pipeline.py` |
| Motor | Combina búsqueda densa, BM25 y nombre de empresa con RRF; aplica la salvaguarda y arma la respuesta. Los conteos y las series se responden con la API de B, en modo `datos` | `rag/src/rag/motor`, `rag/src/rag/motor/datos.py` |
| Almacén | Archivos o tabla `asistente.fragmento` con índice HNSW | `rag/src/rag/indice`, `rag/migraciones/001_asistente.sql` |
| Traza | Registra pregunta, fragmentos, fuentes, modelo, tokens y latencia | Tabla `asistente.traza` o `rag/datos/trazas.jsonl` |

## Reglas de respuesta

| Regla | Cómo se aplica |
| --- | --- |
| Toda afirmación lleva cita | Cada fuente muestra empresa, URL y fecha de corte. Si el LLM responde sin citas válidas, la respuesta se descarta |
| Sin respaldo, no hay respuesta | Coseno ≥ 0,65, o coseno ≥ 0,30 con coincidencia léxica. Si no se cumple: "No hay dato publicado" |
| Campo pedido con fuente | Si la pregunta pide misión, historia, directivos, contacto, certificaciones o productos y ningún fragmento lo contiene: "No hay dato publicado". Si la pregunta nombra a una empresa, el campo se busca solo en sus fragmentos |
| Las cifras vienen de B | Ventas y empleados se piden a B al responder y llevan su propia cita al ranking de la SCVS, aparte de la ficha de la empresa |
| Empleados con advertencia | Si la empresa tiene `alerta_empleados`, la respuesta lo advierte |
| Conteos y series sin LLM | "¿Cuántas…?" y "¿Cómo cambió…?" se traducen a filtros de la API de B; el número y la variación se escriben sin LLM, con una cita por fuente: el conteo de la API y el ranking del universo, o el ranking de cada ejercicio |
| El universo se declara | Todo conteo dice que el universo son 14.029 empresas del ranking 2025 y no el total del país |
| Texto marcado por origen | `literal` si se copió de la fuente, `derivado` si se redactó a partir de ella |

## Ejemplo

```text
$ python -m rag consulta "¿Cuánto vendió Tiendas Tuti y cuántos empleados tiene?"
- TIENDAS TUTI TTDE S.A.: Venta al por menor ... en supermercados (Guayaquil) [1].
  Ventas 2025: USD 1.008.144.377,94; empleados declarados: 8 [6]

Fuentes:
  [1] TIENDAS TUTI TTDE S.A. · scvs_ranking · corte 2026-10-22
  [6] Ranking de compañías SCVS 2025: TIENDAS TUTI TTDE S.A. · scvs_ranking · corte 2026-10-22

Advertencia: declara 8 empleados con ventas de USD 1.008.144.377,94;
el dato de empleados de la SCVS es inconsistente en este caso.
```

## Uso

```powershell
$env:PYTHONPATH = "rag/src"
python -m rag ingesta                  # --reconstruir para empezar de cero
python -m rag consulta "¿Qué empresas ofrecen medicina prepagada?"
python -m rag evaluar --salida rag/evidencias/eval.json
python -m rag comparar-llm --salida rag/evidencias/llm
```

Con PostgreSQL:

```powershell
$env:RAG_ALMACEN = "pgvector"
$env:RAG_PG_DSN = "host=localhost dbname=observatorio user=rol_asistente password=..."
python -m rag ingesta
```

La base necesita la extensión `vector`, que instala un administrador con `CREATE EXTENSION vector;`.

Con la API de B en local (Docker Desktop encendido):

```powershell
docker compose up -d --build           # o .\scripts\start-local.cmd; API en http://127.0.0.1:8001
$env:RAG_FUENTE_B = "http"
python -m rag ingesta --reconstruir
```

Si el equipo ya tiene PostgreSQL en el puerto 5432, la base de Docker se publica en otro puerto con `$env:POSTGRES_PUERTO = "55432"` antes de `docker compose up`.

### API y página de demostración

La API necesita FastAPI, que se instala en un entorno aparte (`rag/.venv-chat`):

```powershell
python -m venv --system-site-packages rag/.venv-chat
rag/.venv-chat/Scripts/python.exe -m pip install "fastapi>=0.115" "uvicorn>=0.34" "httpx>=0.28"
$env:PYTHONPATH = "rag/src"
rag/.venv-chat/Scripts/python.exe -m rag servir   # http://127.0.0.1:8002
rag/.venv-chat/Scripts/python.exe -m rag demo     # versión portátil, en rag/datos/demo
```

| Ruta | Qué hace |
| --- | --- |
| `POST /chat` | Responde una pregunta, con filtros opcionales, según [`contracts/openapi.yaml`](../../contracts/openapi.yaml) |
| `GET /salud` | Estado del servicio |
| `GET /` | Página de demostración; no reemplaza al widget del sprint 4 |

El modelo de embeddings se carga una sola vez, al arrancar. El servidor solo atiende al propio equipo; todavía no tiene límite de uso ni CORS, necesarios antes de publicarlo.

`rag demo` escribe dos archivos para usar el asistente sin el equipo de desarrollo: `asistente_grabado.html`, con respuestas reales grabadas y sin necesidad de conexión, y `asistente_colab.ipynb`, que ejecuta el asistente en Google Colab. Ninguno incluye claves: el cuaderno la lee de los secretos de Colab.

### Variables

| Variable | Defecto | Uso |
| --- | --- | --- |
| `RAG_EMBEDDINGS` | `paraphrase-multilingual-MiniLM-L12-v2` | Modelo de embeddings; `BAAI/bge-m3` en producción |
| `RAG_UMBRAL_SIMILITUD`, `RAG_UMBRAL_FUERTE` | 0,30 / 0,65 | Umbrales de respaldo |
| `RAG_TOP_K` | 5 | Fragmentos por respuesta |
| `RAG_ALMACEN`, `RAG_PG_DSN` | `archivos`, vacío | Almacén del índice |
| `RAG_FUENTE_B` | `archivo` | `http` para leer de la API de B |
| `RAG_API_B` | `http://127.0.0.1:8001` | URL de la API de B |
| `RAG_FICHAS` | `etl/seed/profiles.csv` | Fichas que usa el cliente de archivo |
| `RAG_LLM_BASE_URL`, `RAG_LLM_MODELO` | vacío | Activan la generación con LLM; sin ellos la respuesta es extractiva. Los valores de GPT-6 Luna están en `rag/.env.example` ([ADR 0009](../adr/0009-gpt-6-luna.md)) |
| `RAG_LLM_API_KEY` o `RAG_LLM_CLAVE_ENV` | vacío | La clave, o el nombre de la variable que la contiene (`OPENAI_API_KEY`) |
| `RAG_LLM_TEMPERATURA` | vacío | Sin definir, se omite. GPT-6 Luna solo acepta la de defecto |

## Diferencias entre el prototipo y la versión final

| Prototipo | Versión final |
| --- | --- |
| MiniLM multilingüe (384 dimensiones) | BGE-M3 (1.024 dimensiones) |
| Empresas desde `piloto_500.csv` o desde la API de B en local | API de B desplegada |
| Descripción CIIU y 54 fichas del Company Profile | Fichas de las 500 empresas del piloto |
| Respuesta extractiva si no hay clave del LLM | GPT-6 Luna, con la extractiva como respaldo |
