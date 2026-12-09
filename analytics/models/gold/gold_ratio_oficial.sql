{{ config(alias='v_gold_ratio_oficial') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."observation_id",
       g."expediente",
       g."anio",
       g."ratio",
       g."unit",
       g."value",
       g."value_exact",
       g."raw_value",
       g."status",
       g."family",
       g."edition",
       g."origin",
       g."storage_rounded",
       g."formula_reported",
       g."active_edition",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'ratio_oficial') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
