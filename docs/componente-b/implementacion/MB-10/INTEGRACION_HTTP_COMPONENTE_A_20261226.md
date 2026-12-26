# Integración HTTP del Componente A con la API de B

**Fecha:** 26-12-2026 · **API:** 1.36.0 (`api/contracts/openapi-v1.36.0.json`) · **Alcance:** solo lado de B.

Este documento no modifica `rag/` ni `contracts/`. Fija qué ofrece B hoy, qué tendría que implementar A y qué partes del contrato compartido requieren revisión conjunta (ADR 0003: todo cambio entra por PR revisado por el otro estudiante).

## 1. Estado actual

- **B: rutas estables.** `GET /v1/empresas` (listado paginado con filtros) y `GET /v1/empresas/{expediente}` (detalle con serie anual y procedencia por año). Están validadas por `api/tests/test_consumer_contract.py`.
- **A: sin cliente HTTP.** `rag/src/rag/cliente_b` define el protocolo `ClienteB` con `empresas()` y `empresa(expediente)` y solo tiene `ClienteBArchivo`, que lee una exportación CSV ausente en este equipo. `ClienteBHttp` no existe.
- **Sin acceso a la base.** `rol_asistente` no lee tablas de B (ADR 0002, comprobado en `MB-49`). A consume los datos únicamente por HTTP.

## 2. Lo que A tiene que implementar: `ClienteBHttp`

### 2.1. Configuración

- **URL base configurable.** En local es `http://127.0.0.1:8001`; en el despliegue, el dominio EPN con HTTPS. El prefijo `/v1` es parte del contrato: un cambio incompatible crea `/v2` con su ADR.
- **Tiempo de espera de 10 s por solicitud.** Hoy el p99 es de 117 ms con 8 lectores (`MB-47/RENDIMIENTO_20261226.json`). La primera consulta en frío de rutas agregadas puede tardar hasta 2,6 s.
- **Reintentos.** A lo sumo 3, con espera exponencial de 0,5, 1 y 2 s, y solo ante errores de conexión o HTTP 503. Nunca ante 400, 404 ni 422.

### 2.2. `empresas()`: recorrido completo del listado

```
GET /v1/empresas?limit=100&offset=0&orden=ventas
→ {"total": 14080, "limit": 100, "offset": 0, "datos": [ … ]}
```

- **Paginación.** Pedir con `limit=100` (el máximo) y aumentar `offset` hasta `offset + limit >= total`. Son 141 solicitudes para la cohorte completa, unos 10 s en local (medido con la implementación de referencia del §2.6: 14.080 empresas en 9,7 s).
- **Filtros opcionales, para no descargar todo:** `grupo` (TEC, G, C, M, K), `seccion_ciiu`, `provincia`, `tamano`, `nombre` (contiene), `tiene_alerta`.
- **Campos de cada elemento:** `expediente`, `ruc`, `nombre`, `nombre_comercial`, `ciiu`, `ciiu_descripcion`, `seccion_ciiu`, `grupo`, `provincia`, `ciudad`, `ventas`, `empleados`, `tamano`, `tiene_alerta`, `motivo_alerta` y `estado_ficha`.

### 2.3. `empresa(expediente)`: detalle

```
GET /v1/empresas/{expediente}
→ 200 con el detalle · 404 problem+json si no existe · 422 si el expediente no es entero positivo
```

Además de los campos del listado, devuelve:
- `division_ciiu`, `tipo_compania`, `region` y `es_holding`;
- `cifras[]`, uno por año, con `empleados`, `activo`, `patrimonio`, `ventas`, `utilidad_neta`, `ingreso_total`, banderas de dato no reportado y `procedencia` (`fuente_tipo`, `fuente_url`, `fecha_corte`).

### 2.4. Correspondencia con lo que A usa hoy

| Campo que usa A (`cliente_b`) | Fuente en la API de B | Nota |
|---|---|---|
| `expediente` | `expediente` (entero) | A lo convierte a texto; B acepta el entero en la ruta |
| `nombre`, `ciudad`, `provincia`, `ciiu`, `grupo`, `ventas` | campos del mismo nombre | Obligatorios para A; presentes en listado y detalle |
| `empleados` | `empleados` | En listado y detalle |
| `activo`, `patrimonio`, `utilidad_neta`, `ingreso_total` | `cifras[]` del año más reciente (detalle) | No están en el listado. Hay que pedir el detalle |
| `es_holding` | `es_holding` (detalle) | |
| `alerta_empleados` | `tiene_alerta` y `motivo_alerta` | Nombre distinto; B explica el motivo |
| `en_top50_tec` | No existe | A puede derivarlo: `grupo=TEC&orden=ventas&limit=50` |
| `fuente_url`, `fuente_tipo`, `fecha_corte` | `cifras[].procedencia` | Hoy A los fija como constantes; debe tomarlos de B, año por año |

