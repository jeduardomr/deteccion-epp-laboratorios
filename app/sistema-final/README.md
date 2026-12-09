# Sistema Final — EPP (Flask)

Backend Flask + YOLO para detección de EPP en tiempo real en laboratorios de industrias alimentarias. Ver el [README raíz](../../README.md) para la visión general del proyecto.

## Descripción

API Flask con doble inferencia YOLO (personas + EPP), streaming MJPEG, CRUD sobre MariaDB y generación de reportes PDF. Sirve además el dashboard web, el módulo de base de datos y el módulo de reportes.

## Estructura

```
app/sistema-final/
├── app.py                 # Aplicación principal (rutas, modelos, cámara, reportes)
├── Dockerfile             # Imagen del servicio backend
├── requirements.txt       # Dependencias con pisos mínimos (>=)
├── .dockerignore          # Excluye models/, uploads/, outputs/, raspi/ del build
├── .env.example           # Plantilla de variables (copiar a .env en la raíz)
├── models/                # Pesos YOLO (ignorado por git, copiar manualmente)
│   ├── yolo26m.pt         # Detección de personas
│   └── modeloepp_v1.pt    # Clasificación de EPP (15 clases)
├── templates/
│   ├── index.html         # Dashboard principal
│   ├── database.html      # Gestión de base de datos
│   ├── ModuloReportes.html  # Módulo de reportes
│   └── reports/report_template.html  # Plantilla del PDF
├── static/
│   ├── css/  js/          # Dashboard, CRUD y reportes (vanilla JS, sin build)
│   ├── uploads/ outputs/  # Capturas (ignorado por git, se crea en arranque)
│   └── logo.png           # Logo del proyecto para los PDF
├── raspi/                 # Nodo de captura Raspberry Pi (ver raspi/README.md)
└── README.md
```

## Puesta en marcha

```bash
# Desde la raíz del proyecto, con .env configurado:
docker compose up --build

# Solo reconstruir tras cambiar Dockerfile o requirements.txt.
# Para cambios en app.py, templates/ o static/: basta con
docker compose restart backend
```

## Endpoints

> **Autenticación:** todas las rutas `/api/*` exigen el header
> `Authorization: Bearer $API_TOKEN`, salvo `GET /api/stats` (lo usa el
> healthcheck de Docker). Las páginas web no lo piden: el token llega en el
> atributo `data-api-token` del `<body>`.

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/` | Dashboard principal |
| `GET` | `/database` | Gestión de base de datos |
| `GET` | `/reportes` | Módulo de reportes |
| `GET` | `/video_feed` | Stream MJPEG anotado |
| `POST` | `/api/detect` | Inferencia sobre imagen (`image`, multipart) |
| `POST` | `/api/save_current` | Guarda el frame actual de la cámara |
| `POST` | `/api/start_camera` `/api/stop_camera` | Control de la cámara |
| `POST` | `/api/set_camera_source` | Fuente: `local` o `raspberry` |
| `GET` | `/api/latest_stats` | Últimas detecciones + FPS (polling del dashboard) |
| `GET` | `/api/stats` | Contadores globales (también lo usa el healthcheck) |
| `GET/POST/PUT/DELETE` | `/api/detections`, `/api/sessions`, `/api/alerts`, `/api/metrics`, `/api/models` | CRUD por tabla |
| `GET/POST/DELETE` | `/api/calendar` | Enlace del calendario (se guarda en `calendar_config`) |
| `GET` | `/api/calendar/week-data` | Eventos iCal de la semana (usa el enlace configurado o `ICAL_CALENDAR_URL`) |
| `GET` | `/api/reports/week-summary`, `/api/reports/weekly`, `/api/reports/event-detail` | Datos para reportes |
| `POST` | `/api/reports/export` | Genera el PDF (WeasyPrint) |

## Variables de entorno

Se inyectan vía `docker-compose.yml` desde el `.env` de la raíz (plantilla en [../../.env.example](../../.env.example)).

| Variable | Uso |
|----------|-----|
| `FLASK_ENV` | Debe ser `production`. El debug está fijado en `False` por código. |
| `API_TOKEN` | Obligatorio. Bearer para todas las rutas `/api/*` salvo `/api/stats`. |
| `ALLOWED_ORIGINS` | Orígenes CORS permitidos, separados por coma. |
| `ICAL_CALENDAR_URL` | iCal de respaldo cuando no hay calendario configurado desde el panel. |
| `DB_*` | Credenciales de MariaDB, reescritas desde `MARIADB_*` en el `.env`. |

> **Nota:** existe también un `.env.example` en esta carpeta; la fuente canónica
> es el de la raíz. Si divergen, manda el de la raíz.

## Notas de desarrollo

- Zona horaria: siempre `America/Mexico_City` con los helpers `get_mexico_time()` / `to_mexico_time()` de `app.py`; no usar `datetime.now()` naive.
- Las clases EPP usan tildes (`pantalón`); la comparación contra `VIOLATION_CLASSES` es exacta (UTF-8).
- La inferencia de cámara y `/api/detect` comparten los modelos bajo un lock (`infer_lock`).
- `image_path` / `output_path` pasan por `safe_rel_path()`: canonicaliza y rechaza cualquier ruta fuera de `BASE_DIR`.
- `/api/detect` está limitado a 10 peticiones/minuto y `/api/save_current` a 30 (rate limit en memoria, se reinicia con el contenedor).
- Los errores devuelven mensajes genéricos; el detalle va a `docker compose logs backend` vía `app.logger.exception()`.
- Devcontainer propio en `.devcontainer/` (tema Monokai Dimmed).
