-- Propuesta de mínimo privilegio para el API público (rol_api). NO se ejecuta en la
-- inicialización: se valida con `LEAST_PRIVILEGE_PROBE=1 pytest api/tests/test_least_privilege.py`
-- dentro de una transacción revertida y se aplica solo con autorización.
-- Conjunto obtenido empíricamente: cada endpoint público respondió 200 asumiendo rol_api con
-- exactamente estos objetos (25-12-2026).
-- ENABLE ROW LEVEL SECURITY toma un bloqueo ACCESS EXCLUSIVE sobre registro_empresa_fuente:
-- mientras dure la transacción, las lecturas concurrentes esperan (observado el 25-12-2026).
-- Aplicar en una ventana sin tráfico; si no se obtiene el bloqueo en 5 s, la transacción falla.
SET LOCAL lock_timeout = '5s';
GRANT SELECT ON
    public.v_ficha_empresa,
    public.perfil_empresa,
    public.v_gold_release,
    public.v_gold_empresa,
    public.v_gold_medida_conciliada,
    public.v_gold_indicador,
    public.v_gold_indicador_categoria,
    public.v_gold_agregado_cohorte,
    public.registro_empresa_fuente
TO rol_api;

-- registro_empresa_fuente guarda también el directorio SCVS (contactos, canal privado). El rol
-- público solo ve SRI y SERCOP; rol_vistas (dueño de las vistas Gold) conserva la lectura completa.
-- postgres, dueño de la tabla y de v_ficha_empresa, no está sujeto a RLS.
ALTER TABLE public.registro_empresa_fuente ENABLE ROW LEVEL SECURITY;
CREATE POLICY registro_lectura_interna ON public.registro_empresa_fuente
    FOR SELECT TO rol_vistas USING (true);
CREATE POLICY registro_lectura_publica ON public.registro_empresa_fuente
    FOR SELECT TO rol_api USING (fuente IN ('sri', 'sercop'));

-- Solo los roles con login necesarios pueden conectarse a la base.
REVOKE CONNECT ON DATABASE observatorio_local FROM PUBLIC;
GRANT CONNECT ON DATABASE observatorio_local TO rol_api, rol_api_privado, rol_datos, rol_airflow;
-- Para aplicarla en el API: crear un usuario con LOGIN miembro de rol_api (credencial nueva en
-- .env, nunca en el repositorio) o, como paso intermedio, API_DB_ROLE=rol_api, que hace
-- SET LOCAL ROLE en cada lectura.
