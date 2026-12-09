{{ config(alias='v_gold_panel_comun_variables') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."expediente",
       g."concept",
       g."scope",
       g."unit",
       g."years",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'panel_comun_variables') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
