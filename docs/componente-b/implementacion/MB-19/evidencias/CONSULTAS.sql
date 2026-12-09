BEGIN READ ONLY;
-- years
SELECT l.family,l.fiscal_year,l.row_count,l.accepted_count,l.rejected_count,l.conflict_count,
 (SELECT count(*) FROM analytics_mb19_v1.history_gold g WHERE g.batch_id=l.id) AS gold_companies,
 l.id AS batch_id,l.contract_id,l.resource_id,l.execution_id FROM staging.history_load l ORDER BY 2,1;

-- counts
SELECT (SELECT count(*) FROM core.company) AS cohort,(SELECT count(*) FROM public.empresa WHERE en_piloto) AS pilot,
 (SELECT count(*) FROM public.cifras_anuales) AS legacy,
 (SELECT count(*) FROM staging.history_silver) AS silver,
 (SELECT count(*) FROM analytics_mb19_v1.history_gold) AS gold,
 (SELECT count(*) FROM publication.active WHERE product_id LIKE 'scvs.history.%' AND channel='private') AS private_pointers,
 (SELECT count(*) FROM publication.active WHERE product_id LIKE 'scvs.history.%' AND channel='public') AS public_pointers;

-- quality
SELECT family,row_state,count(*) AS rows FROM staging.history_silver s JOIN staging.history_load l ON l.id=s.batch_id GROUP BY 1,2 ORDER BY 1,2;

-- growth
SELECT family,reason,count(*) AS observations,count(sales_growth) AS computed FROM analytics_mb19_v1.history_growth GROUP BY 1,2 ORDER BY 1,2;

-- size
SELECT relname,pg_relation_size(c.oid) AS heap_bytes,pg_indexes_size(c.oid) AS index_bytes,pg_total_relation_size(c.oid) AS total_bytes
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE
 (n.nspname='staging' AND relname IN ('history_silver','history_load')) OR (n.nspname='analytics_mb19_v1' AND relname='history_gold');

-- permissions
SELECT r,has_table_privilege(r,'staging.history_silver','SELECT') AS silver_read,
 has_table_privilege(r,'analytics_mb19_v1.history_gold','SELECT') AS gold_read,
 has_table_privilege(r,'staging.history_silver','INSERT') AS silver_write
 FROM unnest(ARRAY['rol_api','rol_serving_private','rol_analytics']) r;

-- watermarks
SELECT dataset_id,stage,position,cursor FROM control.watermark WHERE dataset_id LIKE 'scvs.history.%' ORDER BY 1,2;

-- pointers
SELECT a.product_id,a.period,a.release_id,a.generation,i.record_count FROM publication.active a JOIN serving.release_index i ON i.release_id=a.release_id WHERE product_id LIKE 'scvs.history.%' ORDER BY 2,1;

-- keys_reconciled
SELECT count(*) AS bi_keys,count(*) FILTER(WHERE s.row_state='accepted') AS accepted,
 count(*) FILTER(WHERE s.row_state='rejected') AS rejected,count(*) FILTER(WHERE s.row_state='conflict') AS retained,
 count(*) FILTER(WHERE s.row_state='accepted' AND g.expediente IS NULL) AS missing_gold
 FROM staging.history_silver s JOIN staging.history_load l ON l.id=s.batch_id LEFT JOIN analytics_mb19_v1.history_gold g ON g.batch_id=s.batch_id AND g.expediente=s.expediente WHERE l.family='bi' ;
ROLLBACK;
