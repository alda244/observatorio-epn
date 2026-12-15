# PIB nominal anual · 15 de diciembre de 2026

La verificación SQL encontró 475 filas en `v_gold_bce_serie` entre 2018 y 2024. El libro BAM termina en 2024. La extensión que existía en código cubría seis años anteriores y dejaba 2025 sin datos.

La revisión aditiva `0029_bce_pib` crea `public.bce_pib_nominal`. Se cargaron 14 filas desde los XLSX locales del BCE cotejados con el SHA-256 de `crudo/MANIFEST.csv`. Se conserva el libro, la hoja y el hash por observación. Para 2012–2024 se usa la serie anual de retropolación, con 2024 provisional. Para 2025 se comparan oferta y demanda a seis decimales en miles de USD, trimestre por trimestre, sin ajuste estacional. Se suma una sola serie y se divide para mil. El resultado derivado es 130320,560391881 millones USD. Debe revisarse cuando se incorpore una edición anual 2025.

Desde la raíz con el entorno sincronizado y la migración aplicada se ejecutan:

```sh
uv run --no-sync etl historico cargar-pib
uv run --no-sync etl historico construir-vista-pib
```

La primera carga insertó 14 filas. Ambas repeticiones cambiaron cero. dbt creó únicamente `v_bce_pib_anual` y aprobó `bce_cobertura`. La variable `build_bce` mantiene separado este modelo del grafo de 21 modelos Gold. FastAPI local 1.8 respondió 401 sin credencial y 200 con token en `GET /v1/privado/bce/pib-nominal`. Los 14 pares año/valor coincidieron exactamente con SQL.

La tabla de contexto evita duplicar datos financieros y deja intacta la huella activa. Incorporar estos datos al catálogo Gold exige otra versión autorizada. No se modificaron las migraciones anteriores ni se publicó un release.

El DAG de consumo falló por esperar 30 tablas aun con la revisión 0028. Tras validar el recuento por revisión y ejecutar el código del montaje de solo lectura, el run `manual__2026-12-15T10:24:04.498706+00:00` terminó en success. Se mantuvieron las 60 tablas Airflow. Conteos SQL de referencia confirmados de 14.080 empresas, 123.439 empresa-año, 2.468.780 indicadores y 19 datasets.
