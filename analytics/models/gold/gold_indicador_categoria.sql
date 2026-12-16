{{ config(alias='v_gold_indicador_categoria') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."categoria_referencia",
       g."anio",
       g."panel",
       g."indicator",
       g."formula_version",
       g."value",
       g."status",
       g."reason",
       g."denominator_sales",
       g."denominator_sales_exact",
       g."companies",
       g."population",
       g."source_partition",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'indicador_categoria') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
