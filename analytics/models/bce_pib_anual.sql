{{ config(enabled=var('build_bce', false), alias='v_bce_pib_anual') }}
select anio, millones_usd, metodo, fuentes
from {{ source('contexto', 'bce_pib_nominal') }}
