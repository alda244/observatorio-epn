# Catálogo híbrido · 15 de diciembre de 2026

No existe ADR0009 en el directorio compartido. Se conserva la propuesta local preexistente sin modificarla. La función `etl.publicacion.ckan.preview_catalog` consume la respuesta de `GET /v1/privado/gold/datasets`. La prueba con FastAPI local produjo 19 borradores privados ordenados, con nombre estable, versión y conteo. Cero recursos, copias de datos o solicitudes de escritura. No se expone la clave interna ni se asignan licencias por defecto.

Antes del despliegue se requiere acordar el aislamiento de CKAN en la base única y revisar el ADR entre A y B. El ensayo posterior deberá probar el acceso por rol, la actualización idempotente y la retirada de recursos. Solo se vincularán distribuciones con licencia y acceso confirmados. Quedaban 9,9 GiB libres. No se crearon contenedores, esquemas ni usuarios para CKAN.
