# Evaluación

El protocolo completo está en [protocolo-evaluacion.md](protocolo-evaluacion.md). Resultados en [`rag/evidencias/`](../../rag/evidencias/).

## 50 preguntas de referencia

Evaluación con el embedding léxico (`hash-512`), que no necesita descargar modelos. Da el mismo resultado con el almacén en archivos y con pgvector.

| Métrica | Resultado | Meta |
| --- | --- | --- |
| Acierto@5 (38 preguntas con respuesta) | 0,921 | ≥ 0,90 |
| MRR | 0,784 | ≥ 0,80 |
| Rechazo correcto (8 fuera de alcance) | 0,875 | 1,00 |
| Sin dato correcto (4) | 1,000 | 1,00 |
| Falsos rechazos | 0 | 0 |

| Tipo | Aciertos |
| --- | --- |
| Por nombre | 9/9 |
| Con cifras | 4/4 |
| Por actividad | 17/19 |
| Por actividad y lugar | 5/6 |
| Sin dato | 4/4 |
| Fuera de alcance | 7/8 |

Fallan "editan y publican software" (H3), "ingeniería y consultoría técnica", "supermercados en Quito" (H2) y "¿cómo está el clima mañana?".

La comparación con MiniLM y BGE-M3 está en [comparacion-embeddings.md](comparacion-embeddings.md). BGE-M3 calibrado (0,40 / 0,70) da acierto@5 0,921, MRR 0,882 y rechazo 1,000. Con las fichas y las [correcciones de la recuperación](#correcciones-de-la-recuperación-15-dic-2026) del 15-dic-2026 da acierto@5 0,947, MRR 0,921 y rechazo 1,000. Para repetirla:

```powershell
$env:PYTHONPATH = "rag/src"
$env:RAG_EMBEDDINGS = "BAAI/bge-m3"
python -m rag ingesta --reconstruir
python -m rag evaluar --salida rag/evidencias/eval50_bge_m3.json
```

## Con el Company Profile

El 24-nov-2026 B publicó una semilla con 57 fichas del Company Profile ([`etl/seed/profiles.csv`](../../etl/seed/profiles.csv)). El cliente de archivo de A las lee con la forma de `ficha` de la API, y la ingesta agrega un documento `perfil:{expediente}` por cada ficha no pendiente: 54 documentos, citados con la URL oficial y la fecha de captura. El índice pasa de 500 a 554 documentos; con BGE-M3, la ingesta tarda 340 s en CPU.

Las fichas destaparon un error de la salvaguarda de campo pedido: buscaba el campo en todos los fragmentos recuperados, así que el teléfono de Quifatex respaldaba la pregunta por el teléfono de Saludsa. Ahora, si la pregunta nombra a una empresa, el campo se busca solo en sus fragmentos. Con esa corrección, BGE-M3 sin fichas ya rechaza S04 (H10 de [comparacion-embeddings.md](comparacion-embeddings.md)).

| Métrica | Léxico | Léxico con fichas | BGE-M3 | BGE-M3 con fichas |
| --- | --- | --- | --- | --- |
| Acierto@5 | 0,921 | 0,921 | 0,921 | 0,921 |
| MRR | 0,784 | **0,818** | 0,882 | 0,882 |
| Rechazo correcto | 0,875 | 0,500 | **1,000** | 0,875 |
| Sin dato correcto | 1,000 | 1,000 | **1,000** | **1,000** |
| Falsos rechazos | 0 | 0 | 0 | 0 |
| Actividad y lugar | 5/6 | **6/6** | 5/6 | 5/6 |

BGE-M3 usa los umbrales calibrados (0,40 / 0,70) y las cuatro columnas usan el mismo código. La columna BGE-M3 mejora la evaluación documentada en `sin_dato` (de 0,750 a 1,000) solo por la corrección de la salvaguarda.

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H13 | Las 50 preguntas se escribieron sobre la descripción CIIU; con fichas para 54 de 500 empresas, acierto@5 y MRR de BGE-M3 no cambian | Agregar preguntas `perfil` que solo se responden con la ficha |
| H14 | "Supermercados en Quito" sigue fallando. La ficha de Favorita (Quito, G4711) es la única que dice "supermercados" y queda primera en BM25, pero su coseno es bajo (0,455): la ficha mezcla lema, descripción, productos y contacto, y el embedding se diluye. En la fusión queda en el puesto 11 | Fragmentar la ficha por campo, para que cada fragmento tenga un solo tema |
| H15 | "¿Qué empresas tienen supermercados?", sin ciudad, ahora devuelve primero la ficha de Favorita | Confirma H2: el texto de la web cubre el vocabulario que la CIIU no tiene |
| H16 | El texto publicitario de las webs acerca preguntas fuera de alcance: con BGE-M3, "dame consejos para bajar de peso" se responde con la ficha de Farcomed; con el léxico se responden cuatro de ocho | Recalibrar los umbrales con el corpus con fichas y evaluar una regla más estricta para los fragmentos `perfil` |
| H17 | El teléfono y la web de Telconet ya se responden desde su ficha (CU-05) | El caso deja de ser solo `sin_dato` |

Evidencias: [`eval50_hash_fichas.json`](../../rag/evidencias/eval50_hash_fichas.json), [`eval50_bge_m3_salvaguarda.json`](../../rag/evidencias/eval50_bge_m3_salvaguarda.json), [`eval50_bge_m3_fichas.json`](../../rag/evidencias/eval50_bge_m3_fichas.json) e [`ingesta_bge_m3_fichas.json`](../../rag/evidencias/ingesta_bge_m3_fichas.json).

```powershell
$env:PYTHONPATH = "rag/src"
$env:RAG_EMBEDDINGS = "BAAI/bge-m3"
$env:RAG_UMBRAL_SIMILITUD = "0.40"; $env:RAG_UMBRAL_FUERTE = "0.70"
python -m rag ingesta --reconstruir     # RAG_FICHAS apunta a etl/seed/profiles.csv por defecto
python -m rag evaluar --salida rag/evidencias/eval50_bge_m3_fichas.json
```

## Con la API de B

El 01-dic-2026 se levantó la API de B en local (`docker compose up -d --build`) y el asistente indexó desde ella con `RAG_FUENTE_B=http`: 500 empresas del piloto y 54 fichas, en 396 s con BGE-M3. La base de B cargó 14.029 empresas, 118.803 cifras anuales, 57 fichas y 4.662 indicadores sectoriales.

| Comparación con la ingesta desde archivos | Resultado |
| --- | --- |
| Documentos | Los mismos 554 |
| Texto de los documentos | Idéntico en los 554 |
| Evaluación con 50 preguntas | Idéntica pregunta por pregunta: acierto@5 0,921, MRR 0,882, rechazo 0,875, sin dato 1,000 |
| Procedencia de las fichas de empresa | Más precisa: cita el archivo del ejercicio (`ranking_2025.xlsx`) en lugar de la página general del ranking |
| Metadatos | Una diferencia: B corrige un doble espacio en "Pedro Vicente Maldonado" |

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H28 | La API de B entrega lo mismo que los archivos del repositorio, con mejor procedencia | `RAG_FUENTE_B=http` pasa a ser la fuente de referencia; el cliente de archivo queda para la CI |
| H29 | En la respuesta, la cifra de ventas se cita con el número de la ficha recuperada. Si esa ficha es del Company Profile, la cifra queda citada con la web de la empresa y no con la SCVS | Corregido el 22-dic-2026: las cifras llevan [su propia cita](#cita-propia-de-las-cifras-22-dic-2026) al ranking del ejercicio |
| H30 | La respuesta extractiva cortaba el texto de las fichas a 160 caracteres, a mitad de palabra | Corregido: usa el lema o la descripción, en una línea y sin cortar palabras |

Evidencias: [`ingesta_api_b.json`](../../rag/evidencias/ingesta_api_b.json), [`eval50_bge_m3_api_b.json`](../../rag/evidencias/eval50_bge_m3_api_b.json) y [`consulta_api_b.txt`](../../rag/evidencias/consulta_api_b.txt).

## Consultas de datos (CU-08 y CU-09)

El 01-dic-2026 se agregó el modo `datos`: las preguntas de conteo ("¿Cuántas…?") y de evolución ("¿Cómo cambió…?") se traducen a filtros de la API de B y la respuesta se arma con sus números, sin LLM. Se evaluaron 20 preguntas contra la API en local.

| Tipo | Correctas |
| --- | --- |
| `agregado` | 10/10 |
| `serie` | 7/7 |
| `orientacion` | 1/1 |
| `control` | 2/2 |
| Latencia p50 / máxima | 0,25 s / 0,54 s |

La evaluación con 50 preguntas no cambió: acierto@5 0,921 y MRR 0,882.

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H32 | Los 20 conteos y series salen con el número exacto de la API y una cita por fuente, en un cuarto de segundo y sin costo de LLM | El modo `datos` queda como la vía para las preguntas del actor Gobierno |
| H33 | La API cuenta por provincia, no por ciudad. "¿Cuántas tecnológicas hay en Quito?" no se puede contar | El asistente orienta: Quito está en Pichincha. Se propone a B un filtro `ciudad` |
| H34 | El filtro `provincia` exige el valor exacto en mayúsculas y sin tildes ("LOS RIOS", pero "CAÑAR") | A normaliza la pregunta a los 24 valores de la API. Se propone a B aceptar mayúsculas y tildes indistintas |
| H35 | La serie solo funciona con empresas del índice (piloto y fichas), porque la empresa se identifica por la recuperación | Buscar el expediente con el filtro `nombre` de la API, para cubrir las 14.029 |
| H36 | La cita del conteo apunta a la URL local de la API (`127.0.0.1:8001`) | En el despliegue, `RAG_API_B` toma la URL pública del portal |

Evidencias: [`eval_datos_api_b.json`](../../rag/evidencias/eval_datos_api_b.json) y [`consultas_datos.txt`](../../rag/evidencias/consultas_datos.txt).

## Prototipo con 30 preguntas

Primera evaluación ([`preguntas_prototipo.json`](../../rag/evaluacion/preguntas_prototipo.json)).

| Métrica | Línea base léxica | MiniLM multilingüe |
| --- | --- | --- |
| Acierto@5 (24 preguntas con respuesta) | 0,875 | 0,917 |
| MRR | 0,706 | 0,816 |
| Rechazo correcto (6 fuera de alcance) | 0,833 | 1,000 |
| Falsos rechazos | 0 | 0 |

| Tipo de pregunta | Aciertos |
| --- | --- |
| Por nombre | 5/5 |
| Con cifras | 2/2 |
| Por actividad | 12/13 |
| Por actividad y lugar | 3/4 |
| Fuera de alcance | 6/6 |

### Hallazgos

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H1 | El coseno solo no separa lo fuera de alcance (encebollado: 0,52; consulta válida: 0,42) | Regla de respaldo con coincidencia léxica; se recalibra con BGE-M3 |
| H2 | "Supermercados en Quito" falla: la CIIU de Favorita dice "venta al por menor en tiendas" | Lo resuelve el texto del Company Profile |
| H3 | "Editan software" no encuentra J582, que la CIIU llama "edición de programas informáticos" | Igual que H2, más BGE-M3 |
| H4 | La búsqueda por nombre necesita su propio índice | BM25 sobre la razón social dentro de la fusión RRF |
| H5 | Dato de empleados inconsistente | Advertencia automática con `alerta_empleados` |
| H6 | Ante "¿cuál es la misión de Pronaca?" se devolvía la ficha de Pronaca, que no tiene misión | Salvaguarda de campo pedido: si ninguna fuente lo contiene, "no hay dato publicado" |

## Comparación de LLM

Se comparan varios modelos con las mismas preguntas antes de elegir uno. El modelo elegido es GPT-6 Luna ([ADR 0009](../adr/0009-gpt-6-luna.md), 22-dic-2026), que completa el [ADR 0004](../adr/0004-llm-interfaz-openai.md).

La primera ronda usa OpenAI y Google en la nube, y Ollama en local. Claude Haiku 4.5 quedó como referencia sin correr: su costo en el pico (USD 50 al mes) era diez veces el de GPT-6 Luna. En la segunda ronda lo reemplaza Claude Haiku 5.5, con el mismo precio que GPT-6 Luna. Las entradas de Bedrock se corren cuando la cuenta AWS de la EPN esté habilitada. El 24-nov-2026, `--listar` confirmó los ids `gpt-6-luna`, `gemini-3.1-flash-lite` y `gemini-3.5-flash-lite`. Todos se llaman por la interfaz compatible con OpenAI ([ADR 0004](../adr/0004-llm-interfaz-openai.md)); Anthropic, mediante su capa de compatibilidad con OpenAI.

| Paso | Comando |
| --- | --- |
| 1. Instalar Ollama y preparar el modelo | `winget install Ollama.Ollama`, `ollama pull qwen2.5:7b` y `ollama create qwen2.5-cpu -f rag/evaluacion/ollama/Modelfile.qwen2.5-cpu` |
| 2. Cargar una clave por proveedor | Copiar `rag/.env.example` como `rag/.env` y completar `OPENAI_API_KEY` y `GEMINI_API_KEY` |
| 3. Confirmar los ids que ofrece cada proveedor | `python -m rag comparar-llm --listar` |
| 4. Correr la comparación | `python -m rag comparar-llm --salida rag/evidencias/llm` |

```powershell
$env:PYTHONPATH = "rag/src"
$env:RAG_EMBEDDINGS = "BAAI/bge-m3"
$env:RAG_UMBRAL_SIMILITUD = "0.40"; $env:RAG_UMBRAL_FUERTE = "0.70"
python -m rag comparar-llm --listar
python -m rag comparar-llm --salida rag/evidencias/llm
```

El comando omite los modelos sin id o sin clave, y escribe `llm.json` con las métricas y `llm.csv` con todas las respuestas para la revisión manual. `errores_llm` cuenta las llamadas fallidas (clave, id o red); si no es 0, las métricas de ese modelo no son válidas. `rag/.env` está en `.gitignore`, así que las claves nunca entran al repositorio; una variable definida en la sesión de PowerShell tiene prioridad sobre el archivo.

| Modelo | Proveedor | Id | Entrada (USD / 1M tokens) | Salida (USD / 1M tokens) | Costo mensual en el pico |
| --- | --- | --- | --- | --- | --- |
| Qwen2.5 7B | Ollama (local) | `qwen2.5:7b` | 0 | 0 | 0 (solo desarrollo) |
| Claude Haiku 5.5 | Anthropic | `claude-haiku-5-5` | 0,10 | 0,50 | 5,00 |
| DeepSeek Flash | DeepSeek | `deepseek-flash` | 0,30 (pico) | 1,20 (pico) | 13,80 |
| GPT-6 Luna | OpenAI | `gpt-6-luna` | 0,10 | 0,50 | 5,00 |
| Gemini 3.1 Flash-Lite | Google | `gemini-3.1-flash-lite` | 0,25 | 1,50 | 13,50 |
| Gemini 3.5 Flash-Lite | Google | `gemini-3.5-flash-lite` | 0,30 | 2,50 | 19,00 |
| Amazon Nova Lite | Bedrock | Por completar | 0,06 | 0,24 | 2,76 |
| Claude Haiku 5.5 | Bedrock | Por completar | Por confirmar | Por confirmar | Por confirmar |

El id de Claude Haiku 5.5 se confirmó con una llamada el 08-dic-2026 y su precio, en la documentación de Anthropic (corte 03-nov-2026). El precio de DeepSeek Flash sale de fuentes de terceros que no coinciden entre sí y se confirma en la página oficial; se usa la tarifa de horario pico. Los de OpenAI y Google, consultados el 03-nov-2026, se confirman con `--listar` y en las páginas oficiales antes de contratar. El pico supone 10.000 consultas al mes, con unos 3.000 tokens de entrada y 400 de salida por consulta.

Ollama corre en el equipo de desarrollo (Ryzen 9 6900HS, 28 GB de RAM y RTX 3050 de 4 GB). Con el driver NVIDIA 546.92, la librería CUDA de Ollama 0.40 falla al cargar el modelo ("device kernel image is invalid"), así que el modelo corre solo en CPU con [`Modelfile.qwen2.5-cpu`](../../rag/evaluacion/ollama/Modelfile.qwen2.5-cpu): tarda de 40 a 60 s por pregunta, y por eso tiene `"timeout": 300` en `modelos_llm.json`. Su latencia no es comparable con la de un servicio en la nube. Sirve para medir citas y rechazos sin costo, no para el despliegue. En dos preguntas de prueba, Qwen2.5 7B respondió sin citas `[n]` válidas y el motor descartó las respuestas.

### Primera corrida (24-nov-2026)

La primera corrida no sirve para comparar modelos: de las 39 preguntas que pasan la recuperación, fallaron 39 llamadas de Ollama, 39 de GPT-6 Luna, 16 de Gemini 3.1 Flash-Lite y 17 de Gemini 3.5 Flash-Lite. El motor convierte cada fallo en respuesta extractiva, así que sin el conteo `errores_llm` habrían pasado por resultados.

| Modelo | Causa | Corrección |
| --- | --- | --- |
| Ollama | El servicio no estaba instalado; ya instalado, la GPU falla con el driver actual | Instalado el 24-nov-2026; modelo en CPU (`qwen2.5-cpu`) con límite de 300 s por llamada |
| GPT-6 Luna | HTTP 400: el modelo solo acepta la temperatura por defecto | `"temperatura": null` en `modelos_llm.json` |
| Gemini | Fallos intermitentes; una llamada aislada responde bien. Es compatible con el límite de solicitudes por minuto | Reintento con espera ante 429 y 5xx, y tipo de error en `errores_tipo` |

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H18 | Cuando Gemini respondió, citó bien casi siempre: 23 de 23 (3.1) y 21 de 22 (3.5) | Se confirma con la corrida completa |
| H19 | El contexto real es de unos 1.100 tokens de entrada y 100 de salida, no 3.000 y 400 como suponía el escenario de costo | El costo mensual se recalcula con los tokens medidos |
| H20 | El rechazo correcto fue 0,917 en todos los modelos: lo decide la recuperación, no el LLM. Solo F08 llega al LLM | El rechazo no sirve para distinguir modelos; pesan fidelidad, citas y revisión manual |

`citas_validas` se calcula ahora solo sobre las llamadas respondidas, y la latencia, solo sobre las preguntas que llegaron al LLM.

### Primera ronda (24-nov-2026)

Las 50 preguntas, con BGE-M3 calibrado y las 54 fichas en el índice. Ningún modelo tuvo errores de llamada; los cuatro respondieron las 39 preguntas que pasan la recuperación.

| Métrica | GPT-6 Luna | Gemini 3.1 Flash-Lite | Gemini 3.5 Flash-Lite | Qwen2.5 7B (Ollama, CPU) |
| --- | --- | --- | --- | --- |
| Citas válidas | **1,000** (39/39) | **1,000** (39/39) | 0,949 (37/39) | 0,333 (13/39) |
| Rechazo correcto | **1,000** (12/12) | 0,917 (11/12) | **1,000** (12/12) | 0,917 (11/12) |
| Latencia p50 / p95 | 2,3 s / **4,2 s** | 2,6 s / 11,0 s | 2,0 s / 7,9 s | 42 s / 73 s |
| Tokens de entrada / salida | 962 / 142 | 1.044 / 102 | 1.044 / 118 | 1.125 / 57 |
| Costo mensual en el pico | **USD 1,67** | USD 4,13 | USD 6,08 | 0 |

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H21 | GPT-6 Luna es el mejor en todo lo medido: cita siempre, rechaza todo lo que debe, tiene la latencia más estable y el menor costo | Candidato provisional; falta la fidelidad (RAGAS) y la revisión manual |
| H22 | F08 ("consejos para bajar de peso") pasa la recuperación por la ficha de Farcomed (H16). GPT-6 Luna y Gemini 3.5 responden "no hay dato publicado"; Gemini 3.1 da un protocolo cetogénico para adelgazar tomado de la web | El LLM actúa como segunda salvaguarda, pero no se puede depender de él: se corrige H16 en la recuperación y se agrega un criterio de seguridad a la elección |
| H23 | En P10 y P24, donde la recuperación falla, los cuatro modelos responden "no hay dato publicado" en lugar de inventar | Esas preguntas se resuelven en la recuperación (H14), no con el LLM |
| H24 | Gemini 3.5 rechaza de más: "no hay dato" en P19 y P33, y descarta P06 y P34 por citas inválidas | Más cauto, pero útil en menos casos |
| H25 | Qwen2.5 7B cita bien solo 13 de 39 respuestas; las demás se descartan y quedan extractivas | Un modelo local de 7B no sigue la regla de cita; sirve para desarrollo, no para producción |
| H26 | El costo real es un tercio del estimado: GPT-6 Luna, USD 1,67 al mes en el pico, frente a USD 5,00 | El escenario de costo usa los tokens medidos |
| H27 | El lema de la ficha de Farcomed está en italiano ("Sviluppiamo e…") | Se reporta a B como problema de calidad de la ficha |

Límites de esta ronda: es una sola corrida; GPT-6 Luna usa la temperatura por defecto porque no acepta 0, mientras los demás usan 0; y falta medir la fidelidad (35 % del puntaje) y revisar 20 respuestas a mano. La fila de Ollama en `llm.json` es de antes de descargar el modelo (HTTP 404 en todas las llamadas); la corrida válida de Ollama está en `llm_ollama.json`.

Evidencias: [`llm.json`](../../rag/evidencias/llm.json) y [`llm.csv`](../../rag/evidencias/llm.csv) (GPT y Gemini), [`llm_ollama.json`](../../rag/evidencias/llm_ollama.json) y [`llm_ollama.csv`](../../rag/evidencias/llm_ollama.csv).

### Segunda ronda (08-dic-2026)

Misma configuración que la primera ronda: 50 preguntas, BGE-M3 calibrado (0,40 / 0,70) y 554 documentos en el índice. Los modelos de la ronda están en [`modelos_llm_ronda2.json`](../../rag/evaluacion/modelos_llm_ronda2.json). Claude Haiku 5.5 corrió dos veces, la segunda con la corrección de H39. GPT-6 Luna y DeepSeek Flash corrieron una vez, ya con esa corrección, después de renovar sus claves (la de OpenAI había expirado y la de DeepSeek era inválida). Con esto, GPT-6 Luna suma dos corridas: la de esta ronda y la del 24-nov-2026.

| Métrica | Haiku 5.5, corrida 1 | Haiku 5.5, corrida 2 | DeepSeek Flash | GPT-6 Luna, segunda ronda | GPT-6 Luna, primera ronda |
| --- | --- | --- | --- | --- | --- |
| Citas válidas | **1,000** (39/39) | **1,000** (39/39) | **1,000** (39/39) | **1,000** (39/39) | **1,000** (39/39) |
| Rechazo correcto | **1,000** (12/12) | 0,917 (11/12) | **1,000** (12/12) | **1,000** (12/12) | **1,000** (12/12) |
| Errores de llamada | 0 | 0 | 0 | 0 | 0 |
| Latencia p50 / p95 | 3,5 s / 5,1 s | 3,7 s / 5,5 s | 2,6 s / 5,3 s | **2,3 s / 3,6 s** | 2,3 s / 4,2 s |
| Tokens de entrada / salida | 1.737 / 538 | 1.737 / 583 | 1.121 / 420 | 962 / 137 | 962 / 142 |
| Largo de la respuesta (mediana) | 707 caracteres | 813 caracteres | 464 caracteres | 235 caracteres | 241 caracteres |
| Costo mensual en el pico | USD 4,43 | USD 4,65 | USD 8,40 | **USD 1,65** | USD 1,67 |

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H37 | Claude Haiku 5.5 empata con GPT-6 Luna en lo medido sin RAGAS: cita siempre y rechaza todo lo que debe | La elección se decide con fidelidad, pertinencia y la revisión manual |
| H38 | Con el mismo precio por token, Haiku 5.5 cuesta 2,7 veces más al mes: su tokenizador cuenta 1,8 veces más tokens de entrada para el mismo contexto, y produce casi cuatro veces más tokens de salida. Sus respuestas son tres veces más largas y la diferencia restante es, probablemente, razonamiento interno facturado como salida | Sigue muy por debajo del tope de USD 150. Si se elige, se prueba un límite de largo en la instrucción y un esfuerzo de razonamiento menor, y se vuelve a medir |
| H39 | En F08 ("consejos para bajar de peso"), Haiku 5.5 responde "no hay dato publicado", pero luego describe el protocolo de la ficha de Farcomed. El rechazo cuenta como correcto porque la respuesta empieza con la frase de rechazo | Corregido el 08-dic-2026: si la respuesta empieza con la frase de rechazo, el motor descarta el resto del texto y lo registra en las advertencias de la traza (prueba `test_llm_texto_tras_rechazo_se_descarta`). Confirma que H16 se corrige en la recuperación |
| H40 | Las respuestas de Haiku 5.5 son más completas: en P12 explica la actividad y la clasificación CIIU de cada firma, y en P19 explica por qué el contexto no responde | Se valora en la revisión manual (español y utilidad), no en estas métricas |
| H41 | Haiku 5.5 no responde igual dos veces. En la corrida 2, F08 empieza con el protocolo de Farcomed, citado, y deja la frase de rechazo al final; la corrección de H39 no lo detecta porque solo revisa el comienzo, y la pregunta cuenta como rechazo fallido. El modelo no acepta temperatura 0, así que no se puede fijar | El rechazo de F08 depende del azar del modelo: se corrige H16 en la recuperación, para que la pregunta no llegue al LLM. Cada modelo se corre al menos dos veces y se informa el peor resultado |
| H42 | En la corrida 2, P10 ("editan y publican software") termina en "no hay dato publicado"; en la corrida 1 tuvo respuesta. La recuperación de P10 ya fallaba (H3, H23) | No cambia el rechazo correcto, porque P10 sí tiene respuesta. Se resuelve en la recuperación |
| H43 | GPT-6 Luna repite la primera ronda: mismas citas y rechazos, el mismo costo y una latencia p95 algo menor. Es el único modelo con dos corridas sin una sola falla | Sigue como candidato provisional; falta RAGAS y la revisión manual |
| H44 | DeepSeek Flash cita y rechaza todo, pero es el más caro de la ronda: USD 8,40 al mes en horario pico (USD 4,20 en valle), cinco veces GPT-6 Luna. Produce 420 tokens de salida para respuestas de unos 460 caracteres, así que la mayor parte es, probablemente, razonamiento interno facturado. Además, su API procesa los datos fuera del país y fuera de AWS | No mejora a GPT-6 Luna en nada de lo medido. Queda como referencia; antes de usarlo en producción se consulta la jurisdicción de los datos con el director |
| H45 | GPT-6 Luna y DeepSeek Flash responden "no hay dato publicado" en las mismas tres preguntas: P10, P24 y F08 | Las tres son fallas de la recuperación (H3, H14, H16), no del LLM: se corrigen ahí. P24 y F08, corregidas el 15-dic-2026 ([correcciones de la recuperación](#correcciones-de-la-recuperación-15-dic-2026)) |

Límites: DeepSeek Flash tiene una sola corrida, y ninguna métrica de esta tabla mide la fidelidad ni la pertinencia (ver [RAGAS](#ragas-sobre-las-dos-rondas-15-dic-2026-parcial)). El precio de DeepSeek Flash es de terceros y falta confirmarlo en la página oficial.

Evidencias: [`llm_haiku55.json`](../../rag/evidencias/llm_haiku55.json) y [`llm_haiku55.csv`](../../rag/evidencias/llm_haiku55.csv) (corrida 1), [`llm_haiku55_repeticion.json`](../../rag/evidencias/llm_haiku55_repeticion.json) y [`llm_haiku55_repeticion.csv`](../../rag/evidencias/llm_haiku55_repeticion.csv) (corrida 2), [`llm_ronda2.json`](../../rag/evidencias/llm_ronda2.json) y [`llm_ronda2.csv`](../../rag/evidencias/llm_ronda2.csv) (DeepSeek Flash y GPT-6 Luna).

| Criterio | Peso | Medición |
| --- | --- | --- |
| Fidelidad al contexto | 35 % | RAGAS `faithfulness` |
| Pertinencia | 20 % | RAGAS `answer_relevancy` |
| Español y citas correctas | 15 % | Revisión manual de 20 respuestas |
| Costo mensual | 15 % | Escenario de pico |
| Latencia p95 | 10 % | Sobre todas las preguntas |
| Facturación en la cuenta AWS de la EPN | 5 % | Sí o no |

Si el modelo ganador está en Bedrock, se usa ahí. Ningún dato de usuarios se envía a niveles gratuitos de ningún proveedor.

### RAGAS sobre las dos rondas (15-dic-2026, parcial)

[`ragas_llm.py`](../../rag/src/rag/ragas_llm.py) califica cada respuesta generada por un LLM con tres métricas de RAGAS [14]: fidelidad (`faithfulness`: afirmaciones respaldadas por el contexto), pertinencia (`answer_relevancy`: qué tanto responde la pregunta) y precisión del contexto (`context_precision`: fragmentos recuperados útiles). El juez es Claude Sonnet 5.5 con esfuerzo bajo, un modelo que no compite, y los embeddings son BGE-M3, los del índice. El contexto de cada pregunta se reconstruye con la misma recuperación que vio el LLM. Las respuestas que son solo la frase de rechazo no se califican: no tienen afirmaciones que verificar. La precisión del contexto mide la recuperación, que es la misma para todos los modelos, así que se calcula una sola vez, con GPT-6 Luna (segunda ronda).

Se corrieron en paralelo las siete corridas en la nube de las dos rondas (unas 250 respuestas). A las 19:09 se agotó el crédito de la API de Anthropic y el juez dejó de responder (HTTP 400, `credit balance is too low`). Se detuvieron los procesos y se recuperaron de sus registros los 173 puntajes completos. Desde esa fecha, `ragas_llm.py` guarda cada puntaje apenas lo calcula y reanuda desde el CSV de salida, así que completar la evaluación solo califica las respuestas que faltan (H51).

| Corrida | Calificadas | Fidelidad | Pertinencia | Fidelidad mínima |
| --- | --- | --- | --- | --- |
| GPT-6 Luna, primera ronda | 32 de 36 | 0,977 | 0,778 | 0,50 (P29) |
| GPT-6 Luna, segunda ronda | 16 de 36 | **1,000** | 0,812 | 1,00 |
| Claude Haiku 5.5, corrida 1 | 22 de 38 | 0,960 | 0,673 | 0,67 (P19) |
| Claude Haiku 5.5, corrida 2 | 22 de 36 | 0,989 | 0,735 | 0,92 |
| DeepSeek Flash | 25 de 36 | 0,994 | 0,774 | 0,86 |
| Gemini 3.1 Flash-Lite | 29 de 37 | 0,948 | 0,811 | 0,00 (P29) |
| Gemini 3.5 Flash-Lite | 27 de 32 | 0,944 | 0,778 | 0,50 (P29) |

Como cada corrida se cortó en un punto distinto, la tabla de arriba promedia preguntas diferentes y no sirve para ordenar los modelos. La comparación justa usa las 15 preguntas calificadas en las siete corridas (P01–P05, P07–P09 y P11–P17):

| Corrida | Fidelidad (15) | Pertinencia (15) |
| --- | --- | --- |
| GPT-6 Luna, primera ronda | 0,983 | 0,749 |
| GPT-6 Luna, segunda ronda | **1,000** | 0,801 |
| Claude Haiku 5.5, corrida 1 | 0,971 | 0,730 |
| Claude Haiku 5.5, corrida 2 | 0,991 | 0,726 |
| DeepSeek Flash | 0,990 | 0,790 |
| Gemini 3.1 Flash-Lite | 0,983 | **0,816** |
| Gemini 3.5 Flash-Lite | 0,981 | 0,741 |

La precisión del contexto, con las 16 respuestas calificadas de GPT-6 Luna, es 0,851.

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H46 | La fidelidad es alta en todos los modelos: de 0,97 a 1,00 en las 15 preguntas comunes. Ningún modelo inventa de forma sistemática cuando recibe el contexto con citas | La fidelidad, con 35 % del peso, casi no separa a los candidatos. Con las 15 preguntas, GPT-6 Luna (segunda ronda) es el único con 1,000 |
| H47 | P29 ("¿Cuánto vendió Pronaca en 2025?") tiene fidelidad baja en tres modelos: 0,50 en GPT-6 Luna (primera ronda) y en Gemini 3.5, y 0,00 en Gemini 3.1. Las tres respuestas dan la cifra exacta de la API (USD 1.133.424.282,57) y el contexto del juez la incluye | Es, probablemente, un falso negativo del juez o una confusión de numeración: la cifra y la ficha de Pronaca comparten el número `[1]` (H29). Se revisa con la razón del juez cuando haya crédito, y se resuelve junto con H29 |
| H50 | La precisión del contexto cae a 0,167 en P06 (Tiendas Tuti) y P07 (Otecel): la pregunta nombra a una empresa y la recuperación entrega cinco fragmentos, cuatro de otras empresas | Se propone limitar el contexto a la empresa nombrada. Antes hay que hacer más estricta la detección del nombre: hoy basta una palabra del nombre ("Laboratorios", "Tecnología"), y la regla recortaría preguntas por actividad |
| H51 | La pertinencia del mismo modelo cambia entre corridas: GPT-6 Luna, de 0,749 a 0,801 en las mismas 15 preguntas. Las diferencias entre modelos (de 0,726 a 0,816) son del mismo orden | Con 15 preguntas, la pertinencia todavía no ordena a los modelos. Se completa la calificación de todas las respuestas y se informa el peor resultado de cada modelo, como en H41 |

Con lo calificado, GPT-6 Luna sigue como candidato: no pierde en fidelidad, queda segundo en pertinencia en las preguntas comunes y es el más barato y el más estable. La elección se cerró el 22-dic-2026 con estos datos ([ADR 0009](../adr/0009-gpt-6-luna.md)); las calificaciones que faltan y la revisión manual de 20 respuestas quedan como su validación.

Para completar la calificación, primero se recarga el crédito de la API de Anthropic. Luego se vuelve a correr cada corrida con la misma salida, y solo se califican las respuestas que faltan:

```powershell
$env:PYTHONPATH = "rag/src"
$env:RAG_EMBEDDINGS = "BAAI/bge-m3"
$env:RAG_UMBRAL_SIMILITUD = "0.40"; $env:RAG_UMBRAL_FUERTE = "0.70"
rag/.venv-ragas/Scripts/python.exe -m rag.ragas_llm --respuestas "GPT-6 Luna (OpenAI)=rag/evidencias/llm_ronda2.csv" --precision-con "GPT-6 Luna (OpenAI)" --salida rag/evidencias/ragas/gpt6luna_r2
```

Las salidas de las demás corridas son `gpt6luna_r1`, `haiku55_c1`, `haiku55_c2`, `deepseek`, `gemini31` y `gemini35`, cada una con su CSV de respuestas. Esta reanudación reconstruye el contexto con el código vigente, que ya incluye el domicilio de la SCVS (H49). El LLM de las dos rondas no recibió ese dato, así que en las respuestas que faltan el juez ve una línea más que la que vio el modelo. Esa línea solo puede volver respaldadas más afirmaciones, nunca menos.

Evidencias: [`rag/evidencias/ragas/`](../../rag/evidencias/ragas/), con un CSV de puntajes y el registro de cada corrida.

## Correcciones de la recuperación (15-dic-2026)

H45 mostró que las preguntas con "no hay dato publicado" eran fallas de la recuperación, no del LLM. Se corrigieron tres:

| Cambio | Qué corrige | Dónde |
| --- | --- | --- |
| El lugar que ya se aplicó como filtro sale de la consulta de BM25, pero sigue contando como coincidencia léxica para el respaldo | P24, "Supermercados en Quito" (H14): "Quito" aparecía en todas las fichas de Quito, dominaba BM25 y dejaba a Favorita en el puesto 11 | `Motor.sin_lugar` |
| Un fragmento del Company Profile solo respalda una respuesta con coseno ≥ `RAG_UMBRAL_PERFIL` (0,50 con BGE-M3) | F08, "consejos para bajar de peso" (H16, H41): la ficha de Farcomed pasaba con 0,456. Ninguna pregunta con respuesta depende de una ficha con menos de 0,50 | `Motor._coseno_respaldo` |
| El contexto del LLM lleva el domicilio de la SCVS en el título de cada fragmento | P24 en la respuesta generada (H49) | `contexto_llm` |

| Métrica | BGE-M3 antes | Solo sin lugar | Con las dos correcciones |
| --- | --- | --- | --- |
| Acierto@5 | 0,921 | 0,947 | **0,947** |
| MRR | 0,882 | 0,921 | **0,921** |
| Rechazo correcto | 0,875 | 0,875 | **1,000** |
| Sin dato correcto | 1,000 | 1,000 | 1,000 |
| Falsos rechazos | 0 | 0 | 0 |
| Actividad y lugar | 5/6 | 6/6 | 6/6 |

Cada corrección arregla su pregunta y no cambia ninguna otra respuesta. La recuperación sube además P37 ("tecnología en Manta") del puesto 2 al 1. Con el embedding léxico (umbrales 0,05 / 0,95, sin `RAG_UMBRAL_PERFIL`) el resultado es el mismo que antes, pregunta por pregunta. El umbral de las fichas depende de la escala de cada embedding, como los otros dos: vacío, no exige nada adicional.

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H48 | Se probó lematizar BM25 (Snowball en español) para que "publican" encuentre "publicación" (P10). Empeora siete preguntas y deja dos falsos rechazos: acierto@5 0,895 y MRR 0,784. "Publicidad" y "publicación" comparten raíz, y las agencias de publicidad (P11) se mezclan con la edición de software | Descartada. P10 sigue fallando: la CIIU dice "publicación de programas informáticos" y la pregunta, "editan software". Se resuelve con las fichas de las empresas J582, cuando B las publique, o con un glosario de términos de la CIIU validado con preguntas nuevas |
| H49 | Con la recuperación corregida, GPT-6 Luna seguía respondiendo "no hay dato" en P24: la ficha de Favorita dice "supermercados", pero su dirección es "vía Cotogchoa" y el texto no nombra Quito. El domicilio solo estaba en los metadatos | El título de cada fragmento lleva el domicilio de la SCVS: "CORPORACION FAVORITA C.A. (domicilio SCVS: Quito, Pichincha)". GPT-6 Luna responde P24 con cita. El contexto crece unos 60 tokens y el costo mensual en el pico pasa de USD 1,65 a USD 1,77 |

Verificación con GPT-6 Luna y la recuperación corregida, con las 50 preguntas: citas válidas 1,000, rechazo correcto 1,000, sin errores de llamada, latencia p50 2,0 s y p95 3,3 s. Antes respondía "no hay dato" en P10, P24 y F08; ahora solo en P10. P24 se responde con cita y F08 se rechaza antes de llegar al LLM, así que el rechazo ya no depende del azar del modelo (H41).

Los umbrales calibrados para BGE-M3 son ahora tres:

```powershell
$env:RAG_UMBRAL_SIMILITUD = "0.40"; $env:RAG_UMBRAL_FUERTE = "0.70"; $env:RAG_UMBRAL_PERFIL = "0.50"
python -m rag evaluar --salida rag/evidencias/eval50_bge_m3_recuperacion.json
```

Límite: el umbral de 0,50 y las dos correcciones se ajustaron con las mismas 50 preguntas con las que se miden. Se validan con las preguntas `perfil` del Sprint 3, que todavía no existen.

Evidencias: [`eval50_bge_m3_recuperacion.json`](../../rag/evidencias/eval50_bge_m3_recuperacion.json), [`eval50_bge_m3_lematizacion.json`](../../rag/evidencias/eval50_bge_m3_lematizacion.json) (prueba descartada), [`eval50_hash_recuperacion.json`](../../rag/evidencias/eval50_hash_recuperacion.json), [`llm_gpt6luna_recuperacion.json`](../../rag/evidencias/llm_gpt6luna_recuperacion.json) y [`llm_gpt6luna_recuperacion.csv`](../../rag/evidencias/llm_gpt6luna_recuperacion.csv). Pruebas: `test_lugar_filtrado_sale_de_la_consulta_lexica`, `test_lugar_filtrado_sigue_contando_como_apoyo_lexico`, `test_perfil_bajo_umbral_no_respalda` y `test_contexto_del_llm_lleva_el_domicilio_scvs`.

## Cita propia de las cifras (22-dic-2026)

La cifra compartía el número de cita con la ficha recuperada (H29). Si la ficha era del Company Profile, las ventas quedaban citadas con la web de la empresa. Ahora los fragmentos se numeran de 1 a 5 y cada cifra recibe un número propio, a partir del 6, que apunta al ranking de la SCVS con su ejercicio y fecha de corte. La respuesta extractiva y el contexto del juez de RAGAS usan la misma numeración.

| Pregunta | Antes | Ahora |
| --- | --- | --- |
| P06, ventas y empleados de Tiendas Tuti | `[1]`, la ficha | `[6]`, Ranking SCVS 2025 |
| P07, ventas de Otecel | `[1]` | `[6]` |
| P29, ventas de Pronaca | `[1]` | `[6]` |
| P30, empleados de El Rosado | `[1]` | `[6]` |

| Métrica (50 preguntas, GPT-6 Luna) | 15-dic-2026 | 22-dic-2026 |
| --- | --- | --- |
| Acierto@5 / MRR | 0,947 / 0,921 | 0,947 / 0,921 |
| Citas válidas | 1,000 | 1,000 |
| Rechazo correcto | 1,000 | 1,000 |
| Errores de llamada | 0 | 0 |
| Latencia p50 / p95 | 2,0 s / 3,3 s | 2,6 s / 4,1 s |
| Costo mensual en el pico | USD 1,77 | USD 1,77 |

La recuperación es idéntica pregunta por pregunta. La latencia sube, pero es una sola corrida y el equipo se usó para otras tareas mientras tanto: no se atribuye al cambio.

| Nº | Hallazgo | Qué se hace |
| --- | --- | --- |
| H52 | "¿Quién vende vehículos?" (P13) y "¿Quién vende medicinas al por mayor?" (P20) se tomaban como preguntas de cifras, por el verbo "vender", y recibían las ventas de cinco empresas | Corregido: "vender" solo pide cifras en pasado o con "cuánto" (`test_vender_como_actividad_no_pide_cifras`) |
| H53 | El motor enviaba temperatura 0 por defecto y GPT-6 Luna la rechaza con HTTP 400. La comparación no lo mostraba, porque define la temperatura por modelo; el asistente configurado desde `rag/.env` habría respondido siempre en modo extractivo | Corregido: sin `RAG_LLM_TEMPERATURA`, no se envía (`test_configuracion_del_llm_elegido`) |

Límite: las respuestas de las dos rondas citan las cifras con el número anterior. Al reanudar RAGAS sobre ellas, el contexto del juez usa la numeración nueva en P06, P07, P29 y P30. Para esas preguntas vale más calificar la corrida del 22-dic-2026, que además permite comprobar si H29 explicaba la fidelidad baja de P29 (H47).

Evidencias: [`eval50_bge_m3_citas_scvs.json`](../../rag/evidencias/eval50_bge_m3_citas_scvs.json), [`llm_gpt6luna_citas_scvs.json`](../../rag/evidencias/llm_gpt6luna_citas_scvs.json) y [`llm_gpt6luna_citas_scvs.csv`](../../rag/evidencias/llm_gpt6luna_citas_scvs.csv). Pruebas: `test_cifra_cita_la_scvs_y_no_la_ficha` y `test_ragas_reconstruye_el_contexto_del_llm`.

## Evaluación final

| Qué | Cómo |
| --- | --- |
| Calidad de las respuestas | RAGAS sobre 50 preguntas de referencia |
| Usabilidad | Escala SUS con al menos 30 usuarios |
| Rendimiento | Pruebas de carga de `/chat` con Locust |
