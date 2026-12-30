with expected as (
 select release_id, manifest from public.gold_release
 where integration_state='validated'
 and release_id=:huella
)
select 'missing_or_unvalidated_release' as failure where not exists(select 1 from expected)
union all
select 'company_year_count' from expected e where
 (select count(*) from public.v_gold_empresa_anio where release_id=e.release_id) IS DISTINCT FROM
 (e.manifest->>'observed_company_years')::bigint
union all
select 'indicator_count' from expected e where
 (select count(*) from public.v_gold_indicador where release_id=e.release_id) IS DISTINCT FROM
 ((e.manifest->'quality'->'indicator_status'->>'calculated')::bigint +
  (e.manifest->'quality'->'indicator_status'->>'unavailable')::bigint)
