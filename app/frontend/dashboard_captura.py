import cv2
import time
import subprocess
import pytz
import pandas as pd
from datetime import datetime
from pathlib import Path
import streamlit as st
import numpy as np
from ultralytics import YOLO
from collections import defaultdict

# Configuración de página
st.set_page_config(
    page_title="EPP Lab — Panel de Captura", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# CONFIGURACIÓN GLOBAL
# ==========================================
# Rutas a modelos (manteniendo tus rutas originales)
PERSON_MODEL_PATH = "/app/models/yolo26m.pt"
EPP_MODEL_PATH    = "/app/models/modeloepp_v1.pt"

# Rutas de salida
BASE_OUTPUT       = Path("/workspaces/deteccioneppalimentarias/data/raw/tec_teziutlan/session_lab_alimentos")

# Parámetros de inferencia
IMGSZ       = 640
CONF_PERSON = 0.4
CONF_EPP    = 0.3
RESOLUCIONES = [
    (640, 480),
    (320, 240),
    (160, 120),
]

# Definición de clases y colores
PERSON_NAMES = {0: "persona"}
EPP_NAMES = {
    1:   "guante",      2:   "no_guante",
    3:   "gafas",       4:   "no_gafas",
    5:   "gorro",       6:   "no_gorro",
    7:   "bata",        8:   "no_bata",
    9:   "mascarilla",  10:  "no_mascarilla",
    11:  "pantalón",    12:  "no_pantalón",
    13:  "botas",       14:  "no_botas",
}

PERSON_COLOR = (255, 0, 0)
EPP_COLORS = {
    1:  (0, 0, 200),      2:  (0, 100, 200),
    3:  (0, 200, 0),      4:  (0, 150, 150),
    5:  (200, 0, 200),    6:  (150, 0, 150),
    7:  (200, 200, 0),    8:  (100, 100, 0),
    9:  (200, 0, 100),    10: (150, 0, 80),
    11: (0, 165, 255),    12: (0, 100, 200),
    13: (128, 0, 128),    14: (80, 0, 80),
}

# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def add_timestamp(frame):
    """Añade marca de tiempo en CDMX (Solo hora, sin texto fijo)"""
    # Obtener hora actual en CDMX
    tz_cdmx = pytz.timezone('America/Mexico_City')
    now = datetime.now(tz_cdmx)
    timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")
    
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), _ = cv2.getTextSize(timestamp_str, font, 0.6, 1)
    
    # Dibujar fondo negro translúcido para legibilidad
    cv2.rectangle(frame, (5, 5), (5 + tw + 8, 5 + th + 8), (0, 0, 0), -1)
    cv2.putText(frame, timestamp_str, (7, 5 + th + 2), font, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return frame

def apply_clahe(frame):
    """Mejora el contraste de la imagen"""
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)

