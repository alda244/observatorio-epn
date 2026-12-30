-- Company Profiles (MB-21-31): directorio propio, independiente de los releases Gold.
-- Un registro por empresa, nunca versionado por release; capturado_en/actualizado_en
-- y content_sha256 bastan para saber si cambio desde la ultima captura.
CREATE TABLE public.perfil_empresa (
	expediente BIGINT PRIMARY KEY REFERENCES public.empresa_referencia (expediente),
	ruc_referencia TEXT NOT NULL,
	dominio TEXT NOT NULL,
	estado_descubrimiento TEXT NOT NULL,
	evidencia_descubrimiento TEXT,
	nombre_comercial TEXT,
	nombre_comercial_fuente TEXT,
	logo TEXT,
	logo_fuente TEXT,
	descripcion TEXT,
	descripcion_fuente TEXT,
	mision TEXT,
	mision_fuente TEXT,
	vision TEXT,
	vision_fuente TEXT,
	productos TEXT,
	productos_fuente TEXT,
	servicios TEXT,
	servicios_fuente TEXT,
	ubicacion TEXT,
	ubicacion_fuente TEXT,
	sitio_web TEXT,
	estado_verificacion TEXT NOT NULL,
	content_sha256 TEXT NOT NULL,
	paginas_usadas JSONB NOT NULL DEFAULT '[]'::jsonb,
	capturado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
	actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
	CONSTRAINT perfil_empresa_estado_descubrimiento CHECK (
		estado_descubrimiento IN ('verificado', 'ambiguo', 'no_encontrado')
	),
	CONSTRAINT perfil_empresa_estado_verificacion CHECK (
		estado_verificacion IN ('completo', 'parcial', 'sin_evidencia')
	)
);

COMMENT ON TABLE public.perfil_empresa IS
	'Company Profiles (MB-21-31): piloto 2026-12, descubrimiento+captura+extraccion propios,
	 sin pipeline legacy. No participa en el modelo de releases Gold.';
