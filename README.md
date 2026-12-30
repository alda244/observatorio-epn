# Observatorio EPN

El directorio empresarial ofrece una API HTTP para el asistente conversacional. Cada componente administra su entorno y sus dependencias.

| Componente | Código | Inicio |
| --- | --- | --- |
| A · Asistente | `rag/`, `widget/` | Entorno propio del asistente |
| B · Datos y API | [componente-b](componente-b/) | [Guía de B](componente-b/GUIA_OPERATIVA_B.md) |

Los contratos compartidos permanecen en `contracts/`. El código de B se puede instalar desde su carpeta sin el resto del monorepo. Las rutas anteriores en los informes históricos corresponden a las versiones que documentan.

## Entorno de B

Ejecuta los comandos desde `componente-b/`. Si ya utilizabas el entorno del monorepo, lee primero la [transición del entorno](componente-b/README.md). El Compose conserva el nombre de proyecto y los volúmenes anteriores.

## Datos locales del asistente

Para el Componente A siguen vigentes dos
archivos locales: `universo/2025/piloto_500.csv` (fallback del cliente de B
usado por RAG) y `crudo/2025/bi_ciiu.csv` (catálogo CIIU leído por la
configuración RAG y por `rag/tests/test_pipeline.py`). En una instalación nueva,
solicita copias autorizadas al custodio acordado y colócalas bajo
`.local/datos/`; desde la raíz del repositorio exporta:

```bash
export RAG_FUENTE_EMPRESAS=.local/datos/universo/2025/piloto_500.csv
export RAG_CATALOGO_CIIU=.local/datos/crudo/2025/bi_ciiu.csv
```

La prueba de A fija la ruta `etl/datos/crudo/2025/bi_ciiu.csv` y no consume la
variable de entorno. Para ejecutarla sin cambiar A, provisiona allí una liga
simbólica local e ignorada al archivo externo:

```bash
mkdir -p etl/datos/crudo/2025
test -e etl/datos/crudo/2025/bi_ciiu.csv || \
  ln -s ../../../../.local/datos/crudo/2025/bi_ciiu.csv etl/datos/crudo/2025/bi_ciiu.csv
```

El primer archivo es consumido por el fallback RAG; el catálogo lo consume la
configuración y prueba indicadas. A debe coordinar con B el custodio, permisos
de uso y el canal para entregar copias; su responsable debe confirmar si desea
mantener esta prueba con la ruta histórica o adaptarla en su propio alcance.
No hay evidencia de una licencia que permita redistribuir esos datos en Git.
No se modificaron archivos ni contratos de A.
