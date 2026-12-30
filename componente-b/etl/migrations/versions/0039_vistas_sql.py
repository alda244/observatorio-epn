"""Instala las vistas nativas sin eliminar objetos ni reescribir datos."""

from alembic import op

from etl.publicacion.vistas import instalar_todas

revision = "0039_vistas_sql"
down_revision = "0038_documents_profile_attrs"
branch_labels = depends_on = None


def upgrade():
    c = op.get_bind()
    c.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    # Conservar el OID, los permisos y las dependencias del propietario histórico.
    c.exec_driver_sql("ALTER ROLE rol_dbt RENAME TO rol_vistas")
    instalar_todas(c)


def downgrade():
    # Las vistas siguen siendo necesarias para el directorio de 0038.
    op.execute("ALTER ROLE rol_vistas RENAME TO rol_dbt")
