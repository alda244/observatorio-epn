# portal-datos · Componente B

Dueño: Eduardo Muzo. Interfaz de publicación y consulta de conjuntos de datos abiertos.

**Dirección adoptada para B: arquitectura híbrida CKAN + plataforma propia**, según
[ADR0009](../docs/adr/0009-arquitectura-hibrida-componente-b.md). La implementación
sigue pendiente: CKAN será catálogo y portal de datasets; la plataforma propia
ofrecerá directorio, Company Profiles y analítica, con FastAPI como API especializada.

CKAN enlazará exports inmutables por release sin duplicar toda la base analítica.
La revisión de acuerdos compartidos sigue pendiente; no se instalaron servicios
ni se creó frontend por esta decisión. PoC y publicación: MB-13–16. El primer
vertical financiero H1 debe incluir Airflow y dbt, aunque CKAN se integre después.
