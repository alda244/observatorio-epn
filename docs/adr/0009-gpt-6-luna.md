# 0009. GPT-6 Luna como LLM del asistente

| Campo | Valor |
| --- | --- |
| Estado | Aceptado |
| Fecha | 2026-12-22 |
| Componente | A |

## Contexto

El [ADR 0004](0004-llm-interfaz-openai.md) fijó la interfaz y dejó el modelo pendiente de la comparación. Se probaron seis modelos con las mismas 50 preguntas y la misma recuperación, en dos rondas ([evaluacion.md](../componente-a/evaluacion.md#comparación-de-llm)). De los modelos con dos corridas se muestra el peor resultado.

| Criterio (peso) | GPT-6 Luna | Claude Haiku 5.5 | DeepSeek Flash | Gemini 3.1 Flash-Lite | Gemini 3.5 Flash-Lite |
| --- | --- | --- | --- | --- | --- |
| Fidelidad, 15 preguntas comunes (35 %) | 0,983 | 0,971 | **0,990** | 0,983 | 0,981 |
| Pertinencia, 15 preguntas comunes (20 %) | 0,749 | 0,726 | 0,790 | **0,816** | 0,741 |
| Citas válidas (15 %, con la revisión manual) | **1,000** | **1,000** | **1,000** | **1,000** | 0,949 |
| Costo mensual en el pico (15 %) | **USD 1,67** | USD 4,65 | USD 8,40 | USD 4,13 | USD 6,08 |
| Latencia p95 (10 %) | **4,2 s** | 5,5 s | 5,3 s | 11,0 s | 7,9 s |
| Facturación en la cuenta AWS (5 %) | No | Posible, por Bedrock | No | No | No |
| Rechazo correcto (seguridad) | **1,000** | 0,917 | **1,000** | 0,917 | **1,000** |

Qwen2.5 7B, en local, queda fuera: solo 13 de 39 respuestas con citas válidas.

## Decisión

El asistente usa **GPT-6 Luna** (`gpt-6-luna`) por la API de OpenAI. Las diferencias de fidelidad entre los modelos son mínimas, y las de pertinencia son del mismo orden que las que muestra un mismo modelo entre dos corridas (H51). Deciden, por tanto, los criterios que sí los separan: es el más barato, el de menor latencia p95 y el único con dos corridas sin fallas de citas ni de rechazo.

| Variable | Valor |
| --- | --- |
| `RAG_LLM_BASE_URL` | `https://api.openai.com/v1` |
| `RAG_LLM_MODELO` | `gpt-6-luna` |
| `RAG_LLM_CLAVE_ENV` | `OPENAI_API_KEY` |
| `RAG_LLM_TEMPERATURA` | Sin definir: el modelo solo acepta la de defecto |

Claude Haiku 5.5 queda como alternativa: cumple lo mismo en citas, y es la opción a evaluar si la facturación en la cuenta AWS pasa a ser obligatoria.

## Consecuencias

| Tipo | Detalle |
| --- | --- |
| Positiva | El costo del LLM es cercano al 1 % del tope de USD 150 al mes ([ADR 0008](0008-infraestructura.md)) |
| Positiva | Cambiar de modelo sigue siendo un cambio de configuración, y sin LLM el asistente responde en modo extractivo |
| Negativa | Sin temperatura 0, dos corridas pueden redactar distinto: cada evaluación se repite y se informa el peor resultado |
| Negativa | Las preguntas de los usuarios salen a OpenAI, fuera de la cuenta AWS de la EPN: el widget debe advertir que no se escriban datos personales |
| Negativa | La facturación es aparte de la cuenta AWS y necesita una clave institucional para el despliegue |

## Evidencia pendiente

La elección se tomó con RAGAS parcial (173 de unas 250 respuestas) y sin la revisión manual de 20 respuestas. Ambas se completan como validación de esta decisión. Se revisa, con un ADR nuevo, si GPT-6 Luna queda bajo las metas del [protocolo](../componente-a/protocolo-evaluacion.md#2-generación): fidelidad ≥ 0,85, pertinencia ≥ 0,80 y revisión manual ≥ 4. La pertinencia es el punto por vigilar: 0,749 y 0,801 en sus dos corridas.
