CREATE SCHEMA serving AUTHORIZATION rol_datos;
REVOKE ALL ON SCHEMA serving FROM PUBLIC;
CREATE TABLE serving.release_index (
 release_id uuid PRIMARY KEY REFERENCES publication.release(id),
 parquet_sha256 text NOT NULL CHECK(parquet_sha256 ~ '^[0-9a-f]{64}$'),
 record_count bigint NOT NULL CHECK(record_count>0),
 kind text NOT NULL CHECK(kind IN ('scvs_financial','synthetic')),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE serving.record (
 release_id uuid NOT NULL REFERENCES serving.release_index(release_id),
 entity_id bigint NOT NULL CHECK(entity_id>0), fiscal_year integer NOT NULL,
 category text CHECK(category IN ('TEC','G','C','M','K')), in_pilot boolean,
 payload jsonb NOT NULL,
 PRIMARY KEY(release_id,entity_id,fiscal_year)
);
CREATE INDEX record_category_key ON serving.record(release_id,category,entity_id);
CREATE INDEX record_pilot_key ON serving.record(release_id,in_pilot,entity_id);
CREATE TRIGGER index_immutable BEFORE UPDATE OR DELETE ON serving.release_index
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER record_immutable BEFORE UPDATE OR DELETE ON serving.record
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
GRANT USAGE ON SCHEMA serving TO rol_release,rol_api,rol_serving_private;
GRANT SELECT,INSERT ON serving.release_index,serving.record TO rol_release;
-- Las vistas son el límite SQL: versiones sin promoción no son visibles.
CREATE VIEW serving.v_public_versions WITH(security_barrier=true) AS
 SELECT r.id AS release_id,r.product_id,r.period,r.population,r.manifest,i.kind,i.record_count,
 (SELECT max(generation) FROM publication.event e WHERE e.release_id=r.id AND e.channel='public') AS generation
 FROM publication.release r JOIN serving.release_index i ON i.release_id=r.id
 WHERE EXISTS(SELECT 1 FROM publication.event e WHERE e.release_id=r.id AND e.channel='public')
 AND (r.manifest->>'publication_eligible')::boolean
 AND NOT EXISTS(SELECT 1 FROM publication.release_input x WHERE x.release_id=r.id AND
  (x.contract->>'reuse_status' IS DISTINCT FROM 'authorized' OR coalesce(x.contract->>'license_id','')='' OR coalesce(x.contract->>'reuse_evidence','')=''));
CREATE VIEW serving.v_private_versions WITH(security_barrier=true) AS
 SELECT r.id AS release_id,r.product_id,r.period,r.population,r.manifest,i.kind,i.record_count,
 (SELECT max(generation) FROM publication.event e WHERE e.release_id=r.id AND e.channel='private') AS generation
 FROM publication.release r JOIN serving.release_index i ON i.release_id=r.id
 WHERE EXISTS(SELECT 1 FROM publication.event e WHERE e.release_id=r.id AND e.channel='private');
CREATE VIEW serving.v_public_active WITH(security_barrier=true) AS
 SELECT v.*,a.generation AS active_generation FROM publication.active a
 JOIN serving.v_public_versions v ON v.release_id=a.release_id WHERE a.channel='public';
CREATE VIEW serving.v_private_active WITH(security_barrier=true) AS
 SELECT v.*,a.generation AS active_generation FROM publication.active a
 JOIN serving.v_private_versions v ON v.release_id=a.release_id WHERE a.channel='private';
CREATE VIEW serving.v_public_records WITH(security_barrier=true) AS
 SELECT d.* FROM serving.record d JOIN serving.v_public_versions v ON v.release_id=d.release_id;
CREATE VIEW serving.v_private_records WITH(security_barrier=true) AS
 SELECT d.* FROM serving.record d JOIN serving.v_private_versions v ON v.release_id=d.release_id;
CREATE VIEW serving.v_public_distributions WITH(security_barrier=true) AS
 SELECT d.release_id,d.format,r.area,r.object_key,r.sha256,r.bytes
 FROM publication.distribution d JOIN control.resource r ON r.id=d.resource_id
 JOIN serving.v_public_versions v ON v.release_id=d.release_id
 WHERE d.audience='public' AND r.area='exports';
CREATE VIEW serving.v_private_distributions WITH(security_barrier=true) AS
 SELECT d.release_id,d.format,r.area,r.object_key,r.sha256,r.bytes
 FROM publication.distribution d JOIN control.resource r ON r.id=d.resource_id
 JOIN serving.v_private_versions v ON v.release_id=d.release_id
 WHERE d.audience='private' AND r.area='artifacts';
GRANT SELECT ON serving.v_public_versions,serving.v_public_active,
 serving.v_public_records,serving.v_public_distributions TO rol_api;
GRANT SELECT ON serving.v_private_versions,serving.v_private_active,
 serving.v_private_records,serving.v_private_distributions TO rol_serving_private;
