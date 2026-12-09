{{ config(alias='v_gold_reem_estadistica') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."anio",
       g."territorio",
       g."actividad",
       g."population",
       g."aggregation_level",
       g."source_rows",
       g."variable",
       g."unit",
       g."value_repr",
       g."nonmissing",
       g."missing",
       g."invalid",
       g."precision_basis",
       g."edition_product",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'reem_estadistica') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
