import cv2
import numpy as np
import os
import time
import base64
import threading
import pytz
import urllib.request
import ssl
import io
import csv
import re
import subprocess
import gc
import hmac
from datetime import datetime, timedelta
from urllib.parse import quote_plus, quote, unquote, urlparse, parse_qs
from flask import Flask, request, jsonify, render_template, redirect, Response, send_file, abort
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, cast, Date, case
from weasyprint import HTML

MEXICO_TZ = pytz.timezone('America/Mexico_City')

def get_mexico_time():
    return datetime.now(MEXICO_TZ)

def to_mexico_time(dt):
    if dt is None: return None
    if dt.tzinfo is None: dt = MEXICO_TZ.localize(dt)
    return dt.astimezone(MEXICO_TZ)

app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app, resources={r'/api/*': {'origins': [o for o in os.environ.get('ALLOWED_ORIGINS', '').split(',') if o]}})

API_TOKEN = os.getenv('API_TOKEN', '')

@app.before_request
def require_token():
    if not request.path.startswith('/api/') or request.path == '/api/stats':
        return None
    if not API_TOKEN or not hmac.compare_digest(request.headers.get('Authorization', ''), f'Bearer {API_TOKEN}'):
        return jsonify({'error': 'No autorizado'}), 401

@app.after_request
def security_headers(resp):
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'DENY'
    return resp

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
OUTPUT_FOLDER = os.path.join(BASE_DIR, 'static', 'outputs')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

def safe_rel_path(p):
    if not p:
        return None
    full = os.path.realpath(os.path.join(BASE_DIR, p))
    roots = (os.path.realpath(UPLOAD_FOLDER) + os.sep, os.path.realpath(OUTPUT_FOLDER) + os.sep)
    if not full.startswith(roots):
        abort(400)
    return p

def arg_int(name, default, lo=1, hi=200):
    try:
        return max(lo, min(hi, int(request.args.get(name, default))))
    except (TypeError, ValueError):
        abort(400)

def json_body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}

_rate_hits = {}
_rate_lock = threading.Lock()

def rate_limit(max_per_min):
    def deco(fn):
        def wrapper(*a, **k):
            now = time.time()
            key = fn.__name__
            with _rate_lock:
                hits = [t for t in _rate_hits.get(key, []) if now - t < 60]
                if len(hits) >= max_per_min:
                    return jsonify({'error': 'Demasiadas solicitudes'}), 429
                hits.append(now)
                _rate_hits[key] = hits
            return fn(*a, **k)
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco

DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '3306')
DB_NAME = os.getenv('DB_NAME', 'epp_db')

if not DB_PASSWORD:
    raise RuntimeError('DB_PASSWORD vacío: defínelo en el .env (MARIADB_PASSWORD)')

app.config['SQLALCHEMY_DATABASE_URI'] = f'mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_recycle': 280, 'pool_pre_ping': True, 'pool_size': 5, 'max_overflow': 10}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

db = SQLAlchemy(app)

PERSON_NAMES = {0: 'persona'}
EPP_NAMES = {1: 'guante', 2: 'no_guante', 3: 'gafas', 4: 'no_gafas', 5: 'gorro', 6: 'no_gorro', 7: 'bata', 8: 'no_bata', 9: 'mascarilla', 10: 'no_mascarilla', 11: 'pantalón', 12: 'no_pantalón', 13: 'botas', 14: 'no_botas'}
VIOLATION_CLASSES = {'no_guante', 'no_gafas', 'no_gorro', 'no_bata', 'no_mascarilla', 'no_pantalón', 'no_botas'}
PERSON_COLOR = (255, 0, 0)
EPP_COLORS = {1: (0, 0, 200), 2: (0, 100, 200), 3: (0, 200, 0), 4: (0, 150, 150), 5: (200, 0, 200), 6: (150, 0, 150), 7: (200, 200, 0), 8: (100, 100, 0), 9: (200, 0, 100), 10: (150, 0, 80), 11: (0, 165, 255), 12: (0, 100, 200), 13: (128, 0, 128), 14: (80, 0, 80)}

ICAL_CALENDAR_URL = os.getenv('ICAL_CALENDAR_URL', '')
FFMPEG_UDP_DEST = os.getenv('FFMPEG_UDP_DEST') or 'udp://10.42.0.1:6000?pkt_size=1316'

CALENDAR_ID_RE = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')

def calendar_id(raw):
    """Acepta un ID, un enlace embed, un enlace cid o un .ics de Google Calendar."""
    raw = (raw or '').strip()
    if CALENDAR_ID_RE.match(raw):
        return raw
    u = urlparse(raw)
    if u.scheme not in ('http', 'https') or u.netloc != 'calendar.google.com':
        return None
    m = re.search(r'/calendar/ical/([^/]+)/', u.path)
    if m:
        return unquote(m.group(1))
    for key in ('src', 'cid'):
        val = (parse_qs(u.query).get(key) or [''])[0]
        if CALENDAR_ID_RE.match(val):
            return val
        try:
            val = val.replace(' ', '+')
            decoded = base64.b64decode(val + '=' * (-len(val) % 4)).decode()
        except Exception:
            continue
        if CALENDAR_ID_RE.match(decoded):
            return decoded
    return None

def calendar_embed_url(raw):
    cid = calendar_id(raw)
    if not cid:
        return ''
    src = base64.b64encode(cid.encode()).decode().rstrip('=')
    return ('https://calendar.google.com/calendar/embed?'
            f'src={quote(src, safe="")}&ctz=America/Mexico_City&mode=WEEK&wkst=2'
            '&bgcolor=%23D81B60&color=%23D81B60&height=400')

def calendar_ical_url(raw):
    raw = (raw or '').strip()
    u = urlparse(raw)
    if u.scheme in ('http', 'https') and u.netloc == 'calendar.google.com' and u.path.endswith('.ics'):
        return raw
    cid = calendar_id(raw)
    return f'https://calendar.google.com/calendar/ical/{quote(cid, safe="@")}/public/basic.ics' if cid else ''

class ModelConfig(db.Model):
    __tablename__ = 'model_config'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    weights_path = db.Column(db.String(255))
    conf_threshold = db.Column(db.Float, default=0.25)
    iou_threshold = db.Column(db.Float, default=0.45)
    img_size = db.Column(db.Integer, default=640)
    created_at = db.Column(db.DateTime, default=get_mexico_time)
    updated_at = db.Column(db.DateTime, default=get_mexico_time, onupdate=get_mexico_time)
    metrics = db.relationship('TrainingMetric', backref='model', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'weights_path': self.weights_path, 'conf_threshold': self.conf_threshold, 'iou_threshold': self.iou_threshold, 'img_size': self.img_size, 'created_at': to_mexico_time(self.created_at).strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None, 'updated_at': to_mexico_time(self.updated_at).strftime('%Y-%m-%d %H:%M:%S') if self.updated_at else None}

class Session(db.Model):
    __tablename__ = 'sessions'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    timestamp = db.Column(db.DateTime, default=get_mexico_time, index=True)
    source = db.Column(db.String(50))
    image_path = db.Column(db.String(512))
    output_path = db.Column(db.String(512))
    duration_ms = db.Column(db.Integer)
    total_persons = db.Column(db.Integer, default=0)
    total_epp_ok = db.Column(db.Integer, default=0)
    detections = db.relationship('Detection', backref='session', lazy=True, cascade='all, delete-orphan')
    alerts = db.relationship('Alert', backref='session', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {'id': self.id, 'timestamp': to_mexico_time(self.timestamp).strftime('%Y-%m-%d %H:%M:%S') if self.timestamp else None, 'source': self.source, 'image_path': self.image_path, 'output_path': self.output_path, 'duration_ms': self.duration_ms, 'total_persons': self.total_persons, 'total_epp_ok': self.total_epp_ok}

class Detection(db.Model):
    __tablename__ = 'detections'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    session_id = db.Column(db.Integer, db.ForeignKey('sessions.id', ondelete='CASCADE'), index=True)
    model_used = db.Column(db.String(100))
    class_name = db.Column(db.String(50), index=True)
    confidence = db.Column(db.Float)
    x1 = db.Column(db.Float)
    y1 = db.Column(db.Float)
    x2 = db.Column(db.Float)
    y2 = db.Column(db.Float)
    is_violation = db.Column(db.Boolean, default=False, index=True)
    person_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=get_mexico_time)

    def to_dict(self):
        return {'id': self.id, 'session_id': self.session_id, 'model_used': self.model_used, 'class_name': self.class_name, 'confidence': self.confidence, 'x1': self.x1, 'y1': self.y1, 'x2': self.x2, 'y2': self.y2, 'is_violation': self.is_violation, 'person_id': self.person_id, 'created_at': to_mexico_time(self.created_at).strftime('%Y-%m-%d %H:%M:%S') if self.created_at else None}

