# Auditoría del Componente B · 22-nov-2026

Estado real, verificado contra el repositorio, los datos en disco y la base de
datos local. No es una lista de deseos: cada cifra sale de correr algo.

## 1. Qué hay hoy, y funciona

| | |
| --- | --- |
| Pipeline | 9 pasos, uno por comando, por año e idempotentes |
| Años corridos | 16 (2010–2025); la serie publicable empieza en 2012 |
| Datos limpios | 14.027 empresas · 118.792 filas de cifras · 57 fichas |
| Verificación | `etl verificar`: 279 comprobaciones, **275 OK, 0 fallas**, 4 avisos |
| Pruebas | 149 pasan, ruff limpio, CI en GitHub Actions |
| Notebooks | Los 6 corren importando del paquete, sin duplicar lógica |
| Documentos | `etl-guide.md`, `database.md`, `database-contents.md`, `README.md` |

El universo coincide con `docs/universo.md` grupo por grupo (TEC 5.898, G 5.210,
C 1.748, M 654, K 517), salvo las dos filas con año en cero que la propia
delimitación excluye.

## 2. Los cuatro bloqueos, en orden de urgencia

### 2.1 La base de datos tiene datos viejos que contradicen lo aprobado

La base local existe y está sana —esquemas `plata`, `oro` y `asistente`, los
tres roles, pgvector 0.8.7—, pero **lo que hay cargado es de una corrida
anterior y ya no corresponde**:

| Tabla | En la base | Debería tener | Problema |
| --- | --- | --- | --- |
| `oro.empresa` | 15.238 | 14.027 | 1.211 empresas de más: se cargó uniendo el universo de 2024 y 2025, antes de corregir que el universo se fija con un año |
| `oro.cifras_anuales` | 26.958 | 118.792 | Solo dos años; falta la serie 2012–2025 |
| `oro.universo` | 26.958 | 118.792 | Igual |
| `oro.ficha` | 0 | 57 | Nunca se cargó |
| `oro.documento` | 0 | 180 | Nunca se cargó |
| `oro.indicador_sector` | 4.662 | 4.662 | Correcto |

Y hay dos problemas de forma que impiden cargar sin más:

- **Faltan cuatro columnas** que el ETL produce y la tabla no tiene:
  `en_universo_ese_anio`, `ingreso_total_no_reportado`, `utilidad_no_reportada`
  y `anio_identificacion`. `create_all` crea tablas que faltan pero **no altera
  las que ya existen**, así que la carga no las escribiría.
- **Cero claves foráneas declaradas.** Las relaciones están en el diseño y en
  `etl verificar`, pero la base no las impone.

No hay migraciones (Alembic sigue pendiente). Mientras no haya nada que valga
la pena conservar, lo correcto es recrear el volumen y cargar desde el
consolidado; después, adoptar migraciones antes de la primera carga que importe.

También falta el `.env`: la base está corriendo con las claves por omisión de
`.env.example`. Sirve en local, no sirve para desplegar.

### 2.2 No existe el contrato, y el Componente A está bloqueado por eso

Esto es lo más importante que encontré, y no lo habíamos visto.

`rag/src/rag/cliente_b/__init__.py` ya define la interfaz que A espera de B:

```python
class ClienteB(Protocol):
    def empresas(self) -> list[dict]: ...
    def empresa(self, expediente: str) -> dict | None: ...
```

Y mientras la API no exista, A lee **un archivo mío**:
`etl/datos/universo/2025/piloto_500.csv`. Eso trae dos consecuencias:

1. **A está leyendo una foto vieja.** Ese CSV es de la selección inicial del
   04-nov; el pipeline hoy publica `datos/oro/2025/piloto.csv`. Las cifras que
   cite el asistente no son las que publicaría la API.
2. **Hay un desacuerdo de tipos que rompería las citas.** A convierte
   `alerta_empleados` a booleano:

   ```python
   CAMPOS_BOOLEANOS = ("es_holding", "alerta_empleados", "en_top50_tec")
   out[c] = str(out[c]).strip().lower() == "true"
   ```

   Pero en el ETL `alerta_empleados` **no es un booleano**: es un texto con la
   causa (`imposible`, `grande_menos_10`, `fuera_de_rango_division`, o vacío).
   Tal como está, una empresa con alerta llega a A como `False`: el asistente
   diría que el dato de empleados es confiable justo en los casos en que no lo
   es. Es el problema de Tiendas Tuti otra vez, por la puerta de atrás.

