-- ============================================================
--  EPP Lab — Estructura de base de datos MariaDB
--  Base de datos ya creada — solo ejecutar tablas
-- ============================================================

USE epp_db;

-- ── Tabla: configuración de modelos YOLO ─────────────────────
CREATE TABLE IF NOT EXISTS model_config (
    id             INT          NOT NULL AUTO_INCREMENT,
    name           VARCHAR(100) NOT NULL,
    weights_path   VARCHAR(255),
    conf_threshold FLOAT        DEFAULT 0.25,
    iou_threshold  FLOAT        DEFAULT 0.45,
    img_size       INT          DEFAULT 640,
    created_at     DATETIME     DEFAULT CURRENT_TIMESTAMP,
    updated_at     DATETIME     DEFAULT CURRENT_TIMESTAMP
                                ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_model_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Tabla: sesiones de detección ─────────────────────────────
CREATE TABLE IF NOT EXISTS sessions (
    id            INT          NOT NULL AUTO_INCREMENT,
    timestamp     DATETIME     DEFAULT CURRENT_TIMESTAMP,
    source        VARCHAR(50),
    image_path    VARCHAR(512),
    output_path   VARCHAR(512),
    duration_ms   INT,
    total_persons INT          DEFAULT 0,
    total_epp_ok  INT          DEFAULT 0,
    PRIMARY KEY (id),
    KEY idx_sessions_timestamp (timestamp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Tabla: detecciones individuales (bounding boxes) ─────────
CREATE TABLE IF NOT EXISTS detections (
    id           INT        NOT NULL AUTO_INCREMENT,
    session_id   INT,
    model_used   VARCHAR(100),
    class_name   VARCHAR(50),
    confidence   FLOAT,
    x1           FLOAT,
    y1           FLOAT,
    x2           FLOAT,
    y2           FLOAT,
    is_violation TINYINT(1) DEFAULT 0,
    person_id    INT,
    created_at   DATETIME   DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_det_session   (session_id),
    KEY idx_det_class     (class_name),
    KEY idx_det_violation (is_violation),
    CONSTRAINT fk_det_session FOREIGN KEY (session_id)
        REFERENCES sessions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Tabla: alertas de violación ───────────────────────────────
CREATE TABLE IF NOT EXISTS alerts (
    id         INT        NOT NULL AUTO_INCREMENT,
    session_id INT,
    alert_type VARCHAR(50),
    severity   VARCHAR(20),
    timestamp  DATETIME   DEFAULT CURRENT_TIMESTAMP,
    resolved   TINYINT(1) DEFAULT 0,
    notes      TEXT,
    PRIMARY KEY (id),
    KEY idx_alert_session   (session_id),
    KEY idx_alert_timestamp (timestamp),
    CONSTRAINT fk_alert_session FOREIGN KEY (session_id)
        REFERENCES sessions(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Tabla: métricas de entrenamiento ─────────────────────────
CREATE TABLE IF NOT EXISTS training_metrics (
    id          INT      NOT NULL AUTO_INCREMENT,
    model_id    INT,
    epoch       INT,
    box_loss    FLOAT,
    cls_loss    FLOAT,
    dfl_loss    FLOAT,
    `precision` FLOAT,
    recall      FLOAT,
    map50       FLOAT,
    map50_95    FLOAT,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_metrics_model (model_id),
    CONSTRAINT fk_metrics_model FOREIGN KEY (model_id)
        REFERENCES model_config(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ── Tabla: configuración del calendario de reportes ──────────
CREATE TABLE IF NOT EXISTS calendar_config (
    id         INT          NOT NULL AUTO_INCREMENT,
    url        VARCHAR(512) NOT NULL,
    updated_at DATETIME     DEFAULT CURRENT_TIMESTAMP
                            ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

SELECT 'Tablas creadas correctamente en epp_db' AS resultado;