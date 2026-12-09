# Contribuir

Este repositorio es un estudio de viabilidad **congelado**: no hay mantenimiento
activo ni equipo de guardia.

- **Issues:** se leen cuando hay tiempo; no hay plazo de respuesta.
- **Pull requests:** pueden quedar sin revisar. Si abres uno, explica el problema
  y cómo lo verificaste a mano.
- **Seguridad:** no abras un issue público; sigue [SECURITY.md](.github/SECURITY.md).

## Antes de proponer un cambio

1. Levanta el stack: `docker compose up --build`.
2. Verifica `curl http://localhost:5000/api/stats` y las páginas `/`,
   `/database` y `/reportes`.
3. Si tocas la base de datos, mantén sincronizados `app/sistema-final/app.py` (modelos
   SQLAlchemy) y `app/db/init/setup_db.sql`.
4. Respeta la zona horaria `America/Mexico_City` (helpers `get_mexico_time()` /
   `to_mexico_time()`) y los nombres de clase con acentos (`pantalón`).

No hay tests, linters ni CI: la verificación es manual.

## Licencia

Al contribuir aceptas que tu aportación se distribuya bajo **AGPL-3.0**, la
licencia del repositorio.
