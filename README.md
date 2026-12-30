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

El prototipo de A busca `piloto_500.csv` y `bi_ciiu.csv` en `rag/datos/`. Ambos se suministran fuera de Git. Para usar los archivos en otra ubicación, configura `RAG_FUENTE_EMPRESAS` y `RAG_CATALOGO_CIIU` con sus rutas absolutas. Las pruebas del asistente también respetan la ubicación del catálogo.

Si ya tienes esos archivos en `.local/datos/`, puedes reutilizarlos desde la raíz del repositorio.

```bash
export RAG_FUENTE_EMPRESAS="$PWD/.local/datos/universo/2025/piloto_500.csv"
export RAG_CATALOGO_CIIU="$PWD/.local/datos/crudo/2025/bi_ciiu.csv"
```

Conserva las carpetas de datos antiguas hasta haber comprobado las rutas de ambos componentes. Git solo mueve los archivos versionados.
