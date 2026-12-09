{{ config(alias='v_gold_agregado_cohorte') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."categoria_referencia",
       g."anio",
       g."concept",
       g."scope",
       g."unit",
       g."panel",
       g."cohort_companies",
       g."panel_companies",
       g."observed_company_years",
       g."reported_values",
       g."eligible_values",
       g."sum_reported",
       g."sum_reported_exact",
       g."sum_eligible",
       g."sum_eligible_exact",
       g."coverage_cohort",
       g."coverage_observed",
       g."coverage_panel",
       g."source_partition",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'agregado_cohorte') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
