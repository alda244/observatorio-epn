{{ config(alias='v_gold_catalogo_diccionario') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."source_id",
       g."source_edition",
       g."variable",
       g."dtype",
       g."raw_variable",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'catalogo_diccionario') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
