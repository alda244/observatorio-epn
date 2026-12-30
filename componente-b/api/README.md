# API del Componente B

FastAPI expone el directorio empresarial y productos Gold desde PostgreSQL.
Usa la configuración del `.env` de B y el usuario local `postgres`. La API
mantiene autenticación Bearer para rutas privadas, cursores firmados y valores
financieros Decimal serializados sin convertirlos a `float`.

## Desarrollo

Desde la raíz de B, con `.env` configurado:

```sh
uv sync --locked --all-packages
uv run --package observatorio-api uvicorn api.main:app --reload --port 8001
uv run pytest api/tests -q
uv run ruff check api
uv run ruff format --check api
```

Swagger local: `http://127.0.0.1:8001/docs`. Compose define el servicio
permanente; sus arranques no ejecutan seeds ni migraciones. Una instalación
nueva debe seguir la secuencia vigente del plan maestro y no debe apuntar a una
base con datos ajenos.

## Superficies

- `GET /v1/empresas`: directorio Gold con filtros y paginación.
- `GET /v1/empresas/{expediente}`: perfil del directorio y cifras públicas
  disponibles para la empresa.
- `GET /v1/empresas/{expediente}/ficha-ampliada`: actividad y sucursales del SRI,
  cifras e indicadores del Gold activo, contratación pública, comparación con el
  sector y la división CIIU y procedencia por fuente. Excluye el contacto
  registral SCVS (licencia sin verificar).
- `GET /v1/empresas/{expediente}/perfil-corporativo`: perfil web verificado con
  `nivel_identidad` (evidencia de identidad) y `nivel_perfil` (completitud), que
  son dimensiones distintas.
- `GET /v1/empresas/resumen-sectorial`: agregados por sector y división CIIU,
  sin datos individuales.
- `GET /v1/empresas/resumen-territorial`: empresas, ventas y cobertura web por
  provincia, sin datos individuales.
- `GET /v1/estado-datos`: cortes y fechas de actualización (directorio, último
  ejercicio, carga de perfiles, registros, versión Gold y de los indicadores
  analíticos), para vigilar la frescura.
- La ficha ampliada incluye `indicadores_analiticos`: margen bruto alternativo,
  patrimonio derivado, empleo atípico y diferencias resumen-estado, leídos de
  `${ETL_DATOS_DIR}/plata/variantes_financieras/`. No reemplazan a los oficiales.
- `/v1/datasets`: catálogo de productos y versiones autorizadas.
- `/v1/privado/gold/...`: catálogo, metadata y páginas de los 19 productos Gold;
  requiere Bearer y no anuncia fixtures archivados.
- `/v1/privado/empresas/{expediente}/...`: lecturas privadas financieras;
  requiere Bearer.

La procedencia del directorio se lee desde
`${ETL_DATOS_DIR}/crudo/MANIFEST.csv`; en Compose, la misma raíz de datos se
monta en `/app/etl/datos`. No se deben publicar balances privados por las rutas
anónimas del directorio.

`api/contracts/` contiene snapshots OpenAPI propios de la API. No reemplazan los
contratos compartidos de `contracts/`; esos requieren revisión conjunta con el
responsable del Componente A.

## Contratos OpenAPI

FastAPI genera el esquema desde el código. En `contracts/` se conservan dos archivos que las pruebas leen. La versión 1.4.0 permite detectar cambios incompatibles en las rutas públicas originales y la 1.40.0 comprueba que el esquema coincide con la implementación actual. Al cambiar la versión, sustituye el archivo vigente y conserva la referencia de compatibilidad. Git guarda las versiones intermedias.
