"""Separar diferencias crudas de conflictos entre representaciones comparables."""

from alembic import op

revision = "0012_core_comparable_claims"
down_revision = "0011_core_period_guard"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
CREATE VIEW core.attribute_claim WITH (security_invoker=true) AS
 SELECT o.company_id,o.fiscal_year,o.id AS observation_id,v.field,v.value,
 CASE WHEN v.field='size_original' THEN b.kind ELSE 'reported_code_or_value' END AS comparison_basis
 FROM core.observation o JOIN core.batch b ON b.execution_id=o.execution_id
 CROSS JOIN LATERAL (VALUES ('name',name),('ciiu',ciiu_normalized),('province',province),
 ('city',city),('canton',canton),('size_original',size_original),
 ('legal_status',legal_status),('company_type',company_type)) v(field,value)
 WHERE o.fiscal_year IS NOT NULL AND v.value IS NOT NULL;
CREATE VIEW core.attribute_difference WITH (security_invoker=true) AS
 SELECT company_id,fiscal_year,field,count(DISTINCT value) AS alternatives,
 jsonb_agg(DISTINCT value) AS values_observed,
 array_agg(DISTINCT observation_id) AS observation_ids
 FROM core.attribute_claim GROUP BY company_id,fiscal_year,field HAVING count(DISTINCT value)>1;
CREATE OR REPLACE VIEW core.attribute_conflict WITH (security_invoker=true) AS
 SELECT company_id,fiscal_year,field,count(DISTINCT value) AS alternatives,
 jsonb_agg(DISTINCT value) AS values_observed,
 array_agg(DISTINCT observation_id) AS observation_ids,comparison_basis
 FROM core.attribute_claim GROUP BY company_id,fiscal_year,field,comparison_basis
 HAVING count(DISTINCT value)>1;
GRANT SELECT ON core.attribute_claim,core.attribute_difference TO rol_analytics;
REVOKE ALL ON core.attribute_claim,core.attribute_difference
 FROM PUBLIC,rol_api,rol_serving_private;
""")


def downgrade():
    # La versión anterior no tiene la columna comparison_basis.
    op.execute("""
DROP VIEW core.attribute_conflict;
DROP VIEW core.attribute_difference;
CREATE VIEW core.attribute_conflict WITH (security_invoker=true) AS
 SELECT o.company_id,o.fiscal_year,v.field,count(DISTINCT v.value) AS alternatives,
 jsonb_agg(DISTINCT v.value) AS values_observed,array_agg(DISTINCT o.id) AS observation_ids
 FROM core.observation o CROSS JOIN LATERAL
 (VALUES ('name',name),('ciiu',ciiu_normalized),('province',province),('city',city),
 ('canton',canton),('size_original',size_original),('legal_status',legal_status),
 ('company_type',company_type)) v(field,value)
 WHERE fiscal_year IS NOT NULL AND v.value IS NOT NULL
 GROUP BY o.company_id,o.fiscal_year,v.field HAVING count(DISTINCT v.value)>1;
GRANT SELECT ON core.attribute_conflict TO rol_analytics;
DROP VIEW core.attribute_claim;
""")
