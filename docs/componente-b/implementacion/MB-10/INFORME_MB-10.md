# MB-10 — API Gold

**Corte: 8 de diciembre de 2026.**

- **Implementado y desplegado:** FastAPI 1.6.0 en un backend único, integrada con Gold PostgreSQL y resolución automática del release activo.
- **Validado:** smoke HTTP Gold aprobado; 19 datasets, 14.080 empresas, precisión Decimal y linaje comprobados; las rutas privadas sin Bearer responden 401.
- **Pendiente:** carga concurrente sostenida e instalación vacía completa. La suite unitaria de API en esta rama pasó 48 pruebas con una advertencia deprecada de Starlette/httpx.

Los contratos OpenAPI propios de API se conservan en `api/contracts/`; los acuerdos compartidos con A no se modificaron.