class Alert(db.Model):
    __tablename__ = 'alerts'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    session_id = db.Column(db.Integer, db.ForeignKey('sessions.id', ondelete='CASCADE'), index=True)
    alert_type = db.Column(db.String(50))
    severity = db.Column(db.String(20))
    timestamp = db.Column(db.DateTime, default=get_mexico_time, index=True)
    resolved = db.Column(db.Boolean, default=False)
    notes = db.Column(db.Text)

    def to_dict(self):
        return {'id': self.id, 'session_id': self.session_id, 'alert_type': self.alert_type, 'severity': self.severity, 'timestamp': to_mexico_time(self.timestamp).strftime('%Y-%m-%d %H:%M:%S') if self.timestamp else None, 'resolved': self.resolved, 'notes': self.notes}

class TrainingMetric(db.Model):
    __tablename__ = 'training_metrics'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    model_id = db.Column(db.Integer, db.ForeignKey('model_config.id', ondelete='CASCADE'), index=True)
    epoch = db.Column(db.Integer)
    box_loss = db.Column(db.Float)
    cls_loss = db.Column(db.Float)
    dfl_loss = db.Column(db.Float)
    precision = db.Column(db.Float)
    recall = db.Column(db.Float)
    map50 = db.Column(db.Float)
    map50_95 = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=get_mexico_time)

    def to_dict(self):
        return {'id': self.id, 'model_id': self.model_id, 'epoch': self.epoch, 'box_loss': self.box_loss, 'cls_loss': self.cls_loss, 'dfl_loss': self.dfl_loss, 'precision': self.precision, 'recall': self.recall, 'map50': self.map50, 'map50_95': self.map50_95}

class CalendarConfig(db.Model):
    __tablename__ = 'calendar_config'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    url = db.Column(db.String(512), nullable=False)
    updated_at = db.Column(db.DateTime, default=get_mexico_time, onupdate=get_mexico_time)

def configured_calendar():
    return CalendarConfig.query.first()

model_person = None
model_epp = None
camera_source = os.getenv('DEFAULT_CAMERA_SOURCE') or 'local'
camera_running = False
camera_thread = None
_camera_gen = 0
latest_annotated_frame = None
latest_frame_lock = threading.Lock()
last_frame = None
latest_detections = []
last_stats = {'total_persons': 0, 'violations': 0, 'detections': [], 'fps': 0}
last_stats_lock = threading.Lock()
camera_lock = threading.Lock()
infer_lock = threading.Lock()
_fps_counter = 0
_fps_ts = time.time()
_fps_current = 0
_frame_count = 0

def load_models():
    global model_person, model_epp
    try:
        from ultralytics import YOLO
        p = os.path.join(BASE_DIR, 'models', 'yolo26m.pt')
        e = os.path.join(BASE_DIR, 'models', 'modeloepp_v1.pt')
        if os.path.exists(p): model_person = YOLO(p)
        if os.path.exists(e): model_epp = YOLO(e)
    except Exception as ex:
        print(f'[WARN] Modelos no disponibles: {type(ex).__name__}: {ex}')