def draw_detections(frame, results_person, results_epp):
    """Dibuja las cajas de detección sobre el frame"""
    annotated = frame.copy()
    
    if results_person is not None and len(results_person) > 0:
        for box in results_person[0].boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            conf = box.conf[0].item()
            cls  = int(box.cls[0])
            if cls == 0:
                label = f"{PERSON_NAMES[cls]} {conf:.2f}"
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), PERSON_COLOR, 2)
                cv2.rectangle(annotated, (x1, y1 - th - 4), (x1 + tw + 4, y1), PERSON_COLOR, -1)
                cv2.putText(annotated, label, (x1 + 2, y1 - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

    if results_epp is not None and len(results_epp) > 0:
        for box in results_epp[0].boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            conf  = box.conf[0].item()
            cls   = int(box.cls[0])
            label = EPP_NAMES.get(cls, f"clase_{cls}")
            color = EPP_COLORS.get(cls, (100, 100, 100))
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            cv2.rectangle(annotated, (x1, y1 - th - 4), (x1 + tw + 4, y1), color, -1)
            cv2.putText(annotated, label, (x1 + 2, y1 - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

    return annotated

@st.cache_resource
def load_models():
    """Carga los modelos YOLO en memoria"""
    print("Cargando modelos YOLO...")
    model_person = YOLO(PERSON_MODEL_PATH)
    model_epp    = YOLO(EPP_MODEL_PATH)
    return model_person, model_epp

# Carga de modelos global
model_person, model_epp = load_models()

def init_camera(device_idx, formato):
    """Inicializa la cámara con los parámetros dados"""
    fourcc_map = {
        'MJPG': cv2.VideoWriter_fourcc('M', 'J', 'P', 'G'),
        'YUYV': cv2.VideoWriter_fourcc('Y', 'U', 'Y', 'V'),
    }
    fourcc = fourcc_map.get(formato)
    if fourcc is None: return None
    
    indices = list(dict.fromkeys([device_idx, 0, 1, 2, 3]))
    for idx in indices:
        cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
        if not cap.isOpened(): continue
        for width, height in RESOLUCIONES:
            cap.set(cv2.CAP_PROP_FOURCC, fourcc)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            cap.set(cv2.CAP_PROP_FPS, 30)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            for _ in range(3):
                ret, frame = cap.read()
                if ret and frame is not None: return cap
        cap.release()
    return None

def guardar_captura(frame_original, results, clase, is_negative, use_clahe):
    """Guarda la imagen y las etiquetas en disco"""
    ts        = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    tipo      = "neg" if is_negative else "pos"
    base_name = f"{clase}{tipo}{ts}"
    
    # Estructura de directorios: fecha/clase/
    output_dir = BASE_OUTPUT / f"sesion_{datetime.now().strftime('%Y%m%d')}" / clase
    output_dir.mkdir(parents=True, exist_ok=True)

    original_path  = output_dir / f"{base_name}.jpg"
    annotated_path = output_dir / f"{base_name}_annotated.jpg"
    labels_path    = output_dir / f"{base_name}.txt"

    frame_to_save = frame_original.copy()
    if use_clahe: frame_to_save = apply_clahe(frame_to_save)

    cv2.imwrite(str(original_path),  add_timestamp(frame_to_save))
    cv2.imwrite(str(annotated_path), add_timestamp(draw_detections(frame_to_save, *results)))

    results_person, results_epp = results
    with open(labels_path, 'w') as f:
        if not is_negative:
            if results_person is not None and len(results_person) > 0:
                for box in results_person[0].boxes:
                    cls  = int(box.cls[0])
                    xywh = box.xywhn[0].tolist()
                    f.write(f"{cls} {xywh[0]:.6f} {xywh[1]:.6f} {xywh[2]:.6f} {xywh[3]:.6f}\n")
            if results_epp is not None and len(results_epp) > 0:
                for box in results_epp[0].boxes:
                    cls  = int(box.cls[0])
                    xywh = box.xywhn[0].tolist()
                    f.write(f"{cls} {xywh[0]:.6f} {xywh[1]:.6f} {xywh[2]:.6f} {xywh[3]:.6f}\n")
    
    return original_path, annotated_path, labels_path

# ==========================================
# INTERFAZ STREAMLIT
# ==========================================

# Session State
defaults = {
    'capturando':     False,
    'intervalo':      3,
    'clase':          'guantes',
    'contador':       0,
    'ultima_captura': time.time(),
    'frame_actual':   None,
    'last_results':   (None, None),
    'cap':            None,
    'device_idx':     0,
    'camera_ok':      False,
    'formato':        'MJPG',
    'use_clahe':      False,
    'is_negative':    False,
    'conf_pos':       0.15,
    'conf_neg':       0.05,
    'dev_metrics':    defaultdict(lambda: {'count': 0, 'total_conf': 0.0}),
    'fps_display':    0,
    'latency_display': 0
}
for k, v in defaults.items():
    if k not in st.session_state: st.session_state[k] = v

# Layout Principal
st.title("🛡️ EPP Lab — Captura y Monitoreo")

# Barra lateral de controles
with st.sidebar:
    st.header("⚙️ Controles")
    device_idx = st.number_input("Índice de cámara", min_value=0, max_value=10, value=st.session_state.device_idx, step=1)
    if device_idx != st.session_state.device_idx:
        st.session_state.device_idx = device_idx
        if st.session_state.cap: st.session_state.cap.release()
        st.session_state.cap = None
        st.session_state.camera_ok = False

    formato = st.selectbox("Formato", ["MJPG", "YUYV"], index=0 if st.session_state.formato == "MJPG" else 1)
    if formato != st.session_state.formato:
        st.session_state.formato = formato
        if st.session_state.cap: st.session_state.cap.release()
        st.session_state.cap = None
        st.session_state.camera_ok = False

    if st.button("🔌 Conectar cámara", use_container_width=True):
        if st.session_state.cap: st.session_state.cap.release()
        st.session_state.cap = init_camera(st.session_state.device_idx, st.session_state.formato)
        st.session_state.camera_ok = st.session_state.cap is not None
        if st.session_state.camera_ok: st.success("✅ Cámara conectada")
        else: st.error("❌ Error al conectar")

    st.markdown("---")
    st.session_state.clase = st.text_input("Clase a capturar", value=st.session_state.clase)
    st.session_state.use_clahe = st.checkbox("Usar CLAHE (Mejora contraste)", value=st.session_state.use_clahe)
    st.session_state.is_negative = st.checkbox("Captura negativa (Sin etiquetas)", value=st.session_state.is_negative)

    st.markdown("#### Umbrales de confianza")
    st.session_state.conf_pos = st.slider("Positivos (EPP presente)", 0.0, 1.0, st.session_state.conf_pos, 0.01)
    st.session_state.conf_neg = st.slider("Negativos (EPP ausente)", 0.0, 1.0, st.session_state.conf_neg, 0.01)
    st.session_state.intervalo = st.slider("Intervalo captura (s)", 1, 10, st.session_state.intervalo)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("⏯️ Pausar/Reanudar", use_container_width=True):
            st.session_state.capturando = not st.session_state.capturando
            if st.session_state.capturando: st.session_state.ultima_captura = time.time()
    with col2:
        if st.button("📸 Manual", use_container_width=True):
            if st.session_state.frame_actual is not None:
                guardar_captura(st.session_state.frame_actual, st.session_state.last_results, st.session_state.clase, st.session_state.is_negative, st.session_state.use_clahe)
                st.session_state.contador += 1

    st.metric("Estado", "▶️ ACTIVO" if st.session_state.capturando else "⏸️ PAUSADO", delta_color="normal")
    st.metric("Capturas", st.session_state.contador)

# Columnas principales
col_video, col_dev = st.columns([2, 1])

# Columna de Video
with col_video:
    if not st.session_state.camera_ok:
        st.warning("⚠️ Conecta la cámara desde el panel lateral para iniciar.")
    else:
        video_placeholder = st.empty()

# Columna de Desarrollador (Métricas)
with col_dev:
    st.subheader("📊 Vista de Desarrollador")
    
    # Métricas de rendimiento (FPS, Latencia)
    m1, m2, m3 = st.columns(3)
    m1.metric("FPS (En Vivo)", f"{st.session_state.fps_display:.1f}")
    m2.metric("Latencia", f"{st.session_state.latency_display:.1f} ms")
    m3.metric("Total Objetos", len(st.session_state.dev_metrics))

    # Tabla de distribución por clase (Simulación de pérdida/comportamiento)
    st.markdown("### Distribución por Clase")
    
    # Convertir diccionario a DataFrame para visualización
    if st.session_state.dev_metrics:
        data = []
        for cls_name, stats in st.session_state.dev_metrics.items():
            avg_conf = stats['total_conf'] / stats['count'] if stats['count'] > 0 else 0
            data.append({
                "Clase": cls_name,
                "Detecciones": stats['count'],
                "Conf. Promedio": f"{avg_conf:.2%}"
            })
        
        df = pd.DataFrame(data).sort_values(by="Detecciones", ascending=False).reset_index(drop=True)
        
        # Estilizar dataframe
        st.dataframe(
            df.style.highlight_max(subset=['Detecciones'], color='rgba(255, 100, 100, 0.3)'),
            use_container_width=True,
            hide_index=True,
            height=350
        )
    else:
        st.info("Esperando detecciones...")

# ==========================================
# BUCLE PRINCIPAL
# ==========================================
cap = st.session_state.cap
frame_count = 0
error_count = 0
last_time = time.time()
fps_counter = 0

while True and st.session_state.camera_ok:
    try:
        ret, frame = cap.read()
        if not ret:
            error_count += 1
            if error_count > 10:
                st.error("⚠️ Se perdió la conexión con la cámara")
                cap.release()
                st.session_state.camera_ok = False
                st.rerun()
            time.sleep(0.1)
            continue
        
        error_count = 0
        frame_count += 1
        
        # Cálculo de FPS y Latencia
        current_time = time.time()
        fps_counter += 1
        if current_time - last_time >= 1.0:
            st.session_state.fps_display = fps_counter
            fps_counter = 0
            last_time = current_time

        start_inf = time.time()
        
        # Inferencia
        frame_annotated, results = draw_detections(frame, 
            model_person(frame, conf=CONF_PERSON, classes=[0], imgsz=IMGSZ, verbose=False, half=True),
            model_epp(frame, conf=CONF_EPP, imgsz=IMGSZ, verbose=False, half=True)
        )
        
        latency = (time.time() - start_inf) * 1000
        st.session_state.latency_display = latency

        # Actualizar estadísticas de desarrollador
        if frame_count % 10 == 0: # Actualizar stats cada 10 frames para rendimiento
            st.session_state.dev_metrics.clear()
            
            res_p, res_e = results
            if res_p and len(res_p) > 0:
                for box in res_p[0].boxes:
                    name = PERSON_NAMES.get(int(box.cls[0]), "persona")
                    st.session_state.dev_metrics[name]['count'] += 1
                    st.session_state.dev_metrics[name]['total_conf'] += box.conf[0].item()
            
            if res_e and len(res_e) > 0:
                for box in res_e[0].boxes:
                    name = EPP_NAMES.get(int(box.cls[0]), "desconocido")
                    st.session_state.dev_metrics[name]['count'] += 1
                    st.session_state.dev_metrics[name]['total_conf'] += box.conf[0].item()

        st.session_state.frame_actual = frame.copy()
        st.session_state.last_results = results

        # Mostrar video
        frame_rgb = cv2.cvtColor(add_timestamp(frame_annotated), cv2.COLOR_BGR2RGB)
        video_placeholder.image(frame_rgb, channels="RGB", use_container_width=True)

        # Captura automática
        if st.session_state.capturando and (time.time() - st.session_state.ultima_captura) >= st.session_state.intervalo:
            guardar_captura(frame, results, st.session_state.clase, st.session_state.is_negative, st.session_state.use_clahe)
            st.session_state.ultima_captura = time.time()
            st.session_state.contador += 1
            # No usar st.toast aquí para no bloquear el loop

        time.sleep(0.01)

    except Exception as e:
        st.error(f"Error inesperado: {e}")
        time.sleep(1)