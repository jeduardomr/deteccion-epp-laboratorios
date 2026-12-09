# Estudio Preliminar para Sistema de Detección Inteligente EPP

[![Licencia: AGPL-3.0](https://img.shields.io/badge/Licencia-AGPL--3.0-blue.svg)](https://www.gnu.org/licenses/agpl-3.0.html)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=flat&logo=python&logoColor=white)
![YOLO](https://img.shields.io/badge/YOLO-Ultralytics_8.4-FF6B35?style=flat)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat&logo=docker&logoColor=white)

<img src="docs/portada-safevision.png" alt="SafeVision EPP — Critical Vsion, Smart AI Visual Systems" width="100%">

<p align="center">
  <a href="https://innova.tecnm.mx/"><img src="docs/insignia-innovatecnm.png" alt="InnovaTecNM 2026 — Etapa Local ABR–MAY" width="440"></a>
</p>

Estudio preliminar sobre la viabilidad de un sistema de visión por computadora para la detección en tiempo real del uso correcto de **Equipos de Protección Personal (EPP)** en laboratorios de industrias alimentarias, con referencia a la ***NOM-018-STPS-2015*** y la ***NOM-251-SSA1-2009***.

> **Alcance:** es un estudio de viabilidad y un entorno de demostración, no un sistema de producción. Ver [Limitaciones conocidas](#limitaciones-conocidas).

## Tabla de contenido

- [Perfiles de ejecución](#perfiles-de-ejecución)
- [Características](#características)
- [Tecnologías](#tecnologías)
- [Arquitectura](#arquitectura)
- [Capturas](#capturas)
- [Investigación](#investigación)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Cómo empezar](#cómo-empezar)
- [Variables de entorno](#variables-de-entorno)
- [Cámara Raspberry Pi](#cámara-raspberry-pi)
- [Desarrollo con devcontainers](#desarrollo-con-devcontainers)
- [Limitaciones conocidas](#limitaciones-conocidas)
- [Normatividad](#normatividad)
- [Autoría y contribuciones](#autoría-y-contribuciones)
- [Licencia](#licencia)

## Perfiles de ejecución

Tres perfiles Docker Compose independientes (no simultáneos):

| Perfil | Comando | Servicios | Propósito |
|--------|---------|-----------|-----------|
| **sistema final** (por defecto) | `docker compose up -d` | db + backend | API Flask + base de datos |
| **app-interna** | `docker compose --profile app-interna up -d` | db + backend + app-interna | Herramienta Streamlit de captura/etiquetado (la app-interna depende del backend) |
| **entrenamiento** | `docker compose --profile entrenamiento up -d` | entorno | Notebooks y scripts de entrenamiento (sin inferencia) |

- **Sistema final (Flask):** API con modelos YOLO (`yolo26m.pt` + `modeloepp_v1.pt`), dashboard web, CRUD y reportes PDF. Detalle en [app/sistema-final/README.md](app/sistema-final/README.md).
- **App interna (Streamlit):** captura/etiquetado durante el desarrollo. Usa los pesos del sistema final. Detalle en [app/app-interna/README.md](app/app-interna/README.md).
- **Base de datos (MariaDB 10.11):** común a ambos perfiles operativos. Guarda detecciones, sesiones, alertas y métricas.
- **Entrenamiento:** notebooks, datasets (`data/`, `data_person/`) y resultados fuera de `app/`.

## Características

### Detección en tiempo real

- Doble cámara: **local** (V4L2) y **Raspberry Pi** (stream UDP). Detalle en [app/sistema-final/raspi/README.md](app/sistema-final/raspi/README.md).
- Doble inferencia YOLO: personas + EPP (15 clases: `persona`, `guante`/`no_guante`, `gafas`/`no_gafas`, `gorro`/`no_gorro`, `bata`/`no_bata`, `mascarilla`/`no_mascarilla`, `pantalón`/`no_pantalón`, `botas`/`no_botas`).
- Alertas al detectar ausencia de EPP y stream MJPEG con bounding boxes.

### Panel web

- Dashboard con tema oscuro/claro, estadísticas en vivo (personas, violaciones, FPS).
- Historial con filtros (clase, estado, modelo, confianza mínima) y gráficas de métricas de entrenamiento.
- Registro de configuraciones de modelo (ver [Limitaciones conocidas](#limitaciones-conocidas) sobre los umbrales).

### Calendario de prácticas

- Integración con el calendario del laboratorio vía iCal (eventos, docente, carrera, horario).
- El enlace se configura desde **Configuración** en el panel y se guarda en MariaDB; se transforma al formato de Google Calendar para el iframe de Reportes. `ICAL_CALENDAR_URL` queda como respaldo si no hay enlace configurado.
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

## Arquitectura

Flujo completo: las cámaras y la Raspberry Pi alimentan la API Flask, que corre la
inferencia YOLO, persiste en MariaDB y produce los reportes PDF. La app interna de
Streamlit escribe el dataset local y el calendario aporta las prácticas del
laboratorio.

```mermaid
flowchart TB
  accTitle: Arquitectura del sistema de detección de EPP
  accDescr: Cámaras y navegador alimentan la API Flask, que usa YOLO, guarda en MariaDB y genera reportes PDF; Streamlit escribe el dataset y el calendario aporta las prácticas.

  subgraph CAP["Captura y clientes"]
    direction LR
    cam["Cámaras y Raspberry Pi<br/>V4L2 local · UDP 10.42.0.x"]
    nav["Navegador web<br/>dashboard · CRUD · reportes"]
    st["App interna · Streamlit<br/>captura y etiquetado"]
  end

  subgraph CORE["Núcleo · Docker Compose"]
    direction LR
    yolo["Modelos YOLO<br/>yolo26m.pt · modeloepp_v1.pt"]
    flask["Flask · API + dashboard<br/>app.py · :5000 · /api/*"]
    pdf["Reportes PDF<br/>WeasyPrint · Jinja2"]
  end

  subgraph DATA["Datos y servicios"]
    direction LR
    cal["Google Calendar<br/>iCal · prácticas del laboratorio"]
    db[("MariaDB<br/>localhost:3307 · epp_db")]
    ds[("Dataset local<br/>data/raw · imágenes + labels")]
  end

  cam -->|UDP · TS| flask
  nav -->|HTTP/MJPEG| flask
  st -->|CAPTURAS| ds
  flask -->|INFERENCIA| yolo
  flask -->|WEASYPRINT| pdf
  flask -->|SQL| db
  pdf -->|CONSULTA| db
  cal -->|ICAL| flask

  classDef focus stroke:#00A86B,stroke-width:2px;
  class flask,db focus;
```

> Los bordes verdes marcan los dos puntos de integración: Flask y MariaDB.

## Capturas

> Maquetas de referencia de la interfaz; no son capturas de una sesión real con cámara.

### Sistema final (Flask)

<p>
  <img src="docs/capturas/flask-dashboard.png" alt="Dashboard de detección en tiempo real" width="49%">
  <img src="docs/capturas/flask-subir-imagen.png" alt="Subida de imagen para detección" width="49%">
</p>
<p>
  <img src="docs/capturas/flask-historial.png" alt="Historial de detecciones y sesiones" width="49%">
  <img src="docs/capturas/flask-reportes.png" alt="Módulo de reportes" width="49%">
</p>
<p>
  <img src="docs/capturas/flask-metricas.png" alt="Métricas del sistema" width="49%">
  <img src="docs/capturas/flask-base-datos.png" alt="Administración de la base de datos" width="49%">
</p>
<p align="center">
  <img src="docs/capturas/flask-configuracion.png" alt="Configuración de cámara, calendario y modelo" width="49%">
</p>

### App interna (Streamlit)

<p align="center">
  <img src="docs/capturas/streamlit-captura.png" alt="Panel de captura y monitoreo en Streamlit" width="49%">
</p>

## Investigación

<p align="center">
  <a href="https://jeduardomr.github.io/deteccion-epp-laboratorios/"><img src="docs/investigacion/portada-investigacion.png" alt="Portada de Bases y fundamentos del sistema de detección de EPP" width="330"></a>
</p>

**[Bases y fundamentos del sistema de detección de EPP](https://jeduardomr.github.io/deteccion-epp-laboratorios/)** (31 páginas, PDF · 467 KB) — estado del arte, marco normativo y decisiones de arquitectura para laboratorios de la industria alimentaria.

Documentación en GitHub Pages: [jeduardomr.github.io/deteccion-epp-laboratorios](https://jeduardomr.github.io/deteccion-epp-laboratorios/) · [PDF directo desde el repositorio](docs/investigacion/bases-y-fundamentos-deteccion-epp.pdf)

> El documento se distribuye bajo [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/deed.es), distinta de la AGPL-3.0 del código. Se publica solo el PDF compilado; las fuentes LaTeX permanecen locales y no se versionan.

## Estructura del proyecto

```
.
├── app/
│   ├── sistema-final/      # Sistema final Flask + panel web (ver su README)
│   │   ├── app.py          # API, inferencia, cámara, reportes
│   │   ├── models/         # Pesos YOLO (ignorado por git)
│   │   ├── templates/  static/   # Web (HTML/CSS/JS, uploads/, outputs/)
│   │   └── raspi/          # Nodo Raspberry Pi (ver su README)
│   ├── app-interna/        # App Streamlit interna (ver su README)
│   └── db/init/setup_db.sql   # Esquema inicial de MariaDB
├── data/  data_person/     # Datasets (ignorado por git)
├── notebooks/              # Jupyter + retrain.py (ignorado por git)
├── models/                 # Pesos y corridas de entrenamiento (ignorado por git)
├── training_results/       # Corridas y pesos del entrenamiento (ignorado por git)
├── evaluation_results/     # Métricas, curvas y matrices de confusión (ignorado por git)
├── .devcontainer/          # Devcontainer de entrenamiento (raíz)
├── .env                    # Variables locales (no versionado)
├── .env.example            # Plantilla de .env (copiar y rellenar)
├── docs/                   # GitHub Pages, capturas, ADR e investigación
├── docker-compose.yml
├── docker-compose.gpu.yml  # Reservas NVIDIA (lo añade ./up.sh si hay GPU)
├── docker-compose.override.yml  # Hardware local (no versionado)
├── up.sh                   # Atajo: detecta GPU y elige compose
├── requirements.txt        # Deps de notebooks/entrenamiento
├── .github/                # Plantillas y políticas de seguridad
├── CITATION.cff            # Cita del software
├── CONTRIBUTING.md
├── THIRD_PARTY.md
├── .gitignore
├── LICENSE
└── README.md
```

## Cómo empezar

### Prerrequisitos

- Docker y Docker Compose.
- NVIDIA Container Runtime (solo para inferencia/entrenamiento en GPU).
- Para cámara local en WSL2: `usbipd-win` con `/dev/video*` disponible.
- Para Raspberry Pi: red con la Pi accesible (ver [raspi/README.md](app/sistema-final/raspi/README.md)).

### Pasos

1. **Clona el repositorio** y entra a la carpeta.

2. **Crea el `.env`** en la raíz a partir de [.env.example](.env.example) y rellena todas las variables (ver [Variables de entorno](#variables-de-entorno)). En particular, genera el token de la API:

   ```bash
   printf '\nAPI_TOKEN=%s\n' "$(openssl rand -hex 32)" >> .env
   ```

   > **Sin `API_TOKEN` Compose no levanta el backend.** Ejecutada fuera de Compose,
   > la API falla cerrada con `401` en todas las rutas `/api/*`.
   > El `printf` con `\n` inicial evita que el token se pegue a la línea anterior.

3. **Coloca los modelos YOLO** en `app/sistema-final/models/`: `yolo26m.pt` (detección de
   personas) y `modeloepp_v1.pt` (clasificación de EPP, 15 clases). Pesan ~85 MB y
   **no se obtienen con `git clone`** — el repositorio versiona código y esquema, no
   pesos (ver [Limitaciones conocidas](#limitaciones-conocidas)).

   > Los pesos **no se distribuyen** con este repositorio ni como assets del
   > release: son privados. Si prefieres trabajar con modelos propios, reentrena
   > levantando el perfil de entrenamiento y copia los `.pt` resultantes a
   > `app/sistema-final/models/`.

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
| `MARIADB_ROOT_PASSWORD`, `MARIADB_USER`, `MARIADB_PASSWORD`, `MARIADB_NAME` | MariaDB. El backend no arranca si `MARIADB_PASSWORD` está vacío. |
| `MARIADB_PORT` | Puerto interno de la BD (`DB_PORT` en el backend; el puerto host es fijo `3307`) |
| `FLASK_ENV` | Debe ser `production`. El modo debug está deshabilitado por código y no se reactiva por variable. |
| `API_TOKEN` | **Obligatorio.** Clave bearer para `Authorization` en toda ruta `/api/*`. Sin valor, Compose no levanta el backend; ejecutado fuera de Compose, la API falla cerrada con `401`. Generar con `openssl rand -hex 32`. |
| `ALLOWED_ORIGINS` | Orígenes permitidos por CORS, separados por coma (ej. `http://localhost:5000`). Vacío bloquea el acceso cross-origin. |
| `ICAL_CALENDAR_URL` | iCal de respaldo cuando no hay calendario configurado desde el panel. Vacío y sin configuración hace que `/api/calendar/week-data` responda `503`. |
| `FFMPEG_UDP_DEST` | Destino UDP del video anotado hacia la Pi |
| `DEFAULT_CAMERA_SOURCE` | Cámara inicial: `local` o `raspberry` |

## Cámara Raspberry Pi

La Pi envía video por UDP al puerto 5000 del backend; el backend devuelve el video anotado al puerto 6000 para la pantalla de la Pi. Configuración completa (hardware, systemd, IPs, solución de problemas) en [app/sistema-final/raspi/README.md](app/sistema-final/raspi/README.md).

### Cámara local con Docker

El acceso a `/dev/video*` no viene en el compose base: créalo en `docker-compose.override.yml` (local, no versionado; `up.sh` lo carga si existe):

```yaml
services:
  backend:
    devices:
      - /dev/video0:/dev/video0
    group_add: ["44"]  # grupo video en el host
```

Repite el bloque en `app-interna` si la captura de Streamlit usará la misma cámara.

## Desarrollo con devcontainers

Un contenedor por área de trabajo (filosofía del proyecto: separar entornos):

| Carpeta | Contenedor | Uso |
|---------|-----------|-----|
| Raíz (`.devcontainer/`) | Entrenamiento y notebooks | Jupyter, reentrenamiento |
| `app/sistema-final/.devcontainer/` | Sistema final | API Flask |
| `app/app-interna/.devcontainer/` | App interna | Streamlit |

Abrir la carpeta correspondiente en VS Code → *Reopen in Container*.

## Limitaciones conocidas

- **Autenticación de un solo token compartido:** toda ruta `/api/*` exige `Authorization: Bearer $API_TOKEN` (salvo `/api/stats`). No hay usuarios, roles ni sesiones, y el token viaja en el HTML de cada página. Esto frena el acceso casual y el CSRF, pero **no** a quien ya pueda abrir el panel en la red.
- **Solo para red local de confianza:** no expongas el puerto `5000` a Internet. El token se entrega en el HTML del panel y `/video_feed` no pide autenticación.
- **Capturas sin auth ni retención:** las imágenes de `app/sistema-final/static/uploads|outputs` se sirven bajo `/static/` sin token, no se cifran y nunca se purgan. Contienen personas identificables: bórralas antes de compartir el equipo o una copia del volumen.
- **Modo degradado sin pesos:** si faltan los `.pt`, la app arranca igual y `/api/detect` responde `models_loaded:false` con lista vacía. El panel no distingue eso de "no hay nadie en cuadro".
- **Rate limit por ruta, no por IP:** el límite es global por nombre de función; un solo cliente puede agotar `/api/detect` para los demás. Suficiente para un laboratorio, no para exposición pública.
- **Umbrales de `model_config` no aplicados:** la inferencia usa confianza fija (0.25 personas, 0.1 EPP); el CRUD de configuración solo persiste valores.
- **Sin asociación persona↔EPP:** el cumplimiento se calcula globalmente, no por persona detectada, y solo cubre 4 de las 7 categorías (guante, gafas, gorro y bata).
- **Dependencia de red externa:** Chart.js, iconos y el iframe del calendario cargan desde CDN/Google; sin internet el dashboard pierde gráficas.
- **Datasets y pesos no versionados:** `data/`, `data_person/`, `models/`, `app/sistema-final/models/*.pt` y `notebooks/` están en `.gitignore`; el repo solo versiona código y esquema. Un clon no incluye los pesos ni las notebooks de entrenamiento.
- **Versiones de entrenamiento e inferencia:** la imagen del perfil `entrenamiento` usa Ultralytics 8.4.12 y el backend pide Ultralytics >=8.4.30; son las condiciones del experimento, no una recomendación de despliegue.
- **Curvas solo del modelo EPP:** la tabla de métricas se siembra con las 100 épocas reales de `modeloepp_v1` desde `app/sistema-final/data/training_metrics_epp.csv`; el modelo de personas no tiene curvas en el panel.

## Normatividad

Referencia de diseño (citada en los reportes):

- **NOM-018-STPS-2015:** Sistema Globalmente Armonizado de identificación y comunicación de peligros por sustancias químicas.
- **NOM-251-SSA1-2009:** Prácticas de higiene para el proceso de alimentos, bebidas y suplementos alimenticios.

## Autoría y contribuciones

- **App interna (`app/app-interna/`):** desarrollada por [@jeduardomr](https://github.com/jeduardomr) durante su residencia profesional (enero–mayo de 2026).
- **Sistema final (`app/sistema-final/`):** desarrollado en conjunto durante el mismo periodo, en el marco de la convocatoria InnovaTecNM 2026:
  - **Concepción y dirección:** planteamiento teórico e idea de funcionamiento del sistema: [@jeduardomr](https://github.com/jeduardomr).
  - **Backend, modelos e integración** (`app.py`, API, inferencia YOLO, base de datos y reportes): [@jeduardomr](https://github.com/jeduardomr).
  - **Frontend visual e interacción** (`templates/` y `static/`): aportado por el **Equipo EPP Lab** —el diseño visual del panel y la lógica con la que la interfaz se comunica con el modelo en funcionamiento (visualización en vivo, estados y acciones del operador).
  El equipo decidió no publicar nombres ni cuentas individuales, por lo que su aportación se reconoce de forma colectiva.
- **Documento de investigación:** autoría individual de [@jeduardomr](https://github.com/jeduardomr), publicado bajo CC BY-NC-ND 4.0 (ver [Investigación](#investigación)).
- **Integración, despliegue y repositorio:** [@jeduardomr](https://github.com/jeduardomr) integró el sistema final, la app interna, MariaDB y el entorno de entrenamiento con Docker Compose (perfiles independientes, `up.sh` para CPU/GPU, healthchecks y configuración por `.env`), y estuvo a cargo de la publicación. El historial Git refleja quién publicó cada cambio; la autoría por componente es la declarada arriba.

## Licencia

**GNU Affero General Public License v3.0 (AGPL-3.0).** Puedes usar, estudiar, modificar y redistribuir el proyecto, incluso con fines comerciales, siempre que las obras derivadas se distribuyan bajo la misma licencia y el código fuente quede disponible para quien use el servicio por red. Texto completo en [LICENSE](LICENSE) y en [gnu.org](https://www.gnu.org/licenses/agpl-3.0.html).

Los pesos (`yolo26m.pt`, `modeloepp_v1.pt`) **no se distribuyen** con este repositorio. `yolo26m.pt` es un modelo de [Ultralytics](https://www.ultralytics.com/license) (AGPL-3.0); `modeloepp_v1.pt` es un entrenamiento propio y tampoco se publica.
