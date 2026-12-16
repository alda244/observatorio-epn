{{ config(alias='v_gold_dataset') }}
-- Logical pagination keys come from the sealed content contract, including views.
{% set contract = var('gold_content_contract', {}) %}
{% if not contract.get('tables') %}
  {{ exceptions.raise_compiler_error('Use the ETL Gold dbt command: content contract required') }}
{% endif %}
with logical_keys(dataset, key_columns) as (
 values
 {% for name, definition in contract['tables'].items() %}
 ('{{ name }}', ARRAY[
 {% for key in definition['key'] %}
 '{{ "artifact_id" if key == "artifact_path" else key }}'{% if not loop.last %},{% endif %}
 {% endfor %}
 ]::text[]){% if not loop.last %},{% endif %}
 {% endfor %}
)
select r.release_id,r.release_key,a.dataset,sum(a.row_count)::bigint as rows,
       k.key_columns
from {{ source('local_gold','artifact') }} a
join {{ source('local_gold','release') }} r using(release_key)
left join logical_keys k on k.dataset=a.dataset
where r.integration_state = 'validated'
group by r.release_id,r.release_key,a.dataset,k.key_columns
