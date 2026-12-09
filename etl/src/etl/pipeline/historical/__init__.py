"""Limpieza Bronze -> Plata de las fuentes completas (SCVS, INEC REEM, BCE).

Capa nueva y separada de `etl.pipeline.financials` (contrato de producción
2025, 25 cuentas fijas). Aquí se procesan todos los años/fuentes disponibles
en `etl/datos/crudo/{scvs,inec,bce}/` sin filtrar por cohorte ni por sector,
y se escribe en `etl/datos/plata/historico/` para no chocar con la ruta de
producción `etl/datos/plata/<anio>/`.
"""
