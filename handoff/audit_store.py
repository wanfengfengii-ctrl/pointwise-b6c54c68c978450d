import json
import sqlite3

from museum import Problem, pack


class AuditStore:
    """Persistent state for audited first acceptances, kept in the operations DB."""

    def __init__(self, db):
        self.db = db

    def initialize(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS audit_requests (
                operation_id TEXT PRIMARY KEY,
                shift_id TEXT NOT NULL UNIQUE,
                desk_id TEXT NOT NULL,
                transfer_id TEXT NOT NULL,
                stage TEXT NOT NULL CHECK (stage IN ('waiting', 'delivering', 'ready')),
                certificate TEXT
            );
        ''')

    def get(self, operation_id):
        row = self.db.execute('SELECT * FROM audit_requests WHERE operation_id = ?',
                              (operation_id,)).fetchone()
        return dict(row) if row else None

    def insert_waiting(self, operation_id, shift_id, desk_id, transfer_id):
        try:
            self.db.execute('''
                INSERT INTO audit_requests
                    (operation_id, shift_id, desk_id, transfer_id, stage, certificate)
                VALUES (?, ?, ?, ?, 'waiting', NULL)
            ''', (operation_id, shift_id, desk_id, transfer_id))
        except sqlite3.IntegrityError as error:
            raise Problem('conflict', 'the shift already has an audited acceptance operation') from error

    def mark_delivering(self, operation_id):
        self.db.execute("UPDATE audit_requests SET stage = 'delivering' WHERE operation_id = ?",
                        (operation_id,))

    def save_certificate(self, operation_id, certificate):
        self.db.execute('''
            UPDATE audit_requests
            SET stage = 'ready', certificate = ?
            WHERE operation_id = ?
        ''', (pack(certificate), operation_id))

    def get_certificate(self, operation_id):
        row = self.db.execute('SELECT certificate FROM audit_requests WHERE operation_id = ?',
                              (operation_id,)).fetchone()
        return json.loads(row['certificate']) if row is not None and row['certificate'] is not None else None

    def remove(self, operation_id):
        self.db.execute('DELETE FROM audit_requests WHERE operation_id = ?', (operation_id,))
