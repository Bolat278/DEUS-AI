import sqlite3
import os
from datetime import datetime
from backend.config import DATABASE_PATH, CONFIDENCE_THRESHOLD, TARGET_CLASSES
from contextlib import closing

def get_db_connection():
    """Establish connection to SQLite database."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Create events and subscribers tables if they do not exist yet."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            event_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            confidence REAL NOT NULL,
            snapshot_path TEXT,
            status TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subscribers (
            chat_id TEXT PRIMARY KEY,
            username TEXT,
            latitude REAL,
            longitude REAL,
            updated_at TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_registrations (
            qr_id TEXT PRIMARY KEY,
            user_name TEXT,
            user_phone TEXT,
            ip_address TEXT,
            latitude REAL,
            longitude REAL,
            registration_time TEXT,
            is_active INTEGER DEFAULT 1
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS detection_reviews (
            event_id INTEGER PRIMARY KEY,
            event_type TEXT NOT NULL,
            confidence REAL NOT NULL,
            verdict TEXT NOT NULL CHECK(verdict IN ('correct', 'incorrect'))
        )
    """)
    conn.commit()
    conn.close()

def save_subscriber(chat_id: str, username: str, latitude: float, longitude: float):
    """Upsert a subscriber location record securely."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM subscribers WHERE chat_id = ?", (chat_id,))
    exists = cursor.fetchone()
    if exists:
        cursor.execute("""
            UPDATE subscribers SET username=?, latitude=?, longitude=?, updated_at=?
            WHERE chat_id=?
        """, (username, latitude, longitude, timestamp, chat_id))
    else:
        cursor.execute("""
            INSERT INTO subscribers (chat_id, username, latitude, longitude, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (chat_id, username, latitude, longitude, timestamp))
    conn.commit()
    conn.close()

def get_subscribers():
    """Retrieve all registered subscribers."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM subscribers")
    rows = cursor.fetchall()
    conn.close()
    
    subs = []
    for row in rows:
        subs.append({
            "chat_id": str(row["chat_id"]),
            "username": row["username"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "updated_at": row["updated_at"]
        })
    return subs

def log_event(event_type: str, severity: str, confidence: float, snapshot_path: str, status: str = "UNREAD") -> int:
    """Insert a new event log into the database."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO events (timestamp, event_type, severity, confidence, snapshot_path, status)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (timestamp, event_type, severity, confidence, snapshot_path, status))
    conn.commit()
    event_id = cursor.lastrowid
    conn.close()
    return event_id

def review_detection(event_id, verdict):
    with closing(get_db_connection()) as conn, conn:
        row = conn.execute("SELECT event_type, confidence FROM events WHERE id=?", (event_id,)).fetchone()
        if row is None or row["event_type"] not in {f"{label} Detected" for label in TARGET_CLASSES.values()}:
            return False
        conn.execute("""
            INSERT INTO detection_reviews VALUES (?, ?, ?, ?)
            ON CONFLICT(event_id) DO UPDATE SET verdict=excluded.verdict
        """, (event_id, row["event_type"], row["confidence"], verdict))
        return True


def learned_thresholds():
    # Raise a class cutoff only when it removes at least three more reviewed
    # mistakes than the weighted cost of losing confirmed detections.
    with closing(get_db_connection()) as conn:
        rows = conn.execute("""
            SELECT event_type, confidence,
                   SUM(CASE verdict WHEN 'incorrect' THEN 1 ELSE -2 END) AS gain
            FROM detection_reviews WHERE confidence >= ? AND confidence < ?
            GROUP BY event_type, confidence ORDER BY event_type, confidence
        """, (CONFIDENCE_THRESHOLD, min(1.0, CONFIDENCE_THRESHOLD + 0.15))).fetchall()
    thresholds = {}
    gains = {}
    best = {}
    for row in rows:
        kind = row["event_type"]
        gains[kind] = gains.get(kind, 0) + row["gain"]
        if gains[kind] > best.get(kind, 2):
            best[kind] = gains[kind]
            thresholds[kind] = min(CONFIDENCE_THRESHOLD + 0.15, row["confidence"] + 1e-9)
    return thresholds


def get_events(limit: int = 50):
    """Retrieve the most recent events."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""SELECT events.*, verdict FROM events LEFT JOIN detection_reviews
                      ON events.id=detection_reviews.event_id ORDER BY events.id DESC LIMIT ?""", (limit,))
    rows = cursor.fetchall()
    conn.close()
    
    events = []
    for row in rows:
        events.append({
            "id": row["id"],
            "timestamp": row["timestamp"],
            "event_type": row["event_type"],
            "severity": row["severity"],
            "confidence": round(row["confidence"], 2),
            "snapshot_path": row["snapshot_path"],
            "status": row["status"],
            "verdict": row["verdict"]
        })
    return events

def acknowledge_event(event_id: int):
    """Update event status to ACKNOWLEDGED."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE events SET status = 'ACKNOWLEDGED' WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()

def clear_all_events():
    """Clear database for demonstration resets."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM events")
    conn.commit()
    conn.close()

def delete_event(event_id: int) -> str:
    """Delete an event by ID and return its snapshot path if it exists."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT snapshot_path FROM events WHERE id = ?", (event_id,))
    row = cursor.fetchone()
    snapshot_path = row["snapshot_path"] if row else None
    cursor.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()
    return snapshot_path
