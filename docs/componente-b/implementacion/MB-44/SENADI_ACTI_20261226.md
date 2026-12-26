# Discovery SENADI y ACTI: decisión e integración (26-12-2026)

## SENADI: integrado

| Criterio | Resultado |
|---|---|
| Recurso | `SENADI_ReporteSolicitudesIngresadasPT_2020Enero.xlsx` (248.641 bytes), con diccionario (DD) y metadatos (PM), de la ficha `numero-de-solicitudes-de-patentes-de-invencion` |
| Licencia | CC-BY-4.0 en la ficha y en el PM (creado el 15-06-2020). La ficha de junio de 2022 repite el mismo archivo sin licencia y no se usa |
| Grano | Una fila por solicitud: fecha, país del titular, modalidad y sector tecnológico. Sin solicitantes ni datos personales |
| Identificadores | Sin RUC ni identificador de empresa: no se vincula con la cohorte. Es contexto nacional de innovación |
| Cobertura | 2011–2021, con 7.154 solicitudes; 2021 llega hasta el 30 de septiembre |
| Calidad | Sector ausente en 2017–2018 y en diseños industriales; variantes de escritura unificadas; pico de diseños industriales de residentes en 2018 (246), conservado |

**Integración:**
- `etl historico senadi-patentes`;
- `observatorio_bce_context`, `scope=innovation`;
- `/v1/contexto/innovacion/patentes`;
- panel de innovación en la vista TIC;
- conjunto abierto `senadi-solicitudes-propiedad-industrial`, con dos recursos.

Pruebas: `etl/tests/test_senadi_patents.py`. Detalle en `MB-50/FUENTES_TRANSFORMACION_DIGITAL_20261226.md` §5.

## ACTI: no disponible

Las búsquedas del catálogo nacional del 26-12-2026 («ciencia tecnologia innovacion», «investigacion desarrollo», «patentes», «software») no devuelven la Encuesta de Actividades de Ciencia, Tecnología e Innovación ni otro conjunto de I+D. SENESCYT publica becas y docentes con licencia no comercial, sin relación directa con TIC.

La decisión de buscar ACTI fuera del catálogo, mediante una solicitud a SENESCYT o al INEC, corresponde al estudiante y al tutor.

## SENAE

Sin cambios respecto de §30 del plan maestro.
