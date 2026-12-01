import json

from museum import Problem, pack


class HandoffStore:
    def __init__(self, db):
        self.db = db

    def initialize(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS close_requests (
                operation_id TEXT PRIMARY KEY,
                shift_id TEXT NOT NULL UNIQUE REFERENCES openings(shift_id),
                book_id TEXT UNIQUE,
                result TEXT
            );
            CREATE TABLE IF NOT EXISTS eligibilities (
                book_id TEXT NOT NULL REFERENCES close_requests(book_id),
                transfer_id TEXT NOT NULL REFERENCES transfers(transfer_id),
                source_shift TEXT NOT NULL,
                next_shift TEXT NOT NULL REFERENCES schedule(shift_id),
                question_id TEXT NOT NULL,
                consumed_by TEXT UNIQUE REFERENCES continuations(operation_id),
                PRIMARY KEY (book_id, transfer_id),
                FOREIGN KEY (source_shift, question_id) REFERENCES questions(shift_id, question_id)
            );
            CREATE TABLE IF NOT EXISTS continuations (
                operation_id TEXT PRIMARY KEY,
                book_id TEXT NOT NULL,
                transfer_id TEXT NOT NULL,
                receipt TEXT NOT NULL,
                UNIQUE (book_id, transfer_id),
                FOREIGN KEY (book_id, transfer_id) REFERENCES eligibilities(book_id, transfer_id)
            );
        ''')

    def get_close(self, operation_id):
        row = self.db.execute('SELECT * FROM close_requests WHERE operation_id = ?', (operation_id,)).fetchone()
        return dict(row) if row else None

    def reserve_close(self, operation_id, shift_id):
        previous = self.get_close(operation_id)
        if previous is not None:
            if previous['shift_id'] != shift_id:
                raise Problem('conflict', 'close operation already belongs to another shift')
            return previous
        if self.db.execute('SELECT 1 FROM close_requests WHERE shift_id = ?', (shift_id,)).fetchone():
            raise Problem('conflict', 'shift already has a close operation')
        self.db.execute('INSERT INTO close_requests(operation_id, shift_id) VALUES (?, ?)',
                        (operation_id, shift_id))
        return self.get_close(operation_id)

    def freeze_book(self, result):
        operation_id = result['operation_id']
        book = result['book']
        self.db.execute('UPDATE close_requests SET book_id = ?, result = ? WHERE operation_id = ?',
                        (book['book_id'], pack(result), operation_id))
        self.db.executemany('''
            INSERT INTO eligibilities (book_id, transfer_id, source_shift, next_shift, question_id)
            VALUES (?, ?, ?, ?, ?)
        ''', [(book['book_id'], entry['transfer_id'], book['source_shift'], book['next_shift'],
               entry['question_id']) for entry in book['entries'] if entry['assignment'] == 'next'])

    def get_eligibility(self, book_id, transfer_id):
        row = self.db.execute('SELECT * FROM eligibilities WHERE book_id = ? AND transfer_id = ?',
                              (book_id, transfer_id)).fetchone()
        return dict(row) if row else None

    def get_continuation(self, operation_id):
        row = self.db.execute('SELECT receipt FROM continuations WHERE operation_id = ?',
                              (operation_id,)).fetchone()
        return json.loads(row['receipt']) if row else None

    def consume_eligibility(self, receipt):
        book_id, transfer_id = receipt['book_id'], receipt['transfer_id']
        operation_id = receipt['operation_id']
        current = self.get_eligibility(book_id, transfer_id)
        if current is None or current['consumed_by'] is not None:
            raise Problem('not_eligible', 'transfer has no unused eligibility in this book')
        self.db.execute('INSERT INTO continuations VALUES (?, ?, ?, ?)',
                        (operation_id, book_id, transfer_id, pack(receipt)))
        self.db.execute('UPDATE eligibilities SET consumed_by = ? WHERE book_id = ? AND transfer_id = ?',
                        (operation_id, book_id, transfer_id))
        return receipt
