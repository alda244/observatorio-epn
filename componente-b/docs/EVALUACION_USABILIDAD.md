# Evaluación de usabilidad del portal

Instrumento preparado el 25-12-2026. **No hay resultados registrados**: se completan con usuarios reales.

## 1. Diseño

- **Participantes:** entre 5 y 8 personas de dos perfiles: (a) analistas o estudiantes de economía o administración y (b) usuarios técnicos que consumen datos. Cinco participantes por perfil detectan la mayoría de problemas de usabilidad.
- **Sesión:** 30–40 minutos, individual, en el portal local (`/portal`), con observación y la técnica de pensar en voz alta. El evaluador no ayuda salvo bloqueo de más de 3 minutos (se registra).
- **Medidas por tarea:** éxito (completa, parcial, fallida), tiempo, número de errores y comentarios.
- **Medida global:** System Usability Scale (SUS), 10 ítems en escala 1–5.
- **Consentimiento:** se informa el propósito académico, que no se graban datos personales y que puede retirarse en cualquier momento.

## 2. Escenarios de prueba

| # | Escenario | Criterio de éxito |
|---|---|---|
| T1 | «Encuentre la empresa con mayores ventas del sector Comercio en la provincia de Guayas.» | Usa filtros de sector y provincia y abre la ficha correcta |
| T2 | «¿Cómo evolucionaron las ventas de esa empresa entre 2012 y 2025?» | Lee la serie en la pestaña Resumen y menciona la tendencia |
| T3 | «¿Su margen neto en 2025 está por encima o por debajo de lo típico de su sector?» | Usa la pestaña Comparación sectorial y responde correctamente |
| T4 | «¿Cuántos establecimientos tiene abiertos y en qué cantón se concentran?» | Lee la pestaña Sucursales |
| T5 | «¿Ha contratado con el Estado? ¿Por qué monto en el último año disponible?» | Usa la pestaña Contratación pública o interpreta correctamente su ausencia |
| T6 | «¿El sitio web mostrado es con certeza el de la empresa?» | Interpreta el nivel de identidad (confirmada, por nombre comercial o no confirmada) |
| T7 | «Compare dos empresas del mismo sector en rentabilidad del activo.» | Usa Agregar a la comparación y lee la tabla |
| T8 | «En 2015, ¿qué significa que el patrimonio aparezca como derivado?» | Explica que la fuente publicó un valor que no cuadra y que el derivado es complementario |

## 3. Cuestionario SUS (escala 1 = muy en desacuerdo, 5 = muy de acuerdo)

1. Creo que usaría este portal con frecuencia.
2. Encontré el portal innecesariamente complejo.
3. Pensé que el portal era fácil de usar.
4. Creo que necesitaría ayuda de una persona con conocimientos técnicos para usarlo.
5. Las funciones del portal están bien integradas.
6. Pensé que había demasiada inconsistencia en el portal.
7. Imagino que la mayoría de las personas aprendería a usarlo muy rápido.
8. Encontré el portal muy incómodo de usar.
9. Me sentí muy seguro usando el portal.
10. Necesité aprender muchas cosas antes de poder usarlo.

Puntaje SUS = 2,5 × [Σ(ítems impares − 1) + Σ(5 − ítems pares)], de 0 a 100. Referencia habitual: 68 como promedio.

Preguntas abiertas: ¿Qué fue lo más útil? ¿Qué le confundió? ¿Qué información esperaba encontrar y no encontró? ¿Confía en los datos? ¿Por qué?

## 4. Plantilla de registro

Archivo: [RESULTADOS_USABILIDAD_PLANTILLA.csv](RESULTADOS_USABILIDAD_PLANTILLA.csv). Una fila por participante y tarea; las columnas SUS se completan una vez por participante (en la fila de T1).

## 5. Análisis

- Tasa de éxito por tarea (completa = 1, parcial = 0,5) con intervalo de Wilson al 95 %.
- Mediana y rango de tiempo por tarea.
- SUS medio y desviación estándar por perfil.
- Problemas agrupados por pantalla, con su frecuencia y severidad (1 cosmético a 4 bloqueante).
- Los resultados y las correcciones derivadas se registran en el informe de la tesis, con la fecha de la sesión y la versión del portal.
