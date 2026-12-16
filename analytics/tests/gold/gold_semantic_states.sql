select 'indicator_state' as failure from {{ ref('gold_indicador') }}
where (status='calculated' and (value is null or reason is not null or cardinality(operand_ids)=0))
   or (status='unavailable' and (value is not null or reason is null))
union all
select 'reconciled_alerts' from {{ ref('gold_medida_conciliada') }}
where ratio_eligible and (cardinality(quality_flags)>0 or selected_measure_id is null
                         or status not in ('reported','derived'))
union all
select 'hhi_population' from {{ ref('gold_indicador_categoria') }}
where population <> 'selected_SCvs_cohort_not_national_market'
