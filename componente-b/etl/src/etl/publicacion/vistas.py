"""Vistas de lectura en PostgreSQL. Las cifras provienen del contrato Gold validado."""

from importlib.resources import files

from sqlalchemy import text

from etl.bd.connection import require_local_postgres
from etl.publicacion.gold_schema import CONTRACT

PRUEBAS_GOLD = ("gold_dataset_keys", "gold_release_counts", "gold_semantic_states")
PIB = "select anio, millones_usd, metodo, fuentes from public.bce_pib_nominal"


def _sql(nombre):
    return files("etl.publicacion").joinpath(f"sql/{nombre}.sql").read_text(encoding="utf-8")


def vistas_gold():
    """Proyecta solo las columnas y las claves públicas del contrato versionado."""
    vistas = {"gold_release": _sql("gold_release")}
    claves = []
    for nombre, tabla in CONTRACT["tables"].items():
        campos = ", ".join(f'g."{campo["name"]}"' for campo in tabla["fields"])
        vistas["gold_" + nombre] = f"""
            select r.release_id, a.artifact_path, g.artifact_row, {campos},
                   g.artifact_id, g.release_key
            from public.gold_{nombre} g
            join public.gold_release r using (release_key)
            join public.gold_artifact a using (release_key, artifact_id)
            where r.integration_state = 'validated'"""
        columnas = ["artifact_id" if k == "artifact_path" else k for k in tabla["key"]]
        claves.append(f"('{nombre}', ARRAY{columnas!r}::text[])")
    vistas["gold_dataset"] = f"""
        with logical_keys(dataset, key_columns) as (values {", ".join(claves)})
        select r.release_id, r.release_key, a.dataset, sum(a.row_count)::bigint as rows,
               k.key_columns
        from public.gold_artifact a
        join public.gold_release r using (release_key)
        left join logical_keys k on k.dataset = a.dataset
        where r.integration_state = 'validated'
        group by r.release_id, r.release_key, a.dataset, k.key_columns"""
    return vistas


def instalar_vistas(conexion, vistas):
    """Los nombres y consultas son internos. Conservar dependencias y permisos existentes."""
    for nombre, consulta in vistas.items():
        vista = f"public.v_{nombre}"
        conexion.exec_driver_sql(f"CREATE OR REPLACE VIEW {vista} AS {consulta}")
        conexion.exec_driver_sql(f"GRANT SELECT ON {vista} TO rol_serving_private, rol_release")
        conexion.exec_driver_sql(f"ALTER VIEW {vista} OWNER TO rol_vistas")


def vistas_publicacion():
    return {
        **vistas_gold(),
        "sercop_adjudicacion_anual_entidad": _sql("sercop_adjudicacion_anual_entidad"),
        "sri_empresa_resumen": _sql("sri_empresa_resumen"),
    }


def instalar_todas(conexion):
    instalar_vistas(conexion, {**vistas_publicacion(), "bce_pib_anual": PIB})


def _validar(conexion, prueba, **parametros):
    consulta = text(_sql("validar_" + prueba) + "\nLIMIT 1")
    error = conexion.execute(consulta, parametros).first()
    if error is not None:
        raise ValueError(f"Falló {prueba}: {error[0]}")


def construir_pib(engine):
    with engine.begin() as c:
        require_local_postgres(c)
        instalar_vistas(c, {"bce_pib_anual": PIB})
        _validar(c, "bce_cobertura")


def construir_gold(engine, huella, *, solo_vistas=False, solo_pruebas=False):
    if solo_vistas and solo_pruebas:
        raise ValueError("Seleccione solo vistas o solo pruebas")
    vistas = {} if solo_pruebas else vistas_publicacion()
    with engine.begin() as c:
        if solo_pruebas:
            c.exec_driver_sql("SET TRANSACTION READ ONLY")
        require_local_postgres(c)
        if not c.scalar(
            text("""SELECT 1 FROM public.gold_release
                WHERE release_id=:id AND integration_state='validated'"""),
            {"id": huella},
        ):
            raise ValueError("La versión Gold debe estar cargada y validada")
        if not solo_pruebas:
            instalar_vistas(c, vistas)
        if not solo_vistas:
            for prueba in PRUEBAS_GOLD:
                _validar(c, prueba, huella=huella)
    return {
        "status": "gold_views_projected_tests_pending"
        if solo_vistas
        else ("gold_sql_tests_passed" if solo_pruebas else "gold_sql_build_passed"),
        "fingerprint": huella,
        "models": len(vistas),
        "tests": 0 if solo_vistas else len(PRUEBAS_GOLD),
    }
