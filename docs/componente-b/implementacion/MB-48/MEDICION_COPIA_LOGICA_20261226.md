# Medición de una copia lógica de `observatorio_local`

**Fecha:** 26-12-2026 · **Historia:** MB-48 · **Estado:** pendiente por restricción (copias solo fuera de desarrollo).

## Qué se midió y cómo

No se escribió ninguna copia a disco. El volcado completo pasó en flujo por `wc -c`. En paralelo, `pg_restore -l` leyó el mismo flujo para comprobar que el índice del archivo es legible:

```
docker compose exec -T db sh -c 'mkfifo /tmp/p; (pg_restore -l < /tmp/p > /tmp/toc) &
  pg_dump -U postgres -Fc -Z 6 observatorio_local | tee -p /tmp/p | wc -c; wait'
```

`tee -p` evita que el volcado se corte cuando `pg_restore -l` termina de leer el índice. Un primer intento sin esa opción se detuvo a los 344 KB.

## Resultado

| Medida | Valor |
|---|---|
| Tamaño de la base (`pg_database_size`) | 18 GB: 18 GB en `public`, 8,8 MB en `airflow` |
| Copia lógica comprimida (`-Fc -Z 6`) | 1,57 GB (1.568.502.374 bytes) |
| Duración del volcado | 109 s |
| Entradas del índice / tablas con datos | 771 / 93 |
| Espacio libre en el equipo | 15 GB (95 % ocupado) |

Las tablas Gold suman unos 14 GB (medidas observadas, ratios oficiales, medidas conciliadas e indicadores). Incluyen la versión activa y las 51 sintéticas, que se conservan por decisión vigente.

## Qué significa para la recuperación

- **Copia completa:** se puede sacar en unos 2 minutos y ocupa 1,6 GB. Cabe en el disco actual, pero conviene guardarla fuera del equipo de desarrollo.
- **Restauración no ensayada.** Probarla exige una segunda base o un segundo servidor, y la restricción de una sola base local lo impide. Lo único comprobado es que el índice del archivo se lee completo.
- **Qué se puede reconstruir sin copia:**
  - Bronce (con `MANIFEST.csv` y hashes);
  - Plata y los artefactos JSON (comandos `etl historico …`);
  - dbt.
- **Qué solo se recupera desde una copia:**
  - el historial de versiones Gold y su puntero de activación;
  - las anotaciones humanas, cuando existan;
  - las ejecuciones de Airflow.

## Propuesta, sujeta a autorización

1. **Copia diaria fuera del equipo de desarrollo** en formato custom, con retención de 7 diarias y 4 semanales.
2. **Ensayo trimestral de restauración** en un servidor aparte, verificando:
   - el número de filas de las tablas Gold;
   - el `release_id` activo;
   - `etl verificar`.
3. **Objetivos:** RPO de 24 h y RTO menor de 1 h. Los 109 s de volcado sugieren una restauración del mismo orden más la reconstrucción de índices, pero falta medirla.
