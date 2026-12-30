CREATE SCHEMA control AUTHORIZATION rol_datos;
REVOKE ALL ON SCHEMA control FROM PUBLIC;
REVOKE ALL ON SCHEMA control FROM rol_api;
CREATE TABLE control.source (
 id text PRIMARY KEY CHECK (length(btrim(id))>0),
 institution text NOT NULL CHECK (length(btrim(institution))>0),
 country text NOT NULL CHECK (country='EC'), created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE control.dataset (
 id text PRIMARY KEY, source_id text NOT NULL REFERENCES control.source(id),
 granularity text NOT NULL, population text NOT NULL,
 UNIQUE(id,source_id)
);
CREATE TABLE control.edition (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), dataset_id text NOT NULL REFERENCES control.dataset(id),
 edition_key text NOT NULL, contract_version text NOT NULL CHECK(contract_version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
 contract jsonb NOT NULL CHECK(jsonb_typeof(contract)='object'),
 period_start date NOT NULL, period_end date NOT NULL CHECK(period_end>=period_start),
 publication_state text NOT NULL DEFAULT 'not_published' CHECK(publication_state='not_published'),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(dataset_id,edition_key), UNIQUE(id,dataset_id)
);
CREATE TABLE control.resource (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), area text NOT NULL CHECK(area IN ('bronze','silver','quarantine','exports','documents','artifacts')),
 object_key text NOT NULL CHECK(object_key ~ '^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$' AND object_key !~ '(^|/)\.{1,2}(/|$)'),
 sha256 text NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'), bytes bigint NOT NULL CHECK(bytes>=0),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(area,object_key)
);
CREATE TABLE control.manifest (
 edition_id uuid NOT NULL REFERENCES control.edition(id), resource_id uuid NOT NULL REFERENCES control.resource(id),
 provenance jsonb NOT NULL CHECK(jsonb_typeof(provenance)='object'),
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(edition_id,resource_id)
);
CREATE TABLE control.execution (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), edition_id uuid NOT NULL,
 resource_id uuid NOT NULL, dataset_id text NOT NULL,
 external_key text NOT NULL CHECK(length(btrim(external_key))>0),
 status text NOT NULL DEFAULT 'running' CHECK(status IN ('running','succeeded','failed','rejected')),
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 extracted_count bigint NOT NULL DEFAULT 0 CHECK(extracted_count>=0),
 accepted_count bigint NOT NULL DEFAULT 0 CHECK(accepted_count>=0),
 quarantined_count bigint NOT NULL DEFAULT 0 CHECK(quarantined_count>=0), reason text,
 FOREIGN KEY(edition_id,resource_id) REFERENCES control.manifest(edition_id,resource_id),
 FOREIGN KEY(edition_id,dataset_id) REFERENCES control.edition(id,dataset_id),
 UNIQUE(dataset_id,external_key), UNIQUE(id,dataset_id),
 CHECK(accepted_count+quarantined_count<=extracted_count),
 CHECK((status='running')=(finished_at IS NULL)),
 CHECK(finished_at IS NULL OR finished_at>=started_at),
 CHECK(status NOT IN ('failed','rejected') OR (reason IS NOT NULL AND length(btrim(reason))>0 AND accepted_count=0))
);
CREATE TABLE control.quality_result (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 execution_id uuid NOT NULL REFERENCES control.execution(id), rule text NOT NULL CHECK(length(btrim(rule))>0),
 result text NOT NULL CHECK(result IN ('pass','warn','fail')), detail jsonb NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(execution_id,rule)
);
CREATE TABLE control.quarantine (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), execution_id uuid NOT NULL REFERENCES control.execution(id),
 resource_id uuid NOT NULL REFERENCES control.resource(id),
 reason text NOT NULL CHECK(length(btrim(reason))>0), row_count bigint NOT NULL CHECK(row_count>0),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(execution_id,resource_id,reason)
);
CREATE TABLE control.watermark (
 dataset_id text NOT NULL REFERENCES control.dataset(id),
 stage text NOT NULL CHECK(stage IN ('extraction','acceptance')),
 position bigint NOT NULL CHECK(position>=0), cursor jsonb NOT NULL,
 execution_id uuid NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(dataset_id,stage),
 FOREIGN KEY(execution_id,dataset_id) REFERENCES control.execution(id,dataset_id)
);
CREATE INDEX execution_edition_status ON control.execution(edition_id,status);
CREATE INDEX execution_started ON control.execution(started_at);
CREATE INDEX manifest_resource ON control.manifest(resource_id);
CREATE INDEX quarantine_execution ON control.quarantine(execution_id);
CREATE FUNCTION control.guard_result() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s text;
BEGIN
 SELECT status INTO s FROM control.execution WHERE id=NEW.execution_id FOR UPDATE;
 IF s IS DISTINCT FROM 'running' THEN RAISE EXCEPTION 'Execution is not running'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER quality_running BEFORE INSERT ON control.quality_result FOR EACH ROW EXECUTE FUNCTION control.guard_result();
