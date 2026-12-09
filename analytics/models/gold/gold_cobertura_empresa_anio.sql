{{ config(alias='v_gold_cobertura_empresa_anio') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."expediente",
       g."categoria_referencia",
       g."anio",
       g."observed",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'cobertura_empresa_anio') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
