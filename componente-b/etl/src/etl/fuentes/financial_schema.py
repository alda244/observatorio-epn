"""Catálogo y esquema de los 25 conceptos financieros SCVS del contrato 2025.

El archivo crudo trae una columna por cuenta contable (más de 600) con el
código, no el nombre; el catálogo del mismo año traduce esos códigos. De todas
las cuentas se conservan las que el Observatorio necesita, entre ellas el gasto
en sueldos, que permite interpretar el dato de empleados del ranking.

La validación incluye la identidad que define un balance, Activo = Pasivo +
Patrimonio. En los balances 2025 se cumple exactamente en las 154.904 filas,
así que cualquier desvío futuro significa que el archivo no se leyó bien o que
la fuente cambió.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

IDENTIFICACION = [
    "anio",
    "expediente",
    "ruc",
    "nombre",
    "rama_actividad",
    "descripcion_rama",
    "ciiu",
]

# Cuentas del catálogo SCVS que se conservan, con el nombre que llevan en plata.
CUENTAS = {
    "1": "activo",
    "101": "activo_corriente",
    "10101": "efectivo_equivalentes",
    # El codigo 10105 es "activos por impuestos corrientes" en todos los
    # catalogos oficiales verificados (2012-2025); 10103 es el que declaran
    # consistentemente como "INVENTARIOS".
    "10103": "inventarios",
    "102": "activo_no_corriente",
    "2": "pasivo",
    "201": "pasivo_corriente",
    "202": "pasivo_no_corriente",
    "3": "patrimonio",
    "301": "capital",
    "401": "ingresos_actividades_ordinarias",
    "402": "ganancia_bruta",
    "403": "otros_ingresos",
    "501": "costo_ventas_produccion",
    "502": "gastos",
    "5020101": "sueldos_salarios_remuneraciones",
    "5020103": "beneficios_sociales_indemnizaciones",
    "5020106": "remuneraciones_otros_trabajadores",
    "5020201": "sueldos_salarios_remuneraciones_ventas",
    "5020203": "beneficios_sociales_indemnizaciones_ventas",
    "600": "utilidad_antes_participacion_impuestos",
    "601": "participacion_trabajadores",
    "602": "utilidad_antes_impuestos",
    "603": "impuesto_renta_causado",
    "707": "utilidad_neta",
}
# Cuentas que suman el gasto total en personal.
CUENTAS_PERSONAL = [
    "sueldos_salarios_remuneraciones",
    "beneficios_sociales_indemnizaciones",
    "remuneraciones_otros_trabajadores",
    "sueldos_salarios_remuneraciones_ventas",
    "beneficios_sociales_indemnizaciones_ventas",
]

# Tolerancia de la ecuación contable, en dólares. En los balances 2025 el
# desvío máximo es exactamente 0, así que un dólar es holgura de sobra para
# redondeos y cualquier desvío mayor es un error que hay que ver.
TOLERANCIA_BALANCE = 1.0

ESQUEMA = pa.DataFrameSchema(
    {
        "expediente": pa.Column(int, pa.Check.gt(0), unique=True),
        "anio": pa.Column(int, pa.Check.gt(2000)),
        "nombre": pa.Column(str, pa.Check.str_length(min_value=1)),
        "ruc": pa.Column(str, pa.Check.str_matches(r"^\d{13}$"), nullable=True),
        "activo": pa.Column(float, pa.Check.ge(0)),
        "pasivo": pa.Column(float, pa.Check.ge(0)),
        "patrimonio": pa.Column(float),  # puede ser negativo
        "gasto_personal": pa.Column(float, pa.Check.ge(0)),
    },
    checks=pa.Check(
        # Activo = Pasivo + Patrimonio. Es la identidad que define un balance:
        # si no se cumple, el archivo no se leyó bien o la fuente está mal.
        lambda t: (t["activo"] - (t["pasivo"] + t["patrimonio"])).abs() <= TOLERANCIA_BALANCE,
        error="el activo no es igual al pasivo más el patrimonio",
    ),
    strict=False,
)


def leer_catalogo(ruta) -> dict[str, str]:
    cat = pd.read_csv(
        ruta,
        sep="\t",
        header=None,
        names=["codigo", "nombre"],
        dtype={"codigo": str},
        encoding="latin-1",
    )
    return dict(zip(cat["codigo"].str.strip(), cat["nombre"].str.strip(), strict=False))
