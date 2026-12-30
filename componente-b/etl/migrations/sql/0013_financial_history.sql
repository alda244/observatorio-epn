CREATE TABLE control.financial_contract (
 id text PRIMARY KEY CHECK(id ~ '^[0-9a-f]{64}$'), version text NOT NULL,
 family text NOT NULL CHECK(family IN ('ranking','bi','detailed','sector')),
 definition jsonb NOT NULL, resource_id uuid NOT NULL REFERENCES control.resource(id),
 publication_eligible boolean NOT NULL DEFAULT false CHECK(NOT publication_eligible)
);
CREATE TABLE control.financial_variable (
 contract_id text NOT NULL REFERENCES control.financial_contract(id), source_field text NOT NULL,
 kind text NOT NULL CHECK(kind IN ('metadata','amount','ratio','employment')),
 definition jsonb NOT NULL, PRIMARY KEY(contract_id,source_field),
 UNIQUE(contract_id,source_field,kind)
);
CREATE TABLE control.financial_preparation (
 scope_sha256 text NOT NULL, kind text NOT NULL, record_sha256 text NOT NULL,
 data jsonb NOT NULL, PRIMARY KEY(scope_sha256,kind,record_sha256)
);
CREATE TABLE staging.history_trial_batch (
 id text PRIMARY KEY CHECK(id ~ '^[0-9a-f]{64}$'),
 execution_id uuid NOT NULL REFERENCES control.execution(id),
 contract_id text NOT NULL REFERENCES control.financial_contract(id),
 scope text NOT NULL CHECK(scope='HISTORY_TYPED_TRIAL_NOT_RELEASE'), UNIQUE(id,contract_id)
);
CREATE TABLE staging.history_trial_observation (
 id uuid PRIMARY KEY, batch_id text NOT NULL REFERENCES staging.history_trial_batch(id),
 company_id uuid NOT NULL REFERENCES core.company(id), fiscal_year integer NOT NULL
 CHECK(fiscal_year BETWEEN 2012 AND 2026), source_locator text NOT NULL,
 row_sha256 text NOT NULL CHECK(row_sha256 ~ '^[0-9a-f]{64}$'),
 row_reasons jsonb NOT NULL, UNIQUE(batch_id,source_locator), UNIQUE(id,batch_id)
);
CREATE TABLE staging.history_trial_measure (
 observation_id uuid NOT NULL, batch_id text NOT NULL, contract_id text NOT NULL,
 source_field text NOT NULL, kind text NOT NULL CHECK(kind<>'metadata'),
 original_token text, amount numeric(38,6), ratio numeric(38,12), employment numeric(38,0),
 value_status text CHECK(value_status IN ('observed','missing','not_reported','not_applicable')),
 decision text NOT NULL CHECK(decision IN ('accepted','missing','withheld','reported_only','rejected')),
 reason text, evidence text,
 PRIMARY KEY(observation_id,source_field),
 FOREIGN KEY(observation_id,batch_id) REFERENCES staging.history_trial_observation(id,batch_id),
 FOREIGN KEY(batch_id,contract_id) REFERENCES staging.history_trial_batch(id,contract_id),
 FOREIGN KEY(contract_id,source_field,kind)
 REFERENCES control.financial_variable(contract_id,source_field,kind),
 CHECK((amount IS NULL OR kind='amount') AND (ratio IS NULL OR kind='ratio')
 AND (employment IS NULL OR kind='employment')),
 CHECK((value_status='observed' AND num_nonnulls(amount,ratio,employment)=1) OR
 (value_status IS DISTINCT FROM 'observed' AND num_nonnulls(amount,ratio,employment)=0)),
 CHECK(value_status IS NOT NULL OR decision='rejected'),
 CHECK(value_status NOT IN ('not_reported','not_applicable') OR nullif(btrim(evidence),'') IS NOT NULL),
 CHECK(decision NOT IN ('withheld','rejected','reported_only') OR reason IS NOT NULL)
);
CREATE INDEX history_trial_company_year ON staging.history_trial_observation(company_id,fiscal_year);
CREATE INDEX history_trial_decision ON staging.history_trial_measure(batch_id,decision);
DO $$ DECLARE r text; BEGIN
 FOREACH r IN ARRAY ARRAY['control.financial_contract','control.financial_variable',
 'control.financial_preparation','staging.history_trial_batch',
 'staging.history_trial_observation','staging.history_trial_measure'] LOOP
 EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON %s '
 'FOR EACH ROW EXECUTE FUNCTION control.immutable_row()',r);
 EXECUTE format('REVOKE ALL ON %s FROM PUBLIC,rol_api,rol_serving_private',r);
 END LOOP;
END $$;
GRANT SELECT ON control.financial_contract,control.financial_variable,
 staging.history_trial_batch,staging.history_trial_observation,staging.history_trial_measure TO rol_analytics;