def run_inference(img_array):
    if model_epp is None or model_person is None: return []
    dets = []
    try:
        use_half = model_person.device.type != 'cpu'
        with infer_lock:
            results_person = model_person(img_array, conf=0.25, classes=[0], imgsz=640, verbose=False, half=use_half)
        if results_person:
            for box in results_person[0].boxes:
                x1, y1, x2, y2 = map(float, box.xyxy[0])
                dets.append({'class_name': 'persona', 'confidence': float(box.conf[0]), 'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'is_violation': False, 'model_used': 'yolo26m', 'class_id': 0})

        with infer_lock:
            results_epp = model_epp(img_array, conf=0.1, imgsz=640, verbose=False, half=use_half)
        if results_epp:
            for box in results_epp[0].boxes:
                x1, y1, x2, y2 = map(float, box.xyxy[0])
                cls_id = int(box.cls[0])
                class_name = EPP_NAMES.get(cls_id, f'class_{cls_id}')
                dets.append({'class_name': class_name, 'confidence': float(box.conf[0]), 'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'is_violation': class_name in VIOLATION_CLASSES, 'model_used': 'modeloepp_v1', 'class_id': cls_id})
    except Exception as e:
        print(f"[INFERENCE ERROR] {e}")
        return []
    return dets

def draw_boxes(img, dets):
    out = img.copy()
    for d in dets:
        x1, y1, x2, y2 = int(d['x1']), int(d['y1']), int(d['x2']), int(d['y2'])
        cls_id = d.get('class_id', 0)
        col = PERSON_COLOR if d['class_name'] == 'persona' else EPP_COLORS.get(cls_id, (200, 200, 200))
        cv2.rectangle(out, (x1, y1), (x2, y2), col, 2)
        lbl = f"{d['class_name']} {d['confidence']:.2f}"
        (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(out, (x1, y1 - th - 6), (x1 + tw + 6, y1), col, -1)
        cv2.putText(out, lbl, (x1 + 3, y1 - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return out

def update_last_stats(dets, persons, viols):
    global _fps_counter, _fps_ts, _fps_current
    _fps_counter += 1
    now = time.time()
    elapsed = now - _fps_ts
    if elapsed >= 1.0:
        _fps_current = round(_fps_counter / elapsed, 1)
        _fps_counter = 0
        _fps_ts = now
    with last_stats_lock:
        last_stats['total_persons'] = persons
        last_stats['violations'] = viols
        last_stats['detections'] = dets[:20]
        last_stats['fps'] = _fps_current

def probe_local_camera():
    INDICES = [0, 1, 2, 3]
    FORMATS = ['MJPG', 'YUYV']
    RESOLUTIONS = [(640, 480), (320, 240), (160, 120)]
    for idx in INDICES:
        for fmt in FORMATS:
            fourcc = cv2.VideoWriter_fourcc(*fmt)
            for w, h in RESOLUTIONS:
                cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
                if not cap.isOpened():
                    cap.release()
                    continue
                cap.set(cv2.CAP_PROP_FOURCC, fourcc)
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
                cap.set(cv2.CAP_PROP_FPS, 30)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                for _ in range(5):
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        return cap
                cap.release()
    return None

def get_ffmpeg_cmd(w, h):
    return [
        'ffmpeg', '-y', '-f', 'rawvideo', '-vcodec', 'rawvideo',
        '-pix_fmt', 'bgr24', '-s', f'{w}x{h}', '-r', '15', '-i', '-',
        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'ultrafast',
        '-tune', 'zerolatency', '-f', 'mpegts',
        FFMPEG_UDP_DEST
    ]

def camera_worker(gen):
    global camera_running, latest_annotated_frame, last_frame, latest_detections, _frame_count
    os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'timeout;2000000'
    udp_url = "udp://0.0.0.0:5000?fifo_size=1048576&overrun_nonfatal=1&buffer_size=2048"
    proc = None
    cap = None
    opened_source = None
    open_failures = 0

    try:
        while camera_running and gen == _camera_gen:
            with camera_lock:
                current_source = camera_source

            if cap is not None and cap.isOpened() and opened_source is not None and opened_source != current_source:
                cap.release(); cap = None; opened_source = None
                if proc:
                    try: proc.terminate(); proc.wait(timeout=2)
                    except: pass
                    proc = None

            if cap is None or not cap.isOpened():
                if current_source == 'local':
                    cap = probe_local_camera()
                else:
                    cap = cv2.VideoCapture(udp_url, cv2.CAP_FFMPEG)

                if cap is None or not cap.isOpened():
                    open_failures += 1
                    time.sleep(min(1.5 * (2 ** min(open_failures - 1, 4)), 30))
                    continue
                open_failures = 0; opened_source = current_source
                    
            ret, frame = cap.read()
            if not ret or frame is None:
                time.sleep(0.05)
                continue
            
            _frame_count += 1
            
            detections = run_inference(frame)
            annotated = draw_boxes(frame, detections)
            
            with latest_frame_lock:
                latest_annotated_frame = annotated
                last_frame = frame
                latest_detections = detections.copy()
            
            persons = sum(1 for d in detections if d['class_name'] == 'persona')
            viols = len([d for d in detections if d['is_violation']])
            update_last_stats(detections, persons, viols)
            
            h, w = frame.shape[:2]
            ffmpeg_cmd = get_ffmpeg_cmd(w, h)
            
            if proc is None or proc.poll() is not None:
                if proc:
                    try: 
                        proc.terminate()
                        proc.wait(timeout=2)
                    except: pass
                try: 
                    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                except: 
                    proc = None
                
            if proc is not None:
                try: 
                    proc.stdin.write(annotated.tobytes())
                    proc.stdin.flush()
                except:
                    try: proc.terminate()
                    except: pass
                    proc = None
            
            time.sleep(0.066)
            
    except Exception as e:
        print(f"[CAMERA WORKER ERROR] {e}")
    finally:
        if cap: cap.release()
        if proc:
            try: 
                proc.terminate()
                proc.wait(timeout=2)
            except: pass
        if gen == _camera_gen:
            with latest_frame_lock:
                latest_annotated_frame = None
                last_frame = None
                latest_detections = []
            camera_running = False
        gc.collect()

def start_camera_thread():
    global camera_thread, camera_running, _camera_gen
    if camera_thread and not camera_thread.is_alive():
        camera_running = False
        camera_thread = None

    if camera_running: return

    with camera_lock:
        _camera_gen += 1
        gen = _camera_gen
        camera_running = True
    camera_thread = threading.Thread(target=camera_worker, args=(gen,), daemon=True)
    camera_thread.start()

def stop_camera_thread():
    global camera_running, camera_thread, _camera_gen
    with camera_lock:
        _camera_gen += 1
        camera_running = False
    if camera_thread and camera_thread.is_alive():
        camera_thread.join(timeout=3)
    if not camera_thread or not camera_thread.is_alive():
        camera_thread = None

def generate_frames():
    global latest_annotated_frame
    while True:
        with latest_frame_lock:
            frame_to_encode = latest_annotated_frame
        
        if frame_to_encode is None:
            time.sleep(0.1)
            continue
        
        ret, jpeg = cv2.imencode('.jpg', frame_to_encode, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if not ret:
            time.sleep(0.1)
            continue
        
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
        time.sleep(0.04)

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/start_camera', methods=['POST'])
def start_camera_api():
    start_camera_thread()
    return jsonify({'ok': True})

@app.route('/api/stop_camera', methods=['POST'])
def stop_camera():
    stop_camera_thread()
    return jsonify({'ok': True})

@app.route('/api/set_camera_source', methods=['POST'])
def set_camera_source():
    global camera_source
    data = json_body() or {}
    source = data.get('source', 'local')
    if source not in ['local', 'raspberry']:
        return jsonify({'error': 'Invalid source'}), 400
    with camera_lock:
        camera_source = source
    return jsonify({'ok': True, 'source': source})

@app.route('/api/latest_stats')
def latest_stats():
    with last_stats_lock:
        return jsonify(last_stats.copy())

@app.route('/api/save_current', methods=['POST'])
@rate_limit(30)
def save_current():
    with latest_frame_lock:
        frame_to_save = last_frame.copy() if last_frame is not None else None
        dets = latest_detections.copy()
    
    if frame_to_save is None:
        return jsonify({'error': 'No hay frame disponible'}), 400
    
    save_images = request.json.get('save_images', True) if request.is_json else True
    source = request.json.get('source', 'camara') if request.is_json else 'camara'
    
    try:
        t0 = time.time()
        img_out = draw_boxes(frame_to_save, dets)
        dur = int((time.time() - t0) * 1000)
        
        persons = sum(1 for d in dets if d['class_name'] == 'persona')
        viols = [d for d in dets if d['is_violation']]
        
        in_path_rel = None
        out_path_rel = None
        
        if save_images:
            ts = get_mexico_time().strftime('%Y%m%d_%H%M%S_%f')
            in_path = os.path.join(UPLOAD_FOLDER, f'in_{ts}.jpg')
            out_path = os.path.join(OUTPUT_FOLDER, f'out_{ts}.jpg')
            cv2.imwrite(in_path, frame_to_save)
            cv2.imwrite(out_path, img_out)
            in_path_rel = f'static/uploads/in_{ts}.jpg'
            out_path_rel = f'static/outputs/out_{ts}.jpg'
        
        ses = Session(source=source, image_path=in_path_rel, output_path=out_path_rel, 
                     duration_ms=dur, total_persons=persons, total_epp_ok=max(0, persons - len(viols)))
        db.session.add(ses)
        db.session.flush()
        
        for d in dets:
            db.session.add(Detection(session_id=ses.id, model_used=d['model_used'], 
                                    class_name=d['class_name'], confidence=d['confidence'],
                                    x1=d['x1'], y1=d['y1'], x2=d['x2'], y2=d['y2'], 
                                    is_violation=d['is_violation']))
        for v in viols:
            db.session.add(Alert(session_id=ses.id, alert_type=v['class_name'], severity='danger'))
        
        db.session.commit()
        return jsonify({'session_id': ses.id, 'saved': True})
    
    except Exception:
        db.session.rollback()
        app.logger.exception('save_current error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/detect', methods=['POST'])
@rate_limit(10)
def detect():
    t0 = time.time()
    if 'image' not in request.files: return jsonify({'error': 'No imagen recibida'}), 400
    img = cv2.imdecode(np.frombuffer(request.files['image'].read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None or img.shape[0] * img.shape[1] > 40_000_000: return jsonify({'error': 'Imagen inválida o corrupta'}), 400
    
    save_images = request.form.get('save_images', 'true').lower() != 'false'
    source = request.form.get('source', 'upload')
    
    if model_epp is None and model_person is None:
        return jsonify({'warning': 'Modelos no cargados', 'models_loaded': False, 'detections': [], 'total_persons': 0, 'violations': 0, 'duration_ms': int((time.time() - t0) * 1000)}), 200
        
    dets = run_inference(img)
    img_out = draw_boxes(img, dets)
    dur = int((time.time() - t0) * 1000)
    
    persons = sum(1 for d in dets if d['class_name'] == 'persona')
    viols = [d for d in dets if d['is_violation']]
    
    in_path_rel = None
    out_path_rel = None
    if save_images:
        ts = get_mexico_time().strftime('%Y%m%d_%H%M%S_%f')
        in_path = os.path.join(UPLOAD_FOLDER, f'in_{ts}.jpg')
        out_path = os.path.join(OUTPUT_FOLDER, f'out_{ts}.jpg')
        cv2.imwrite(in_path, img)
        cv2.imwrite(out_path, img_out)
        in_path_rel = f'static/uploads/in_{ts}.jpg'
        out_path_rel = f'static/outputs/out_{ts}.jpg'
    
    ses = Session(source=source, image_path=in_path_rel, output_path=out_path_rel, duration_ms=dur, total_persons=persons, total_epp_ok=max(0, persons - len(viols)))
    db.session.add(ses)
    db.session.flush()
    
    for d in dets:
        db.session.add(Detection(session_id=ses.id, model_used=d['model_used'], class_name=d['class_name'], confidence=d['confidence'], x1=d['x1'], y1=d['y1'], x2=d['x2'], y2=d['y2'], is_violation=d['is_violation']))
    for v in viols:
        db.session.add(Alert(session_id=ses.id, alert_type=v['class_name'], severity='danger'))
        
    db.session.commit()
    
    ret, buffer = cv2.imencode('.jpg', img_out, [cv2.IMWRITE_JPEG_QUALITY, 85])
    b64 = base64.b64encode(buffer).decode() if ret else ""
    
    return jsonify({
        'session_id': ses.id, 
        'detections': dets, 
        'duration_ms': dur, 
        'total_persons': persons, 
        'violations': len(viols), 
        'saved_images': save_images, 
        'output_image': f'image/jpeg;base64,{b64}'
    })

@app.route('/api/stats')
def stats():
    avg_conf = db.session.query(func.avg(Detection.confidence)).scalar() or 0
    return jsonify({
        'total_detections': Detection.query.count(), 
        'total_sessions': Session.query.count(), 
        'total_violations': Detection.query.filter_by(is_violation=True).count(), 
        'total_alerts': Alert.query.count(), 
        'unresolved_alerts': Alert.query.filter_by(resolved=False).count(), 
        'avg_confidence': round(float(avg_conf), 4)
    })

@app.route('/api/stats/by_class')
def stats_by_class():
    rows = db.session.query(Detection.class_name, func.count(Detection.id)).group_by(Detection.class_name).all()
    return jsonify(dict(rows))

@app.route('/api/detections', methods=['GET'])
def detections_read():
    pagina = arg_int('pagina', 1)
    limite = arg_int('limite', 20)
    clase = request.args.get('clase', '')
    estado = request.args.get('estado', '')
    modelo = request.args.get('modelo', '')
    try:
        conf_min = float(request.args.get('conf_min', 0))
    except (TypeError, ValueError):
        abort(400)
    q = Detection.query
    if clase: q = q.filter(Detection.class_name == clase)
    if estado == 'viol': q = q.filter(Detection.is_violation == True)
    if estado == 'ok': q = q.filter(Detection.is_violation == False)
    if modelo: q = q.filter(Detection.model_used == modelo)
    if conf_min > 0: q = q.filter(Detection.confidence >= conf_min)
    q = q.order_by(Detection.id.desc())
    total = q.count()
    rows = q.offset((pagina - 1) * limite).limit(limite).all()
    return jsonify({'total': total, 'pagina': pagina, 'data': [r.to_dict() for r in rows]})

@app.route('/api/detections/<int:rid>', methods=['GET'])
def detection_get(rid):
    return jsonify(Detection.query.get_or_404(rid).to_dict())

@app.route('/api/detections', methods=['POST'])
def detection_create():
    d = json_body()
    try:
        rec = Detection(session_id=d.get('session_id'), model_used=d.get('model_used'), class_name=d.get('class_name'), confidence=d.get('confidence'), x1=d.get('x1', 0), y1=d.get('y1', 0), x2=d.get('x2', 0), y2=d.get('y2', 0), is_violation=bool(d.get('is_violation', False)), person_id=d.get('person_id'))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/detections/<int:rid>', methods=['PUT'])
def detection_update(rid):
    rec = Detection.query.get_or_404(rid)
    d = json_body()
    try:
        for field in ['model_used', 'class_name', 'confidence', 'x1', 'y1', 'x2', 'y2', 'is_violation', 'person_id']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/detections/<int:rid>', methods=['DELETE'])
def detection_delete(rid):
    rec = Detection.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/sessions', methods=['GET'])
def sessions_read():
    pagina = arg_int('pagina', 1)
    limite = arg_int('limite', 20)
    source = request.args.get('source', '')
    q = Session.query
    if source: q = q.filter(Session.source == source)
    q = q.order_by(Session.timestamp.desc())
    total = q.count()
    rows = q.offset((pagina - 1) * limite).limit(limite).all()
    return jsonify({'total': total, 'pagina': pagina, 'data': [r.to_dict() for r in rows]})

@app.route('/api/sessions/<int:rid>', methods=['GET'])
def session_get(rid):
    row = Session.query.get_or_404(rid)
    data = row.to_dict()
    data['detections'] = [d.to_dict() for d in row.detections]
    data['alerts'] = [a.to_dict() for a in row.alerts]
    return jsonify(data)

@app.route('/api/sessions', methods=['POST'])
def session_create():
    d = json_body()
    image_path = safe_rel_path(d.get('image_path'))
    output_path = safe_rel_path(d.get('output_path'))
    try:
        rec = Session(source=d.get('source'), image_path=image_path or '', output_path=output_path or '', duration_ms=d.get('duration_ms'), total_persons=d.get('total_persons', 0), total_epp_ok=d.get('total_epp_ok', 0))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/sessions/<int:rid>', methods=['PUT'])
def session_update(rid):
    rec = Session.query.get_or_404(rid)
    d = json_body()
    for field in ['image_path', 'output_path']:
        if field in d:
            d[field] = safe_rel_path(d[field])
    try:
        for field in ['source', 'image_path', 'output_path', 'duration_ms', 'total_persons', 'total_epp_ok']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/sessions/<int:rid>', methods=['DELETE'])
def session_delete(rid):
    rec = Session.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/alerts', methods=['GET'])
def alerts_read():
    pagina = arg_int('pagina', 1)
    limite = arg_int('limite', 20)
    resolved = request.args.get('resolved', '')
    severity = request.args.get('severity', '')
    q = Alert.query
    if resolved == 'true': q = q.filter(Alert.resolved == True)
    if resolved == 'false': q = q.filter(Alert.resolved == False)
    if severity: q = q.filter(Alert.severity == severity)
    q = q.order_by(Alert.timestamp.desc())
    total = q.count()
    rows = q.offset((pagina - 1) * limite).limit(limite).all()
    return jsonify({'total': total, 'pagina': pagina, 'data': [r.to_dict() for r in rows]})

@app.route('/api/alerts/<int:rid>', methods=['GET'])
def alert_get(rid):
    return jsonify(Alert.query.get_or_404(rid).to_dict())

@app.route('/api/alerts', methods=['POST'])
def alert_create():
    d = json_body()
    try:
        rec = Alert(session_id=d.get('session_id'), alert_type=d.get('alert_type'), severity=d.get('severity', 'warn'), resolved=bool(d.get('resolved', False)), notes=d.get('notes', ''))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/alerts/<int:rid>', methods=['PUT'])
def alert_update(rid):
    rec = Alert.query.get_or_404(rid)
    d = json_body()
    try:
        for field in ['alert_type', 'severity', 'resolved', 'notes']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/alerts/<int:rid>', methods=['DELETE'])
def alert_delete(rid):
    rec = Alert.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/metrics', methods=['GET'])
def metrics_read():
    model_id = request.args.get('model_id', type=int)
    q = TrainingMetric.query
    if model_id: q = q.filter(TrainingMetric.model_id == model_id)
    q = q.order_by(TrainingMetric.epoch)
    rows = q.all()
    return jsonify({'total': len(rows), 'data': [r.to_dict() for r in rows]})

@app.route('/api/metrics/<int:rid>', methods=['GET'])
def metric_get(rid):
    return jsonify(TrainingMetric.query.get_or_404(rid).to_dict())

@app.route('/api/metrics', methods=['POST'])
def metric_create():
    d = json_body()
    try:
        rec = TrainingMetric(model_id=d.get('model_id', 1), epoch=d.get('epoch'), box_loss=d.get('box_loss'), cls_loss=d.get('cls_loss'), dfl_loss=d.get('dfl_loss'), precision=d.get('precision'), recall=d.get('recall'), map50=d.get('map50'), map50_95=d.get('map50_95'))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/metrics/<int:rid>', methods=['PUT'])
def metric_update(rid):
    rec = TrainingMetric.query.get_or_404(rid)
    d = json_body()
    try:
        for field in ['epoch', 'box_loss', 'cls_loss', 'dfl_loss', 'precision', 'recall', 'map50', 'map50_95']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/metrics/<int:rid>', methods=['DELETE'])
def metric_delete(rid):
    rec = TrainingMetric.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/models', methods=['GET'])
def models_read():
    rows = ModelConfig.query.all()
    return jsonify({'total': len(rows), 'data': [r.to_dict() for r in rows]})

@app.route('/api/models/<int:rid>', methods=['GET'])
def model_get(rid):
    return jsonify(ModelConfig.query.get_or_404(rid).to_dict())

@app.route('/api/models', methods=['POST'])
def model_create():
    d = json_body()
    try:
        rec = ModelConfig(name=d.get('name'), weights_path=d.get('weights_path', ''), conf_threshold=d.get('conf_threshold', 0.25), iou_threshold=d.get('iou_threshold', 0.45), img_size=d.get('img_size', 640))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/models/<int:rid>', methods=['PUT'])
def model_update(rid):
    rec = ModelConfig.query.get_or_404(rid)
    d = json_body()
    try:
        for field in ['name', 'weights_path', 'conf_threshold', 'iou_threshold', 'img_size']:
            if field in d: setattr(rec, field, d[field])
        rec.updated_at = get_mexico_time()
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/models/<int:rid>', methods=['DELETE'])
def model_delete(rid):
    rec = ModelConfig.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception:
        db.session.rollback()
        app.logger.exception('CRUD error')
        return jsonify({'error': 'Error interno'}), 500

@app.route('/api/historial')
def historial_compat():
    tabla = request.args.get('tabla', 'detections')
    REDIRECT = {'sessions': '/api/sessions', 'alerts': '/api/alerts', 'training_metrics': '/api/metrics', 'model_config': '/api/models'}
    if tabla in REDIRECT:
        args = request.query_string.decode()
        return redirect(f"{REDIRECT[tabla]}?{args}")
    return detections_read()

@app.route('/api/metricas')
def metricas_compat():
    model_id = request.args.get('model_id', type=int)
    if model_id is None:
        cfg = ModelConfig.query.filter_by(name='modeloepp_v1').first()
        model_id = cfg.id if cfg else 1
    rows = TrainingMetric.query.filter_by(model_id=model_id).order_by(TrainingMetric.epoch).all()
    if not rows:
        return jsonify({'epocas': [], 'map50': [], 'box_loss': [], 'cls_loss': [], 'dfl_loss': [], 'precision': [], 'recall': []})
    return jsonify({'epocas': [r.epoch for r in rows], 'map50': [r.map50 for r in rows], 'box_loss': [r.box_loss for r in rows], 'cls_loss': [r.cls_loss for r in rows], 'dfl_loss': [r.dfl_loss for r in rows], 'precision': [r.precision for r in rows], 'recall': [r.recall for r in rows]})

@app.route('/api/config', methods=['GET'])
def config_compat():
    return models_read()

@app.route('/api/config/<int:cid>', methods=['PUT'])
def config_update_compat(cid):
    return model_update(cid)

@app.route('/api/calendar', methods=['GET'])
def calendar_get():
    cfg = configured_calendar()
    return jsonify({'configured': bool(cfg), 'url': cfg.url if cfg else '',
                    'embed_url': calendar_embed_url(cfg.url) if cfg else ''})

@app.route('/api/calendar', methods=['POST'])
def calendar_save():
    raw = (request.get_json(silent=True) or {}).get('url') or ''
    raw = raw.strip() if isinstance(raw, str) else ''
    if not calendar_id(raw):
        return jsonify({'error': 'Enlace de Google Calendar no válido'}), 400
    cfg = configured_calendar() or CalendarConfig()
    cfg.url = raw
    db.session.add(cfg)
    db.session.commit()
    return jsonify({'ok': True, 'embed_url': calendar_embed_url(raw)})

@app.route('/api/calendar', methods=['DELETE'])
def calendar_delete():
    CalendarConfig.query.delete()
    db.session.commit()
    return jsonify({'ok': True})

DIAS_SEMANA_ES = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

def fetch_ical_events_by_range(url, start_date, end_date):
    try:
        ssl_context = ssl.create_default_context()
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, context=ssl_context, timeout=10) as response:
            ical_data = response.read().decode('utf-8')
        ical_data = re.sub(r'\r\n[ \t]', '', ical_data)
        calendar_name = "Laboratorio"
        match_cal_name = re.search(r'X-WR-CALNAME:(.+)', ical_data)
        if match_cal_name: calendar_name = match_cal_name.group(1).strip()
        events = []
        current_event = {}
        mexico_tz = pytz.timezone('America/Mexico_City')
        for line in ical_data.split('\n'):
            line = line.strip()
            if line.startswith('BEGIN:VEVENT'):
                current_event = {'start_time': '--:--', 'end_time': '--:--', 'calendar_name': calendar_name, 'summary': '', 'description': '', 'teacher': 'No asignado', 'career': 'No especificada', 'practice_name': '', 'location': ''}
            elif line.startswith('END:VEVENT'):
                if current_event.get('date'):
                    try:
                        dt_str = current_event['date']
                        event_date = datetime.strptime(dt_str.split('T')[0] if 'T' in dt_str else dt_str, '%Y%m%d').date()
                        if start_date <= event_date <= end_date:
                            current_event['practice_name'] = current_event.get('summary', 'Sin título')
                            events.append(current_event.copy())
                    except:
                        if current_event.get('date'): events.append(current_event.copy())
            elif line.startswith('SUMMARY:'): current_event['summary'] = line.split(':', 1)[1].strip()
            elif line.startswith('DTSTART;VALUE=DATE:'):
                val = line.split(':', 1)[1].strip()
                if len(val) >= 8: current_event['date'] = val[:8]; current_event['start_time'] = '--:--'; current_event['end_time'] = '--:--'
            elif line.startswith('DTSTART') and 'VALUE=DATE:' not in line:
                try:
                    raw = line.split(':', 1)[1].strip()
                    if raw.endswith('Z'):
                        dt_part = raw.replace('Z', '').split('T')
                        if len(dt_part) > 1 and len(dt_part[1]) >= 4:
                            naive_dt = datetime.strptime(f"{dt_part[0]}T{dt_part[1][:6]}", '%Y%m%dT%H%M%S')
                            mx_dt = pytz.utc.localize(naive_dt).astimezone(mexico_tz)
                            current_event['date'] = mx_dt.strftime('%Y%m%d')
                            current_event['start_time'] = mx_dt.strftime('%H:%M')
                    else:
                        left, right = line.split(':', 1)
                        right = right.strip()
                        is_utc = 'TZID=UTC' in left or 'TZID=GMT' in left
                        if 'T' in right:
                            dt_part = right.split('T')
                            current_event['date'] = dt_part[0]
                            if len(dt_part) > 1 and len(dt_part[1]) >= 4:
                                h, m = int(dt_part[1][:2]), int(dt_part[1][2:4])
                                if is_utc:
                                    naive_dt = datetime.strptime(f"{dt_part[0]}T{dt_part[1][:6]}", '%Y%m%dT%H%M%S')
                                    utc_dt = pytz.utc.localize(naive_dt)
                                    current_event['start_time'] = utc_dt.astimezone(mexico_tz).strftime('%H:%M')
                                else: current_event['start_time'] = f"{h:02d}:{m:02d}"
                except: pass
            elif line.startswith('DTEND') and 'VALUE=DATE:' not in line:
                try:
                    raw = line.split(':', 1)[1].strip()
                    if raw.endswith('Z'):
                        dt_part = raw.replace('Z', '').split('T')
                        if len(dt_part) > 1 and len(dt_part[1]) >= 4:
                            naive_dt = datetime.strptime(f"{dt_part[0]}T{dt_part[1][:6]}", '%Y%m%dT%H%M%S')
                            utc_dt = pytz.utc.localize(naive_dt)
                            current_event['end_time'] = utc_dt.astimezone(mexico_tz).strftime('%H:%M')
                    else:
                        left, right = line.split(':', 1)
                        right = right.strip()
                        is_utc = 'TZID=UTC' in left or 'TZID=GMT' in left
                        if 'T' in right:
                            dt_part = right.split('T')
                            if len(dt_part) > 1 and len(dt_part[1]) >= 4:
                                h, m = int(dt_part[1][:2]), int(dt_part[1][2:4])
                                if is_utc:
                                    naive_dt = datetime.strptime(f"{dt_part[0]}T{dt_part[1][:6]}", '%Y%m%dT%H%M%S')
                                    utc_dt = pytz.utc.localize(naive_dt)
                                    current_event['end_time'] = utc_dt.astimezone(mexico_tz).strftime('%H:%M')
                                else: current_event['end_time'] = f"{h:02d}:{m:02d}"
                except: pass
            elif line.startswith('LOCATION:'): current_event['location'] = line.split(':', 1)[1].strip()
            elif line.startswith('DESCRIPTION:'):
                desc = line.split(':', 1)[1]
                current_event['description'] = desc
                clean_desc = re.sub(r'<[^>]+>', ' ', desc).strip()
                clean_desc = re.sub(r'\s+', ' ', clean_desc)
                match = re.search(r'Docente:\s*(.*?)(?:Carrera:|Práctica:|Nombre de la práctica:|Ubicación:|Enlace:|$)', clean_desc, re.IGNORECASE)
                if match: current_event['teacher'] = match.group(1).strip()
                match = re.search(r'Carrera:\s*(.*?)(?:Docente:|Práctica:|Nombre de la práctica:|Ubicación:|Enlace:|$)', clean_desc, re.IGNORECASE)
                if match: current_event['career'] = match.group(1).strip()
                match = re.search(r'(?:Nombre de la práctica|Práctica):\s*(.*?)(?:Docente:|Carrera:|Ubicación:|Enlace:|$)', clean_desc, re.IGNORECASE)
                if match: current_event['practice_name'] = match.group(1).strip()
        return events
    except Exception as e:
        print(f"[CALENDAR] Error fetching iCal: {e}")
        return []

def iso_week_first_day(year, week):
    try:
        return datetime.strptime(f'{year}-W{week}-1', '%G-W%V-%u').date()
    except (TypeError, ValueError):
        return None

@app.route('/api/calendar/week-data')
def calendar_week_data():
    cfg = configured_calendar()
    ical_url = calendar_ical_url(cfg.url) if cfg else ''
    ical_url = ical_url or ICAL_CALENDAR_URL
    if not ical_url:
        return jsonify({'success': False, 'error': 'Calendario no configurado'}), 503
    year = request.args.get('year', type=int)
    week = request.args.get('week', type=int)
    if not year or not week:
        iso = get_mexico_time().isocalendar()
        year, week = iso[0], iso[1]
    first_day = iso_week_first_day(year, week)
    if first_day is None: return jsonify({'success': False, 'error': 'Semana inválida'}), 400
    last_day = first_day + timedelta(days=6)
    events = fetch_ical_events_by_range(ical_url, first_day, last_day)
    days_data = {}
    for i in range(7):
        curr = first_day + timedelta(days=i)
        ds = curr.strftime('%Y-%m-%d')
        days_data[ds] = {'date': curr.strftime('%d/%m/%Y'), 'day_name': DIAS_SEMANA_ES[curr.weekday()], 'events': [{'summary': e.get('summary','Sin título'), 'teacher': e.get('teacher','Docente no asignado'), 'career': e.get('career','Carrera no especificada'), 'calendar_name': e.get('calendar_name','Laboratorio'), 'practice_name': e.get('summary','Sin título'), 'start_time': e.get('start_time','--:--'), 'end_time': e.get('end_time','--:--'), 'date': ds} for e in events if e.get('date') == curr.strftime('%Y%m%d')]}
    return jsonify({'success': True, 'days': days_data})

@app.route('/api/reports/week-summary')
def reports_week_summary():
    year = request.args.get('year', type=int)
    week = request.args.get('week', type=int)
    if not year or not week:
        iso = get_mexico_time().isocalendar()
        year, week = iso[0], iso[1]
    first_day = iso_week_first_day(year, week)
    if first_day is None: return jsonify({'success': False, 'error': 'Semana inválida'}), 400
    last_day = first_day + timedelta(days=6)
    
    start_dt = datetime.combine(first_day, datetime.min.time())
    end_dt = datetime.combine(last_day, datetime.max.time())
    
    total_detections = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= start_dt, Session.timestamp <= end_dt).scalar() or 0
    total_violations = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= start_dt, Session.timestamp <= end_dt, Detection.is_violation == True).scalar() or 0
    total_alerts = db.session.query(func.count(Alert.id)).join(Session).filter(Session.timestamp >= start_dt, Session.timestamp <= end_dt).scalar() or 0
    
    compliance = {}
    categories = [('guante', 'no_guante', 'guantes'), ('gafas', 'no_gafas', 'gafas'), ('gorro', 'no_gorro', 'cofia'), ('bata', 'no_bata', 'bata')]
    for pos_class, neg_class, key in categories:
        pos_count = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= start_dt, Session.timestamp <= end_dt, Detection.class_name == pos_class, Detection.confidence >= 0.3).scalar() or 0
        neg_count = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= start_dt, Session.timestamp <= end_dt, Detection.class_name == neg_class, Detection.confidence >= 0.3).scalar() or 0
        total = pos_count + neg_count
        compliance[key] = round((pos_count / total) * 100, 2) if total > 0 else 0
    return jsonify({'success': True, 'total_detections': total_detections, 'total_violations': total_violations, 'total_alerts': total_alerts, 'compliance': compliance})

@app.route('/api/reports/weekly')
def reports_weekly():
    try:
        year = request.args.get('year', type=int)
        week = request.args.get('week', type=int)
        if not year or not week:
            iso = get_mexico_time().isocalendar()
            year, week = iso[0], iso[1]
        first_day = iso_week_first_day(year, week)
        if first_day is None: return jsonify({'success': False, 'error': 'Semana inválida'}), 400
        last_day = first_day + timedelta(days=6)
        
        start_dt = datetime.combine(first_day, datetime.min.time())
        end_dt = datetime.combine(last_day, datetime.max.time())
        
        daily_data = db.session.query(
            cast(Session.timestamp, Date).label('day'), 
            func.count(Detection.id).label('total'), 
            func.sum(case((Detection.is_violation == True, 1), else_=0)).label('violations')
        ).join(Session).filter(
            Session.timestamp >= start_dt, Session.timestamp <= end_dt
        ).group_by(cast(Session.timestamp, Date)).all()
        
        days = []
        compliance = []
        non_compliance = []
        for i in range(7):
            curr = first_day + timedelta(days=i)
            days.append(f"{DIAS_SEMANA_ES[curr.weekday()]} {curr.day:02d}")
            info = next((d for d in daily_data if d.day == curr), None)
            total = info.total if info else 0
            viol = info.violations if info else 0
            if total > 0:
                compliance.append(round(((total - viol) / total) * 100, 2))
                non_compliance.append(round((viol / total) * 100, 2))
            else:
                compliance.append(0)
                non_compliance.append(0)
        return jsonify({'success': True, 'days': days, 'compliance': compliance, 'non_compliance': non_compliance})
    except Exception:
        app.logger.exception('reportes error')
        return jsonify({'success': False, 'error': 'Error interno'}), 500

def practice_dt_range(day, start=None, end=None):
    def parse(v):
        try: return datetime.strptime(v, '%H:%M').time(), True
        except (TypeError, ValueError): return None, False
    start_t, start_ok = parse(start)
    end_t, end_ok = parse(end)
    start_dt = datetime.combine(day, start_t if start_ok else datetime.min.time())
    end_dt = datetime.combine(day, end_t if end_ok else datetime.max.time())
    if end_ok: end_dt += timedelta(minutes=1)
    if end_dt <= start_dt:
        return datetime.combine(day, datetime.min.time()), datetime.combine(day, datetime.max.time())
    return start_dt, end_dt

@app.route('/api/reports/event-detail')
def reports_event_detail():
    try:
        event_date = request.args.get('date')
        if not event_date: return jsonify({'success': False, 'error': 'Fecha requerida'}), 400
        
        target_date = datetime.strptime(event_date, '%Y-%m-%d').date()
        target_dt_start, target_dt_end = practice_dt_range(target_date, request.args.get('start_time'), request.args.get('end_time'))
        
        sessions = db.session.query(Session).filter(Session.timestamp >= target_dt_start, Session.timestamp <= target_dt_end).all()
        session_dict = {s.id: s for s in sessions}
        session_ids = list(session_dict.keys())
        
        detections = db.session.query(Detection).filter(Detection.session_id.in_(session_ids)).all()
        total = len(detections)
        viol = len([d for d in detections if d.is_violation])
        
        compliance = {}
        categories = [('gorro', 'no_gorro', 'cofia'), ('gafas', 'no_gafas', 'gafas'), ('guante', 'no_guante', 'guantes'), ('bata', 'no_bata', 'bata')]
        for pos_class, neg_class, key in categories:
            pos_count = len([d for d in detections if d.class_name == pos_class and d.confidence >= 0.3])
            neg_count = len([d for d in detections if d.class_name == neg_class and d.confidence >= 0.3])
            total_cat = pos_count + neg_count
            compliance[key] = round((pos_count / total_cat) * 100, 2) if total_cat > 0 else 0
            
        hourly_data = {}
        for d in detections:
            session = session_dict.get(d.session_id)
            if session and session.timestamp:
                ts_mx = to_mexico_time(session.timestamp)
                hour_key = f"{ts_mx.hour:02d}:00"
                if hour_key not in hourly_data: hourly_data[hour_key] = {'hour': hour_key, 'detections': 0, 'violations': 0}
                hourly_data[hour_key]['detections'] += 1
                if d.is_violation: hourly_data[hour_key]['violations'] += 1
                
        hourly_list = sorted(hourly_data.values(), key=lambda x: x['hour'])
        total_alerts = db.session.query(func.count(Alert.id)).filter(Alert.session_id.in_(session_ids)).scalar() or 0
        return jsonify({'success': True, 'event_stats': {'total_detections': total, 'violations': viol, 'correct_compliance': max(0, total - viol), 'total_alerts': total_alerts, 'compliance': compliance, 'hourly_data': hourly_list}})
    except Exception:
        app.logger.exception('reportes error')
        return jsonify({'success': False, 'error': 'Error interno'}), 500

@app.route('/api/reports/export', methods=['POST'])
def export_report():
    try:
        data = json_body()
        report_type = data.get('type', 'week')
        
        rec_map = {
            'no_guante': 'Usar guantes adecuados para la sustancia manipulada.',
            'no_gafas': 'Colocarse gafas de seguridad inmediatamente.',
            'no_gorro': 'Ajustarse la cofia cubriendo todo el cabello.',
            'no_bata': 'Vestir la bata de laboratorio abrochada.',
            'no_mascarilla': 'Colocar mascarilla protectora.'
        }

        context = {
            'logo_path': None,
            'report_title': 'Reporte de Cumplimiento EPP',
            'generated_at': datetime.now(MEXICO_TZ).strftime('%d/%m/%Y %H:%M:%S'),
            'period': '', 'practice_name': '', 'teacher': '', 'career': '',
            'risk_level': '',
            'total_detections': 0, 'compliance_pct': 0.0,
            'total_violations': 0, 'total_alerts': 0,
            'categories': [], 'evidence_images': [],
            'violations_detail': [], 'hourly_data': []
        }

        logo_path_disk = os.path.join(BASE_DIR, 'static', 'logo.png')
        if os.path.exists(logo_path_disk):
            with open(logo_path_disk, "rb") as img_file:
                context['logo_path'] = f"data:image/png;base64,{base64.b64encode(img_file.read()).decode('utf-8')}"

        cat_defs = [('gorro', 'no_gorro', 'Cofia'), ('gafas', 'no_gafas', 'Gafas'), ('guante', 'no_guante', 'Guantes'), ('bata', 'no_bata', 'Bata')]

        if report_type == 'event':
            practice = data.get('practice', 'Sin nombre')
            teacher = data.get('teacher', 'No asignado')
            career = data.get('career', 'No especificada')
            date_str = data.get('date', '')
            start = data.get('start_time', '--:--')
            end = data.get('end_time', '--:--')
            
            try:
                dt = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return jsonify({'error': 'Formato de fecha inválido. Use YYYY-MM-DD.'}), 400
                
            context['practice_name'] = practice
            context['teacher'] = teacher
            context['career'] = career
            context['period'] = f"Práctica del {date_str} ({start} - {end})"
            
            dt_start, dt_end = practice_dt_range(dt, start, end)
            sessions = Session.query.filter(Session.timestamp >= dt_start, Session.timestamp <= dt_end).order_by(Session.timestamp.asc()).all()
            
            session_dict = {s.id: s for s in sessions}
            session_ids = list(session_dict.keys())
            detections = Detection.query.filter(Detection.session_id.in_(session_ids)).all()
            
            context['total_detections'] = len(detections)
            context['total_violations'] = len([d for d in detections if d.is_violation])
            context['total_alerts'] = Alert.query.filter(Alert.session_id.in_(session_ids)).count()
            context['compliance_pct'] = round(((context['total_detections'] - context['total_violations']) / context['total_detections'] * 100), 2) if context['total_detections'] > 0 else 0.0
            
            for pos, neg, label in cat_defs:
                pos_dets = [d for d in detections if d.class_name == pos and d.confidence >= 0.3]
                neg_dets = [d for d in detections if d.class_name == neg and d.confidence >= 0.3]
                total_cat = len(pos_dets) + len(neg_dets)
                avg_conf = sum(d.confidence for d in pos_dets) / len(pos_dets) if pos_dets else 0
                context['categories'].append({
                    'label': label,
                    'compliance': round((len(pos_dets) / total_cat) * 100, 2) if total_cat > 0 else 0,
                    'positive_count': len(pos_dets),
                    'negative_count': len(neg_dets),
                    'avg_confidence': round(avg_conf * 100, 1)
                })
                
            hourly_dict = {}
            for d in detections:
                session = session_dict.get(d.session_id)
                if session and session.timestamp:
                    ts_mx = to_mexico_time(session.timestamp)
                    hour_key = f"{ts_mx.hour:02d}:00"
                    if hour_key not in hourly_dict: hourly_dict[hour_key] = {'hour': hour_key, 'detections': 0, 'violations': 0}
                    hourly_dict[hour_key]['detections'] += 1
                    if d.is_violation: hourly_dict[hour_key]['violations'] += 1
            context['hourly_data'] = sorted(hourly_dict.values(), key=lambda x: x['hour'])
            
            viols = [d for d in detections if d.is_violation]
            for v in viols[:30]:
                session = session_dict.get(v.session_id)
                v_time = to_mexico_time(session.timestamp).strftime('%H:%M:%S') if session and session.timestamp else '--:--'
                context['violations_detail'].append({
                    'timestamp': v_time,
                    'class_name': v.class_name,
                    'confidence': v.confidence,
                    'person_id': v.person_id,
                    'recommendation': rec_map.get(v.class_name, 'Revisar protocolo de seguridad.')
                })
            
            max_images = 8
            sessions_with_images = [s for s in sessions if s.output_path and os.path.exists(os.path.join(BASE_DIR, safe_rel_path(s.output_path)))]
            if sessions_with_images:
                num_images = min(max_images, len(sessions_with_images))
                step = max(1, len(sessions_with_images) // num_images)
                selected_sessions = sessions_with_images[::step][:num_images]

                for s in selected_sessions:
                    full_path = os.path.join(BASE_DIR, safe_rel_path(s.output_path))
                    ts_str = to_mexico_time(s.timestamp).strftime('%H:%M:%S') if s.timestamp else ''
                    
                    sess_dets = [d for d in detections if d.session_id == s.id]
                    top_dets = sorted(sess_dets, key=lambda x: x.confidence, reverse=True)[:3]
                    viol_count = len([d for d in sess_dets if d.is_violation])
                    
                    with open(full_path, "rb") as img_file:
                        b64 = base64.b64encode(img_file.read()).decode('utf-8')
                        
                    context['evidence_images'].append({
                        'path': f"data:image/jpeg;base64,{b64}",
                        'timestamp': ts_str,
                        'detections_count': len(sess_dets),
                        'top_detections': [{'class_name': d.class_name, 'confidence': d.confidence} for d in top_dets],
                        'violations_count': viol_count
                    })
                    
        else:
            year = data.get('year')
            week = data.get('week')
            if not year or not week:
                iso = get_mexico_time().isocalendar()
                year, week = iso[0], iso[1]
            year, week = int(year), int(week)
            first_day = iso_week_first_day(year, week)
            if first_day is None: return jsonify({'error': 'Semana inválida'}), 400
            last_day = first_day + timedelta(days=6)
            
            context['period'] = f"Semana {week} del {year} ({first_day.strftime('%d/%m/%Y')} - {last_day.strftime('%d/%m/%Y')})"
            
            first_dt = datetime.combine(first_day, datetime.min.time())
            last_dt = datetime.combine(last_day, datetime.max.time())
            
            context['total_detections'] = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= first_dt, Session.timestamp <= last_dt).scalar() or 0
            context['total_violations'] = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= first_dt, Session.timestamp <= last_dt, Detection.is_violation == True).scalar() or 0
            context['total_alerts'] = db.session.query(func.count(Alert.id)).join(Session).filter(Session.timestamp >= first_dt, Session.timestamp <= last_dt).scalar() or 0
            context['compliance_pct'] = round(((context['total_detections'] - context['total_violations']) / context['total_detections'] * 100), 2) if context['total_detections'] > 0 else 0.0
            
            for pos, neg, label in cat_defs:
                pos_cnt = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= first_dt, Session.timestamp <= last_dt, Detection.class_name == pos, Detection.confidence >= 0.3).scalar() or 0
                neg_cnt = db.session.query(func.count(Detection.id)).join(Session).filter(Session.timestamp >= first_dt, Session.timestamp <= last_dt, Detection.class_name == neg, Detection.confidence >= 0.3).scalar() or 0
                total_cat = pos_cnt + neg_cnt
                context['categories'].append({
                    'label': label,
                    'compliance': round((pos_cnt / total_cat) * 100, 2) if total_cat > 0 else 0,
                    'positive_count': pos_cnt,
                    'negative_count': neg_cnt,
                    'avg_confidence': 0
                })

            max_images = 8
            weekly_sessions = Session.query.filter(
                Session.timestamp >= first_dt, 
                Session.timestamp <= last_dt,
                Session.output_path.isnot(None)
            ).order_by(Session.timestamp.asc()).all()
            
            sessions_with_images = [s for s in weekly_sessions if s.output_path and os.path.exists(os.path.join(BASE_DIR, safe_rel_path(s.output_path)))]
            if sessions_with_images:
                num_images = min(max_images, len(sessions_with_images))
                step = max(1, len(sessions_with_images) // num_images)
                selected_sessions = sessions_with_images[::step][:num_images]

                for s in selected_sessions:
                    full_path = os.path.join(BASE_DIR, safe_rel_path(s.output_path))
                    ts_str = to_mexico_time(s.timestamp).strftime('%d/%m/%Y %H:%M') if s.timestamp else ''
                    
                    sess_dets = Detection.query.filter_by(session_id=s.id).all()
                    top_dets = sorted(sess_dets, key=lambda x: x.confidence, reverse=True)[:3]
                    viol_count = len([d for d in sess_dets if d.is_violation])
                    
                    with open(full_path, "rb") as img_file:
                        b64 = base64.b64encode(img_file.read()).decode('utf-8')
                        
                    context['evidence_images'].append({
                        'path': f"data:image/jpeg;base64,{b64}",
                        'timestamp': ts_str,
                        'detections_count': len(sess_dets),
                        'top_detections': [{'class_name': d.class_name, 'confidence': d.confidence} for d in top_dets],
                        'violations_count': viol_count
                    })

        if context['compliance_pct'] >= 90:
            context['risk_level'] = 'Bajo'
        elif context['compliance_pct'] >= 70:
            context['risk_level'] = 'Medio'
        else:
            context['risk_level'] = 'Alto'

        html_string = render_template('reports/report_template.html', **context)

        pdf = HTML(string=html_string).write_pdf()

        if report_type == 'event':
            safe_practice = re.sub(r'[^a-zA-Z0-9_-]', ' ', context['practice_name'])[:30]
            filename = f"reporte_{safe_practice}_{date_str}.pdf"
        else:
            filename = f"reporte_semana{week}_{year}.pdf"
            
        return send_file(
            io.BytesIO(pdf),
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )
        
    except Exception:
        app.logger.exception('EXPORT error')
        return jsonify({'error': 'Error al generar el reporte'}), 500

@app.route('/reportes')
def reportes_page():
    cfg = configured_calendar()
    return render_template('ModuloReportes.html', api_token=API_TOKEN,
                           calendar_embed_url=calendar_embed_url(cfg.url) if cfg else '')

def seed_db():
    if ModelConfig.query.count() == 0:
        db.session.add_all([ModelConfig(name='yolo26m', weights_path='models/yolo26m.pt', conf_threshold=0.25, iou_threshold=0.45, img_size=640), ModelConfig(name='modeloepp_v1', weights_path='models/modeloepp_v1.pt', conf_threshold=0.35, iou_threshold=0.45, img_size=640)])
        db.session.flush()
    epp_model = ModelConfig.query.filter_by(name='modeloepp_v1').first()
    if epp_model:
        # Migra el seed de demostración de versiones anteriores (6 épocas falsas, mAP ~0).
        legacy = TrainingMetric.query.filter_by(model_id=epp_model.id).all()
        if len(legacy) == 6 and max(m.map50 or 0 for m in legacy) < 0.01:
            for m in legacy: db.session.delete(m)
            db.session.flush()
        if TrainingMetric.query.filter_by(model_id=epp_model.id).count() == 0:
            csv_path = os.path.join(BASE_DIR, 'data', 'training_metrics_epp.csv')
            if os.path.exists(csv_path):
                with open(csv_path, newline='') as f:
                    for row in csv.DictReader(f):
                        valores = {k: float(v) for k, v in row.items() if k != 'epoch'}
                        db.session.add(TrainingMetric(model_id=epp_model.id, epoch=int(row['epoch']), **valores))
    db.session.commit()

@app.errorhandler(400)
def bad_request(e):
    return jsonify({'error': 'Solicitud inválida'}), 400

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Recurso no encontrado'}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({'error': 'Error interno del servidor'}), 500

@app.route('/')
def index():
    return render_template('index.html', api_token=API_TOKEN, camera_source=camera_source)

@app.route('/database')
def database():
    return render_template('database.html', api_token=API_TOKEN)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_db()
        load_models()
    app.run(debug=False, host='0.0.0.0', port=5000, use_reloader=False)