# Manual de usuario del portal del Observatorio EPN

Portal: `http://127.0.0.1:8001/portal` (instalación local; ver [GUIA_OPERATIVA_B.md](../../../../GUIA_OPERATIVA_B.md) §4). No requiere cuenta ni contraseña. Funciona en navegadores actuales y en pantallas de teléfono.

## 1. Qué ofrece

Información de las 14.080 empresas del ranking empresarial 2025 de la Superintendencia de Compañías, Valores y Seguros (SCVS), con su historia financiera 2012–2025, su registro en el SRI, la contratación pública de SERCOP y, cuando existe, su sitio web oficial verificado. Cada dato indica su fuente; un guion (—) significa que no hay un valor publicado, nunca cero.

## 2. Navegación

La barra bajo la cabecera, siempre visible al desplazarse, tiene siete vistas:

| Vista | Para qué sirve |
|---|---|
| Empresas | Indicadores clave, panorama por sector, buscador y lista de empresas (secciones 3 a 5) |
| Rankings | Ordena empresas por ventas, activo, pasivo, patrimonio, utilidad, personas reportadas o un indicador oficial, para un año, sector y provincia. La participación es sobre la suma de las empresas filtradas, no cuota de mercado nacional |
| Sectores | Por categoría, de 2012 a 2025: ventas agregadas, empresas con ventas, concentración (HHI y CR4), medianas de indicadores, liquidez y monto adjudicado en SERCOP, con la tabla anual |
| Territorio | Empresas, ventas y sitios verificados por provincia |
| TIC | Adopción de TIC del INEC por sector o tamaño (2024) y su evolución 2016–2024. Es una estadística de la encuesta, no describe a ninguna empresa |
| Calidad de datos | Cobertura por año y por fuente, alertas, indicadores no calculables, perfiles web y frescura de cada fuente. Mide cuántos datos hay, no su precisión |
| Fuentes y metodología | Fuentes oficiales con años, granularidad y licencia; resumen de la metodología |

**Descargar CSV** (en Rankings, Sectores, TIC y la pestaña Evolución de la ficha) guarda los datos que se ven, tomados del API público. Usa UTF-8, separador coma y punto decimal. El ranking descarga hasta las primeras 1.000 posiciones del filtro.

## 3. Pantalla inicial

- **Indicadores clave:** empresas en la cohorte, ventas del ejercicio, empresas con sitio verificado (y cuántas con identidad confirmada) y perfiles ricos o completos.
- **Panorama por sector:** una tarjeta por sector (Manufactura, Comercio, Finanzas y seguros, Actividades profesionales, Tecnología) con el número de empresas, el porcentaje con sitio verificado y una barra de completitud de perfiles (completo, rico, básico).
- **Buscador:** razón social, sector, provincia, tamaño y orden (mayor venta, más empleados o nombre). Pulse **Buscar**.
- **Lista de empresas:** ventas en formato compacto (el valor exacto aparece al pasar el cursor) y empleados del último ejercicio. Use **Anterior** y **Siguiente** para paginar.

## 4. Ficha de una empresa

Haga clic en una fila de la lista o del ranking. La ficha ocupa todo el ancho; **← Volver** regresa a la vista anterior en la misma posición.

| Pestaña | Contenido |
|---|---|
| Resumen | Actividad económica y estado en el SRI, tipo de compañía, establecimientos, perfil web verificado y **fuentes de esta ficha** |
| Evolución | Gráfico 2012–2025 de ventas, activo, pasivo, patrimonio, utilidad o personas reportadas; variación interanual; crecimiento anual compuesto; percentil de ventas dentro de su sector |
| Finanzas | Selector de ejercicio; estados financieros reportados; indicadores oficiales (porcentajes y «veces») con su estado; **indicadores analíticos complementarios** |
| Sucursales | Establecimientos del SRI por provincia y cantón, abiertos y totales |
| Contratación pública | Adjudicaciones y montos por año (SERCOP) |
| Comparación sectorial | Posición de la empresa frente al rango típico (percentil 25 a 75) de su sector y la mediana de su división CIIU |

### Cómo leer los estados

- **Oficial:** indicador del Gold activo calculado con la fórmula aprobada.
- **Calculado (variante):** indicador analítico complementario, por ejemplo el margen bruto con el costo del estado financiero cuando el resumen no lo publica.
- **Derivado:** valor obtenido de otros publicados, por ejemplo patrimonio = activo − pasivo cuando la fuente publicó 0 o sin signo.
- **Inconsistente:** la fuente publica valores que no cuadran o difieren entre formularios.
- **No disponible / no calculable:** falta un dato necesario o el año anterior; se indica el motivo.

### Sitio web e identidad

La ficha distingue dos cosas:

- **Identidad del sitio:** *confirmada* (el sitio muestra el RUC o la razón social), *por nombre comercial* (muestra el nombre comercial registrado en el SRI) o *no confirmada* (solo coinciden palabras del nombre; en rojo, requiere revisión).
- **Completitud del perfil:** completo, rico (3 o más de 7 elementos), básico o solo nombre comercial.

Que una empresa no tenga sitio en el portal no significa que no lo tenga: solo que no se pudo verificar con fuentes documentadas.

## 5. Comparar empresas

En la ficha pulse **Agregar a la comparación** (hasta cuatro empresas). La sección **Comparación entre empresas** muestra ventas e indicadores clave del último ejercicio de cada una. **Vaciar** reinicia la comparación.

## 6. Para usuarios técnicos

La documentación interactiva del API está en `/docs`. Los endpoints públicos que usa el portal están descritos en [api/README.md](../../../../api/README.md) y el significado de cada campo en [DICCIONARIO_DATOS.md](DICCIONARIO_DATOS.md).