`contracts/openapi.yaml` no existe, aunque el [ADR 0003](../../docs/adr/0003-contrato-primero.md)
dice que se escribe antes del código y tres README lo enlazan. Escribirlo
resuelve el desacuerdo de tipos por definición, y es lo que A necesita para su
servidor simulado.

### 2.3 El scraping va a mitad de camino

| | Empresas |
| --- | --- |
| Piloto | 500 |
| Con URL buscada | 259 |
| Verificadas | 58 |
| En revisión a mano | 52 |
| Sin web encontrada | 149 |
| Con ficha | 57 (21 completas, 33 parciales, 3 pendientes) |

180 páginas capturadas y **40 PDF oficiales detectados y nunca leídos**
—memorias de sostenibilidad, portafolios, brochures—. `pdfplumber` está
instalado desde el principio y no se usa. Ahí está la descripción detallada y
el catálogo de productos que les falta a las 33 fichas parciales.

### 2.4 Los archivos crudos no tienen respaldo

923 MB en `datos/crudo`, de los cuales cinco archivos pesan 738 MB:

| Archivo | Peso |
| --- | --- |
| `bi_ranking.csv` | 357 MB |
| `balances_2025_1.txt` | 244 MB |
| `bi_compania.csv` y su copia fechada | 104 MB |
| `estadosFinancieros_2025.zip` | 33 MB |

En git van 29 MB (manifiestos, CSV chicos y reportes). Los grandes están
ignorados y **solo existen en tu máquina**. El `MANIFEST.csv` guarda su URL y
su hash, así que son recuperables… hasta que la SCVS cambie el archivo o tumbe
el formulario, que ya pasó una vez con el 502.

## 3. Resumen de hallazgos

| # | Hallazgo | Gravedad |
| --- | --- | --- |
| 1 | `alerta_empleados` llega a A como booleano y pierde la causa | **Alta** · afecta lo que responde el asistente |
| 2 | A lee un CSV viejo de mi carpeta en vez de la API | **Alta** · dos versiones de la verdad |
| 3 | La base tiene 15.238 empresas donde la delimitación dice 14.027 | **Alta** |
| 4 | Faltan 4 columnas en la base y no hay migraciones | Media |
| 5 | No existe `contracts/openapi.yaml` aunque el ADR 0003 lo exige | Media |
| 6 | Cero claves foráneas en `oro` | Media |
| 7 | 40 PDF oficiales detectados y sin leer | Media · es la mitad de las fichas parciales |
| 8 | 738 MB de datos crudos sin respaldo fuera de tu máquina | Media |
| 9 | Sin `.env`: la base corre con claves por omisión | Baja en local, alta al desplegar |
| 10 | A oro le faltan los agregados que va a graficar el portal | Baja |
| 11 | `url_origen` vacía en varias filas del MANIFEST | Baja |
| 12 | Falta registro de corridas del pipeline | Baja |

## 4. Cómo avanzar, en orden

El orden no es arbitrario: cada etapa desbloquea la siguiente y las tres
primeras arreglan los hallazgos de gravedad alta.

### Etapa 1 · El contrato (desbloquea a A)

Escribir `contracts/openapi.yaml` con las cinco rutas, y en el mismo PR
resolver el desacuerdo de `alerta_empleados`: o es un texto con la causa, o son
dos campos (`tiene_alerta` booleano y `motivo_alerta` texto). Mi preferencia es
el texto con la causa, porque es lo que el asistente necesita para advertir.
Lo revisa Alicia, que es quien lo consume.

**Listo cuando** A puede generar su servidor simulado del contrato y apunta a
él en vez de a mi CSV.

### Etapa 2 · La base de datos cargada y limpia

Recrear el volumen (`docker compose down -v`), agregar las claves foráneas al
esquema, crear el `.env`, y cargar el consolidado: 14.027 empresas, 118.792
cifras, 57 fichas y 180 documentos. Adoptar Alembic en el mismo paso, antes de
que haya datos que doler.

