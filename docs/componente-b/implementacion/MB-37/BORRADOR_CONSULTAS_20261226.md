# Borradores de consulta (no enviados) · 26-12-2026

Textos breves para que el estudiante decida si los envía. Ninguno se envió.

## 1. Al SRI: dataset «Ventas - Compras» del formulario 104

> En el dataset Ventas - Compras (sri_ventas_2024.csv, SHA-256 1862234a…; sri_ventas_2025.csv, bc4cf153…; sri_ventas_2026.csv, e7211577…), quisiéramos confirmar:
> 1. ¿A qué casilleros del formulario 104 corresponden TOTAL_VENTAS y EXPORTACIONES? ¿TOTAL_VENTAS equivale al casillero 419?
> 2. En 2024, TOTAL_VENTAS supera a VENTAS_NETAS_TARIFA_12 + VENTAS_NETAS_TARIFA_0 + EXPORTACIONES en 2.242.170.822,38 USD. La diferencia empieza en abril (202.647.789,06 USD) y se concentra en las secciones C y G (74,29 %). ¿Corresponde a las ventas con tarifa 5 % (casilleros 425–435), que no tienen columna propia en 2024?
> 3. En 2025, VENTAS_NETAS_TARIFA_GRAVADA incluye la tarifa variable y la tarifa 5 % (la identidad se cumple en 47.781 de 47.784 filas sin sumarlas). En 2026 se publican aparte (37.948 de 37.953 filas). ¿Es un cambio de definición del agregado?
> 4. ¿Qué significan los códigos de sector 9, V, W y X y el valor ND en provincia y cantón?
> 5. La ficha ventas_compras-2021 del catálogo nacional no declara licencia. ¿Aplica la misma licencia CC BY que en los demás años?

## 2. A la CCQ: indicador de ventas locales

> El boletín de septiembre de 2025 define las ventas locales como «gravadas al 12% y 0%, sin incluir exportaciones» (15 % desde abril de 2024). Con esa definición, los CSV públicos del SRI dan 157.615 millones para enero–septiembre de 2025, frente a 156.951 del boletín (+0,42 %), y 145.482 para 2024 frente a 146.022 (−0,37 %). En cambio, el visor consultado el 25-12-2026 muestra 208.433 millones para 2024 y 227.208 para 2025. Esas cifras quedan más cerca de TOTAL_VENTAS − EXPORTACIONES (+0,08 % y +0,57 %) que de la definición del boletín (−1,0 %). Además, el boletín da 208.153 millones para 2024 completo. ¿Cambió la definición o el corte del visor? ¿Incluye la tarifa 5 %? ¿De qué fuente del SRI obtienen la separación entre empresas y personas naturales?

## 3. A MINTEL: Encuesta Nacional de Habilidades Digitales

> En la ficha encuesta-nacional-habilidades-digitales, el recurso «MINTEL_ENHD_2023 - DA.xlsx» contiene las mismas 1.291 respuestas de 2021 (envíos del 13-08-2021 al 14-10-2021). Además incluye columnas con datos personales (cédula, nombre, correo, teléfono), y sus metadatos indican «Anonimización: No». Sugerimos revisar su publicación. ¿Existe una edición 2023 distinta, con su metodología y ponderadores?

## 4. A MINTEL: Nivel de Madurez en Ciudades Inteligentes y Sostenibles (añadido el 26-12-2026)

> En la ficha nivel-de-madurez-ciudades-inteligentes-y-sostenibles quisiéramos confirmar:
> 1. ¿Qué fuente y método usa el indicador EC: ICT: ICT: 1C («Porcentaje de hogares con acceso a internet») por cantón? ¿Mide conexiones fijas? En 2022–2025 su mediana cantonal queda entre 25 y 35 puntos por debajo de la ENEMDU provincial.
> 2. En mintel-kpi-nmcis-2020-da.csv ese indicador da 5,29 % para Guayaquil, 17,13 % para Quito y 61,36 % para Girón, y 43 de 218 cantones cambian más de 30 puntos frente a 2022. ¿Las filas de 2020 están desalineadas?
> 3. ¿Publica MINTEL el nivel de madurez alcanzado por cada cantón y la regla para asignarlo?

## 5. Al SENADI: solicitudes de propiedad industrial (añadido el 26-12-2026)

> En SENADI_ReporteSolicitudesIngresadasPT (ficha numero-de-solicitudes-de-patentes-de-invencion), las solicitudes de diseño industrial de titulares de Ecuador son 246 en 2018, frente a 44–82 en los demás años. ¿Hubo un cambio de registro o una campaña ese año? ¿Existen datos posteriores a septiembre de 2021 con la misma estructura?

## 6. Al SERCOP: contratos con monto muy superior a su adjudicación (añadido el 26-12-2026)

> En los paquetes OCDS anuales, 782 contratos de 2015–2026 tienen un monto mayor que 10 veces el de su adjudicación; por ejemplo, el proceso con ocid terminado en EP-HGMACH-2024-01-2763 (adjudicación 325.941,26 USD; contrato 43.024.246.320,00 USD, exactamente 132.000 veces). En 661 casos el contrato es la adjudicación multiplicada por un entero exacto. ¿Se trata de errores de registro del campo `contracts.amount`? ¿Cuál es el monto que debe usarse para agregados?
