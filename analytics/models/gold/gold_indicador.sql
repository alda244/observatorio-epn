{{ config(alias='v_gold_indicador') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."expediente",
       g."anio",
       g."indicator",
       g."formula_version",
       g."unit",
       g."value",
       g."value_exact",
       g."status",
       g."reason",
       g."operand_ids",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'indicador') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
