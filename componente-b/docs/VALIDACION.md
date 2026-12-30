# Cómo evaluar el Observatorio

Registra en la tesis el corte de las fuentes, la revisión del código, la huella de Gold, el comando, el resultado y las limitaciones. Guarda las salidas de cada corrida fuera del repositorio. Separa los ensayos técnicos de los resultados obtenidos con datos reales.

## Datos y calidad

Desde `componente-b/`, con los archivos autorizados y la base cargada, consulta las opciones de cada comando con `uv run etl historico COMANDO --help`.

| Pregunta | Comando | Qué revisar |
| --- | --- | --- |
| ¿Qué empresas cubre cada fuente? | `auditar-fuentes-empresa` | Cuenta empresas distintas y documenta el denominador. |
| ¿Qué ejercicios faltan? | `conciliar-cobertura` | Distingue fila ausente, venta nula, cero y venta positiva. Separa la cohorte anual del panel común. |
| ¿Cuadran los balances? | `auditar-calidad-financiera` | Reporta las diferencias y su explicación. Conserva las cifras originales. |
| ¿Qué información aporta cada perfil? | `evaluar-perfiles` | Mide completitud por campo y registra errores de contenido. |
| ¿Es repetible el proceso? | `verificar-idempotencia-perfiles` | Comprueba que dos ejecuciones con las mismas entradas producen los mismos registros sin duplicados. |

La cobertura web mide cuántas empresas tienen sitio identificado. Para medir la precisión, una persona debe revisar la muestra estratificada y distinguir empresa, marca y coincidencia incorrecta. Ejecuta `evaluar-perfiles --anotaciones ARCHIVO.csv` con esas decisiones. Conserva semilla, pesos e intervalo de confianza. La revisión humana y la [evaluación de usabilidad](EVALUACION_USABILIDAD.md) quedan pendientes hasta contar con resultados observados.

## Comprobación técnica

Ejecuta `uv run pytest -q etl/tests api/tests infra/airflow/tests`. Las pruebas opcionales requieren una base desechable, un servicio local o archivos externos. Anota las omisiones. Con Gold validado usa `uv run etl historico construir-vistas-gold --solo-pruebas` para comprobar claves, conteos y estados. Revisa la correspondencia entre fuente, base y API con la misma empresa y año. Para rendimiento documenta concurrencia, solicitudes, errores, latencia p95 y si hubo caché.

Antes de publicar en CKAN revisa licencias, campos privados y permisos. Una simulación acredita la preparación del catálogo. La publicación requiere comprobar la disponibilidad de los recursos en el servidor.

## Evidencia anterior

Los [informes, muestras y resultados anteriores](https://github.com/alda244/observatorio-epn/tree/61393a9042f92a6d42ebc6091fe3a576b6a2d17c/docs/componente-b) están fijados en el commit `61393a9`. Incluyen la [metodología y mediciones de diciembre](https://github.com/alda244/observatorio-epn/blob/61393a9042f92a6d42ebc6091fe3a576b6a2d17c/docs/componente-b/implementacion/MB-50/METODOLOGIA_EVALUACION.md). Sus cifras corresponden a esos cortes. Para recuperar un documento en el repositorio original usa `git show 61393a9:docs/componente-b/implementacion/MB-50/METODOLOGIA_EVALUACION.md`.
