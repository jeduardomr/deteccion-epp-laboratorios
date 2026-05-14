===========================================================
PROYECTO: DETECCIÓN DE EPP - CONFIGURACIÓN RASPBERRY PI
===========================================================

Este documento detalla los pasos necesarios para configurar la Raspberry Pi 
para funcionar como nodo de captura y visualización.

1. CONFIGURACIÓN DEL HARDWARE (Camera Module 3)
-----------------------------------------------
* El flexor debe tener los pines metálicos mirando hacia los puertos HDMI.
* En el módulo de la cámara, presionar el conector "Sunny" (el cuadrito negro)
  para asegurar que no haya errores de "Device Busy".
* En /boot/firmware/config.txt, asegurar las líneas:
    camera_auto_detect=1
    dtoverlay=imx708

2. DEPENDENCIAS NECESARIAS
--------------------------
Ejecutar los siguientes comandos para instalar el software de soporte:
    sudo apt update
    sudo apt install -y rpicam-apps ffmpeg libavcodec-extra

3. ELIMINACIÓN DE CONFLICTOS
----------------------------
Es CRÍTICO desactivar el servicio que secuestra la cámara por defecto:
    sudo systemctl stop pi-camera-streamer.service
    sudo systemctl disable pi-camera-streamer.service
    sudo systemctl mask pi-camera-streamer.service

4. SERVICIOS DE SYSTEMD 
----------------------------------------
Se deben de colocar los dos archivos en /etc/systemd/system/:
A) envio_camara.service:
B) recepcion_yolo.service

Para activar ambos:
    sudo systemctl daemon-reload
    sudo systemctl enable envio_camara.service recepcion_yolo.service
    sudo systemctl restart envio_camara.service recepcion_yolo.service

5. FLUJO DE TRABAJO
-------------------
1. Encender Raspberry Pi (Crea el Hotspot SafeVision_Project).
2. Conectar Laptop Nitro al Wi-Fi de la Raspi.
3. Verificar que la Laptop tenga la IP 10.42.0.50.
4. Ejecutar el script.
5. El video aparecerá automáticamente en la pantalla HDMI de la Raspi.

NOTAS:
- Si alguna configuracion de la raspi baria como la ip de la lapto a la que
conecta o usuarios y contraseñas deberan cambiarce dentro de los archivos anteriormente
mencionados en el paso 4
- Puerto de envío: 5000 (UDP)
- Puerto de recepción: 6000 (UDP)
===========================================================
