CREATE TABLE control.watermark_history (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 dataset_id text NOT NULL REFERENCES control.dataset(id),
 stage text NOT NULL CHECK(stage IN ('extraction','acceptance')),
 position bigint NOT NULL CHECK(position>=0), cursor jsonb NOT NULL,
 execution_id uuid NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(execution_id,dataset_id) REFERENCES control.execution(id,dataset_id),
 UNIQUE(dataset_id,stage,position)
);
INSERT INTO control.watermark_history(dataset_id,stage,position,cursor,execution_id)
SELECT dataset_id,stage,position,cursor,execution_id FROM control.watermark;
CREATE TRIGGER watermark_history_immutable BEFORE UPDATE OR DELETE ON control.watermark_history
FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE FUNCTION control.audit_watermark() RETURNS trigger LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 INSERT INTO control.watermark_history(dataset_id,stage,position,cursor,execution_id)
 VALUES(NEW.dataset_id,NEW.stage,NEW.position,NEW.cursor,NEW.execution_id);
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION control.audit_watermark() FROM PUBLIC;
CREATE TRIGGER watermark_audit AFTER INSERT OR UPDATE ON control.watermark
FOR EACH ROW EXECUTE FUNCTION control.audit_watermark();
GRANT SELECT ON control.watermark_history TO rol_control;
REVOKE ALL ON control.watermark_history FROM rol_api,PUBLIC;
CREATE OR REPLACE FUNCTION control.guard_result() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s text;
BEGIN
 SELECT status INTO s FROM control.execution WHERE id=NEW.execution_id FOR UPDATE;
 IF s IS DISTINCT FROM 'running' THEN RAISE EXCEPTION 'Execution is not running'; END IF;
 IF TG_TABLE_NAME='quarantine' THEN
   IF NOT EXISTS(SELECT 1 FROM control.resource WHERE id=NEW.resource_id AND area='quarantine')
   THEN RAISE EXCEPTION 'Quarantine requires a quarantine object'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION control.guard_watermark() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE s text;
BEGIN
 SELECT status INTO s FROM control.execution WHERE id=NEW.execution_id FOR UPDATE;
 IF NEW.stage='acceptance' AND s IS DISTINCT FROM 'succeeded' THEN RAISE EXCEPTION 'Only successful executions advance acceptance'; END IF;
 IF TG_OP='UPDATE' THEN
   IF NEW.position<OLD.position OR NEW.dataset_id<>OLD.dataset_id OR NEW.stage<>OLD.stage
   THEN RAISE EXCEPTION 'Watermark cannot regress or change identity'; END IF;
   IF NEW.position=OLD.position AND (NEW.cursor,NEW.execution_id) IS DISTINCT FROM (OLD.cursor,OLD.execution_id)
   THEN RAISE EXCEPTION 'Same position cannot change identity'; END IF;
 END IF;
 RETURN NEW;
END $$;
