{{ config(alias='v_gold_catalogo_homologacion') }}
-- Lossless versioned projection; Python remains the transformation authority.
select r.release_id, a.artifact_path, g.artifact_row,
       g."source_id",
       g."source_edition",
       g."ramo",
       g."concepto",
       g."codigo",
       g."estado_resolucion",
       g."candidatos_ambiguos",
       g."componentes",
       g.artifact_id, g.release_key
from {{ source('local_gold', 'catalogo_homologacion') }} g
join {{ source('local_gold', 'release') }} r using (release_key)
join {{ source('local_gold', 'artifact') }} a using (release_key, artifact_id)
where r.integration_state = 'validated'
