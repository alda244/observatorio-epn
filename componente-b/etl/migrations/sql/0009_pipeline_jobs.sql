CREATE TABLE control.pipeline_job (
 id text PRIMARY KEY CHECK(id ~ '^[0-9a-f]{64}$'), source text NOT NULL,
 edition text NOT NULL, fiscal_year integer NOT NULL CHECK(fiscal_year BETWEEN 2012 AND 2100),
 mode text NOT NULL CHECK(mode IN ('real','mechanics')),
 code_sha256 text NOT NULL, spec jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE control.pipeline_checkpoint (
 job_id text NOT NULL REFERENCES control.pipeline_job(id),
 step text NOT NULL, result jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(job_id,step)
);
CREATE TABLE control.pipeline_attempt (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), job_id text NOT NULL REFERENCES control.pipeline_job(id),
 step text NOT NULL, airflow_run text NOT NULL, try_number integer NOT NULL CHECK(try_number>0),
 status text NOT NULL CHECK(status IN ('running','succeeded','failed')),
 reason text, started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 CHECK((status='running')=(finished_at IS NULL))
);
CREATE TABLE control.pipeline_observation (
 job_id text NOT NULL REFERENCES control.pipeline_job(id), fiscal_year integer NOT NULL,
 step text NOT NULL, entity_id bigint NOT NULL, payload jsonb NOT NULL,
 PRIMARY KEY(job_id,step,entity_id),
 CHECK((payload->>'year')::integer=fiscal_year)
);
CREATE INDEX pipeline_scope ON control.pipeline_job(source,edition,fiscal_year);
CREATE INDEX pipeline_attempt_job ON control.pipeline_attempt(job_id,step,status);
CREATE TRIGGER pipeline_job_immutable BEFORE UPDATE OR DELETE ON control.pipeline_job
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER pipeline_checkpoint_immutable BEFORE UPDATE OR DELETE ON control.pipeline_checkpoint
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER pipeline_observation_immutable BEFORE UPDATE OR DELETE ON control.pipeline_observation
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
REVOKE ALL ON control.pipeline_job,control.pipeline_checkpoint,control.pipeline_attempt,control.pipeline_observation FROM PUBLIC,rol_api,rol_serving_private;
