-- Los security_barrier de las vistas se conservan. El ORDER/LIMIT ocurre dentro
-- de funciones SQL estáticas, autorizadas por canal, para usar record_pkey.
CREATE FUNCTION serving.page_public(p_release uuid,p_after bigint,p_limit integer,p_category text,p_pilot boolean)
RETURNS TABLE(entity_id bigint,payload jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,serving AS $$
 SELECT d.entity_id,d.payload FROM serving.record d
 WHERE d.release_id=p_release AND d.entity_id>p_after AND p_after>=0
 AND (p_category IS NULL OR d.category=p_category)
 AND (p_pilot IS NULL OR d.in_pilot=p_pilot)
 AND EXISTS(SELECT 1 FROM serving.v_public_versions v WHERE v.release_id=p_release)
 ORDER BY d.entity_id,d.fiscal_year LIMIT least(greatest(coalesce(p_limit,50),1),101)
$$;
CREATE FUNCTION serving.page_private(p_release uuid,p_after bigint,p_limit integer,p_category text,p_pilot boolean)
RETURNS TABLE(entity_id bigint,payload jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,serving AS $$
 SELECT d.entity_id,d.payload FROM serving.record d
 WHERE d.release_id=p_release AND d.entity_id>p_after AND p_after>=0
 AND (p_category IS NULL OR d.category=p_category)
 AND (p_pilot IS NULL OR d.in_pilot=p_pilot)
 AND EXISTS(SELECT 1 FROM serving.v_private_versions v WHERE v.release_id=p_release)
 ORDER BY d.entity_id,d.fiscal_year LIMIT least(greatest(coalesce(p_limit,50),1),101)
$$;
REVOKE ALL ON FUNCTION serving.page_public(uuid,bigint,integer,text,boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION serving.page_private(uuid,bigint,integer,text,boolean) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION serving.page_public(uuid,bigint,integer,text,boolean) TO rol_api;
GRANT EXECUTE ON FUNCTION serving.page_private(uuid,bigint,integer,text,boolean) TO rol_serving_private;
