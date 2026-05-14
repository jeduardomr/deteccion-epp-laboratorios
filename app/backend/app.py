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
import re
import matplotlib
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, send_from_directory, redirect, Response, send_file
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, cast, Date, case
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.platypus import Image

MEXICO_TZ = pytz.timezone('America/Mexico_City')

def get_mexico_time():
    return datetime.now(MEXICO_TZ)

def to_mexico_time(dt):
    if dt is None: return None
    if dt.tzinfo is None: dt = pytz.utc.localize(dt)
    return dt.astimezone(MEXICO_TZ)

app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
OUTPUT_FOLDER = os.path.join(BASE_DIR, 'static', 'outputs')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

DB_USER = os.getenv('DB_USER')
DB_PASSWORD = os.getenv('DB_PASSWORD')
DB_HOST = os.getenv('DB_HOST')
DB_PORT = os.getenv('DB_PORT')
DB_NAME = os.getenv('DB_NAME')

app.config['SQLALCHEMY_DATABASE_URI'] = f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_recycle': 280, 'pool_pre_ping': True, 'pool_size': 5, 'max_overflow': 10}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

db = SQLAlchemy(app)

PERSON_NAMES = {0: 'persona'}
EPP_NAMES = {1: 'guante', 2: 'no_guante', 3: 'gafas', 4: 'no_gafas', 5: 'gorro', 6: 'no_gorro', 7: 'bata', 8: 'no_bata', 9: 'mascarilla', 10: 'no_mascarilla', 11: 'pantalón', 12: 'no_pantalón', 13: 'botas', 14: 'no_botas'}
VIOLATION_CLASSES = {'no_guante', 'no_gafas', 'no_gorro', 'no_bata', 'no_mascarilla', 'no_pantalón', 'no_botas'}
PERSON_COLOR = (255, 0, 0)
EPP_COLORS = {1: (0, 0, 200), 2: (0, 100, 200), 3: (0, 200, 0), 4: (0, 150, 150), 5: (200, 0, 200), 6: (150, 0, 150), 7: (200, 200, 0), 8: (100, 100, 0), 9: (200, 0, 100), 10: (150, 0, 80), 11: (0, 165, 255), 12: (0, 100, 200), 13: (128, 0, 128), 14: (80, 0, 80)}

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

model_person = None
model_epp = None

def load_models():
    global model_person, model_epp
    try:
        from ultralytics import YOLO
        p = os.path.join(BASE_DIR, 'models', 'yolo26m.pt')
        e = os.path.join(BASE_DIR, 'models', 'modeloepp_v1.pt')
        if os.path.exists(p): model_person = YOLO(p)
        if os.path.exists(e): model_epp = YOLO(e)
    except Exception:
        pass

