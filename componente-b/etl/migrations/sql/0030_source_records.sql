CREATE TABLE public.registro_empresa_fuente (
    fuente TEXT NOT NULL CHECK (fuente IN ('sri', 'sercop')),
    clave TEXT NOT NULL,
    expediente BIGINT NOT NULL REFERENCES public.empresa_referencia (expediente),
    ruc TEXT NOT NULL CHECK (ruc ~ '^[0-9]{13}$'),
    periodo TEXT,
    datos JSONB NOT NULL,
    archivo_origen TEXT NOT NULL,
    archivo_sha256 TEXT NOT NULL CHECK (archivo_sha256 ~ '^[0-9a-f]{64}$'),
    transform_version INTEGER NOT NULL,
    licencia TEXT NOT NULL,
    cobertura TEXT NOT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (fuente, clave)
);

CREATE INDEX ix_registro_empresa_fuente_expediente
    ON public.registro_empresa_fuente (expediente, fuente, periodo);

COMMENT ON TABLE public.registro_empresa_fuente IS
    'Registros empresariales oficiales SRI y SERCOP vinculados por RUC, con archivo fuente y licencia.';
