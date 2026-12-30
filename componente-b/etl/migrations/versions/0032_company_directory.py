"""Consolidate the active cohort without requiring a corporate website."""

from alembic import op
from sqlalchemy import text

revision = "0032_company_directory"
down_revision = "0031_registry_analytics_read"
branch_labels = depends_on = None


def upgrade():
    # El directorio requiere estas vistas incluso en instalaciones sin datos previos.
    from etl.publicacion.vistas import vistas_gold

    c = op.get_bind()
    for nombre in ("gold_empresa", "gold_release"):
        if not c.scalar(text("SELECT to_regclass(:nombre)"), {"nombre": "public.v_" + nombre}):
            c.exec_driver_sql(f"CREATE VIEW public.v_{nombre} AS {vistas_gold()[nombre]}")
    op.execute("""
    ALTER TABLE public.registro_empresa_fuente
      DROP CONSTRAINT registro_empresa_fuente_fuente_check,
      ADD CHECK (fuente IN ('sri','sercop','scvs'));
    ALTER TABLE public.perfil_empresa
      ALTER COLUMN dominio DROP NOT NULL,
      ALTER COLUMN capturado_en DROP NOT NULL,
      DROP CONSTRAINT perfil_empresa_estado_descubrimiento,
      ADD CONSTRAINT perfil_empresa_estado_descubrimiento CHECK (
        estado_descubrimiento IN ('verificado','ambiguo','no_encontrado',
                                  'restringido','pendiente_revision')
        AND (estado_descubrimiento <> 'verificado' OR dominio IS NOT NULL));
    CREATE VIEW public.v_ficha_empresa AS
    SELECT e.release_id, e.release_key, e.expediente, e.ruc_referencia AS ruc,
        e.nombre AS razon_social, e.categoria_referencia AS sector, e.ciiu, e.ventas, e.anio,
        d.datos->>'estado_societario' AS estado_societario,
        d.datos->>'provincia' AS provincia, d.datos->>'canton' AS canton,
        d.datos->>'ciudad' AS ciudad, d.datos->>'tipo' AS tipo_compania,
        d.periodo AS corte_directorio, d.archivo_sha256 AS sha256_directorio,
        s.nombre_comercial, s.actividad_economica, s.estado_contribuyente,
        s.establecimientos, s.ciiu_sri,
        coalesce(p.estado_descubrimiento,'pendiente_revision') AS estado_web,
        p.evidencia_descubrimiento AS evidencia_web,
        CASE WHEN p.estado_descubrimiento='verificado' THEN p.sitio_web END AS sitio_web
    FROM public.v_gold_empresa e JOIN public.v_gold_release r USING(release_key,release_id)
    LEFT JOIN public.perfil_empresa p ON p.expediente=e.expediente
        AND p.ruc_referencia=e.ruc_referencia
    LEFT JOIN public.registro_empresa_fuente d ON d.fuente='scvs'
        AND d.clave=e.expediente::text AND d.ruc=e.ruc_referencia
    LEFT JOIN LATERAL (
        SELECT mode() WITHIN GROUP (ORDER BY nullif(datos->>'nombre_comercial',''))
                AS nombre_comercial,
            mode() WITHIN GROUP (ORDER BY nullif(datos->>'actividad_economica',''))
                AS actividad_economica,
            mode() WITHIN GROUP (ORDER BY nullif(datos->>'estado_contribuyente',''))
                AS estado_contribuyente,
            mode() WITHIN GROUP (ORDER BY nullif(datos->>'ciiu','')) AS ciiu_sri,
            nullif(count(*),0) AS establecimientos
        FROM public.registro_empresa_fuente
        WHERE fuente='sri' AND expediente=e.expediente AND ruc=e.ruc_referencia
    ) s ON true WHERE r.active AND e.anio=2025;
    """)


def downgrade():
    raise RuntimeError("La reversión descartaría registros oficiales y estados de descubrimiento")
