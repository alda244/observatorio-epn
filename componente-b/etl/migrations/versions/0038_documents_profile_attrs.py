"""Documentos web por empresa y atributos ampliados del perfil corporativo.

Aditiva: `registro_empresa_fuente` admite la fuente `documento_web` (hechos extraídos de PDF
públicos enlazados desde el sitio verificado: URL, SHA-256, página y fragmento; nunca el archivo
completo) y `perfil_empresa` gana `atributos` (redes oficiales, certificaciones, fundación,
sucursales y tecnologías, cada uno con su procedencia). No toca Gold ni fórmulas."""

from alembic import op

revision = "0038_documents_profile_attrs"
down_revision = "0037_gold_measure_concept_index"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '30s';
        ALTER TABLE public.registro_empresa_fuente
          DROP CONSTRAINT registro_empresa_fuente_fuente_check,
          ADD CONSTRAINT registro_empresa_fuente_fuente_check
            CHECK (fuente = ANY (ARRAY['sri', 'sercop', 'scvs', 'documento_web']));
        ALTER TABLE public.perfil_empresa
          ADD COLUMN IF NOT EXISTS atributos jsonb NOT NULL DEFAULT '{}'::jsonb;
    """)


def downgrade():
    op.execute("""
        DELETE FROM public.registro_empresa_fuente WHERE fuente = 'documento_web';
        ALTER TABLE public.registro_empresa_fuente
          DROP CONSTRAINT registro_empresa_fuente_fuente_check,
          ADD CONSTRAINT registro_empresa_fuente_fuente_check
            CHECK (fuente = ANY (ARRAY['sri', 'sercop', 'scvs']));
        ALTER TABLE public.perfil_empresa DROP COLUMN IF EXISTS atributos;
    """)
