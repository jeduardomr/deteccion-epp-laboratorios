# Política de seguridad

## Versiones soportadas

El proyecto no publica versiones etiquetadas: solo se da soporte a la rama `main`.

| Rama | Soportada |
|------|-----------|
| `main` | Sí |
| Cualquier otra | No |

## Reportar una vulnerabilidad

**No abras un issue público para un fallo de seguridad.**

Usa el reporte privado de GitHub:
<https://github.com/jeduardomr/deteccion-epp-laboratorios/security/advisories/new>

Requiere tener habilitado *Private vulnerability reporting* en **Settings → Code security**.

Incluye en el reporte:

- Commit o versión afectada.
- Pasos para reproducirlo.
- Impacto que tiene en quien lo explota.
- Prueba de concepto, si la tienes.

## Alcance

Zonas del sistema que más interesa revisar:

- Autenticación por `API_TOKEN` en las rutas `/api/*`.
- Path traversal en la descarga de reportes PDF y en el acceso a capturas.
- XSS en plantillas y en el historial del panel.
- Exposición de credenciales (`MARIADB_*`, `API_TOKEN`) en logs, reportes o en el stream de video.

## Lo que no es una vulnerabilidad

- Detección de EPP incorrecta: es precisión del modelo, no seguridad. Es un issue normal.
- Que `/api/stats` no pida token: es el healthcheck del contenedor, por diseño.

Es un proyecto académico sin equipo de guardia, así que no hay plazos de respuesta garantizados.
