"""Vincular observaciones con período/captura del contrato y cerrar batches aceptados."""

from alembic import op

revision = "0011_core_period_guard"
down_revision = "0010_core_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
CREATE FUNCTION core.guard_observation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s text; a date; b date; captured date;
BEGIN
 SELECT x.status,e.period_start,e.period_end,(e.contract->>'captured_on')::date
 INTO s,a,b,captured FROM control.execution x
 JOIN control.edition e ON e.id=x.edition_id WHERE x.id=NEW.execution_id;
 IF s IS DISTINCT FROM 'running' THEN RAISE EXCEPTION 'Batch is not running'; END IF;
 IF NEW.observed_on IS DISTINCT FROM captured THEN
   RAISE EXCEPTION 'Capture date differs from source contract'; END IF;
 IF NEW.fiscal_year IS NOT NULL AND
    (NEW.fiscal_year<extract(year FROM a) OR NEW.fiscal_year>extract(year FROM b)) THEN
   RAISE EXCEPTION 'Fiscal period differs from source edition'; END IF;
 IF NEW.constitution_date IS NOT NULL AND NEW.fiscal_year IS NOT NULL THEN
   RAISE EXCEPTION 'Constitution claim requires its own dated snapshot'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER observation_contract BEFORE INSERT ON core.observation
 FOR EACH ROW EXECUTE FUNCTION core.guard_observation();
""")


def downgrade():
    op.execute(
        "DROP TRIGGER observation_contract ON core.observation; "
        "DROP FUNCTION core.guard_observation()"
    )
