from museum import Problem, write


class DeskStore:
    def __init__(self, db, desk_id):
        self.db = db
        self.desk_id = desk_id

    def initialize(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS desk_identity (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                desk_id TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS desk_events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                shift_id TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('accept', 'seal'))
            );
            CREATE TABLE IF NOT EXISTS acceptances (
                operation_id TEXT PRIMARY KEY,
                shift_id TEXT NOT NULL,
                transfer_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                desk_id TEXT NOT NULL,
                sequence INTEGER NOT NULL UNIQUE REFERENCES desk_events(sequence),
                UNIQUE(shift_id, transfer_id)
            );
            CREATE INDEX IF NOT EXISTS desk_accept_scope ON acceptances(shift_id, sequence);
            CREATE TABLE IF NOT EXISTS seals (
                operation_id TEXT PRIMARY KEY,
                shift_id TEXT NOT NULL UNIQUE,
                desk_id TEXT NOT NULL,
                sequence INTEGER NOT NULL UNIQUE REFERENCES desk_events(sequence)
            );
        ''')
        with write(self.db):
            self.db.execute('INSERT INTO desk_identity VALUES (1, ?) ON CONFLICT(singleton) DO NOTHING',
                            (self.desk_id,))
            stored = self.db.execute('SELECT desk_id FROM desk_identity WHERE singleton = 1').fetchone()
            if stored['desk_id'] != self.desk_id:
                raise Problem('conflict', 'database belongs to a different desk')

    def append_event(self, shift_id, kind):
        cursor = self.db.execute('INSERT INTO desk_events(shift_id, kind) VALUES (?, ?)', (shift_id, kind))
        return cursor.lastrowid

    def get_acceptance(self, operation_id):
        row = self.db.execute('SELECT * FROM acceptances WHERE operation_id = ?', (operation_id,)).fetchone()
        return dict(row) if row else None

    def commit_acceptance(self, shift_id, transfer_id, question_id, operation_id):
        with write(self.db):
            previous = self.get_acceptance(operation_id)
            identity = shift_id, transfer_id, question_id, self.desk_id
            if previous is not None:
                if (previous['shift_id'], previous['transfer_id'], previous['question_id'],
                        previous['desk_id']) != identity:
                    raise Problem('conflict', 'accept operation has different parameters')
                return previous
            existing = self.db.execute('SELECT 1 FROM acceptances WHERE shift_id = ? AND transfer_id = ?',
                                       (shift_id, transfer_id)).fetchone()
            if existing:
                raise Problem('conflict', 'transfer already has a formal receipt')
            if self.read_seal(shift_id) is not None:
                raise Problem('sealed', 'desk is closed to first acceptance for this shift')
            sequence = self.append_event(shift_id, 'accept')
            self.db.execute('INSERT INTO acceptances VALUES (?, ?, ?, ?, ?, ?)',
                            (operation_id, *identity, sequence))
            return self.get_acceptance(operation_id)

    def list_acceptances(self, shift_id):
        rows = self.db.execute('SELECT * FROM acceptances WHERE shift_id = ? ORDER BY sequence', (shift_id,))
        return [dict(row) for row in rows]

    def read_seal(self, shift_id):
        row = self.db.execute('SELECT * FROM seals WHERE shift_id = ?', (shift_id,)).fetchone()
        return dict(row) if row else None

    def get_seal_operation(self, operation_id):
        row = self.db.execute('SELECT * FROM seals WHERE operation_id = ?', (operation_id,)).fetchone()
        return dict(row) if row else None

    def commit_seal(self, shift_id, operation_id):
        with write(self.db):
            previous = self.get_seal_operation(operation_id)
            if previous is not None:
                if previous['shift_id'] != shift_id:
                    raise Problem('conflict', 'seal operation has different parameters')
                return previous
            if self.read_seal(shift_id) is not None:
                raise Problem('conflict', 'desk already has a seal operation for this shift')
            sequence = self.append_event(shift_id, 'seal')
            self.db.execute('INSERT INTO seals VALUES (?, ?, ?, ?)',
                            (operation_id, shift_id, self.desk_id, sequence))
            return self.read_seal(shift_id)

    def read_accepts_through_seal(self, shift_id):
        seal = self.read_seal(shift_id)
        if seal is None:
            return None
        rows = self.db.execute('''
            SELECT * FROM acceptances WHERE shift_id = ? AND sequence < ? ORDER BY sequence
        ''', (shift_id, seal['sequence']))
        return seal, [dict(row) for row in rows]
