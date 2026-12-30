CREATE TABLE staging.history_load (
 id text PRIMARY KEY CHECK(id ~ '^[0-9a-f]{64}$'), contract_id text NOT NULL REFERENCES control.financial_contract(id),
 resource_id uuid NOT NULL REFERENCES control.resource(id), execution_id uuid NOT NULL REFERENCES control.execution(id),
 edition_id uuid NOT NULL REFERENCES control.edition(id), fiscal_year integer NOT NULL CHECK(fiscal_year BETWEEN 2012 AND 2026),
 family text NOT NULL CHECK(family IN ('bi','ranking')), silver_resource_id uuid NOT NULL REFERENCES control.resource(id),
 quarantine_resource_id uuid REFERENCES control.resource(id), row_count bigint NOT NULL, accepted_count bigint NOT NULL,
 rejected_count bigint NOT NULL, conflict_count bigint NOT NULL,
 CHECK(row_count=accepted_count+rejected_count+conflict_count), UNIQUE(contract_id,fiscal_year,silver_resource_id)
);
CREATE TABLE staging.history_silver (
 batch_id text NOT NULL REFERENCES staging.history_load(id), source_locator text NOT NULL,
 company_id uuid NOT NULL REFERENCES core.company(id), expediente bigint NOT NULL,
 fiscal_year integer NOT NULL CHECK(fiscal_year BETWEEN 2012 AND 2026), row_sha256 text NOT NULL,
 semantic_sha256 text NOT NULL, row_state text NOT NULL CHECK(row_state IN ('accepted','rejected','conflict')),
 row_reasons jsonb NOT NULL, states jsonb NOT NULL, raw_record jsonb NOT NULL,
 grupo text NOT NULL CHECK(grupo IN ('TEC','G','C','M','K')),en_piloto boolean NOT NULL,
 ciiu_observado text,grupo_observado text,province_original text,
 "activo" numeric(38,6),
 "activos" numeric(38,6),
 "amortizaciones" numeric(38,6),
 "apalancamiento" numeric(38,12),
 "apalancamiento_c_l_plazo" numeric(38,12),
 "apalancamiento_financiero" numeric(38,12),
 "cobertura_interes" numeric(38,12),
 "costos_ventas_prod" numeric(38,6),
 "depreciaciones" numeric(38,6),
 "deuda_total" numeric(38,6),
 "deuda_total_c_plazo" numeric(38,6),
 "empleados" numeric(38,0),
 "end_activo" numeric(38,12),
 "end_activo_fijo" numeric(38,12),
 "end_corto_plazo" numeric(38,12),
 "end_largo_plazo" numeric(38,12),
 "end_patrimonial" numeric(38,12),
 "end_patrimonial_ct" numeric(38,12),
 "end_patrimonial_nct" numeric(38,12),
 "fortaleza_patrimonial" numeric(38,12),
 "gastos_admin_ventas" numeric(38,6),
 "gastos_financieros" numeric(38,6),
 "impac_carga_finan" numeric(38,12),
 "impac_gasto_a_v" numeric(38,12),
 "impuesto_renta" numeric(38,6),
 "ingreso_total" numeric(38,6),
 "ingresos_totales" numeric(38,6),
 "ingresos_ventas" numeric(38,6),
 "ir_causado" numeric(38,6),
 "liquidez_corriente" numeric(38,12),
 "margen_bruto" numeric(38,12),
 "margen_operacional" numeric(38,12),
 "n_empleados" numeric(38,0),
 "patrimonio" numeric(38,6),
 "per_med_cobranza" numeric(38,12),
 "per_med_pago" numeric(38,12),
 "prueba_acida" numeric(38,12),
 "rent_neta_activo" numeric(38,12),
 "rent_neta_ventas" numeric(38,12),
 "rent_ope_activo" numeric(38,12),
 "rent_ope_patrimonio" numeric(38,12),
 "roa" numeric(38,12),
 "roe" numeric(38,12),
 "rot_activo_fijo" numeric(38,12),
 "rot_cartera" numeric(38,12),
 "rot_ventas" numeric(38,12),
 "total_gastos" numeric(38,6),
 "utilidad_an_imp" numeric(38,6),
 "utilidad_antes_impuesto" numeric(38,6),
 "utilidad_ejercicio" numeric(38,6),
 "utilidad_neta" numeric(38,6),
 "ventas" numeric(38,6), PRIMARY KEY(batch_id,source_locator)
);
CREATE INDEX history_silver_company_year ON staging.history_silver(company_id,fiscal_year,batch_id);
CREATE INDEX history_silver_state ON staging.history_silver(batch_id,row_state,expediente);
REVOKE ALL ON SCHEMA analytics FROM PUBLIC,rol_api,rol_serving_private;
GRANT USAGE,CREATE ON SCHEMA analytics TO rol_dbt;
ALTER DEFAULT PRIVILEGES FOR ROLE rol_dbt IN SCHEMA analytics GRANT SELECT ON TABLES TO rol_release;
GRANT USAGE ON SCHEMA staging,core,control TO rol_analytics;
GRANT SELECT ON staging.history_load,staging.history_silver,control.financial_contract,control.financial_variable TO rol_analytics,rol_release;
REVOKE ALL ON staging.history_load,staging.history_silver FROM PUBLIC,rol_api,rol_serving_private;
CREATE TRIGGER history_load_immutable BEFORE UPDATE OR DELETE ON staging.history_load
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
CREATE TRIGGER history_silver_immutable BEFORE UPDATE OR DELETE ON staging.history_silver
 FOR EACH ROW EXECUTE FUNCTION control.immutable_row();
