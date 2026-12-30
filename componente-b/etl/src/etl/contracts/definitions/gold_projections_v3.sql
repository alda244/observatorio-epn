-- Versioned storage contract: immutable once migration 0020 is applied.
-- projection: cobertura_empresa_anio
CREATE VIEW public.gold_coverage_projection AS
WITH companies AS (
    SELECT e.*,
           row_number() OVER (PARTITION BY e.release_key ORDER BY e.expediente) - 1 AS ordinal
    FROM public.gold_empresa e
), periods(rule_version, first_year, last_year) AS (
    VALUES ('master-v3-approved/local-gold-v1', 2012, 2025)
)
SELECT e.release_key, a.artifact_id,
       (e.ordinal * (p.last_year - p.first_year + 1) + y.anio - p.first_year)::bigint AS artifact_row,
       e.expediente, e.categoria_referencia, y.anio::smallint AS anio,
       (h.expediente IS NOT NULL)::boolean AS observed
FROM companies e
JOIN public.gold_release r USING (release_key)
JOIN periods p USING (rule_version)
JOIN public.gold_artifact a ON a.release_key=e.release_key
    AND a.dataset='cobertura_empresa_anio'
CROSS JOIN LATERAL generate_series(p.first_year, p.last_year) y(anio)
LEFT JOIN public.gold_empresa_anio h ON h.release_key=e.release_key
    AND h.expediente=e.expediente AND h.anio=y.anio;

-- projection: panel_comun_observado
CREATE VIEW public.gold_common_panel_projection AS
WITH periods AS (
    SELECT release_key, count(DISTINCT anio) AS years
    FROM public.gold_empresa_anio GROUP BY release_key
), members AS (
    SELECT h.release_key, h.expediente
    FROM public.gold_empresa_anio h
    JOIN periods p USING (release_key)
    GROUP BY h.release_key, h.expediente, p.years
    HAVING count(DISTINCT h.anio)=p.years
)
SELECT m.release_key, a.artifact_id,
       (row_number() OVER (PARTITION BY m.release_key ORDER BY m.expediente)-1)::bigint AS artifact_row,
       m.expediente
FROM members m
JOIN public.gold_artifact a ON a.release_key=m.release_key
    AND a.dataset='panel_comun_observado';
