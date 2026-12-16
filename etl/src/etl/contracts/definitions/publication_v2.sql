-- Versioned projections: one activation authority, no persisted serving copy.
CREATE VIEW public.publication_active_projection AS
SELECT DISTINCT ON (product_id,period,population,channel)
       product_id,period,population,channel,release_id,generation
FROM public.publication_event
ORDER BY product_id,period,population,channel,generation DESC;

CREATE VIEW public.publication_gold_activation_projection AS
SELECT e.channel,e.generation,g.release_id,e.actor,e.reason,e.created_at
FROM public.publication_event e
JOIN public.publication_release r ON r.id=e.release_id
JOIN public.gold_release g ON g.release_key=r.gold_release_key
WHERE r.product_id='gold.local' AND r.period='historico' AND r.population='cohorte';

CREATE OR REPLACE VIEW public.serving_v_private_versions WITH(security_barrier=true) AS
SELECT r.id AS release_id,r.product_id,r.period,r.population,r.manifest,
       r.legacy_index->>'kind' AS kind,
       (r.legacy_index->>'record_count')::bigint AS record_count,
       (SELECT max(generation) FROM public.publication_event e
        WHERE e.release_id=r.id AND e.channel='private') AS generation
FROM public.publication_release r
WHERE r.legacy_index IS NOT NULL
  AND EXISTS(SELECT 1 FROM public.publication_event e WHERE e.release_id=r.id AND e.channel='private');

CREATE OR REPLACE VIEW public.serving_v_public_versions WITH(security_barrier=true) AS
SELECT r.id AS release_id,r.product_id,r.period,r.population,r.manifest,
       r.legacy_index->>'kind' AS kind,
       (r.legacy_index->>'record_count')::bigint AS record_count,
       (SELECT max(generation) FROM public.publication_event e
        WHERE e.release_id=r.id AND e.channel='public') AS generation
FROM public.publication_release r
WHERE r.legacy_index IS NOT NULL
  AND EXISTS(SELECT 1 FROM public.publication_event e WHERE e.release_id=r.id AND e.channel='public')
  AND (r.manifest->>'publication_eligible')::boolean
  AND jsonb_array_length(r.input_contracts)>0
  AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(r.input_contracts) x
      WHERE x->'contract'->>'reuse_status' IS DISTINCT FROM 'authorized'
         OR coalesce(x->'contract'->>'license_id','')=''
         OR coalesce(x->'contract'->>'reuse_evidence','')='');

CREATE OR REPLACE VIEW public.serving_v_private_active WITH(security_barrier=true) AS
SELECT v.*,a.generation AS active_generation FROM public.publication_active_projection a
JOIN public.serving_v_private_versions v ON v.release_id=a.release_id WHERE a.channel='private';
CREATE OR REPLACE VIEW public.serving_v_public_active WITH(security_barrier=true) AS
SELECT v.*,a.generation AS active_generation FROM public.publication_active_projection a
JOIN public.serving_v_public_versions v ON v.release_id=a.release_id WHERE a.channel='public';

CREATE FUNCTION public.publication_guard_release_v2() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE input jsonb;
BEGIN
 FOR input IN SELECT * FROM jsonb_array_elements(NEW.input_contracts) LOOP
   IF NOT EXISTS(SELECT 1 FROM public.control_resource r
      WHERE r.id=(input->>'resource_id')::uuid
        AND r.sha256=input->'contract'->>'sha256')
   THEN RAISE EXCEPTION 'Publication input resource/hash mismatch'; END IF;
 END LOOP;
 RETURN NEW;
END $$;
CREATE TRIGGER release_metadata_guard BEFORE INSERT ON public.publication_release
FOR EACH ROW EXECUTE FUNCTION public.publication_guard_release_v2();

CREATE FUNCTION public.publication_guard_event_v2() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r public.publication_release; latest public.publication_event;
BEGIN
 SELECT * INTO STRICT r FROM public.publication_release WHERE id=NEW.release_id;
 IF (NEW.product_id,NEW.period,NEW.population) IS DISTINCT FROM (r.product_id,r.period,r.population)
 THEN RAISE EXCEPTION 'Publication scope mismatch'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(
   jsonb_build_array(NEW.product_id,NEW.period,NEW.population,NEW.channel)::text,0));
 SELECT * INTO latest FROM public.publication_event
 WHERE product_id=NEW.product_id AND period=NEW.period AND population=NEW.population
 AND channel=NEW.channel ORDER BY generation DESC LIMIT 1;
 IF NEW.generation<>coalesce(latest.generation,0)+1
 OR NEW.previous_id IS DISTINCT FROM latest.release_id
 THEN RAISE EXCEPTION 'Publication generation changed'; END IF;
 IF r.manifest->>'quality_approved' IS DISTINCT FROM 'true'
 THEN RAISE EXCEPTION 'Publication quality is not approved'; END IF;
 IF r.gold_release_key IS NOT NULL AND NOT EXISTS(
   SELECT 1 FROM public.gold_release WHERE release_key=r.gold_release_key AND integration_state='validated')
 THEN RAISE EXCEPTION 'Gold is not validated'; END IF;
 IF NEW.channel='public' AND (
   r.manifest->>'publication_eligible' IS DISTINCT FROM 'true'
   OR jsonb_array_length(r.input_contracts)=0
   OR EXISTS(SELECT 1 FROM jsonb_array_elements(r.input_contracts) x
     WHERE x->'contract'->>'reuse_status' IS DISTINCT FROM 'authorized'
        OR coalesce(x->'contract'->>'license_id','')=''
        OR coalesce(x->'contract'->>'reuse_evidence','')='')
   OR (SELECT count(*) FROM public.publication_distribution d
       JOIN public.control_resource o ON o.id=d.resource_id
       WHERE d.release_id=r.id AND d.audience='public' AND o.area='exports')<>5)
 THEN RAISE EXCEPTION 'Publication license/distributions are not approved'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER event_guard BEFORE INSERT ON public.publication_event
FOR EACH ROW EXECUTE FUNCTION public.publication_guard_event_v2();
