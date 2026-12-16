{{ config(alias='v_gold_observacion_fuente') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."observation_id",
       g."expediente",
       g."anio",
       g."source_id",
       g."source_edition",
       g."source_record",
       g."source_row",
       g."ramo",
       g."source_sha256",
       g."recovered_path",
       g."categoria_historica",
       g."ciiu_original",
       g."tamano_original",
       g."nombre_original",
       g."ruc_original",
       g."quality_flags",
       g."quarantined",
       g."active_edition",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'observacion_fuente') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
