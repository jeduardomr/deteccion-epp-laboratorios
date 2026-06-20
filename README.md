# Estudio Preliminar para Sistema de Detección Inteligente EPP

[![Licencia: CC BY-NC-ND 4.0](https://img.shields.io/badge/Licencia-CC_BY--NC--ND_4.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc-nd/4.0/deed.es)

![Base YOLO26](https://img.shields.io/badge/Base_Model-YOLO26-FF6B35?style=flat&logo=YOLO&logoColor=white&colorA=003366&colorB=FF6B35)
![EPP Model v1.0](https://img.shields.io/badge/EPP_Model-v1.0-003366?style=flat&logo=pytorch&logoColor=white&colorA=003366&colorB=EE4C2C)            

Este repositorio contiene el código fuente y la documentación del proyecto de residencia profesional "Estudio Preliminar para Sistema de Detección Inteligente EPP mediante el uso de IA en Laboratorios" desarrollado en el Instituto Tecnológico Superior de Teziutlán. El objetivo es desarrollar y evaluar la viabilidad de un sistema de visión por computadora para la detección en tiempo real del uso correcto de **Equipos de Protección Personal (EPP)** en laboratorios de industrias alimentarias, alineado con las normativas mexicanas ***NOM-018-STPS-2015*** y ***NOM-251-SSA1-2009***.

## Descripción del Proyecto
El sistema está compuesto por tres servicios principales orquestados con Docker Compose:

* **Backend (Flask API):** Contiene los modelos de IA (`yolo26m.pt` para personas y `modeloepp_v1.pt` para EPP) y expone múltiples endpoints: `/api/detect` para inferencia, un panel de control web interactivo (HTML/JS) en la raíz, y un CRUD completo para gestionar la base de datos MariaDB.
* **Base de datos (MariaDB):** Almacena todas las detecciones, sesiones, alertas y métricas de entrenamiento. Se inicializa automáticamente con el esquema proporcionado.
* **Frontend Streamlit (captura de datos):** Interfaz alternativa de captura en tiempo real, diseñada para la fase de recolección y etiquetado de datos durante la residencia.

### Características Principales

#### Detección en Tiempo Real
* Soporte dual de cámaras: **Local** (V4L2/usbipd en WSL2) y **Raspberry Pi** (stream UDP).
* Inferencia simultánea con dos modelos YOLO: detección de personas + clasificación de EPP.
* 15 clases detectadas: persona, guante, no_guante, gafas, no_gafas, gorro, no_gorro, bata, no_bata, mascarilla, no_mascarilla, pantalón, no_pantalón, botas, no_botas.
* Alertas automáticas al detectar ausencia de EPP obligatorio.
* Stream MJPEG con bounding boxes y etiquetas de confianza.

#### Panel de Control Web
* Dashboard interactivo con tema oscuro/claro.
* Visualización de estadísticas en tiempo real (personas, violaciones, FPS).
* Historial de detecciones con filtros avanzados (clase, estado, modelo, confianza mínima).
* Gráficas de métricas de entrenamiento (mAP50, pérdidas, precisión, recall).
* Distribución de detecciones por clase.
* Administración de configuración de modelos (umbrales de confianza e IOU).

#### Integración con Calendario Académico
* Sincronización automática con Google Calendar (iCal) del laboratorio.
* Visualización semanal de prácticas programadas con docente, carrera y horario.
* Análisis de cumplimiento por práctica individual o por semana completa.

#### Reportes PDF Profesionales
* Generación de reportes con **WeasyPrint + Jinja2** usando plantillas HTML/CSS.
* Reportes por **práctica específica** (para docentes) o **semanales** (para encargados).
* Incluye:
  * Logo institucional y datos del calendario.
  * Marco normativo (NOM-018-STPS-2015 y NOM-251-SSA1-2009).
  * Resumen ejecutivo con nivel de riesgo (Bajo/Medio/Alto).
  * Cumplimiento por categoría de EPP con barras de progreso.
  * Evidencia visual con probabilidades de detección.
  * Registro detallado de incidencias con recomendaciones.
  * Distribución horaria de detecciones y violaciones.
  * Análisis específico para docentes y encargados de laboratorio.
  * Recomendaciones y acciones correctivas.

#### Gestión de Base de Datos
* CRUD completo para todas las tablas (detecciones, sesiones, alertas, métricas, modelos).
* Interfaz web dedicada en `/database` con filtros dinámicos.
* Exportación a CSV.
* Vista previa de consultas SQL.

## Tecnologías Principales

| Categoría | Tecnología |
|-----------|-----------|
| **IA / Visión** | Python 3.11, Ultralytics YOLOv26, OpenCV |
| **Backend** | Flask, Flask-CORS, Flask-SQLAlchemy |
| **Base de Datos** | MariaDB 10.11, PyMySQL, SQLAlchemy |
| **Frontend Web** | HTML5, CSS3, JavaScript, Chart.js |
| **Reportes PDF** | WeasyPrint, Jinja2, ReportLab, Matplotlib |
| **Captura** | Streamlit (interfaz alternativa) |
| **Streaming** | FFmpeg (UDP/MPEG-TS), OpenCV (MJPEG) |
| **Contenedores** | Docker, Docker Compose, NVIDIA Container Runtime |
| **Calendario** | iCal (Google Calendar) |

## Estructura del Proyecto

```
.
├── app/
│ ├── backend/ # Backend Flask + web principal
│ │ ├── Dockerfile
│ │ ├── requirements.txt
│ │ ├── app.py # Aplicación principal (endpoints, modelos, cámara)
│ │ ├── models/ # Modelos YOLO
│ │ │ ├── yolo26m.pt # Modelo detección de personas
│ │ │ └── modeloepp_v1.pt # Modelo detección de EPP
│ │ ├── templates/ # Plantillas HTML
│ │ │ ├── index.html # Dashboard principal
│ │ │ ├── database.html # Gestión de base de datos
│ │ │ ├── ModuloReportes.html # Módulo de reportes
│ │ │ └── reports/
│ │ │ └── report_template.html # Plantilla PDF (WeasyPrint)
│ │ ├── static/ # Archivos estáticos
│ │ │ ├── css/
│ │ │ │ ├── style.css # Estilos dashboard (tema dark/light)
│ │ │ │ ├── database.css # Estilos gestión BD
│ │ │ │ └── reportes.css # Estilos módulo reportes
│ │ │ ├── js/
│ │ │ │ ├── utils.js # Utilidades compartidas (EPP global)
│ │ │ │ ├── dashboard.js # Lógica dashboard principal
│ │ │ │ ├── crud.js # Lógica gestión BD
│ │ │ │ └── reportes.js # Lógica módulo reportes
│ │ │ ├── uploads/ # Imágenes originales capturadas
│ │ │ ├── outputs/ # Imágenes con detecciones
│ │ │ └── logo.png # Logo institucional para reportes
│ │ └── ... (otros archivos)
│ ├── frontend/ # Interfaz Streamlit (captura de datos)
│ │ ├── Dockerfile
│ │ ├── requirements.txt
│ │ └── dashboard_captura.py
│ └── db/ # Scripts de inicialización BD
│ └── init/
│ └── setup_db.sql
├── data/ # Datasets e imágenes (ignorado por git)
├── notebooks/ # Notebooks de Jupyter
├── .devcontainer/ # Configuración devcontainer
│ └── devcontainer.json
├── .env # Variables de entorno
├── .gitignore
├── docker-compose.yml # Orquestador de servicios
├── LICENSE
└── README.md
```

## Cómo Empezar (Configuración para Desarrolladores)

### Prerrequisitos

* **Docker** y **Docker Compose** instalados.
* **NVIDIA Container Runtime** (si se usa GPU para inferencia).
* (Opcional) **Visual Studio Code** con extensiones recomendadas para devcontainer.
* (Para cámara local en WSL2) **usbipd-win** configurado para pasar `/dev/video*` al contenedor.
* (Para cámara Raspberry Pi) Red configurada con la Pi en `10.40.0.1`.

### Pasos para ejecutar el proyecto

1.  **Clona el repositorio:**
    ```bash
    git clone <url_de_tu_repositorio>
    cd deteccioneppalimentarias
    ```

2. **Prepara los modelos YOLO**
   
   Coloca los archivos `yolo26m.pt` y `modeloepp_v1.pt` en `app/backend/models/`. Si no los tienes, puedes descargarlos o entrenarlos según la documentación de Ultralytics.

3. **Construye y levanta los servicios con Docker Compose:**
    ```bash
    docker-compose up --build
    ```
    Esto iniciará:
    * La base de datos MariaDB en `localhost:3307`
    * El backend Flask en `http://localhost:5000`
    * (Opcional) El frontend Streamlit en `http://localhost:8501`

4. **Accede a la aplicación:**
   * **Panel principal:** `http://localhost:5000`
   * **Gestión de base de datos:** `http://localhost:5000/database`
   * **Módulo de reportes:** `http://localhost:5000/reportes`
   * **API de detección:** `POST` `http://localhost:5000/api/detect` (enviando una * imagen con el campo `image`)
   * **Streamlit (si está habilitado):** `http://localhost:8501`
   * **MariaDB** `localhost:3307`

5. **Detener los servicios:**
    ```bash
    docker-compose down
    ```
    Si deseas eliminar también los volúmenes de la base de datos (borrar todos los datos), añade `-v`.

## Variables de entorno

Las variables de entorno se encuentran en el archivo `.env` en la raiz del proyecto. Las variables disponibles son:
* `MARIADB_ROOT_PASSWORD`
* `MARIADB_USER`
* `MARIADB_PASSWORD`
* `MARIADB_PORT`
* `MARIADB_NAME`
* `FLASK_ENV`
* `ICAL_CALENDAR_URL`
* `FFMPEG_UDP_DEST`
* `DEFAULT_CAMERA_SOURCE`
    * Dentro del archivo `.env` deben de definirse las credenciales a usar.

## Cámara Raspberry Pi (UDP)
La Raspberry Pi envía video vía UDP al puerto 5000 del backend. El backend procesa los frames y opcionalmente reenvía el video anotado de vuelta a la Pi en el puerto 6000 para visualización local.

```
Raspberry Pi (10.40.0.1)          Backend (10.40.0.50)
┌─────────────────┐               ┌──────────────────┐
│ libcamera-vid   │  UDP 5000     │  OpenCV + YOLO   │
│ ──────────────> │ ───────────> │  Inferencia      │
│                 │               │                  │
│ ffplay          │  UDP 6000     │  FFmpeg          │
│ <────────────── │ <─────────── │  Reenvío         │
└─────────────────┘               └──────────────────┘
```

## Extensiones de VSCode Recomendadas

Para un desarrollo más cómodo, se recomienda instalar:
* **Dev Containers** (`ms-vscode-remote.remote-containers`) – para trabajar dentro del contenedor.
* **Python** (`ms-python.python`) y Pylance.
* **Docker** (`ms-azuretools.vscode-docker`).
* **GitLens** (`eamodio.gitlens`) – para visualizar el historial.
* **Thunder Client** (`rangav.vscode-thunder-client`) – para probar la API.

## Normatividad
El sistema está diseñado para apoyar el cumplimiento de:
* **NOM-018-STPS-2015:** Sistema Globalmente Armonizado para la Identificación y Comunicación de Peligros y Riesgos por Sustancias Químicas Peligrosas en los Centros de Trabajo.
* **NOM-251-SSA1-2009:** Prácticas de Higiene para el Proceso de Alimentos, Bebidas y Suplementos Alimenticios.

## Licencia

Este proyecto está licenciado bajo la licencia **Creative Commons Atribución-NoComercial-SinDerivadas 4.0 Internacional (CC BY-NC-ND 4.0)**. Esto significa que puedes compartirlo, pero no modificarlo ni usarlo con fines comerciales sin el permiso explícito del autor.

El texto completo de la licencia está disponible en el archivo `LICENSE` de este repositorio y en [https://creativecommons.org/licenses/by-nc-nd/4.0/deed.es](https://creativecommons.org/licenses/by-nc-nd/4.0/deed.es).