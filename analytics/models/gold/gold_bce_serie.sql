{{ config(alias='v_gold_bce_serie') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."source_record",
       g."Variable",
       g."periodo",
       g."valor",
       g."hoja",
       g."anio",
       g."unit",
       g."price_basis",
       g."population",
       g."series_id",
       g."series_key_ambiguous",
       g."statistical_eligible",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'bce_serie') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
