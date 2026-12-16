{{ config(alias='v_gold_reem_tabulados_oficiales') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."cuadro",
       g."categoria",
       g."serie",
       g."valor",
       g."valor_crudo",
       g."es_porcentaje",
       g."definition",
       g."population",
       g."unit",
       g."unit_verified",
       g."statistical_eligible",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'reem_tabulados_oficiales') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
