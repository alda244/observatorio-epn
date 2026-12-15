{{ config(enabled=var('build_bce', false)) }}
select anio
from generate_series(2012, 2025) as calendario(anio)
left join {{ ref('bce_pib_anual') }} using (anio)
group by anio
having count(millones_usd) <> 1 or min(millones_usd) <= 0
    or (anio = 2025 and min(metodo) <> 'suma_trimestral_bruta')
