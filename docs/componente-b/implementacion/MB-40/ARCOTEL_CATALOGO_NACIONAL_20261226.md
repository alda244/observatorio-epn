# ARCOTEL en el catálogo nacional de datos abiertos (26-12-2026)

El discovery del 14-12-2026 no había encontrado conjuntos descargables de ARCOTEL. El 26-12-2026 la API CKAN de datosabiertos.gob.ec (`package_search?q=arcotel`) devuelve 9 conjuntos de la organización ARCOTEL: cuentas de internet fijas y móviles, líneas activas, líneas activas por tecnología, líneas por modalidad, líneas portadas, TV pagada por modalidad, servicio por satélite, abonados de cable submarino y la página institucional.

| Verificación | Resultado |
|---|---|
| Licencia | `cc-nc` (Creative Commons No Comercial) en los 9 |
| Actualización | 13-12-2021 o 17-11-2022 |
| Calidad (cuentas de internet, 1.467 bytes, descargado y registrado en `crudo/arcotel/`) | Serie trimestral nacional de diciembre de 2010 a junio de 2022. Usa coma como separador y como decimal sin comillas: hay filas de 4, 5 y 6 campos, y no se puede saber qué columna se partió. Por ejemplo, «diciembre 2017,8807079,29770026,1779397,16776977» |

**Decisión.** No se integra.
- La licencia no comercial no admite la redistribución abierta que exige el catálogo.
- La serie no se puede leer sin ambigüedad.
- Termina en 2022 y no tiene desagregación territorial.

La conectividad de hogares y personas queda cubierta por la ENEMDU TIC del INEC (CC BY 4.0, 2022–2025 desde microdatos).

Para usar ARCOTEL haría falta una versión con licencia abierta y formato regular, solicitada a ARCOTEL. No se envió ninguna solicitud.