CREATE TRIGGER quarantine_running BEFORE INSERT ON control.quarantine FOR EACH ROW EXECUTE FUNCTION control.guard_result();
CREATE FUNCTION control.guard_execution() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
   IF NEW.status<>'running' THEN RAISE EXCEPTION 'Start execution as running'; END IF;
 ELSE
   IF OLD.status<>'running' THEN RAISE EXCEPTION 'Terminal execution is immutable'; END IF;
   IF (NEW.id,NEW.dataset_id,NEW.edition_id,NEW.resource_id,NEW.external_key,NEW.started_at)
      IS DISTINCT FROM (OLD.id,OLD.dataset_id,OLD.edition_id,OLD.resource_id,OLD.external_key,OLD.started_at)
      THEN RAISE EXCEPTION 'Execution identity is immutable'; END IF;
 END IF;
 IF NEW.status='succeeded' THEN
   IF NOT EXISTS(SELECT 1 FROM control.quality_result WHERE execution_id=NEW.id)
      OR EXISTS(SELECT 1 FROM control.quality_result WHERE execution_id=NEW.id AND result='fail')
      OR NEW.extracted_count<>NEW.accepted_count+NEW.quarantined_count
      THEN RAISE EXCEPTION 'Quality gate or count reconciliation failed'; END IF;
 END IF;
 IF NEW.status<>'running' AND NEW.quarantined_count<>(SELECT coalesce(sum(row_count),0) FROM control.quarantine WHERE execution_id=NEW.id)
 THEN RAISE EXCEPTION 'Quarantine count mismatch'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER execution_guard BEFORE INSERT OR UPDATE ON control.execution FOR EACH ROW EXECUTE FUNCTION control.guard_execution();
CREATE FUNCTION control.guard_watermark() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s text;
BEGIN
 SELECT status INTO s FROM control.execution WHERE id=NEW.execution_id FOR UPDATE;
 IF NEW.stage='acceptance' AND s IS DISTINCT FROM 'succeeded' THEN RAISE EXCEPTION 'Only successful executions advance acceptance'; END IF;
 IF TG_OP='UPDATE' AND (NEW.position<OLD.position OR NEW.dataset_id<>OLD.dataset_id OR NEW.stage<>OLD.stage)
 THEN RAISE EXCEPTION 'Watermark cannot regress or change identity'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER watermark_guard BEFORE INSERT OR UPDATE ON control.watermark FOR EACH ROW EXECUTE FUNCTION control.guard_watermark();
CREATE FUNCTION control.immutable_row() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Control evidence is append-only'; END $$;
CREATE TRIGGER source_immutable BEFORE UPDATE OR DELETE ON control.source FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER dataset_immutable BEFORE UPDATE OR DELETE ON control.dataset FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER edition_immutable BEFORE UPDATE OR DELETE ON control.edition FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER resource_immutable BEFORE UPDATE OR DELETE ON control.resource FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER manifest_immutable BEFORE UPDATE OR DELETE ON control.manifest FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER quality_immutable BEFORE UPDATE OR DELETE ON control.quality_result FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER quarantine_immutable BEFORE UPDATE OR DELETE ON control.quarantine FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
REVOKE ALL ON ALL TABLES IN SCHEMA control FROM PUBLIC,rol_api;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA control FROM PUBLIC;
GRANT USAGE ON SCHEMA control TO rol_control;
GRANT SELECT,INSERT ON ALL TABLES IN SCHEMA control TO rol_control;
GRANT UPDATE(status,finished_at,extracted_count,accepted_count,quarantined_count,reason) ON control.execution TO rol_control;
GRANT UPDATE(position,cursor,execution_id,updated_at) ON control.watermark TO rol_control;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA control TO rol_control;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA control TO rol_control;
