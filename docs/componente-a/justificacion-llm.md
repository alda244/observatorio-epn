# Justificación del uso de un LLM

| Campo | Valor |
| --- | --- |
| Fecha | 2026-12-08 |
| Componente | A |
| Relacionado | [ADR 0004](../adr/0004-llm-interfaz-openai.md), [ADR 0008](../adr/0008-infraestructura.md), [ADR 0009](../adr/0009-gpt-6-luna.md), [evaluacion.md](evaluacion.md) |

El documento responde tres preguntas: qué rol cumple el modelo de lenguaje (LLM) en el asistente, si es necesario y si puede reemplazarse. La respuesta corta: el LLM es el **redactor** del asistente, no su fuente de conocimiento. Es necesario para responder en lenguaje natural a preguntas abiertas, pero no para que los datos sean correctos, y el diseño permite cambiarlo o prescindir de él.

## 1. Rol del LLM

En un sistema RAG [1], [9] el conocimiento está en el índice y en la API de B, no en el modelo. El LLM recibe la pregunta y los cinco fragmentos recuperados, y redacta la respuesta con una cita `[n]` por afirmación.

```mermaid
flowchart LR
    Q[Pregunta] --> R[Recuperación híbrida]
    R --> S{¿Hay respaldo?}
    S -- no --> N[No hay dato publicado]
    S -- sí --> T{¿Conteo o serie?}
    T -- sí --> D[Modo datos<br/>API de B, sin LLM]
    T -- no --> L[LLM redacta con citas]
    L --> V{¿Citas válidas?}
    V -- sí --> OK[Respuesta]
    V -- no --> E[Respuesta extractiva]
```

| Lo que hace el LLM | Lo que no hace el LLM |
| --- | --- |
| Elige, entre los fragmentos recuperados, los que responden la pregunta | Buscar información: eso lo hace la recuperación |
| Une en un párrafo lo que está repartido en varios fragmentos | Aportar datos propios: solo puede usar el contexto entregado |
| Redacta en español claro y con el tono del portal | Dar cifras: ventas, empleados, conteos y series vienen de la API de B |
| Responde "no hay dato publicado" cuando el contexto no alcanza, como segunda salvaguarda | Decidir si se responde: el umbral de respaldo lo decide antes |
| Cita cada afirmación con `[n]` | Publicar sin control: una respuesta sin citas válidas se descarta |

El principio de diseño es restringir al LLM a la tarea en la que aporta y en la que su error es verificable: redactar a partir de un contexto cerrado, con citas que el motor comprueba.

## 2. ¿Es necesario?

Depende del tipo de pregunta. El asistente ya responde sin LLM en dos situaciones: el modo `datos` (CU-08 y CU-09) y la respuesta extractiva, que se usa cuando no hay LLM configurado o cuando su respuesta falla la verificación de citas.

| Tipo de pregunta | Caso de uso | ¿Necesita LLM? | Motivo |
| --- | --- | --- | --- |
| Conteo y evolución | CU-08, CU-09 | No | Se traducen a filtros de la API de B; 20/20 correctas sin LLM (H32) |
| Fuera de alcance | CU-07 | No | El rechazo lo decide la recuperación: igual en todos los modelos (H20) |
| Cifra de una empresa | CU-04 | No para la cifra | El número viene de B; el LLM solo la pone en una frase |
| Conocer una empresa | CU-01, CU-05 | Conveniente | Une identificación SCVS y ficha del Company Profile en un texto |
| Buscar por actividad o lugar | CU-02, CU-03 | Sí | Hay que descartar los fragmentos recuperados que no responden |
| Preguntas compuestas o reformuladas | Todos | Sí | La respuesta extractiva no entiende la intención, solo copia fragmentos |

### Evidencia: misma pregunta, con y sin LLM

Pregunta P12 de la primera ronda, "Firmas de auditoría y contabilidad", con la misma recuperación ([`llm.csv`](../../rag/evidencias/llm.csv)):

