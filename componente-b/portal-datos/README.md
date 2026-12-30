# Portal de datos del Observatorio EPN

El servicio FastAPI entrega el directorio en [localhost:8001/portal](http://127.0.0.1:8001/portal).
Para actualizar el HTML dentro de la imagen, ejecuta `docker compose up -d --build --no-deps api`
desde `componente-b/`. El portal usa el mismo origen y no requiere otro servidor ni dependencias de frontend.

La consulta pública usa `/v1/empresas` (búsqueda por razón social, sector, provincia, tamaño y
orden), `/v1/empresas/resumen-sectorial` para el panorama por sector, el detalle por expediente
para las series históricas, `/ficha-ampliada` para las pestañas de finanzas, sucursales,
contratación pública y comparación sectorial, y `/perfil-corporativo` para el sitio verificado.
La ficha distingue el nivel de identidad del sitio (confirmada, por nombre comercial o no
confirmada) de la completitud del perfil. La comparación entre empresas reúne hasta cuatro
fichas. Los faltantes se muestran con un guion y nunca como cero.

El contacto registral SCVS, los registros detallados, los indicadores Gold completos, el contexto
regulatorio y la preparación del catálogo CKAN siguen en el canal privado. La página no solicita
credenciales.
La publicación CKAN depende de la decisión compartida sobre ADR0009.
