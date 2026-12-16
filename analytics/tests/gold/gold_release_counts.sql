with expected as (
 select release_id, manifest from {{ source('local_gold', 'release') }}
 where integration_state='validated'
 {% if var('gold_release_id', '') %}
 and release_id='{{ var("gold_release_id") | replace("'", "''") }}'
 {% else %}
 and release_id in (select release_id from {{ ref('gold_release') }} where active)
 {% endif %}
)
select 'missing_or_unvalidated_release' as failure where not exists(select 1 from expected)
union all
select 'company_year_count' from expected e where
 (select count(*) from {{ ref('gold_empresa_anio') }} where release_id=e.release_id) <>
 (e.manifest->>'observed_company_years')::bigint
union all
select 'indicator_count' from expected e where
 (select count(*) from {{ ref('gold_indicador') }} where release_id=e.release_id) <>
 ((e.manifest->'quality'->'indicator_status'->>'calculated')::bigint +
  (e.manifest->'quality'->'indicator_status'->>'unavailable')::bigint)
