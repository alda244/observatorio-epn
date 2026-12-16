CREATE SCHEMA core AUTHORIZATION rol_datos;
REVOKE ALL ON SCHEMA core FROM PUBLIC,rol_api,rol_serving_private;
CREATE TABLE core.batch (
 execution_id uuid PRIMARY KEY REFERENCES control.execution(id),
 kind text NOT NULL CHECK(kind IN ('cohort','ranking','bi','directory','catalog')),
 mapping_version text NOT NULL CHECK(mapping_version='1.0.0'),
 created_at timestamptz NOT NULL DEFAULT now()
);
-- Una identidad interna por entidad ya existente. No duplica sus atributos vigentes.
CREATE TABLE core.company (
 id uuid PRIMARY KEY,
 expediente bigint NOT NULL UNIQUE REFERENCES public.empresa(expediente),
 evidence_execution_id uuid NOT NULL REFERENCES core.batch(execution_id),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE core.identifier (
 namespace text NOT NULL CHECK(namespace IN ('scvs.expediente','ec.ruc')),
 value text NOT NULL,
 company_id uuid NOT NULL REFERENCES core.company(id),
 evidence_execution_id uuid NOT NULL REFERENCES core.batch(execution_id),
 verification text NOT NULL CHECK(verification='exact_source_pair'),
 PRIMARY KEY(namespace,value), UNIQUE(company_id,namespace),
 CHECK((namespace='ec.ruc' AND value ~ '^[0-9]{13}$' AND value<>'0000000000000') OR
       (namespace='scvs.expediente' AND value ~ '^[1-9][0-9]*$'))
);
CREATE TABLE core.reference_item (
 execution_id uuid NOT NULL REFERENCES core.batch(execution_id),
 code text NOT NULL, label text NOT NULL, PRIMARY KEY(execution_id,code)
);
CREATE TABLE core.observation (
 id uuid PRIMARY KEY,
 company_id uuid NOT NULL REFERENCES core.company(id),
 execution_id uuid NOT NULL REFERENCES core.batch(execution_id),
 row_locator text NOT NULL, row_sha256 text NOT NULL CHECK(row_sha256 ~ '^[0-9a-f]{64}$'),
 fiscal_year integer CHECK(fiscal_year BETWEEN 2012 AND 2026),
 temporal_scope text NOT NULL CHECK(temporal_scope IN ('annual_report','capture_snapshot')),
 observed_on date NOT NULL,
 name text, constitution_date date, legal_status text, company_type text,
 size_original text, size_catalog_label text,
 size_catalog_execution_id uuid REFERENCES core.batch(execution_id),
 ciiu_original text, ciiu_normalized text, ciiu_revision text NOT NULL,
 ciiu_rule_version text NOT NULL,
 observed_category text CHECK(observed_category IN ('TEC','G','C','M','K')),
 ciiu_status text NOT NULL,
 region text, province text, province_code_original text, canton text, city text,
 raw_record jsonb NOT NULL CHECK(jsonb_typeof(raw_record)='object'),
 UNIQUE(execution_id,row_locator),
 CHECK((temporal_scope='annual_report')=(fiscal_year IS NOT NULL)),
 CHECK(constitution_date IS NULL OR constitution_date<=observed_on)
);
CREATE INDEX observation_company_period ON core.observation(company_id,fiscal_year);
CREATE INDEX observation_period_ciiu ON core.observation(fiscal_year,ciiu_normalized);
CREATE INDEX observation_execution ON core.observation(execution_id);
CREATE TABLE core.ciiu_catalog (
 id text PRIMARY KEY, institution text NOT NULL, revision text NOT NULL,
 edition text NOT NULL, evidence_execution_id uuid NOT NULL REFERENCES core.batch(execution_id),
 effective_from date, effective_to date,
 CHECK(effective_to IS NULL OR effective_from IS NULL OR effective_to>=effective_from),
 UNIQUE(institution,revision,edition)
);
CREATE TABLE core.ciiu_code (
 catalog_id text NOT NULL REFERENCES core.ciiu_catalog(id),
 original_code text NOT NULL, normalized_code text NOT NULL,
 description text NOT NULL, parent_normalized text,
 parent_present boolean NOT NULL, extraction_status text NOT NULL,
 PRIMARY KEY(catalog_id,original_code)
);
CREATE INDEX ciiu_lookup ON core.ciiu_code(catalog_id,normalized_code);
CREATE TABLE core.ciiu_correspondence (
 source_catalog text NOT NULL, source_code text NOT NULL,
 target_catalog text NOT NULL, target_code text NOT NULL,
 method text NOT NULL CHECK(method IN ('code_presence_candidate','official_crosswalk')),
 verified_equivalence boolean NOT NULL DEFAULT false,
 evidence_execution_id uuid NOT NULL REFERENCES core.batch(execution_id),
 PRIMARY KEY(source_catalog,source_code,target_catalog,target_code),
 FOREIGN KEY(source_catalog,source_code) REFERENCES core.ciiu_code(catalog_id,original_code),
 FOREIGN KEY(target_catalog,target_code) REFERENCES core.ciiu_code(catalog_id,original_code),
 CHECK(NOT verified_equivalence OR method='official_crosswalk')
);
CREATE VIEW core.company_history WITH (security_invoker=true) AS
 SELECT o.*, c.expediente,e.grupo AS cohort_category_2025,e.en_piloto,
        d.source_id,d.id AS dataset_id,ed.edition_key,r.sha256 AS source_sha256,
        r.id AS resource_id,r.area,r.object_key,ed.contract_version
 FROM core.observation o JOIN core.company c ON c.id=o.company_id
 JOIN public.empresa e USING(expediente)
 JOIN control.execution x ON x.id=o.execution_id
 JOIN control.edition ed ON ed.id=x.edition_id
 JOIN control.dataset d ON d.id=ed.dataset_id
 JOIN control.resource r ON r.id=x.resource_id;
-- Solo diferencias dentro del mismo ejercicio; nunca convierte diferencias en una resolución.
CREATE VIEW core.attribute_conflict WITH (security_invoker=true) AS
 SELECT company_id,fiscal_year,v.field,count(DISTINCT v.value) AS alternatives,
        jsonb_agg(DISTINCT v.value) AS values_observed,
        array_agg(DISTINCT o.id) AS observation_ids
 FROM core.observation o CROSS JOIN LATERAL
 (VALUES ('name',name),('ciiu',ciiu_normalized),('province',province),
 ('city',city),('canton',canton),('size_original',size_original),
 ('legal_status',legal_status),('company_type',company_type)) v(field,value)
 WHERE fiscal_year IS NOT NULL AND v.value IS NOT NULL
 GROUP BY company_id,fiscal_year,v.field HAVING count(DISTINCT v.value)>1;
CREATE VIEW core.identifier_conflict WITH (security_invoker=true) AS
 SELECT o.id AS observation_id,c.expediente,o.execution_id,
        o.raw_record->>'ruc' AS claimed_ruc,i.value AS verified_ruc
 FROM core.observation o JOIN core.company c ON c.id=o.company_id
 JOIN core.identifier i ON i.company_id=c.id AND i.namespace='ec.ruc'
 WHERE nullif(btrim(o.raw_record->>'ruc'),'') IS NOT NULL
 AND btrim(o.raw_record->>'ruc')<>i.value;
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['batch','company','identifier','reference_item','observation','ciiu_catalog',
                         'ciiu_code','ciiu_correspondence'] LOOP
  EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON core.%I '
    'FOR EACH ROW EXECUTE FUNCTION control.immutable_row()',t);
 END LOOP;
END $$;
GRANT USAGE ON SCHEMA core TO rol_analytics;
GRANT SELECT ON ALL TABLES IN SCHEMA core TO rol_analytics;
REVOKE ALL ON ALL TABLES IN SCHEMA core FROM PUBLIC,rol_api,rol_serving_private;
