-- Respuestas de datos (conteos CU-08 y series CU-09): se arman con cifras de la API de B, sin LLM.
-- Idempotente: se puede aplicar sobre una base que ya tenga la tabla de 001.
ALTER TABLE asistente.traza DROP CONSTRAINT IF EXISTS traza_modo_check;
ALTER TABLE asistente.traza
    ADD CONSTRAINT traza_modo_check CHECK (modo IN ('llm', 'extractivo', 'datos', 'rechazo'));
