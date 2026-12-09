-- Logical keys support both tables and derived views.
select dataset from {{ ref('gold_dataset') }}
where key_columns is null or cardinality(key_columns)=0
   or array_position(key_columns,'release_key') is not null
   or exists(select 1 from unnest(key_columns) k where k !~ '^[a-z][a-z0-9_]*$')
