{{ config(alias='v_gold_medida_conciliada') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."expediente",
       g."anio",
       g."concept",
       g."scope",
       g."unit",
       g."value",
       g."value_exact",
       g."status",
       g."selected_measure_id",
       g."candidate_ids",
       g."quality_flags",
       g."ratio_eligible",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'medida_conciliada') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
