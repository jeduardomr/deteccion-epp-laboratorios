# 0001 — No usar Dependabot para actualizaciones de versión

- Fecha: 2026-10-26
- Estado: aceptada

## Contexto

Las dependencias usan pisos mínimos (`>=`, sin lockfile) en
`app/sistema-final/requirements.txt` y `app/app-interna/requirements.txt`, más
imágenes de Docker. `numpy` lleva además techo `<2` en el sistema final por el
ABI descrito en la decisión. No hay tests, CI ni
linters: la verificación es manual (`docker compose up --build`,
`/api/stats` y las páginas del panel).

Una corrida con `.github/dependabot.yml` generó 11 pull requests: saltos de dos
a ocho versiones mayores en `numpy`, `weasyprint`, `pillow`,
`opencv-python-headless`, `reportlab` y `flask-cors`, y el cambio de imagen base
`python:3.11-slim` → `3.12-slim`.

## Decisión

No se adopta Dependabot para actualizaciones de versión: se cierran los PRs y se
elimina la configuración.

Motivos:

- `numpy` 2.x rompe el ABI de `opencv-python-headless` y `ultralytics`, que
  vienen compilados contra 1.x.
- `weasyprint` 70 exige un `pydyf` y un Pango más nuevos que los del Dockerfile.
- `ultralytics` cambia el postprocesado entre versiones menores: los pesos y las
  métricas ya registradas dejan de ser comparables.
- Sin tests, cada actualización exige una verificación manual completa.
- Es un estudio de viabilidad, sin mantenimiento continuo.

Sí se mantienen **Dependabot alerts** (Settings → Code security), que informan
CVEs sin abrir PRs ni ramas.

## Consecuencias

- Las versiones quedan congeladas: son parte de las condiciones del experimento.
- Ante una alerta de seguridad se actualiza **un** paquete, se reconstruye la
  imagen y se verifica a mano.
- En diciembre de 2026 se revisaron los pins contra OSV: se actualizaron Flask,
  Flask-CORS, Jinja2, requests, Pillow, PyMySQL, python-dotenv y WeasyPrint, y
  se eliminó `reportlab` (no se usaba). `numpy`, `opencv-python-headless`,
  `ultralytics` y `matplotlib` se mantienen en las versiones del experimento.
- Antes de publicar el repositorio: `pip-audit -r app/sistema-final/requirements.txt`.
