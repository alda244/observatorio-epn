{{ config(alias='v_gold_empresa') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."expediente",
       g."anio",
       g."ciiu",
       g."ventas",
       g."categoria_referencia",
       g."motivo_seleccion",
       g."seleccionada",
       g."nombre",
       g."ruc_referencia",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'empresa') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
