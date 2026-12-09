# App Interna — EPP (Captura y Etiquetado)

Herramienta Streamlit interna para captura y etiquetado de datos durante el desarrollo. **No forma parte del sistema final.** Ver el [README raíz](../../README.md) para la visión general del proyecto.

## Descripción

Interfaz de captura en tiempo real con doble inferencia YOLO (personas + EPP). Guarda imagen original + anotada + etiquetas en formato YOLO, listas para reentrenar. Escribe en `data/raw/...` (ver `BASE_OUTPUT` en el script).

## Estructura

```
app/app-interna/
├── dashboard_captura.py  # App Streamlit (captura, inferencia, guardado)
├── Dockerfile            # Imagen del servicio app-interna
├── requirements.txt      # Dependencias con pisos mínimos (>=)
├── models/               # Pesos propios (vacío: solo .gitkeep)
├── .devcontainer/        # Configuración devcontainer
└── README.md
```

## Puesta en marcha

```bash
# Desde la raíz del proyecto:
docker compose --profile app-interna up -d

# Acceso: http://localhost:8501
```

> **Nota:** levanta `db` + `backend` + `app-interna` (el servicio depende del backend por `API_URL`, aunque no lo consuma directamente).

## Funcionalidades

- Captura en tiempo real (cámara local V4L2; intervalo configurable 1–10 s o manual).
- Doble inferencia YOLO por frame (personas `conf=0.4`, EPP `conf=0.3`, `imgsz=640`).
- Guardado por clase: original + anotada (con timestamp) + `.txt` de etiquetas YOLO.
- Modo "captura negativa" (solo imagen, sin etiquetas) y mejora de contraste (CLAHE).
- Métricas en vivo: FPS, latencia, distribución por clase.

## Modelos

El compose monta `./app/sistema-final/models` en `/app/models`, así que la app usa los pesos del sistema final. `models/` local existe por si necesitas pesos propios: descomenta el bind correspondiente en `docker-compose.yml`.

## Notas de desarrollo

- Requiere cámara (`/dev/video*`, ver `docker-compose.override.yml`).
- La inferencia activa `half` sólo si el modelo no está en CPU (`model_person.device.type != 'cpu'`), así que funciona en ambos casos.
- Devcontainer propio en `.devcontainer/`.
