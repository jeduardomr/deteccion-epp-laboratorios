# Nodo de captura — Raspberry Pi

Configuración de la Raspberry Pi como nodo de captura (envía video) y visualización (muestra el video anotado). Detalle del sistema completo en el [README raíz](../../../README.md).

## Arquitectura

```
Raspberry Pi (hotspot SafeVision_Project)        Laptop / Backend
┌──────────────────────────────┐                ┌──────────────────┐
│ rpicam-vid (640x480, mpegts) │  UDP :5000     │ OpenCV + YOLO    │
│ ────────────────────────────>│ ────────────>  │ Inferencia       │
│                              │                │                  │
│ ffplay (pantalla HDMI)       │  UDP :6000     │ FFmpeg reenvío   │
│ <────────────────────────────│ <────────────  │                  │
└──────────────────────────────┘                └──────────────────┘
```

| Dirección | Puerto | Protocolo | Contenido |
|-----------|--------|-----------|-----------|
| Pi → laptop | 5000 | UDP | Video crudo (MPEG-TS) |
| Laptop → Pi | 6000 | UDP | Video anotado (MPEG-TS) |

> **Nota de red:** los `.service` y el `.env` usan la subred del hotspot de la Pi,
> `10.42.0.x` (laptop en `10.42.0.50`, Pi en `10.42.0.1`). Si tu red usa otro rango,
> ajusta tres cosas: `ExecStart=...udp://IP_LAPTOP:5000` en `envio_camara.service`,
> `FFMPEG_UDP_DEST` en el `.env` de la raíz, y la URL del stream en el backend.

## 1. Hardware (Camera Module 3)

- El flexor con los pines metálicos mirando hacia los puertos HDMI.
- En el módulo de la cámara, presionar el conector "Sunny" (cuadrito negro) para evitar errores de *Device Busy*.
- En `/boot/firmware/config.txt`:
  ```
  camera_auto_detect=1
  dtoverlay=imx708
  ```

## 2. Dependencias

```bash
sudo apt update
sudo apt install -y rpicam-apps ffmpeg libavcodec-extra
```

## 3. Eliminar conflictos

Desactivar el servicio que secuestra la cámara por defecto:

```bash
sudo systemctl stop pi-camera-streamer.service
sudo systemctl disable pi-camera-streamer.service
sudo systemctl mask pi-camera-streamer.service
```

## 4. Instalar los servicios systemd

Copiar los dos `.service` de esta carpeta a `/etc/systemd/system/` y activarlos:

```bash
sudo cp envio_camara.service recepcion_yolo.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable envio_camara.service recepcion_yolo.service
sudo systemctl restart envio_camara.service recepcion_yolo.service
```

### `envio_camara.service`

Envía el video de la cámara a la laptop (`rpicam-vid`, 640x480, MPEG-TS por UDP). El archivo trae el marcador `IP_LAPTOP`: **sustitúyelo** por la IP real de tu equipo antes de activarlo (`sed -i 's/IP_LAPTOP/10.42.0.50/'`).

### `recepcion_yolo.service`

Muestra en la pantalla HDMI el video anotado que devuelve el backend (`ffplay` a pantalla completa sobre `udp://@:6000`). **Ajustar** `User/Group` y `XAUTHORITY` al usuario real de tu Pi (los archivos traen `admin`).

## 5. Flujo de trabajo

1. Encender la Pi (levanta el hotspot `SafeVision_Project`).
2. Conectar la laptop al Wi-Fi de la Pi y verificar su IP.
3. Levantar el backend (`docker compose up` en la laptop).
4. El video anotado aparece en la pantalla HDMI de la Pi.

## Solución de problemas

- **El backend no recibe video:** verificar que la IP de `envio_camara.service` sea la actual de la laptop y que el puerto UDP 5000 esté publicado.
- **La Pi no muestra el anotado:** verificar `FFMPEG_UDP_DEST` en el `.env` y que `recepcion_yolo.service` corra con el usuario de la sesión gráfica.
- **Cámara ocupada:** repetir el paso 3 (servicio enmascarado) y reiniciar.