**Utilidad neta.** Para citar la rentabilidad de un año, A debe consultar `GET /v1/empresas/{expediente}/ficha-ampliada` → `indicadores_analiticos.utilidad_neta_cero`. Si ese año aparece allí, la utilidad neta publicada como 0 no describe la rentabilidad (ver `MB-50/DICCIONARIO_DATOS.md`).

### 2.5. Errores y caché

- **Errores.** Siguen RFC 9457 (`application/problem+json` con `type`, `title`, `status`, `detail` e `instance`). Un 503 significa que la base o un artefacto no está disponible. A debe responder «sin dato publicado» y nunca inventar el valor.
- **Caché.** Los datos solo cambian cuando se activa otra versión Gold o se recarga una fuente. `GET /v1/estado-datos` devuelve `version_gold`, `ultimo_ejercicio` y las fechas de carga. A puede guardar las respuestas usando `version_gold` como clave e invalidarlas cuando cambie. B responde con `Cache-Control: no-store`.

### 2.6. Implementación de referencia

Solo usa la biblioteca estándar. Es una sugerencia para A, no código de B.

```python
import json, time, urllib.error, urllib.request

class ClienteBHttp:
    def __init__(self, base: str, timeout: float = 10.0) -> None:
        self.base, self.timeout = base.rstrip("/"), timeout

    def _get(self, path: str):
        for intento in range(4):
            try:
                with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code != 503 or intento == 3:
                    raise
            except urllib.error.URLError:
                if intento == 3:
                    raise
            time.sleep(0.5 * 2 ** intento)

    def empresas(self) -> list[dict]:
        filas, offset = [], 0
        while True:
            page = self._get(f"/v1/empresas?limit=100&offset={offset}&orden=ventas")
            filas += page["datos"]
            offset += page["limit"]
            if offset >= page["total"]:
                return filas

    def empresa(self, expediente: str) -> dict | None:
        return self._get(f"/v1/empresas/{int(expediente)}")
```

## 3. Pruebas reproducibles desde B

- **`test_openapi_exposes_the_fields_component_a_uses`.** Corre sin red y comprueba que el OpenAPI incluye los campos obligatorios de A en el listado y en el detalle.
- **`test_live_api_answers_component_a_examples`** (opt-in, `CONSUMER_LIVE=1`). Hace las preguntas P21–P24 del prototipo de A (actividad y ciudad) contra el API local.
- **`test_live_public_routes_answer_against_the_real_database`** (opt-in). Recorre todas las rutas públicas contra la base real (31 comprobadas el 26-12).

Comando: `cd api && CONSUMER_LIVE=1 uv run --no-sync pytest tests/test_consumer_contract.py`. Resultado del 26-12: 6 aprobadas.

## 4. Diferencias con el contrato compartido: requieren revisión conjunta

`contracts/README.md` lista cuatro rutas que implementa B. Dos no existen con esa forma:

| Ruta en `contracts/` | Situación en B | Propuesta para discutir con A |
|---|---|---|
| `GET /empresas` y `GET /empresas/{expediente}` | Implementadas con prefijo `/v1` | Registrar el prefijo en el contrato |
| `GET /empresas/{expediente}/documentos` | No existe. B no almacena PDF ni binarios de terceros (MB-25) | Sustituir por `GET /v1/empresas/{expediente}/perfil-corporativo`: textos institucionales con procedencia por campo y nivel de identidad |
| `GET /indicadores` | No existe como ruta global | `GET /v1/empresas/{expediente}/ficha-ampliada` (indicadores oficiales, analíticos y comparación con pares) y `GET /v1/empresas/ranking-publico?indicador=…` |

**Sobre `contracts/openapi.yaml`.** Sigue «por redactar». Lo más simple sería derivarlo del snapshot de B (`api/contracts/openapi-v1.36.0.json`), limitado a las rutas que A consume. Es una decisión conjunta y B no lo redacta por su cuenta.

## 5. Para producción, del lado de B

- **HTTPS** con un proxy inverso del despliegue EPN. Hoy la API escucha en HTTP local.
- **Mismo origen y sin CORS.** El portal comparte origen con la API. Si el widget de A se sirve desde otro origen, habrá que habilitar CORS solo para ese origen.
- **Operación sin superusuario** (`MB-49`). Está validada en transacción revertida; aplicarla requiere autorización.
- **Rendimiento comprobado:** 187,7 sol./s y p99 de 117 ms con 8 lectores. Las cachés de resúmenes duran 60 s y se invalidan por versión Gold.
- **Pendiente del lado de A:** `ClienteBHttp`, la URL base por entorno y el uso de `procedencia` en las citas.
