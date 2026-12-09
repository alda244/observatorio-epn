{{ config(alias='v_gold_medida_observada') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."measure_id",
       g."observation_id",
       g."expediente",
       g."anio",
       g."concept",
       g."scope",
       g."unit",
       g."value",
       g."value_exact",
       g."raw_value",
       g."source_field",
       g."family",
       g."edition",
       g."ramo",
       g."status",
       g."quality_flags",
       g."quarantined",
       g."derivation_fields",
       g."active_edition",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'medida_observada') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
