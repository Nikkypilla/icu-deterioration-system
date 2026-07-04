import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "icu_telemetry.db"))

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("PRAGMA journal_mode=WAL;")
    cursor = conn.cursor()
    
    # 1. Patients Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS patients (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        bed TEXT NOT NULL UNIQUE,
        risk_level TEXT NOT NULL DEFAULT 'GREEN',
        status TEXT NOT NULL DEFAULT 'Active'
    )
    """)
    
    # 2. Telemetry History Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS telemetry_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT NOT NULL,
        timestamp DATETIME NOT NULL,
        heart_rate REAL,
        spo2 REAL,
        respiratory_rate REAL,
        systolic_bp REAL,
        temperature REAL,
        gcs INTEGER,
        news2_score INTEGER NOT NULL,
        risk_level TEXT NOT NULL,
        FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
    )
    """)
    
    # 3. Active & Historical Alerts
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT NOT NULL,
        timestamp DATETIME NOT NULL,
        alert_type TEXT NOT NULL,
        severity TEXT NOT NULL,
        lead_time_snippet TEXT,
        is_acknowledged BOOLEAN NOT NULL DEFAULT 0,
        FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
    )
    """)
    
    # 4. Checklists Table (Bedside clinical protocols)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS checklists (
        patient_id TEXT NOT NULL,
        action_id TEXT NOT NULL,
        completed BOOLEAN NOT NULL DEFAULT 0,
        updated_at DATETIME NOT NULL,
        PRIMARY KEY (patient_id, action_id),
        FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
    )
    """)
    
    # Commit table creation
    conn.commit()
    
    # Seed Patient Data
    initial_patients = [
        ("bed_1", "Alex Mercer", "Bed 1"),
        ("bed_2", "Beatrice Vance", "Bed 2"),
        ("bed_3", "Charles Xavier", "Bed 3"),
        ("bed_4", "Diana Prince", "Bed 4"),
        ("bed_5", "Evan Wright", "Bed 5"),
        ("bed_6", "Fiona Gallagher", "Bed 6"),
        ("bed_7", "Gregory House", "Bed 7"),
        ("bed_8", "Helena Bertinelli", "Bed 8")
    ]
    
    for pid, name, bed in initial_patients:
        cursor.execute("SELECT id FROM patients WHERE id = ?", (pid,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO patients (id, name, bed, risk_level, status) VALUES (?, ?, ?, 'GREEN', 'Active')",
                (pid, name, bed)
            )
            
    conn.commit()
    conn.close()

def save_telemetry(patient_id, hr, spo2, rr, sbp, temp, gcs, news2_score, risk_level):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Update Patient Risk Level
    cursor.execute("UPDATE patients SET risk_level = ? WHERE id = ?", (risk_level, patient_id))
    
    # 2. Insert into history
    now = datetime.utcnow().isoformat()
    cursor.execute("""
    INSERT INTO telemetry_history (patient_id, timestamp, heart_rate, spo2, respiratory_rate, systolic_bp, temperature, gcs, news2_score, risk_level)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (patient_id, now, hr, spo2, rr, sbp, temp, gcs, news2_score, risk_level))
    
    conn.commit()
    conn.close()

def get_latest_patients_states():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Fetch all patients
    cursor.execute("SELECT * FROM patients ORDER BY bed")
    patients = [dict(row) for row in cursor.fetchall()]
    
    # Gather latest telemetry and active alerts for each
    for patient in patients:
        cursor.execute("""
        SELECT heart_rate, spo2, respiratory_rate, systolic_bp, temperature, gcs, news2_score, risk_level, timestamp
        FROM telemetry_history
        WHERE patient_id = ?
        ORDER BY timestamp DESC LIMIT 1
        """, (patient['id'],))
        
        telemetry = cursor.fetchone()
        if telemetry:
            patient['vitals'] = {
                'heart_rate': telemetry['heart_rate'],
                'spo2': telemetry['spo2'],
                'respiratory_rate': telemetry['respiratory_rate'],
                'systolic_bp': telemetry['systolic_bp'],
                'temperature': telemetry['temperature'],
                'gcs': telemetry['gcs'],
                'news2_score': telemetry['news2_score'],
                'timestamp': telemetry['timestamp']
            }
        else:
            patient['vitals'] = {
                'heart_rate': None,
                'spo2': None,
                'respiratory_rate': None,
                'systolic_bp': None,
                'temperature': None,
                'gcs': None,
                'news2_score': 0,
                'timestamp': None
            }
            
        # Get active (unacknowledged) alert
        cursor.execute("""
        SELECT id, alert_type, severity, lead_time_snippet, timestamp
        FROM alerts
        WHERE patient_id = ? AND is_acknowledged = 0
        ORDER BY timestamp DESC LIMIT 1
        """, (patient['id'],))
        alert = cursor.fetchone()
        patient['active_alert'] = dict(alert) if alert else None
        
        # Get checklist
        cursor.execute("SELECT action_id, completed FROM checklists WHERE patient_id = ?", (patient['id'],))
        checklist = {row['action_id']: bool(row['completed']) for row in cursor.fetchall()}
        patient['checklist'] = checklist

    conn.close()
    return patients

def get_patient_history(patient_id, limit=360):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT timestamp, heart_rate, spo2, respiratory_rate, systolic_bp, temperature, gcs, news2_score, risk_level
    FROM telemetry_history
    WHERE patient_id = ?
    ORDER BY timestamp DESC LIMIT ?
    """, (patient_id, limit))
    rows = cursor.fetchall()
    conn.close()
    
    # Reverse so it's in chronological order
    return [dict(row) for row in reversed(rows)]

def save_alert(patient_id, alert_type, severity, lead_time_snippet):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if there is an identical active (unacknowledged) alert already to avoid duplicate spamming
    cursor.execute("""
    SELECT id FROM alerts
    WHERE patient_id = ? AND alert_type = ? AND severity = ? AND is_acknowledged = 0
    """, (patient_id, alert_type, severity))
    
    existing = cursor.fetchone()
    alert_id = None
    if not existing:
        # Acknowledge any other active alerts for this patient to avoid conflicts/superseding
        cursor.execute("""
        UPDATE alerts SET is_acknowledged = 1
        WHERE patient_id = ? AND is_acknowledged = 0
        """, (patient_id,))
        
        now = datetime.utcnow().isoformat()
        cursor.execute("""
        INSERT INTO alerts (patient_id, timestamp, alert_type, severity, lead_time_snippet, is_acknowledged)
        VALUES (?, ?, ?, ?, ?, 0)
        """, (patient_id, now, alert_type, severity, lead_time_snippet))
        alert_id = cursor.lastrowid
        conn.commit()
    else:
        alert_id = existing['id']
        
    conn.close()
    return alert_id

def acknowledge_alert(alert_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE alerts SET is_acknowledged = 1 WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()

def toggle_checklist(patient_id, action_id, completed):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat()
    cursor.execute("""
    INSERT INTO checklists (patient_id, action_id, completed, updated_at)
    VALUES (?, ?, ?, ?)
    ON CONFLICT(patient_id, action_id) DO UPDATE SET
        completed = excluded.completed,
        updated_at = excluded.updated_at
    """, (patient_id, action_id, int(completed), now))
    conn.commit()
    conn.close()

def clear_patient_history(patient_id):
    """Utility to reset history if needed (e.g. for simulations)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM telemetry_history WHERE patient_id = ?", (patient_id,))
    cursor.execute("DELETE FROM alerts WHERE patient_id = ?", (patient_id,))
    cursor.execute("DELETE FROM checklists WHERE patient_id = ?", (patient_id,))
    conn.commit()
    conn.close()
