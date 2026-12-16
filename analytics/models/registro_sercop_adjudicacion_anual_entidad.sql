{{ config(alias='v_sercop_adjudicacion_anual_entidad') }}
-- Awards use their latest persisted release; contracts use distinct (OCID, contract.id).
with source_rows as (
    select *
    from {{ source('official_registries', 'company_source_records') }}
    where fuente = 'sercop'
      and nullif(datos->>'fecha_adjudicacion', '') is not null
),
awards as (
    select
        expediente,
        ruc,
        datos->>'ocid' as ocid,
        datos->>'adjudicacion' as adjudicacion,
        extract(year from (datos->>'fecha_adjudicacion')::date)::int as anio_adjudicacion,
        nullif(datos->>'entidad_contratante', '') as entidad_contratante,
        nullif(datos->>'comprador_ruc', '') as comprador_ruc,
        nullif(datos->>'monto_usd', '')::numeric as monto_usd,
        coalesce(nullif(datos->>'versiones_ocds', '')::int, 1) as versiones_ocds,
        exists (
            select 1
            from jsonb_array_elements(coalesce(datos->'contratos', '[]'::jsonb))
                as contracts(contract_record)
            where nullif(contract_record->>'fecha_firma', '') is not null
        ) as tiene_fecha_firma
    from source_rows
),
award_summary as (
    select
        expediente,
        ruc,
        anio_adjudicacion,
        comprador_ruc,
        entidad_contratante,
        count(distinct ocid) as procesos,
        count(distinct (ocid, adjudicacion)) as adjudicaciones,
        sum(versiones_ocds) as versiones_historicas,
        count(*) filter (where monto_usd is not null) as adjudicaciones_con_monto,
        sum(monto_usd) as monto_adjudicado_usd,
        count(*) filter (where tiene_fecha_firma) as adjudicaciones_con_fecha_firma
    from awards
    group by 1, 2, 3, 4, 5
),
contract_versions as (
    select distinct on (s.expediente, s.datos->>'ocid', contract_record->>'id')
        s.expediente,
        s.ruc,
        extract(year from (s.datos->>'fecha_adjudicacion')::date)::int as anio_adjudicacion,
        nullif(s.datos->>'comprador_ruc', '') as comprador_ruc,
        nullif(s.datos->>'entidad_contratante', '') as entidad_contratante,
        s.datos->>'ocid' as ocid,
        contract_record->>'id' as contrato_id,
        nullif(contract_record->>'monto_usd', '')::numeric as monto_usd
    from source_rows s
    cross join lateral jsonb_array_elements(coalesce(s.datos->'contratos', '[]'::jsonb))
        as contracts(contract_record)
    where nullif(contract_record->>'id', '') is not null
    order by s.expediente, s.datos->>'ocid', contract_record->>'id',
        s.datos->>'fecha_version' desc
),
contract_summary as (
    select
        expediente,
        ruc,
        anio_adjudicacion,
        comprador_ruc,
        entidad_contratante,
        count(*) as contratos_unicos,
        count(*) filter (where monto_usd is not null) as contratos_con_monto_usd,
        sum(monto_usd) as monto_contrato_usd
    from contract_versions
    group by 1, 2, 3, 4, 5
)
select
    a.*,
    coalesce(c.contratos_unicos, 0) as contratos_unicos,
    coalesce(c.contratos_con_monto_usd, 0) as contratos_con_monto_usd,
    c.monto_contrato_usd
from award_summary a
left join contract_summary c
    on a.expediente = c.expediente
    and a.ruc = c.ruc
    and a.anio_adjudicacion = c.anio_adjudicacion
    and a.comprador_ruc is not distinct from c.comprador_ruc
    and a.entidad_contratante is not distinct from c.entidad_contratante