def run_inference(img_array):
    if model_epp is None or model_person is None: return []
    dets = []
    results_person = model_person(img_array, conf=0.25, classes=[0], imgsz=640, verbose=False, half=True)
    if results_person:
        for box in results_person[0].boxes:
            x1, y1, x2, y2 = map(float, box.xyxy[0])
            dets.append({'class_name': 'persona', 'confidence': float(box.conf[0]), 'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'is_violation': False, 'model_used': 'yolo26m', 'class_id': 0})
    results_epp = model_epp(img_array, conf=0.1, imgsz=640, verbose=False, half=True)
    if results_epp:
        for box in results_epp[0].boxes:
            x1, y1, x2, y2 = map(float, box.xyxy[0])
            cls_id = int(box.cls[0])
            class_name = EPP_NAMES.get(cls_id, f'class_{cls_id}')
            dets.append({'class_name': class_name, 'confidence': float(box.conf[0]), 'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'is_violation': class_name in VIOLATION_CLASSES, 'model_used': 'modeloepp_v1', 'class_id': cls_id})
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

INDICES_CAMARA = [0, 1, 2, 3]
FORMATOS_CAM = ['MJPG', 'YUYV']
RESOLUCIONES_CAM = [(640, 480), (320, 240), (160, 120)]
camera = None
camera_active = False
last_frame = None
last_stats = {'total_persons': 0, 'violations': 0, 'detections': [], 'fps': 0}
last_stats_lock = threading.Lock()
_fps_counter = 0
_fps_ts = time.time()
_fps_current = 0

latest_annotated_frame = None
latest_stats_data = None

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
        last_stats['detections'] = dets
        last_stats['fps'] = _fps_current

def camera_worker():
    global latest_annotated_frame, latest_stats_data
    
    os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'timeout;2000000'
    print("[INFO] Iniciando hilo de captura UDP (udp://0.0.0.0:5000)...", flush=True)
    cap = cv2.VideoCapture("udp://0.0.0.0:5000?fifo_size=5000000&overrun_nonfatal=1", cv2.CAP_FFMPEG)
    
    import subprocess
    ffmpeg_cmd = [
        'ffmpeg', '-y', '-f', 'rawvideo', '-vcodec', 'rawvideo',
        '-pix_fmt', 'bgr24', '-s', '640x480', '-r', '20', '-i', '-',
        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-preset', 'ultrafast',
        '-tune', 'zerolatency',
        '-f', 'mpegts', 'udp://10.42.0.1:6000?pkt_size=1316'
    ]
    proc = None
    
    while True:
        if not cap.isOpened():
            print("[WARN] Stream UDP cerrado, reintentando...", flush=True)
            time.sleep(2)
            cap.open("udp://0.0.0.0:5000?fifo_size=5000000&overrun_nonfatal=1", cv2.CAP_FFMPEG)
            continue
            
        ret, frame = cap.read()
        if not ret or frame is None:
            time.sleep(0.01)
            continue
            
        print(f"[DEBUG] Frame recibido! Resolucion: {frame.shape}", flush=True)
        
        detections = run_inference(frame)
        frame_with_boxes = draw_boxes(frame, detections)
        
        persons = sum(1 for d in detections if d['class_name'] == 'persona')
        viols = len([d for d in detections if d['is_violation']])
        update_last_stats(detections, persons, viols)
        
        latest_annotated_frame = frame_with_boxes.copy()
        
        global last_frame
        last_frame = frame.copy()
        
        if proc is None or proc.poll() is not None:
            try:
                # Actualizar resolucion si es diferente
                h, w = frame.shape[:2]
                ffmpeg_cmd[9] = f'{w}x{h}'
                proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except: pass
            
        if proc is not None:
            try:
                proc.stdin.write(frame_with_boxes.tobytes())
            except:
                proc = None

worker_started = False
@app.before_request
def start_worker():
    global worker_started
    if not worker_started:
        worker_started = True
        worker_thread = threading.Thread(target=camera_worker, daemon=True)
        worker_thread.start()

def generate_frames():
    global latest_annotated_frame
    while True:
        if latest_annotated_frame is None:
            time.sleep(0.1)
            continue
            
        # Generar jpeg
        ret, jpeg = cv2.imencode('.jpg', latest_annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ret: 
            time.sleep(0.1)
            continue
            
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
        time.sleep(0.05)

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/stop_camera', methods=['POST'])
def stop_camera():
    global camera_active, camera
    camera_active = False
    if camera is not None: camera.release()
    return jsonify({'ok': True})

@app.route('/api/stats')
def stats():
    avg_conf = db.session.query(db.func.avg(Detection.confidence)).scalar() or 0
    return jsonify({'total_detections': Detection.query.count(), 'total_sessions': Session.query.count(), 'total_violations': Detection.query.filter_by(is_violation=True).count(), 'total_alerts': Alert.query.count(), 'unresolved_alerts': Alert.query.filter_by(resolved=False).count(), 'avg_confidence': round(float(avg_conf), 4)})

@app.route('/api/detections', methods=['GET'])
def detections_read():
    pagina = int(request.args.get('pagina', 1))
    limite = min(int(request.args.get('limite', 20)), 200)
    clase = request.args.get('clase', '')
    estado = request.args.get('estado', '')
    modelo = request.args.get('modelo', '')
    conf_min = float(request.args.get('conf_min', 0))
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
    d = request.get_json()
    try:
        rec = Detection(session_id=d.get('session_id'), model_used=d.get('model_used'), class_name=d.get('class_name'), confidence=d.get('confidence'), x1=d.get('x1', 0), y1=d.get('y1', 0), x2=d.get('x2', 0), y2=d.get('y2', 0), is_violation=bool(d.get('is_violation', False)), person_id=d.get('person_id'))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/detections/<int:rid>', methods=['PUT'])
def detection_update(rid):
    rec = Detection.query.get_or_404(rid)
    d = request.get_json()
    try:
        for field in ['model_used', 'class_name', 'confidence', 'x1', 'y1', 'x2', 'y2', 'is_violation', 'person_id']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/detections/<int:rid>', methods=['DELETE'])
def detection_delete(rid):
    rec = Detection.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/sessions', methods=['GET'])
def sessions_read():
    pagina = int(request.args.get('pagina', 1))
    limite = min(int(request.args.get('limite', 20)), 200)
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
    d = request.get_json()
    try:
        rec = Session(source=d.get('source'), image_path=d.get('image_path', ''), output_path=d.get('output_path', ''), duration_ms=d.get('duration_ms'), total_persons=d.get('total_persons', 0), total_epp_ok=d.get('total_epp_ok', 0))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/sessions/<int:rid>', methods=['PUT'])
def session_update(rid):
    rec = Session.query.get_or_404(rid)
    d = request.get_json()
    try:
        for field in ['source', 'image_path', 'output_path', 'duration_ms', 'total_persons', 'total_epp_ok']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/sessions/<int:rid>', methods=['DELETE'])
def session_delete(rid):
    rec = Session.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/alerts', methods=['GET'])
def alerts_read():
    pagina = int(request.args.get('pagina', 1))
    limite = min(int(request.args.get('limite', 20)), 200)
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
    d = request.get_json()
    try:
        rec = Alert(session_id=d.get('session_id'), alert_type=d.get('alert_type'), severity=d.get('severity', 'warn'), resolved=bool(d.get('resolved', False)), notes=d.get('notes', ''))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/alerts/<int:rid>', methods=['PUT'])
def alert_update(rid):
    rec = Alert.query.get_or_404(rid)
    d = request.get_json()
    try:
        for field in ['alert_type', 'severity', 'resolved', 'notes']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/alerts/<int:rid>', methods=['DELETE'])
def alert_delete(rid):
    rec = Alert.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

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
    d = request.get_json()
    try:
        rec = TrainingMetric(model_id=d.get('model_id', 1), epoch=d.get('epoch'), box_loss=d.get('box_loss'), cls_loss=d.get('cls_loss'), dfl_loss=d.get('dfl_loss'), precision=d.get('precision'), recall=d.get('recall'), map50=d.get('map50'), map50_95=d.get('map50_95'))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/metrics/<int:rid>', methods=['PUT'])
def metric_update(rid):
    rec = TrainingMetric.query.get_or_404(rid)
    d = request.get_json()
    try:
        for field in ['epoch', 'box_loss', 'cls_loss', 'dfl_loss', 'precision', 'recall', 'map50', 'map50_95']:
            if field in d: setattr(rec, field, d[field])
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/metrics/<int:rid>', methods=['DELETE'])
def metric_delete(rid):
    rec = TrainingMetric.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/models', methods=['GET'])
def models_read():
    rows = ModelConfig.query.all()
    return jsonify({'total': len(rows), 'data': [r.to_dict() for r in rows]})

@app.route('/api/models/<int:rid>', methods=['GET'])
def model_get(rid):
    return jsonify(ModelConfig.query.get_or_404(rid).to_dict())

@app.route('/api/models', methods=['POST'])
def model_create():
    d = request.get_json()
    try:
        rec = ModelConfig(name=d.get('name'), weights_path=d.get('weights_path', ''), conf_threshold=d.get('conf_threshold', 0.25), iou_threshold=d.get('iou_threshold', 0.45), img_size=d.get('img_size', 640))
        db.session.add(rec)
        db.session.commit()
        return jsonify({'ok': True, 'id': rec.id, 'data': rec.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/models/<int:rid>', methods=['PUT'])
def model_update(rid):
    rec = ModelConfig.query.get_or_404(rid)
    d = request.get_json()
    try:
        for field in ['name', 'weights_path', 'conf_threshold', 'iou_threshold', 'img_size']:
            if field in d: setattr(rec, field, d[field])
        rec.updated_at = datetime.utcnow()
        db.session.commit()
        return jsonify({'ok': True, 'data': rec.to_dict()})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/models/<int:rid>', methods=['DELETE'])
def model_delete(rid):
    rec = ModelConfig.query.get_or_404(rid)
    try:
        db.session.delete(rec)
        db.session.commit()
        return jsonify({'ok': True, 'deleted_id': rid})
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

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
    model_id = request.args.get('model_id', 1, type=int)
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

@app.route('/api/latest_stats')
def latest_stats():
    with last_stats_lock:
        return jsonify(last_stats)

@app.route('/api/save_current', methods=['POST'])
def save_current():
    global last_frame
    if last_frame is None: return jsonify({'error': 'No hay frame disponible'}), 400
    save_images = request.json.get('save_images', True) if request.is_json else True
    source = request.json.get('source', 'camara') if request.is_json else 'camara'
    frame_to_save = last_frame.copy()
    dets = run_inference(frame_to_save)
    img_out = draw_boxes(frame_to_save, dets)
    persons = sum(1 for d in dets if d['class_name'] == 'persona')
    viols = [d for d in dets if d['is_violation']]
    in_path_rel = None
    out_path_rel = None
    if save_images:
        ts = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        in_path = os.path.join(UPLOAD_FOLDER, f'in_{ts}.jpg')
        out_path = os.path.join(OUTPUT_FOLDER, f'out_{ts}.jpg')
        cv2.imwrite(in_path, frame_to_save)
        cv2.imwrite(out_path, img_out)
        in_path_rel = f'static/uploads/in_{ts}.jpg'
        out_path_rel = f'static/outputs/out_{ts}.jpg'
    ses = Session(source=source, image_path=in_path_rel, output_path=out_path_rel, duration_ms=0, total_persons=persons, total_epp_ok=max(0, persons - len(viols)))
    db.session.add(ses)
    db.session.flush()
    for d in dets:
        db.session.add(Detection(session_id=ses.id, model_used=d['model_used'], class_name=d['class_name'], confidence=d['confidence'], x1=d['x1'], y1=d['y1'], x2=d['x2'], y2=d['y2'], is_violation=d['is_violation']))
    for v in viols:
        db.session.add(Alert(session_id=ses.id, alert_type=v['class_name'], severity='danger'))
    db.session.commit()
    return jsonify({'session_id': ses.id, 'saved': True})

@app.route('/api/detect', methods=['POST'])
def detect():
    t0 = time.time()
    if 'image' not in request.files: return jsonify({'error': 'No imagen recibida'}), 400
    img = cv2.imdecode(np.frombuffer(request.files['image'].read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None: return jsonify({'error': 'Imagen inválida o corrupta'}), 400
    save_images = request.form.get('save_images', 'true').lower() != 'false'
    source = request.form.get('source', 'upload')
    if model_epp is None and model_person is None:
        return jsonify({'warning': 'Modelos no cargados — coloca los .pt en models/', 'models_loaded': False, 'detections': [], 'total_persons': 0, 'violations': 0, 'duration_ms': int((time.time() - t0) * 1000)}), 200
    dets = run_inference(img)
    img_out = draw_boxes(img, dets)
    dur = int((time.time() - t0) * 1000)
    persons = sum(1 for d in dets if d['class_name'] == 'persona')
    viols = [d for d in dets if d['is_violation']]
    in_path_rel = None
    out_path_rel = None
    if save_images:
        ts = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        in_path = os.path.join(UPLOAD_FOLDER, f'in_{ts}.jpg')
        out_path = os.path.join(OUTPUT_FOLDER, f'out_{ts}.jpg')
        cv2.imwrite(in_path, img)
        cv2.imwrite(out_path, img_out)
        in_path_rel = f'static/uploads/in_{ts}.jpg'
        out_path_rel = f'static/outputs/out_{ts}.jpg'
    else:
        tmp_path = os.path.join(OUTPUT_FOLDER, '_tmp_preview.jpg')
        cv2.imwrite(tmp_path, img_out)
        out_path = tmp_path
    ses = Session(source=source, image_path=in_path_rel, output_path=out_path_rel, duration_ms=dur, total_persons=persons, total_epp_ok=max(0, persons - len(viols)))
    db.session.add(ses)
    db.session.flush()
    for d in dets:
        db.session.add(Detection(session_id=ses.id, model_used=d['model_used'], class_name=d['class_name'], confidence=d['confidence'], x1=d['x1'], y1=d['y1'], x2=d['x2'], y2=d['y2'], is_violation=d['is_violation']))
    for v in viols:
        db.session.add(Alert(session_id=ses.id, alert_type=v['class_name'], severity='danger'))
    db.session.commit()
    with open(out_path, 'rb') as f: b64 = base64.b64encode(f.read()).decode()
    if not save_images and os.path.exists(out_path): os.remove(out_path)
    return jsonify({'session_id': ses.id, 'detections': dets, 'duration_ms': dur, 'total_persons': persons, 'violations': len(viols), 'saved_images': save_images, 'output_image': f'image/jpeg;base64,{b64}'})

ICAL_CALENDAR_URL = "https://calendar.google.com/calendar/ical/d9l81cft6ohj46sg8iqo0b2dco%40group.calendar.google.com/public/basic.ics"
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
        if match_cal_name:
            calendar_name = match_cal_name.group(1).strip()

        events = []
        current_event = {}
        mexico_tz = pytz.timezone('America/Mexico_City')
        
        for line in ical_data.split('\n'):
            line = line.strip()
            
            if line.startswith('BEGIN:VEVENT'):
                current_event = {
                    'start_time': '--:--',
                    'end_time': '--:--',
                    'calendar_name': calendar_name,
                    'summary': '',
                    'description': '',
                    'teacher': 'No asignado',
                    'career': 'No especificada',
                    'practice_name': '',
                    'location': ''
                }
                
            elif line.startswith('END:VEVENT'):
                if current_event.get('date'):
                    try:
                        dt_str = current_event['date']
                        if 'T' in dt_str:
                            event_date = datetime.strptime(dt_str.split('T')[0], '%Y%m%d').date()
                        else:
                            event_date = datetime.strptime(dt_str, '%Y%m%d').date()
                        
                        if start_date <= event_date <= end_date:
                            if not current_event.get('practice_name'):
                                current_event['practice_name'] = current_event.get('summary', 'Sin título')
                            events.append(current_event.copy())
                    except Exception as e:
                        print(f"[CALENDAR] Error fecha '{current_event.get('date', '')}': {e}")
                        if current_event.get('date'):
                            events.append(current_event.copy())

            elif line.startswith('SUMMARY:'):
                current_event['summary'] = line.split(':', 1)[1].strip()
                
            elif line.startswith('DTSTART;VALUE=DATE:'):
                val = line.split(':', 1)[1].strip()
                if len(val) >= 8:
                    current_event['date'] = val[:8]
                    current_event['start_time'] = '--:--'
                    current_event['end_time'] = '--:--'

            elif line.startswith('DTSTART:') and 'VALUE=DATE' not in line:
                try:
                    raw = line.split(':', 1)[1].strip()
                    if raw.endswith('Z'):
                        dt_part = raw.replace('Z', '').split('T')
                        current_event['date'] = dt_part[0]
                        if len(dt_part) > 1 and len(dt_part[1]) >= 4:
                            naive_dt = datetime.strptime(f"{dt_part[0]}T{dt_part[1][:6]}", '%Y%m%dT%H%M%S')
                            utc_dt = pytz.utc.localize(naive_dt)
                            mexico_dt = utc_dt.astimezone(mexico_tz)
                            current_event['start_time'] = mexico_dt.strftime('%H:%M')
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
                                    mexico_dt = utc_dt.astimezone(mexico_tz)
                                    current_event['start_time'] = mexico_dt.strftime('%H:%M')
                                else:
                                    current_event['start_time'] = f"{h:02d}:{m:02d}"
                except: pass

            elif line.startswith('DTEND:') and 'VALUE=DATE' not in line:
                try:
                    raw = line.split(':', 1)[1].strip()
                    if raw.endswith('Z'):
                        dt_part = raw.replace('Z', '').split('T')
                        if len(dt_part) > 1 and len(dt_part[1]) >= 4:
                            naive_dt = datetime.strptime(f"{dt_part[0]}T{dt_part[1][:6]}", '%Y%m%dT%H%M%S')
                            utc_dt = pytz.utc.localize(naive_dt)
                            mexico_dt = utc_dt.astimezone(mexico_tz)
                            current_event['end_time'] = mexico_dt.strftime('%H:%M')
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
                                    mexico_dt = utc_dt.astimezone(mexico_tz)
                                    current_event['end_time'] = mexico_dt.strftime('%H:%M')
                                else:
                                    current_event['end_time'] = f"{h:02d}:{m:02d}"
                except: pass

            elif line.startswith('LOCATION:'):
                current_event['location'] = line.split(':', 1)[1].strip()

            elif line.startswith('DESCRIPTION:'):
                desc = line.split(':', 1)[1]
                current_event['description'] = desc
                
                clean_desc = re.sub(r'<[^>]+>', ' ', desc).strip()
                clean_desc = re.sub(r'\s+', ' ', clean_desc)
                
                docente_match = re.search(r'Docente:\s*(.*?)(?:Carrera:|Práctica:|Nombre de la práctica:|Ubicación:|Enlace:|$)', clean_desc, re.IGNORECASE)
                if docente_match:
                    current_event['teacher'] = docente_match.group(1).strip()
                
                carrera_match = re.search(r'Carrera:\s*(.*?)(?:Docente:|Práctica:|Nombre de la práctica:|Ubicación:|Enlace:|$)', clean_desc, re.IGNORECASE)
                if carrera_match:
                    current_event['career'] = carrera_match.group(1).strip()

                practica_match = re.search(r'(?:Nombre de la práctica|Práctica):\s*(.*?)(?:Docente:|Carrera:|Ubicación:|Enlace:|$)', clean_desc, re.IGNORECASE)
                if practica_match:
                    current_event['practice_name'] = practica_match.group(1).strip()

        return events
    except Exception as e:
        print(f"[CALENDAR] Error fetching iCal: {e}")
        return []

@app.route('/api/calendar/week-data')
def calendar_week_data():
    year = request.args.get('year', type=int)
    week = request.args.get('week', type=int)
    if not year or not week:
        iso = datetime.now().isocalendar()
        year, week = iso[0], iso[1]
    
    first_day = datetime.strptime(f'{year}-W{week}-1', '%G-W%V-%u').date()
    last_day = first_day + timedelta(days=6)
    events = fetch_ical_events_by_range(ICAL_CALENDAR_URL, first_day, last_day)
    
    days_data = {}
    for i in range(7):
        curr = first_day + timedelta(days=i)
        ds = curr.strftime('%Y-%m-%d')
        days_data[ds] = {
            'date': curr.strftime('%d/%m/%Y'), 
            'day_name': curr.strftime('%A'), 
            'events': [{
                'summary': e.get('summary','Sin título'), 
                'teacher': e.get('teacher','Docente no asignado'),
                'career': e.get('career','Carrera no especificada'),
                'calendar_name': e.get('calendar_name','Laboratorio'),
                'practice_name': e.get('summary','Sin título'), 
                'start_time': e.get('start_time','--:--'),
                'end_time': e.get('end_time','--:--'), 
                'date': ds
            } for e in events if e.get('date') == curr.strftime('%Y%m%d')]
        }
    return jsonify({'success': True, 'days': days_data})

@app.route('/api/reports/week-summary')
def reports_week_summary():
    year = request.args.get('year', type=int)
    week = request.args.get('week', type=int)
    if not year or not week:
        iso  = datetime.now().isocalendar()
        year, week = iso[0], iso[1]
    first_day = datetime.strptime(f'{year}-W{week}-1', '%G-W%V-%u').date()
    last_day = first_day + timedelta(days=6)
    total_detections = db.session.query(func.count(Detection.id)).join(Session).filter(cast(Session.timestamp, Date)  >= first_day, cast(Session.timestamp, Date)  <= last_day).scalar() or 0
    total_violations = db.session.query(func.count(Detection.id)).join(Session).filter(cast(Session.timestamp, Date)  >= first_day, cast(Session.timestamp, Date)  <= last_day, Detection.is_violation == True).scalar() or 0
    total_alerts = db.session.query(func.count(Alert.id)).join(Session).filter(cast(Session.timestamp, Date)  >= first_day, cast(Session.timestamp, Date)  <= last_day).scalar() or 0
    compliance = {}
    categories = [('guante', 'no_guante', 'guantes'), ('gafas', 'no_gafas', 'gafas'), ('gorro', 'no_gorro', 'cofia'), ('bata', 'no_bata', 'bata')]
    for pos_class, neg_class, key in categories:
        pos_count = db.session.query(func.count(Detection.id)).join(Session).filter(cast(Session.timestamp, Date)  >= first_day, cast(Session.timestamp, Date)  <= last_day, Detection.class_name == pos_class, Detection.confidence  >= 0.3).scalar() or 0
        neg_count = db.session.query(func.count(Detection.id)).join(Session).filter(cast(Session.timestamp, Date)  >= first_day, cast(Session.timestamp, Date)  <= last_day, Detection.class_name == neg_class, Detection.confidence  >= 0.3).scalar() or 0
        total = pos_count + neg_count
        compliance[key] = round((pos_count / total) * 100, 2) if total  > 0 else 0
    return jsonify({'success': True, 'total_detections': total_detections, 'total_violations': total_violations, 'total_alerts': total_alerts, 'compliance': compliance})

@app.route('/api/reports/weekly')
def reports_weekly():
    try:
        year = request.args.get('year', type=int)
        week = request.args.get('week', type=int)
        if not year or not week:
            iso = datetime.now().isocalendar()
            year, week = iso[0], iso[1]
        
        first_day = datetime.strptime(f'{year}-W{week}-1', '%G-W%V-%u').date()
        last_day = first_day + timedelta(days=6)
        
        daily_data = db.session.query(
            cast(Session.timestamp, Date).label('day'),
            func.count(Detection.id).label('total'),
            func.sum(case((Detection.is_violation == True, 1), else_=0)).label('violations')
        ).join(Session).filter(
            cast(Session.timestamp, Date) >= first_day, 
            cast(Session.timestamp, Date) <= last_day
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
    except Exception as e:
        print(f"[ERROR WEEKLY CHART] {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/reports/event-detail')
def reports_event_detail():
    try:
        event_date = request.args.get('date')
        if not event_date: 
            return jsonify({'success': False, 'error': 'Fecha requerida'}), 400
        
        target_date = datetime.strptime(event_date, '%Y-%m-%d').date()
        target_dt_start = MEXICO_TZ.localize(datetime.combine(target_date, datetime.min.time()))
        target_dt_end = MEXICO_TZ.localize(datetime.combine(target_date, datetime.max.time()))
        
        sessions = db.session.query(Session).filter(
            Session.timestamp >= target_dt_start,
            Session.timestamp <= target_dt_end
        ).all()
        
        session_ids = [s.id for s in sessions]
        
        detections = db.session.query(Detection).filter(
            Detection.session_id.in_(session_ids)
        ).all()
        
        total = len(detections)
        viol = len([d for d in detections if d.is_violation])
        
        compliance = {}
        categories = [
            ('gorro', 'no_gorro', 'cofia'),
            ('gafas', 'no_gafas', 'gafas'),
            ('guante', 'no_guante', 'guantes'),
            ('bata', 'no_bata', 'bata')
        ]
        
        for pos_class, neg_class, key in categories:
            pos_count = len([d for d in detections if d.class_name == pos_class and d.confidence >= 0.3])
            neg_count = len([d for d in detections if d.class_name == neg_class and d.confidence >= 0.3])
            total_cat = pos_count + neg_count
            compliance[key] = round((pos_count / total_cat) * 100, 2) if total_cat > 0 else 0
        
        hourly_data = {}
        for d in detections:
            session = next((s for s in sessions if s.id == d.session_id), None)
            if session and session.timestamp:
                ts_mx = to_mexico_time(session.timestamp)
                hour = ts_mx.hour
                hour_key = f"{hour:02d}:00"
                if hour_key not in hourly_data:
                    hourly_data[hour_key] = {'hour': hour_key, 'detections': 0, 'violations': 0}
                hourly_data[hour_key]['detections'] += 1
                if d.is_violation:
                    hourly_data[hour_key]['violations'] += 1
        
        hourly_list = sorted(hourly_data.values(), key=lambda x: x['hour'])
        
        total_alerts = db.session.query(func.count(Alert.id)).filter(
            Alert.session_id.in_(session_ids)
        ).scalar() or 0
        
        return jsonify({
            'success': True,
            'event_stats': {
                'total_detections': total, 
                'violations': viol, 
                'correct_compliance': max(0, total - viol),
                'total_alerts': total_alerts,
                'compliance': compliance,
                'hourly_data': hourly_list
            }
        })
    except Exception as e:
        print(f"[ERROR EVENT DETAIL] {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    
@app.route('/api/reports/export', methods=['POST'])
def export_report():
    """
    Genera un reporte PDF profesional con gráficos, imágenes de evidencia y datos del calendario.
    Soporta type='event' (clase seleccionada) o type='week' (semana completa).
    """
    try:
        data = request.get_json()
        report_type = data.get('type', 'week')

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            topMargin=36,
            bottomMargin=36,
            leftMargin=36,
            rightMargin=36
        )
        elements = []
        styles = getSampleStyleSheet()

        title_style = styles['Title']
        title_style.fontSize = 18
        title_style.textColor = colors.HexColor('#1e293b')

        heading_style = styles['Heading2']
        heading_style.textColor = colors.HexColor('#334155')
        heading_style.fontSize = 14

        normal_style = styles['Normal']
        normal_style.fontSize = 10
        normal_style.fontName = 'Helvetica'

        mono_style = styles['Normal']
        mono_style.fontName = 'Courier'
        mono_style.fontSize = 9

        elements.append(Paragraph("Reporte de Cumplimiento EPP", title_style))
        elements.append(Spacer(1, 12))

        if report_type == 'event':
            practice = data.get('practice', 'Sin nombre')
            teacher = data.get('teacher', 'No asignado')
            career = data.get('career', 'No especificada')
            date_str = data.get('date', '')
            start = data.get('start_time', '--:--')
            end = data.get('end_time', '--:--')

            cal_info = [
                ['Práctica', practice],
                ['Fecha', date_str],
                ['Horario', f'{start} – {end}'],
                ['Docente', teacher],
                ['Carrera', career],
                ['Calendario / Lab', data.get('calendarName', 'Laboratorio')]
            ]
            cal_table = Table(cal_info, colWidths=[100, 200])
            cal_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e2e8f0')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
                ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 10),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')])
            ]))
            elements.append(Paragraph("Datos del Calendario", heading_style))
            elements.append(cal_table)
            elements.append(Spacer(1, 12))

            dt = datetime.strptime(date_str, '%Y-%m-%d').date()
            dt_start = MEXICO_TZ.localize(datetime.combine(dt, datetime.min.time()))
            dt_end = MEXICO_TZ.localize(datetime.combine(dt, datetime.max.time()))

            sessions = Session.query.filter(
                Session.timestamp >= dt_start,
                Session.timestamp <= dt_end
            ).all()
            session_ids = [s.id for s in sessions]

            detections = Detection.query.filter(Detection.session_id.in_(session_ids)).all()
            total_det = len(detections)
            total_viol = len([d for d in detections if d.is_violation])
            total_alerts = Alert.query.filter(Alert.session_id.in_(session_ids)).count()
            compliance_pct = round(((total_det - total_viol) / total_det * 100), 2) if total_det > 0 else 0.0

            categories = [
                ('gorro', 'no_gorro', 'cofia'),
                ('gafas', 'no_gafas', 'gafas'),
                ('guante', 'no_guante', 'guantes'),
                ('bata', 'no_bata', 'bata')
            ]
            cat_compliance = {}
            for pos, neg, key in categories:
                pos_cnt = len([d for d in detections if d.class_name == pos and d.confidence >= 0.3])
                neg_cnt = len([d for d in detections if d.class_name == neg and d.confidence >= 0.3])
                total_cat = pos_cnt + neg_cnt
                cat_compliance[key] = round((pos_cnt / total_cat * 100), 2) if total_cat > 0 else 0.0

            hourly_data = {}
            for d in detections:
                session = next((s for s in sessions if s.id == d.session_id), None)
                if session and session.timestamp:
                    ts_mx = to_mexico_time(session.timestamp)
                    hour = ts_mx.hour
                    hour_key = f"{hour:02d}:00"
                    if hour_key not in hourly_data:
                        hourly_data[hour_key] = {'hour': hour_key, 'detections': 0, 'violations': 0}
                    hourly_data[hour_key]['detections'] += 1
                    if d.is_violation:
                        hourly_data[hour_key]['violations'] += 1
            hourly_list = sorted(hourly_data.values(), key=lambda x: x['hour'])

            image_elements = []
            for s in sessions:
                if s.output_path and len(image_elements) < 4:
                    full_path = os.path.join(BASE_DIR, s.output_path)
                    if os.path.exists(full_path):
                        ts_str = to_mexico_time(s.timestamp).strftime('%H:%M:%S') if s.timestamp else ''
                        img = Image(full_path, width=150, height=100)
                        caption = Paragraph(f"Captura {ts_str}", normal_style)
                        image_elements.append(Table([[img], [caption]], colWidths=[150]))

        else:
            year = data.get('year')
            week = data.get('week')
            if not year or not week:
                iso = datetime.now().isocalendar()
                year, week = iso[0], iso[1]

            first_day = datetime.strptime(f'{year}-W{week}-1', '%G-W%V-%u').date()
            last_day = first_day + timedelta(days=6)

            elements.append(Paragraph(
                f"Semana {week} del {year} &nbsp;&nbsp; ({first_day.strftime('%d/%m/%Y')} – {last_day.strftime('%d/%m/%Y')})",
                normal_style
            ))
            elements.append(Spacer(1, 16))

            first_dt = MEXICO_TZ.localize(datetime.combine(first_day, datetime.min.time()))
            last_dt = MEXICO_TZ.localize(datetime.combine(last_day, datetime.max.time()))

            total_det = db.session.query(func.count(Detection.id)).join(Session).filter(
                Session.timestamp >= first_dt,
                Session.timestamp <= last_dt
            ).scalar() or 0

            total_viol = db.session.query(func.count(Detection.id)).join(Session).filter(
                Session.timestamp >= first_dt,
                Session.timestamp <= last_dt,
                Detection.is_violation == True
            ).scalar() or 0

            total_alerts = db.session.query(func.count(Alert.id)).join(Session).filter(
                Session.timestamp >= first_dt,
                Session.timestamp <= last_dt
            ).scalar() or 0

            compliance_pct = round(((total_det - total_viol) / total_det * 100), 2) if total_det > 0 else 0.0

            pos_counts, neg_counts = {}, {}
            cat_compliance = {}
            for pos, neg, key in [('gorro','no_gorro','cofia'),('gafas','no_gafas','gafas'),
                                   ('guante','no_guante','guantes'),('bata','no_bata','bata')]:
                pos_cnt = db.session.query(func.count(Detection.id)).join(Session).filter(
                    Session.timestamp >= first_dt,
                    Session.timestamp <= last_dt,
                    Detection.class_name == pos,
                    Detection.confidence >= 0.3
                ).scalar() or 0
                neg_cnt = db.session.query(func.count(Detection.id)).join(Session).filter(
                    Session.timestamp >= first_dt,
                    Session.timestamp <= last_dt,
                    Detection.class_name == neg,
                    Detection.confidence >= 0.3
                ).scalar() or 0
                total_cat = pos_cnt + neg_cnt
                cat_compliance[key] = round((pos_cnt / total_cat * 100), 2) if total_cat > 0 else 0.0

            image_elements = []
            sess = Session.query.filter(Session.timestamp >= first_dt, Session.timestamp <= last_dt).limit(1).first()
            if sess and sess.output_path:
                full_path = os.path.join(BASE_DIR, sess.output_path)
                if os.path.exists(full_path):
                    ts_str = to_mexico_time(sess.timestamp).strftime('%d/%m/%Y %H:%M') if sess.timestamp else ''
                    img = Image(full_path, width=200, height=120)
                    image_elements.append(Table([[img], [Paragraph(f"Muestra semanal: {ts_str}", normal_style)]], colWidths=[200]))

        general_data = [
            ['Detecciones totales', str(total_det)],
            ['Cumplimiento correcto', str(total_det - total_viol)],
            ['Violaciones', str(total_viol)],
            ['Alertas generadas', str(total_alerts)],
            ['Porcentaje de cumplimiento', f'{compliance_pct}%']
        ]
        elements.append(Paragraph("1. Resumen General", heading_style))
        table_general = Table(general_data, colWidths=[180, 100])
        table_general.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e2e8f0')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')])
        ]))
        elements.append(table_general)
        elements.append(Spacer(1, 16))

        elements.append(Paragraph("2. Cumplimiento por Categoría", heading_style))
        cat_table_data = [['Categoría', 'Cumplimiento (%)']]
        for label, key in [('Cofia', 'cofia'), ('Gafas', 'gafas'), ('Guantes', 'guantes'), ('Bata', 'bata')]:
            pct = cat_compliance.get(key, 0)
            cat_table_data.append([label, f'{pct}%'])
        cat_table = Table(cat_table_data, colWidths=[140, 140])
        cat_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e2e8f0')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (1, 0), (1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')])
        ]))
        elements.append(cat_table)

        try:
            fig, ax = plt.subplots(figsize=(5, 2.5))
            names = ['Cofia', 'Gafas', 'Guantes', 'Bata']
            values = [cat_compliance.get(k, 0) for k in ['cofia', 'gafas', 'guantes', 'bata']]
            colors_bar = ['#10b981' if v >= 80 else '#f59e0b' if v >= 60 else '#ef4444' for v in values]
            ax.barh(names, values, color=colors_bar)
            ax.set_xlim(0, 100)
            ax.set_xlabel('% Cumplimiento')
            for i, v in enumerate(values):
                ax.text(v + 1, i, f'{v}%', va='center')
            ax.xaxis.set_ticks_position('top')
            ax.invert_yaxis()
            plt.tight_layout()
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=100)
            plt.close()
            buf.seek(0)
            elements.append(Spacer(1, 6))
            elements.append(Image(buf, width=350, height=175))
        except Exception as e:
            print(f"[EXPORT] No se pudo generar gráfico de categorías: {e}")
            elements.append(Paragraph("(Gráfico no disponible)", normal_style))

        elements.append(Spacer(1, 12))

        if report_type == 'event' and hourly_list:
            elements.append(Paragraph("3. Distribución Horaria de Detecciones", heading_style))
            try:
                fig, ax = plt.subplots(figsize=(5, 2.5))
                hours = [h['hour'] for h in hourly_list]
                dets = [h['detections'] for h in hourly_list]
                viols = [h['violations'] for h in hourly_list]
                x = np.arange(len(hours))
                width = 0.35
                ax.bar(x - width/2, dets, width, label='Detecciones', color='#0096ff')
                ax.bar(x + width/2, viols, width, label='Violaciones', color='#ef4444')
                ax.set_xticks(x)
                ax.set_xticklabels(hours, rotation=45)
                ax.legend()
                ax.set_ylabel('Cantidad')
                plt.tight_layout()
                buf = io.BytesIO()
                plt.savefig(buf, format='png', dpi=100)
                plt.close()
                buf.seek(0)
                elements.append(Image(buf, width=400, height=200))
            except Exception as e:
                print(f"[EXPORT] No se pudo generar gráfico horario: {e}")
                elements.append(Paragraph("(Gráfico no disponible)", normal_style))
            elements.append(Spacer(1, 12))

        if image_elements:
            elements.append(Paragraph("4. Evidencia Visual", heading_style))
            for img_table in image_elements:
                elements.append(img_table)
                elements.append(Spacer(1, 6))

        elements.append(Paragraph("5. Detalle de Incidencias", heading_style))
        if report_type == 'event' and total_viol > 0 and session_ids:
            violations = Detection.query.filter(
                Detection.session_id.in_(session_ids),
                Detection.is_violation == True
            ).limit(10).all()
            if violations:
                inc_data = [['Clase', 'Confianza', 'ID Persona']]
                for v in violations:
                    inc_data.append([
                        v.class_name,
                        f"{v.confidence:.2f}",
                        str(v.person_id) if v.person_id else 'N/A'
                    ])
                inc_table = Table(inc_data, colWidths=[100, 80, 100])
                inc_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e2e8f0')),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 0), (-1, -1), 10),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')])
                ]))
                elements.append(inc_table)
            else:
                elements.append(Paragraph("No se encontraron violaciones detalladas.", normal_style))
        else:
            elements.append(Paragraph("Consulte el resumen general para el detalle de cumplimiento.", normal_style))

        elements.append(Spacer(1, 30))
        footer_text = f"Generado el {datetime.now(MEXICO_TZ).strftime('%d/%m/%Y %H:%M:%S')} - EPP Lab"
        elements.append(Paragraph(footer_text, styles['Normal']))

        doc.build(elements)
        buffer.seek(0)

        if report_type == 'event':
            safe_practice = re.sub(r'[^a-zA-Z0-9_\-]', '_', practice)[:30]
            filename = f"reporte_{safe_practice}_{date_str}.pdf"
        else:
            filename = f"reporte_semana{week}_{year}.pdf"

        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        print(f"[EXPORT ERROR] {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Error al generar el reporte'}), 500

@app.route('/api/reports/export/today', methods=['POST'])
def export_today_redirect():
    return redirect('/api/reports/export', code=307)

@app.route('/reportes')
def reportes_page():
    return render_template('ModuloReportes.html')

def seed_db():
    if ModelConfig.query.count() == 0:
        db.session.add_all([ModelConfig(name='yolo26m', weights_path='models/yolo26m.pt', conf_threshold=0.25, iou_threshold=0.45, img_size=640), ModelConfig(name='modeloepp_v1', weights_path='models/modeloepp_v1.pt', conf_threshold=0.35, iou_threshold=0.45, img_size=640)])
        db.session.flush()
    if TrainingMetric.query.count() == 0:
        epp_model = ModelConfig.query.filter_by(name='modeloepp_v1').first()
        if epp_model:
            datos = [(1, 1.863, 3.429, 1.480, 0.035, 0.166, 0.0003), (2, 1.558, 2.011, 1.214, 0.292, 0.311, 0.0006), (3, 1.490, 1.791, 1.219, 0.349, 0.175, 0.0009), (4, 1.424, 1.579, 1.190, 0.362, 0.182, 0.0009), (5, 1.423, 1.463, 1.176, 0.449, 0.259, 0.0008), (6, 1.366, 1.382, 1.154, 0.427, 0.454, 0.0008)]
            for ep, bl, cl, dl, pr, rc, mp in datos:
                db.session.add(TrainingMetric(model_id=epp_model.id, epoch=ep, box_loss=bl, cls_loss=cl, dfl_loss=dl, precision=pr, recall=rc, map50=mp))
    db.session.commit()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/database')
def database():
    return render_template('database.html')

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_db()
        load_models()
    app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=False)