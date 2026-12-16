CREATE SCHEMA publication AUTHORIZATION rol_datos;
REVOKE ALL ON SCHEMA publication FROM PUBLIC,rol_api;
CREATE TABLE publication.product (
 id text PRIMARY KEY CHECK(length(btrim(id))>0),
 definition jsonb NOT NULL CHECK(jsonb_typeof(definition)='object')
);
CREATE TABLE publication.build (
 id uuid PRIMARY KEY,
 kind text NOT NULL CHECK(kind IN ('dbt','synthetic')),
 seal jsonb NOT NULL CHECK(jsonb_typeof(seal)='object'),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE publication.release (
 id uuid PRIMARY KEY,
 product_id text NOT NULL REFERENCES publication.product(id),
 period text NOT NULL, population text NOT NULL,
 build_id uuid NOT NULL REFERENCES publication.build(id),
 identity_sha256 text NOT NULL UNIQUE CHECK(identity_sha256 ~ '^[0-9a-f]{64}$'),
 manifest jsonb NOT NULL CHECK(jsonb_typeof(manifest)='object'),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(id,product_id,period,population)
);
CREATE TABLE publication.release_input (
 release_id uuid NOT NULL REFERENCES publication.release(id),
 slot text NOT NULL,
 resource_id uuid NOT NULL REFERENCES control.resource(id),
 edition_id uuid NOT NULL REFERENCES control.edition(id),
 execution_id uuid NOT NULL REFERENCES control.execution(id),
 contract jsonb NOT NULL,
 PRIMARY KEY(release_id,slot),
 FOREIGN KEY(edition_id,resource_id) REFERENCES control.manifest(edition_id,resource_id)
);
CREATE TABLE publication.distribution (
 release_id uuid NOT NULL REFERENCES publication.release(id),
 audience text NOT NULL CHECK(audience IN ('private','public')),
 format text NOT NULL CHECK(format IN ('csv','parquet','dictionary','methodology','manifest')),
 resource_id uuid NOT NULL REFERENCES control.resource(id),
 PRIMARY KEY(release_id,format,audience)
);
CREATE TABLE publication.active (
 product_id text NOT NULL, period text NOT NULL, population text NOT NULL,
 channel text NOT NULL CHECK(channel IN ('private','public')),
 release_id uuid NOT NULL,
 generation bigint NOT NULL CHECK(generation>0),
 PRIMARY KEY(product_id,period,population,channel),
 FOREIGN KEY(release_id,product_id,period,population)
 REFERENCES publication.release(id,product_id,period,population)
);
CREATE TABLE publication.event (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 product_id text NOT NULL, period text NOT NULL, population text NOT NULL,
 channel text NOT NULL CHECK(channel IN ('private','public')),
 generation bigint NOT NULL, action text NOT NULL CHECK(action IN ('promote','rollback')),
 previous_id uuid REFERENCES publication.release(id),
 release_id uuid NOT NULL REFERENCES publication.release(id),
 actor text NOT NULL CHECK(length(btrim(actor))>0),
 reason text NOT NULL CHECK(length(btrim(reason))>0),
 payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(product_id,period,population,channel,generation)
);
CREATE INDEX release_build ON publication.release(build_id);
CREATE INDEX distribution_resource ON publication.distribution(resource_id);
CREATE INDEX event_channel_id ON publication.event(channel,id);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['product','build','release','release_input','distribution','event'] LOOP
 EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON publication.%I FOR EACH ROW EXECUTE FUNCTION control.immutable_row()',t);
 END LOOP;
END $$;
-- El servicio de publicación es privilegiado y separado de lectores/API/dbt.
GRANT USAGE ON SCHEMA publication,control,staging,analytics TO rol_release;
GRANT SELECT,INSERT ON ALL TABLES IN SCHEMA publication TO rol_release;
GRANT UPDATE ON publication.active TO rol_release;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA publication TO rol_release;
GRANT SELECT ON ALL TABLES IN SCHEMA control,staging TO rol_release;
GRANT INSERT ON control.resource TO rol_release;

CREATE FUNCTION publication.guard_active() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (SELECT (manifest->>'quality_approved')::boolean FROM publication.release WHERE id=NEW.release_id) IS DISTINCT FROM true
 THEN RAISE EXCEPTION 'Release sin calidad aprobada'; END IF;
 IF NEW.channel='public' THEN
  IF NOT EXISTS(SELECT 1 FROM publication.release_input WHERE release_id=NEW.release_id)
   OR EXISTS(SELECT 1 FROM publication.release_input WHERE release_id=NEW.release_id AND
     (contract->>'reuse_status' IS DISTINCT FROM 'authorized' OR coalesce(contract->>'license_id','')='' OR coalesce(contract->>'reuse_evidence','')=''))
   OR (SELECT count(*) FROM publication.distribution d JOIN control.resource r ON r.id=d.resource_id
        WHERE d.release_id=NEW.release_id AND audience='public' AND r.area='exports')<>5
  THEN RAISE EXCEPTION 'Publicación sin autorización o distribuciones'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER active_guard BEFORE INSERT OR UPDATE ON publication.active
 FOR EACH ROW EXECUTE FUNCTION publication.guard_active();