| Modo | Empresas en la respuesta | Pertinentes |
| --- | --- | --- |
| Extractivo | Deloitte, PwC, Projectlab, Pérez Bustamante & Ponce (abogados), Security Data (hospedaje web) | 3 de 5 |
| GPT-6 Luna | Deloitte, PwC | 2 de 2 |
| Gemini 3.1 Flash-Lite | Deloitte, PwC, Projectlab | 3 de 3 |

La respuesta extractiva copia los cinco fragmentos en el orden de la recuperación, incluso los que no responden. Lo mismo ocurre con "¿Cuánto vendió Tiendas Tuti…?": la respuesta extractiva lista cinco empresas cuando se preguntó por una ([`consultas_ejemplo.txt`](../../rag/evidencias/consultas_ejemplo.txt)). La recuperación está pensada para no perder la respuesta correcta (acierto@5 0,921), así que siempre trae fragmentos de más; alguien tiene que filtrarlos, y esa es la tarea principal del LLM.

### Conclusión

El LLM no es necesario para la **exactitud** del asistente: las cifras, los conteos y los rechazos no dependen de él. Sí es necesario para su **utilidad conversacional**: sin él, el asistente es un buscador que devuelve fragmentos, no un asistente que responde. El objetivo del componente es lo segundo.

## 3. ¿Puede ser reemplazado?

Hay dos preguntas distintas: si se puede cambiar un LLM por otro, y si se puede sustituir el LLM por otra técnica.

### 3.1 Cambiar de LLM

Sí, y está previsto. El asistente llama al modelo por una interfaz compatible con OpenAI ([ADR 0004](../adr/0004-llm-interfaz-openai.md)): cambiar de proveedor es cambiar `RAG_LLM_BASE_URL`, `RAG_LLM_MODELO` y `RAG_LLM_API_KEY`. La primera ronda ya probó cuatro modelos de tres proveedores con el mismo código.

| Modelo | Citas válidas | Rechazo correcto | Latencia p95 | Costo mensual en el pico |
| --- | --- | --- | --- | --- |
| GPT-6 Luna | 1,000 | 1,000 | 4,2 s | USD 1,67 |
| Gemini 3.1 Flash-Lite | 1,000 | 0,917 | 11,0 s | USD 4,13 |
| Gemini 3.5 Flash-Lite | 0,949 | 1,000 | 7,9 s | USD 6,08 |
| Qwen2.5 7B (local, CPU) | 0,333 | 0,917 | 73 s | 0 |

### 3.2 Sustituir el LLM por otra técnica

| Alternativa | Qué resuelve | Qué no resuelve | Veredicto |
| --- | --- | --- | --- |
| Solo respuesta extractiva (ya implementada) | Costo cero, sin alucinaciones, 0,1 s | No filtra fragmentos irrelevantes, no une información, se lee como lista | Se mantiene como respaldo, no como respuesta principal |
| Plantillas con clasificador de intención | Preguntas con estructura fija, como conteos y series | Preguntas abiertas: habría que escribir una plantilla por cada forma de preguntar | Ya se usa en el modo `datos`; no escala a CU-01, CU-02, CU-03 y CU-05 |
| Reordenador (*cross-encoder*) más extractivo | Ordena y filtra los fragmentos por pertinencia | La redacción y la unión de fuentes | Complemento viable; se propone medirlo (sección 5) |
| QA extractivo (modelo tipo BERT que señala un tramo del texto) | Respuestas puntuales: un teléfono, una ciudad | Listas de empresas y respuestas de varias fuentes, que son la mayoría | No cubre los casos principales |
| LLM local pequeño | Sin costo por consulta ni envío de datos a terceros | Sigue mal la regla de cita (13/39) y tarda 42 s por pregunta en CPU (H25) | Sirve en desarrollo; para producción necesitaría GPU, de más de USD 300 al mes ([ADR 0008](../adr/0008-infraestructura.md)) |
| Entrenar o ajustar un modelo propio | Control total | No hay datos etiquetados, ni GPU, ni tiempo en un TIC de 9 meses | Fuera de alcance |