**Listo cuando** `etl bd` carga sin tocar nada a mano, `etl verificar` sigue en
cero fallas y las consultas de `database-contents.md` devuelven lo mismo contra la
base que contra los archivos.

### Etapa 3 · La API

FastAPI de solo lectura sobre `oro`, con el rol `rol_api` que ya existe y solo
tiene `SELECT`. Implementa el contrato de la etapa 1. Capas separadas y las
consultas detrás de una interfaz, para poder probar las rutas sin base.

**Listo cuando** A consume `GET /empresas` por HTTP y el widget puede pedir una
ficha.

### Etapa 4 · Terminar la ficha

Dos frentes en paralelo, los dos sobre datos que ya tenemos:

- **Leer los 40 PDF** con pdfplumber. Fuente ya autorizada por
  `docs/ficha-empresa.md` (`informe_anual_oficial`, `catalogo_oficial`).
- **Seguir las tandas** de `urls` y `web` para las 241 empresas que faltan, y
  revisar a mano las 52 dudosas.

**Listo cuando** las 500 del piloto tienen URL resuelta —verificada, revisada o
declarada sin web— y toda verificada tiene ficha.

### Etapa 5 · Agregados en oro y el portal

Empresas por grupo y año, ventas totales, medianas, ventas por empleado. Es lo
que el portal grafica y hoy no existe. Después, decidir CKAN, propio o híbrido
con su ADR.

## 5. Dónde guardar los archivos: Drive, S3 o un repositorio con DOI

Las tres sirven para cosas distintas y no se excluyen.

| Opción | Para qué sirve | Límite y costo | Pega |
| --- | --- | --- | --- |
| **Drive compartido** | Trabajar ahora: compartir los 738 MB contigo, Alicia y el profesor | Gratis con la cuenta institucional | Enlace privado: no es reproducible por un tercero, y no versiona por contenido |
| **S3** | Es lo que ya dice el [plan de infraestructura](../../docs/infraestructura.md): «S3, CloudWatch, Parameter Store < 10 GB ≈ USD 3/mes» | 923 MB entran de sobra | Necesita la cuenta AWS de la EPN andando |
| **Zenodo u otro repositorio con DOI** | Publicar el dataset final de la tesis con DOI citable y acceso permanente | Gratis, 50 GB por registro | Solo para la versión publicada, no para el día a día |

**Mi recomendación:** Drive ahora, porque desbloquea el trabajo compartido hoy
y no cuesta nada; S3 cuando la cuenta AWS esté lista, que es lo que el ADR 0008
ya decidió; y Zenodo al final para el dataset publicado, que es lo que le da
sentido a «datos abiertos» en la tesis.

Lo que no cambia en ninguna de las tres: **el `MANIFEST.csv` con el hash de cada
archivo se queda en git**. Es lo que permite verificar que el archivo que
alguien baja de Drive es el mismo con el que se construyeron los resultados. Sin
eso, un Drive compartido es una carpeta con archivos sueltos.

Hay una decisión previa que conviene tomar antes de subir nada: **qué hacer con
`bi_ranking.csv`** (357 MB, 1.677.347 filas, 2008–2025, con 34 indicadores
financieros ya calculados por la SCVS). Si entra al pipeline, el paso
`financieros` se simplifica, se resuelve el hueco de 2024 y los indicadores los
calcula la fuente y no nosotros. Está explicado en la sección 8 de
[etl-guide.md](../../etl/docs/etl-guide.md).

## 6. Lo que te toca decidir

| Decisión | Por qué no la tomo yo |
| --- | --- |
| `alerta_empleados`: ¿texto con la causa o dos campos? | Cambia el contrato que Alicia consume |
| ¿Entra `bi_ranking.csv` al pipeline? | Cambia la fuente de las cifras de toda la serie |
| ¿Drive, S3 o los dos, y quién tiene acceso? | Es tu cuenta y tu equipo |
| ¿Recreamos la base perdiendo lo cargado? | Son tus datos, aunque estén viejos |
| ¿Portal CKAN, propio o híbrido? | Es el Sprint 1 de tu plan y define el resto |
