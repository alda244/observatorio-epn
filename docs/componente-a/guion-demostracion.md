# Guion de la demostración

Presenta el avance del asistente con preguntas en vivo, sin diapositivas. Duración aproximada: 10 minutos.

## Antes de empezar

| Medio | Cuándo se usa | Cómo se abre |
| --- | --- | --- |
| Servidor local | Hay un computador con el proyecto | `python -m rag servir` y <http://127.0.0.1:8002> ([asistente.md](asistente.md#api-y-página-de-demostración)) |
| Cuaderno de Colab | No hay computador propio, pero sí internet | `asistente_colab.ipynb`, con la celda 1 ejecutada antes de exponer |
| Página grabada | No hay internet o falla lo anterior | `asistente_grabado.html` en el celular. Se aclara que las respuestas son reales, pero grabadas |

## Recorrido

| Min | Qué se muestra | Qué se explica |
| --- | --- | --- |
| 0–1 | Página del asistente | La información pública de las empresas está dispersa. El asistente la responde en lenguaje natural y cita la fuente de cada dato |
| 1–2 | "¿Qué hace Telconet?" | Une dos fuentes: la web oficial `[1]` y la Superintendencia de Compañías `[2]`. Cada una se puede abrir |
| 2–3 | "¿Cuánto vendió Pronaca en 2025?" | La cifra no la produce el modelo: se lee de los datos y cita el ranking de la SCVS |
| 3–4 | "Empresas que desarrollan software en Cuenca" | Búsqueda por actividad y lugar, sin escribir el nombre de ninguna empresa |
| 4–5 | "¿Cuántos empleados tiene Corporación El Rosado?" | El dato oficial dice 6 y es inconsistente con sus ventas: el asistente lo muestra tal como se publicó y lo advierte |
| 5–6 | "¿Quién es el gerente general de Telconet?" y "¿Cuál es la receta del encebollado?" | Sin respaldo no hay respuesta. El rechazo se decide antes de llamar al modelo |
| 6–8 | Resultados (tabla siguiente) | Se midió con 50 preguntas de referencia |
| 8–10 | Limitaciones y siguientes pasos | Lo que falta y en qué orden |

## Resultados

| Métrica | Resultado | Meta |
| --- | --- | --- |
| Acierto@5: la fuente correcta está entre las cinco recuperadas | 0,947 | ≥ 0,90 |
| MRR: qué tan arriba aparece | 0,921 | ≥ 0,80 |
| Rechazo correcto y sin dato correcto | 1,000 | 1,000 |
| Citas válidas con GPT-6 Luna | 1,000 | ≥ 0,95 |
| Latencia p95 | 4,1 s | — |
| Costo del modelo en el mes de mayor uso estimado | USD 1,77 | Tope de infraestructura: USD 150 |

Fuente: [evaluacion.md](evaluacion.md#cita-propia-de-las-cifras-22-dic-2026).

## Limitaciones que conviene declarar

| Limitación | Estado |
| --- | --- |
| La evaluación con RAGAS es parcial: 173 de unas 250 respuestas | Reanudable |
| La pertinencia de GPT-6 Luna fue 0,749 y 0,801 en dos corridas; la meta es 0,80 | Se vigila ([ADR 0009](../adr/0009-gpt-6-luna.md)) |
| Falta la revisión manual de 20 respuestas | Pendiente |
| "Empresas que editan y publican software" (P10) se responde como "no hay dato" | Pendiente |
| Solo 54 empresas tienen ficha de su web oficial en el índice | Depende del Componente B |
| Todavía no hay evaluación con usuarios | Sprint 7 |

En la demostración no se usa P10. Los conteos ("¿Cuántas empresas…?") y las series solo funcionan con la API de B levantada. En la pregunta de El Rosado aparece también una advertencia sobre Multibg, otra empresa recuperada (H50).

## Preguntas probables

| Pregunta | Respuesta breve |
| --- | --- |
| ¿Qué es RAG? | Primero se buscan los textos que tratan de la pregunta y luego el modelo redacta solo con ellos. El conocimiento está en el índice, no en el modelo |
| ¿Por qué no usar ChatGPT directamente? | No garantiza que use las fuentes del Observatorio, ni una cita verificable, ni que calle cuando no hay dato |
| ¿Cómo se evita que invente? | Con tres controles: umbral de respaldo antes del modelo, contexto cerrado y verificación de que cada cita exista. Reducen el riesgo, no lo eliminan: que la cita exista no prueba que la frase sea fiel, y por eso se mide también la fidelidad |
| ¿Por qué GPT-6 Luna? | Los modelos comparados tienen fidelidad similar. Es el más barato, el de menor latencia p95 y el único con dos corridas sin fallas de citas ni de rechazo |
| ¿Qué pasa si OpenAI falla o cambia el precio? | El modelo se cambia por configuración, y sin modelo el asistente responde con las fichas y sus citas |
| ¿Qué datos salen a OpenAI? | La pregunta y los fragmentos recuperados, que son información pública. La página pide no escribir datos personales |
| ¿Por qué búsqueda híbrida? | La semántica encuentra sinónimos; la léxica, términos exactos; la de nombre, la razón social. Se combinan por posición (RRF) |
| ¿Por qué esas empresas? | El piloto son 500 empresas del universo de 14.029, con el sector tecnológico como núcleo y los sectores de mayor peso como comparación ([justificación](../justificacion-universo.md)) |
| ¿50 preguntas son suficientes? | Alcanzan para detectar errores y comparar versiones, no para generalizar. Se complementan con al menos 30 usuarios y SUS |
| ¿Qué sigue? | Widget del portal, completar la validación del modelo y ampliar las fichas |
