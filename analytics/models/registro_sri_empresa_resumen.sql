{{ config(alias='v_sri_empresa_resumen') }}
-- Counts SRI establishments, not unique legal entities or all tax activity.
select
    expediente,
    ruc,
    count(*) as establecimientos_publicados,
    count(*) filter (where nullif(datos->>'razon_social', '') is not null)
        as establecimientos_con_razon_social,
    count(*) filter (where nullif(datos->>'actividad_economica', '') is not null)
        as establecimientos_con_actividad,
    count(*) filter (where nullif(datos->>'estado_contribuyente', '') is not null)
        as establecimientos_con_estado_contribuyente,
    count(distinct nullif(datos->>'provincia', 'ELECTRONICO'))
        as provincias_con_establecimientos,
    min(nullif(datos->>'fecha_inicio_actividades', '')::date)
        as primera_fecha_inicio_publicada,
    max(nullif(datos->>'fecha_actualizacion', '')::date)
        as ultima_fecha_actualizacion_publicada
from {{ source('official_registries', 'company_source_records') }}
where fuente = 'sri'
group by expediente, ruc