Ninguna alternativa sin LLM cubre a la vez el filtrado, la unión de fuentes y la redacción. Las técnicas sin LLM sí sirven donde la pregunta tiene estructura fija, y el asistente ya las usa ahí.

### 3.3 Degradación controlada

El asistente sigue funcionando si el LLM falla: sin clave, sin red o con citas inválidas, la respuesta pasa a ser extractiva y la traza lo registra. El LLM mejora la respuesta, pero no es un punto único de falla.

## 4. Riesgos y controles

| Riesgo | Control | Evidencia |
| --- | --- | --- |
| Alucinación [10] | Umbral de respaldo antes del LLM; contexto cerrado; citas obligatorias y verificadas [11]; cifras fuera del LLM | Citas válidas 1,000 con GPT-6 Luna; H23: con la recuperación fallida, los cuatro modelos dicen "no hay dato" |
| Respuesta dañina con texto publicitario | Rechazo en la recuperación; criterio de seguridad en la elección del modelo | H22: Gemini 3.1 dio una dieta tomada de la web de Farcomed; se corrige H16 en la recuperación |
| Costo | Modelos de gama económica; 5 fragmentos por respuesta [13]; tokens medidos | USD 1,67 al mes en el pico con GPT-6 Luna (H26), dentro del tope de USD 150 |
| Dependencia de un proveedor | Interfaz compatible con OpenAI | Cuatro modelos probados sin cambiar código |
| Privacidad | Ningún dato de usuarios a niveles gratuitos; opción Bedrock dentro de la cuenta AWS de la EPN | Criterio de facturación AWS en la elección (5 %) |
| Latencia | Modelos *lite*; modo `datos` sin LLM | p50 de 2,3 s con GPT-6 Luna; 0,25 s en modo `datos` |
| Falta de trazabilidad | Traza con pregunta, fragmentos, modelo, tokens y latencia | Tabla `asistente.traza` |

## 5. Pendiente para cerrar la justificación

La comparación de la sección 2 es de una pregunta. Para que la necesidad del LLM quede medida y no solo ilustrada, se propone una ablación con las 50 preguntas de referencia y la misma recuperación:

| Variante | Qué aísla |
| --- | --- |
| Extractivo | Línea base sin LLM |
| Reordenador + extractivo | Cuánto aporta solo filtrar |
| LLM elegido: GPT-6 Luna ([ADR 0009](../adr/0009-gpt-6-luna.md)) | Cuánto aporta filtrar, unir y redactar |

Se mide con RAGAS (fidelidad y pertinencia [14]) y con la revisión manual de 20 respuestas del [protocolo](protocolo-evaluacion.md). Si el reordenador alcanzara al LLM en pertinencia, el LLM quedaría justificado solo por la redacción, y esa conclusión también sería válida para la memoria. La tarea está registrada en el Sprint 3 de [plan.md](plan.md#sprint-3--motor-rag).

## Referencias

Numeración de [estado-del-arte.md](estado-del-arte.md).

[1] P. Lewis *et al.*, "Retrieval-augmented generation for knowledge-intensive NLP tasks," en *Proc. NeurIPS*, 2020.

[9] Y. Gao *et al.*, "Retrieval-augmented generation for large language models: A survey," arXiv:2312.10997, 2023.

[10] L. Huang *et al.*, "A survey on hallucination in large language models: Principles, taxonomy, challenges, and open questions," *ACM Trans. Inf. Syst.*, 2025.

[11] T. Gao, H. Yen, J. Yu y D. Chen, "Enabling large language models to generate text with citations," en *Proc. EMNLP*, 2023.

[13] N. F. Liu *et al.*, "Lost in the middle: How language models use long contexts," *Trans. Assoc. Comput. Linguist.*, vol. 12, pp. 157–173, 2024.

[14] S. Es, J. James, L. Espinosa-Anke y S. Schockaert, "RAGAS: Automated evaluation of retrieval augmented generation," en *Proc. EACL: System Demonstrations*, 2024.
