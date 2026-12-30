-- Activation is metadata, never a copy of financial observations.
CREATE TABLE publication.gold_activation (
 channel text NOT NULL CHECK (channel = 'private'),
 generation bigint NOT NULL CHECK (generation > 0),
 release_id text NOT NULL REFERENCES gold.release(release_id),
 actor text NOT NULL CHECK (length(btrim(actor)) > 0),
 reason text NOT NULL CHECK (length(btrim(reason)) > 0),
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (channel, generation)
);
CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON publication.gold_activation
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
GRANT SELECT ON publication.gold_activation TO rol_dbt;
GRANT USAGE ON SCHEMA publication TO rol_dbt;
GRANT USAGE ON SCHEMA analytics TO rol_serving_private;
