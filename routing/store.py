import json
from dataclasses import dataclass

from museum import Problem, pack


@dataclass(frozen=True)
class SentTransfer:
    sequence: int
    transfer_id: str
    shift_id: str
    question_id: str
    source_desk: str
    destination_desk: str
    receipt_id: str


class RoutingStore:
    def __init__(self, db):
        self.db = db

    def initialize(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS transfers (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                transfer_id TEXT NOT NULL UNIQUE,
                shift_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                source_desk TEXT NOT NULL,
                destination_desk TEXT NOT NULL,
                receipt_id TEXT NOT NULL UNIQUE,
                FOREIGN KEY (shift_id, question_id) REFERENCES questions(shift_id, question_id)
            );
            CREATE INDEX IF NOT EXISTS transfer_scope ON transfers(shift_id, sequence);
            CREATE TABLE IF NOT EXISTS transport (
                transfer_id TEXT PRIMARY KEY REFERENCES transfers(transfer_id),
                stage INTEGER NOT NULL CHECK (stage IN (1, 2)),
                ack TEXT
            );
            CREATE TABLE IF NOT EXISTS reconciled_shifts (
                shift_id TEXT PRIMARY KEY REFERENCES openings(shift_id)
            );
            CREATE TABLE IF NOT EXISTS local_recommendations (
                shift_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                desk_id TEXT NOT NULL,
                PRIMARY KEY (shift_id, question_id),
                FOREIGN KEY (shift_id, question_id) REFERENCES questions(shift_id, question_id)
            );
        ''')

    def get_transfer(self, transfer_id):
        row = self.db.execute('SELECT * FROM transfers WHERE transfer_id = ?', (transfer_id,)).fetchone()
        return SentTransfer(**dict(row)) if row else None

    def commit_transfer(self, transfer_id, shift_id, question_id, source_desk, destination_desk):
        previous = self.get_transfer(transfer_id)
        if previous is not None:
            if (previous.shift_id, previous.question_id, previous.source_desk, previous.destination_desk) != (
                    shift_id, question_id, source_desk, destination_desk):
                raise Problem('conflict', 'transfer ID has different send parameters')
            return previous
        if self.db.execute('SELECT 1 FROM reconciled_shifts WHERE shift_id = ?', (shift_id,)).fetchone():
            raise Problem('conflict', 'formal send range is closed')
        self.db.execute('''
            INSERT INTO transfers (transfer_id, shift_id, question_id, source_desk, destination_desk, receipt_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (transfer_id, shift_id, question_id, source_desk, destination_desk, f'send:{transfer_id}'))
        return self.get_transfer(transfer_id)

    def list_sent_for_shift(self, shift_id):
        rows = self.db.execute('SELECT * FROM transfers WHERE shift_id = ? ORDER BY sequence', (shift_id,))
        return [SentTransfer(**dict(row)) for row in rows]

    def record_delivery_progress(self, transfer_id, receipt=None):
        stage = 1 if receipt is None else 2
        self.db.execute('''
            INSERT INTO transport VALUES (?, ?, ?)
            ON CONFLICT(transfer_id) DO UPDATE SET stage = excluded.stage, ack = excluded.ack
            WHERE transport.stage < excluded.stage
        ''', (transfer_id, stage, pack(receipt) if receipt is not None else None))

    def delivery_progress(self, transfer_id):
        row = self.db.execute('SELECT stage, ack FROM transport WHERE transfer_id = ?', (transfer_id,)).fetchone()
        if row is None:
            return {'transfer_id': transfer_id, 'stage': 'sent'}
        if row['stage'] == 1:
            return {'transfer_id': transfer_id, 'stage': 'started'}
        return {'transfer_id': transfer_id, 'stage': 'acknowledged', 'receipt': json.loads(row['ack'])}

    def mark_shift_reconciled(self, shift_id):
        self.db.execute('INSERT INTO reconciled_shifts VALUES (?)', (shift_id,))

    def remember_local(self, shift_id, question_id, desk_id):
        self.db.execute('''
            INSERT INTO local_recommendations VALUES (?, ?, ?)
            ON CONFLICT(shift_id, question_id) DO NOTHING
        ''', (shift_id, question_id, desk_id))

    def has_local_basis(self, shift_id, question_id, desk_id):
        return self.db.execute('''
            SELECT 1 FROM local_recommendations
            WHERE shift_id = ? AND question_id = ? AND desk_id = ?
              AND NOT EXISTS (SELECT 1 FROM transfers WHERE shift_id = ? AND question_id = ?)
        ''', (shift_id, question_id, desk_id, shift_id, question_id)).fetchone() is not None
