"""Persistance SQLite : instantanés de pages et entrées RSS, alertes."""

import hashlib
import os
import sqlite3
import threading
import time


SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT DEFAULT '',
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    fetched_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snapshots_comp_url
    ON snapshots(competitor, url, fetched_at);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competitor TEXT NOT NULL,
    url TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT DEFAULT '',
    detected_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerts_detected ON alerts(detected_at);
"""


class Store:
    def __init__(self, db_path):
        os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
        # Thread-safe : le serveur web (multi-thread) et les scans
        # partagent cette instance.
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        with self._lock:
            self.conn.executescript(SCHEMA)

    def latest_hash(self, competitor, url):
        with self._lock:
            row = self.conn.execute(
                "SELECT content_hash FROM snapshots "
                "WHERE competitor=? AND url=? ORDER BY fetched_at DESC LIMIT 1",
                (competitor, url),
            ).fetchone()
            return row[0] if row else None

    def save_snapshot(self, competitor, url, title, content):
        h = hashlib.sha256(content.encode("utf-8")).hexdigest()
        with self._lock:
            self.conn.execute(
                "INSERT INTO snapshots (competitor, url, title, content, content_hash, fetched_at) "
                "VALUES (?,?,?,?,?,?)",
                (competitor, url, title, content, h, time.time()),
            )
            self.conn.commit()
        return h

    def save_alert(self, competitor, url, kind, detail=""):
        with self._lock:
            self.conn.execute(
                "INSERT INTO alerts (competitor, url, kind, detail, detected_at) "
                "VALUES (?,?,?,?,?)",
                (competitor, url, kind, detail, time.time()),
            )
            self.conn.commit()

    def recent_alerts(self, since):
        with self._lock:
            return self.conn.execute(
                "SELECT competitor, url, kind, detail, detected_at "
                "FROM alerts WHERE detected_at >= ? ORDER BY detected_at DESC",
                (since,),
            ).fetchall()

    def all_alerts(self):
        with self._lock:
            return self.conn.execute(
                "SELECT competitor, url, kind, detail, detected_at "
                "FROM alerts ORDER BY detected_at DESC"
            ).fetchall()

    def query(self, sql, params=()):
        """Requête libre protégée par le verrou (usage interface web)."""
        with self._lock:
            return self.conn.execute(sql, params).fetchall()
