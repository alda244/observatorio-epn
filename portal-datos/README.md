# Portal de datos del Observatorio EPN

El servicio FastAPI entrega el directorio en [localhost:8001/portal](http://127.0.0.1:8001/portal).
Para actualizar el HTML dentro de la imagen, ejecuta `docker compose up -d --build --no-deps api`
desde la raíz. El portal usa el mismo origen y no requiere otro servidor ni dependencias de frontend.

La consulta pública usa `/v1/empresas` para búsqueda por razón social, grupo, orden y paginación,
el detalle por expediente para las cifras históricas de ranking y `/perfil-corporativo` para
el enriquecimiento verificado. El gráfico permite cambiar de métrica y consultar el valor por
año con teclado o puntero. Las cifras públicas corresponden al último ejercicio disponible
para cada empresa. Los faltantes se muestran con un guion.

Las fichas consolidadas, los registros detallados, los indicadores Gold, el contexto regulatorio
y la preparación del catálogo CKAN siguen en el canal privado. La página no solicita credenciales.
La publicación CKAN depende de la decisión compartida sobre ADR0009.
