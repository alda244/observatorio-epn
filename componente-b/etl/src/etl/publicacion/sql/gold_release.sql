-- No file paths, raw manifest or credentials in the consumption metadata.
with latest as (
 select channel,release_id,generation,
        row_number() over (partition by channel order by generation desc) as position
 from public.publication_gold_activation
)
select r.release_id,r.release_key,r.rule_version,(r.manifest->>'cohort_rows')::bigint as companies,
       (r.manifest->>'observed_company_years')::bigint as observed_company_years,
       coalesce(a.position=1,false) as active,a.generation
from public.gold_release r
left join latest a on a.release_id=r.release_id and a.channel='private' and a.position=1
where r.integration_state = 'validated'
