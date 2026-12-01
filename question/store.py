import json

from museum import Problem, pack


class QuestionStore:
    def __init__(self, db):
        self.db = db

    def initialize(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS questions (
                shift_id TEXT NOT NULL REFERENCES openings(shift_id),
                question_id TEXT NOT NULL,
                origin_desk TEXT NOT NULL,
                original_text TEXT NOT NULL,
                exhibit TEXT NOT NULL,
                PRIMARY KEY (shift_id, question_id)
            );
            CREATE TABLE IF NOT EXISTS answers (
                operation_id TEXT PRIMARY KEY,
                shift_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                request TEXT NOT NULL,
                receipt TEXT NOT NULL,
                UNIQUE (shift_id, question_id),
                FOREIGN KEY (shift_id, question_id) REFERENCES questions(shift_id, question_id)
            );
        ''')

    def get_original(self, shift_id, question_id):
        row = self.db.execute('SELECT * FROM questions WHERE shift_id = ? AND question_id = ?',
                              (shift_id, question_id)).fetchone()
        return dict(row) if row else None

    def save_original(self, original):
        db_key = original['shift_id'], original['question_id']
        previous = self.get_original(*db_key)
        if previous is not None:
            if previous != original:
                raise Problem('conflict', 'question identity has different original details')
            return previous
        self.db.execute('''
            INSERT INTO questions (shift_id, question_id, origin_desk, original_text, exhibit)
            VALUES (:shift_id, :question_id, :origin_desk, :original_text, :exhibit)
        ''', original)
        return original

    def get_answer(self, shift_id, question_id):
        row = self.db.execute('SELECT receipt FROM answers WHERE shift_id = ? AND question_id = ?',
                              (shift_id, question_id)).fetchone()
        return json.loads(row['receipt']) if row else None

    def replay_answer(self, operation_id, request):
        row = self.db.execute('SELECT request, receipt FROM answers WHERE operation_id = ?',
                              (operation_id,)).fetchone()
        if row is None:
            return None
        if row['request'] != pack(request):
            raise Problem('conflict', 'answer operation has different parameters')
        return json.loads(row['receipt'])

    def save_answer(self, request, receipt):
        operation_id = receipt['operation_id']
        shift_id, question_id = request['shift_id'], request['question_id']
        previous = self.replay_answer(operation_id, request)
        if previous is not None:
            return previous
        if self.get_answer(shift_id, question_id) is not None:
            raise Problem('conflict', 'question is already answered')
        self.db.execute('INSERT INTO answers VALUES (?, ?, ?, ?, ?)',
                        (operation_id, shift_id, question_id, pack(request), pack(receipt)))
        return receipt

    def list_answered(self, shift_id):
        rows = self.db.execute('SELECT question_id FROM answers WHERE shift_id = ?', (shift_id,))
        return {row['question_id'] for row in rows}
