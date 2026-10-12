# Estudio Preliminar para Sistema de Detección Inteligente EPP

[![Licencia: CC BY-NC-ND 4.0](https://img.shields.io/badge/Licencia-CC_BY--NC--ND_4.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc-nd/4.0/deed.es)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)
![YOLO](https://img.shields.io/badge/YOLO-Ultralytics_8.4-FF6B35?style=flat)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat&logo=docker&logoColor=white)

Estudio preliminar (residencia profesional, Instituto Tecnológico Superior de Teziutlán) sobre la viabilidad de un sistema de visión por computadora para la detección en tiempo real del uso correcto de **Equipos de Protección Personal (EPP)** en laboratorios de industrias alimentarias, con referencia a la ***NOM-018-STPS-2015*** y la ***NOM-251-SSA1-2009***.

> **Alcance:** es un estudio de viabilidad y un entorno de demostración, no un sistema de producción. Ver [Limitaciones conocidas](#limitaciones-conocidas).

## Tabla de contenido

- [Perfiles de ejecución](#perfiles-de-ejecución)
- [Características](#características)
- [Tecnologías](#tecnologías)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Cómo empezar](#cómo-empezar)
- [Variables de entorno](#variables-de-entorno)
- [Cámara Raspberry Pi](#cámara-raspberry-pi)
- [Desarrollo con devcontainers](#desarrollo-con-devcontainers)
- [Limitaciones conocidas](#limitaciones-conocidas)
- [Normatividad](#normatividad)
- [Licencia](#licencia)

## Perfiles de ejecución

Tres perfiles Docker Compose independientes (no simultáneos):

| Perfil | Comando | Servicios | Propósito |
|--------|---------|-----------|-----------|
| **sistema final** (por defecto) | `docker compose up -d` | db + backend | API Flask + base de datos |
| **app-interna** | `docker compose --profile app-interna up -d` | db + backend + frontend | Herramienta Streamlit de captura/etiquetado (el frontend depende del backend) |
| **entrenamiento** | `docker compose --profile entrenamiento up -d` | entorno | Notebooks y scripts de entrenamiento (sin inferencia) |

- **Backend (sistema final):** API Flask con modelos YOLO (`yolo26m.pt` + `modeloepp_v1.pt`), dashboard web, CRUD y reportes PDF. Detalle en [app/backend/README.md](app/backend/README.md).
- **Frontend (app interna):** Streamlit para captura/etiquetado durante el desarrollo. Usa los pesos del backend. Detalle en [app/frontend/README.md](app/frontend/README.md).
- **Base de datos (MariaDB 10.11):** común a ambos perfiles operativos. Guarda detecciones, sesiones, alertas y métricas.
- **Entrenamiento:** notebooks, datasets (`data/`, `data_person/`) y resultados fuera de `app/`.

## Características

### Detección en tiempo real

- Doble cámara: **local** (V4L2) y **Raspberry Pi** (stream UDP). Detalle en [app/backend/raspi/README.md](app/backend/raspi/README.md).
- Doble inferencia YOLO: personas + EPP (15 clases: `persona`, `guante`/`no_guante`, `gafas`/`no_gafas`, `gorro`/`no_gorro`, `bata`/`no_bata`, `mascarilla`/`no_mascarilla`, `pantalón`/`no_pantalón`, `botas`/`no_botas`).
- Alertas al detectar ausencia de EPP y stream MJPEG con bounding boxes.

### Panel web

- Dashboard con tema oscuro/claro, estadísticas en vivo (personas, violaciones, FPS).
- Historial con filtros (clase, estado, modelo, confianza mínima) y gráficas de métricas de entrenamiento.
- Registro de configuraciones de modelo (ver [Limitaciones conocidas](#limitaciones-conocidas) sobre los umbrales).

### Calendario académico

- Integración con el calendario del laboratorio vía iCal (eventos, docente, carrera, horario).
- Análisis de cumplimiento por práctica o por semana.

### Reportes PDF

- Generados con WeasyPrint + Jinja2: por práctica (docentes) o semanales (encargados).
- Resumen ejecutivo con nivel de riesgo, cumplimiento por categoría de EPP, evidencia visual, incidencias con recomendaciones y distribución horaria.

### Gestión de base de datos

- CRUD web en `/database` para las cinco tablas, filtros dinámicos, exportación a CSV y vista previa de la consulta generada.

## Tecnologías

| Categoría | Tecnología |
|-----------|-----------|
| IA / Visión | Python 3.11, Ultralytics 8.4 (YOLO), OpenCV |
| Backend | Flask, Flask-CORS, Flask-SQLAlchemy |
| Base de datos | MariaDB 10.11, PyMySQL, SQLAlchemy |
| Frontend web | HTML5, CSS3, JavaScript vanilla, Chart.js (CDN) |
| Reportes PDF | WeasyPrint, Jinja2 |
| Captura | Streamlit |
| Streaming | FFmpeg (UDP/MPEG-TS), OpenCV (MJPEG) |
| Contenedores | Docker, Docker Compose, NVIDIA Container Runtime |
| Calendario | iCal (Google Calendar) |

## Estructura del proyecto

```
.
├── app/
│   ├── backend/            # Sistema final (ver su README)
│   │   ├── app.py          # API, inferencia, cámara, reportes
│   │   ├── models/         # Pesos YOLO (ignorado por git)
│   │   ├── templates/  static/   # Web (HTML/CSS/JS, uploads/, outputs/)
│   │   └── raspi/          # Nodo Raspberry Pi (ver su README)
│   ├── frontend/           # App Streamlit interna (ver su README)
│   └── db/init/setup_db.sql   # Esquema inicial de MariaDB
├── data/  data_person/     # Datasets (ignorado por git)
├── notebooks/              # Jupyter + retrain.py
├── models/                 # Pesos y corridas de entrenamiento (ignorado por git)
├── training_results/       # Corridas y pesos del entrenamiento
├── evaluation_results/     # Métricas, curvas y matrices de confusión
├── .devcontainer/          # Devcontainer de entrenamiento (raíz)
├── .env                    # Variables locales (no versionado)
├── .env.example            # Plantilla de .env (copiar y rellenar)
├── docker-compose.yml
├── docker-compose.gpu.yml  # Reservas NVIDIA (lo añade ./up.sh si hay GPU)
├── docker-compose.override.yml  # Hardware local (no versionado)
├── up.sh                   # Atajo: detecta GPU y elige compose
├── requirements.txt        # Deps de notebooks/entrenamiento
├── LICENSE
└── README.md
```

## Cómo empezar

### Prerrequisitos

- Docker y Docker Compose.
- NVIDIA Container Runtime (solo para inferencia/entrenamiento en GPU).
- Para cámara local en WSL2: `usbipd-win` con `/dev/video*` disponible.
- Para Raspberry Pi: red con la Pi accesible (ver [raspi/README.md](app/backend/raspi/README.md)).

### Pasos

1. **Clona el repositorio** y entra a la carpeta.

2. **Crea el `.env`** en la raíz a partir de [.env.example](.env.example) y rellena todas las variables (ver [Variables de entorno](#variables-de-entorno)). En particular, genera el token de la API:

   ```bash
   printf '\nAPI_TOKEN=%s\n' "$(openssl rand -hex 32)" >> .env
   ```

   > **Sin `API_TOKEN` la API no responde:** todas las rutas `/api/*` devuelven `401`.
   > El `printf` con `\n` inicial evita que el token se pegue a la línea anterior.

3. **Coloca los modelos YOLO** en `app/backend/models/`: `yolo26m.pt` (detección de
   personas) y `modeloepp_v1.pt` (clasificación de EPP, 15 clases). Pesan ~85 MB y
   **no se obtienen con `git clone`** — el repositorio versiona código y esquema, no
   pesos (ver [Limitaciones conocidas](#limitaciones-conocidas)).

   > El repositorio es **privado**: pide acceso a quien lo mantiene y baja los pesos
   > del release del proyecto. Si prefieres trabajar con modelos propios, reentrena
   > levantando el perfil de entrenamiento y copia los `.pt` resultantes a
   > `app/backend/models/`.

4. **Levanta el perfil que necesites:**

   ```bash
   docker compose up --build                       # sistema final
   docker compose --profile app-interna up -d      # herramienta Streamlit
   docker compose --profile entrenamiento up -d    # entorno de entrenamiento
   ```

   > **Portabilidad y GPU:** el `docker-compose.yml` base es 100% CPU. Para usar la
   > eGPU/NVIDIA automáticamente, levanta con `./up.sh` en vez de `docker compose`:
   > detecta la GPU con `nvidia-smi` y añade `docker-compose.gpu.yml` solo si existe
   > (`CPU=1` fuerza CPU, `GPU=1` fuerza GPU). El hardware de cámaras vive en
   > `docker-compose.override.yml`, que Compose carga automáticamente cuando existe y que
   > **no se versiona**. Sin GPU y sin ese archivo, el stack arranca en CPU en
   > cualquier máquina. Si conectas/desconectas la eGPU, re-ejecuta `./up.sh`.

5. **Accede:**

   | Servicio | URL |
   |----------|-----|
   | Panel principal | `http://localhost:5000` |
   | Base de datos (web) | `http://localhost:5000/database` |
   | Reportes | `http://localhost:5000/reportes` |
   | Streamlit | `http://localhost:8501` |
   | MariaDB | `localhost:3307` |

   Las páginas web se usan sin credenciales: el JavaScript obtiene el token del
   atributo `data-api-token` que el servidor inserta en el HTML. Para llamar a la
   API directamente, manda el header:

   ```bash
   curl -H "Authorization: Bearer $API_TOKEN" \
        -F image=@foto.jpg http://localhost:5000/api/detect
   ```

   Única excepción: `GET /api/stats` es público porque lo consulta el healthcheck
   de Docker (devuelve sólo contadores).

6. **Detener:** `docker compose down`.

   > **No añadas `-v` sin pensar.** Borra el volumen `db_data`: se pierden **todas**
   > las sesiones, detecciones y alertas registradas. Es irreversible; si solo
   > quieres reiniciar el stack, `docker compose down` es suficiente.

Tras editar `app.py`, `templates/` o `static/`, basta con `docker compose restart backend`; reconstruye (`--build`) solo si cambias un `Dockerfile` o su `requirements.txt`.

## Variables de entorno

Viven en el `.env` de la raíz (no versionado) y Compose las inyecta a los contenedores:

| Variable | Uso |
|----------|-----|
| `MARIADB_ROOT_PASSWORD`, `MARIADB_USER`, `MARIADB_PASSWORD`, `MARIADB_NAME` | MariaDB |
| `MARIADB_PORT` | Puerto interno de la BD (`DB_PORT` en el backend; el puerto host es fijo `3307`) |
| `FLASK_ENV` | Debe ser `production`. El modo debug está deshabilitado por código y no se reactiva por variable. |
| `API_TOKEN` | **Obligatorio.** Clave bearer para `Authorization` en toda ruta `/api/*`. Sin valor, la API responde `401` a todo. Generar con `openssl rand -hex 32`. |
| `ALLOWED_ORIGINS` | Orígenes permitidos por CORS, separados por coma (ej. `http://localhost:5000`). Vacío bloquea el acceso cross-origin. |
| `ICAL_CALENDAR_URL` | iCal del calendario académico. Vacío hace que `/api/calendar/week-data` responda `503`. |
| `FFMPEG_UDP_DEST` | Destino UDP del video anotado hacia la Pi |
| `DEFAULT_CAMERA_SOURCE` | Cámara inicial: `local` o `raspberry` |

## Cámara Raspberry Pi

La Pi envía video por UDP al puerto 5000 del backend; el backend devuelve el video anotado al puerto 6000 para la pantalla de la Pi. Configuración completa (hardware, systemd, IPs, solución de problemas) en [app/backend/raspi/README.md](app/backend/raspi/README.md).

## Desarrollo con devcontainers

Un contenedor por área de trabajo (filosofía del proyecto: separar entornos):

| Carpeta | Contenedor | Uso |
|---------|-----------|-----|
| Raíz (`.devcontainer/`) | Entrenamiento y notebooks | Jupyter, reentrenamiento |
| `app/backend/.devcontainer/` | Sistema final | API Flask |
| `app/frontend/.devcontainer/` | App interna | Streamlit |

Abrir la carpeta correspondiente en VS Code → *Reopen in Container*.

## Limitaciones conocidas

- **Autenticación de un solo token compartido:** toda ruta `/api/*` exige `Authorization: Bearer $API_TOKEN` (salvo `/api/stats`). No hay usuarios, roles ni sesiones, y el token viaja en el HTML de cada página. Esto frena el acceso casual y el CSRF, pero **no** a quien ya pueda abrir el panel en la red.
- **Umbrales de `model_config` no aplicados:** la inferencia usa confianza fija (0.25 personas, 0.1 EPP); el CRUD de configuración solo persiste valores.
- **Sin asociación persona↔EPP:** el cumplimiento se calcula globalmente, no por persona detectada.
- **Dependencia de red externa:** Chart.js, iconos y el iframe del calendario cargan desde CDN/Google; sin internet el dashboard pierde gráficas.
- **Datasets y pesos no versionados:** `data/`, `data_person/`, `models/`, `app/backend/models/*.pt` y `notebooks/` están en `.gitignore`; el repo solo versiona código y esquema. Un clon no incluye los pesos ni las notebooks de entrenamiento.
- **Métricas iniciales de ejemplo:** si la tabla de métricas está vacía, el backend inserta 6 épocas de muestra (no son de un entrenamiento real).

## Normatividad

Referencia de diseño (citada en los reportes):

- **NOM-018-STPS-2015:** Sistema Globalmente Armonizado de identificación y comunicación de peligros por sustancias químicas.
- **NOM-251-SSA1-2009:** Prácticas de higiene para el proceso de alimentos, bebidas y suplementos alimenticios.

## Licencia

**Creative Commons Atribución-NoComercial-SinDerivadas 4.0 Internacional (CC BY-NC-ND 4.0).** Puedes compartirlo, pero no modificarlo ni usarlo con fines comerciales sin permiso explícito del autor. Texto completo en [LICENSE](LICENSE) y en [creativecommons.org](https://creativecommons.org/licenses/by-nc-nd/4.0/deed.es).
