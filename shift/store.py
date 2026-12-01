import json
import sqlite3

from museum import Problem, pack
from shift.roster import build_roster


class ShiftStore:
    def __init__(self, db):
        self.db = db

    def initialize(self):
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS schedule (
                shift_id TEXT PRIMARY KEY,
                position INTEGER NOT NULL UNIQUE,
                defaults TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS openings (
                shift_id TEXT PRIMARY KEY REFERENCES schedule(shift_id),
                receipt TEXT NOT NULL
            );
        ''')

    def get_slot(self, shift_id):
        return self.db.execute('SELECT position, defaults FROM schedule WHERE shift_id = ?',
                               (shift_id,)).fetchone()

    def fill_missing_seeds(self, rosters):
        inserted = []
        for roster in rosters:
            try:
                cursor = self.db.execute('''
                    INSERT INTO schedule VALUES (?, ?, ?)
                    ON CONFLICT(shift_id) DO NOTHING
                ''', (roster.shift_id, roster.position, pack(roster.data()['desks'])))
            except sqlite3.IntegrityError as error:
                raise Problem('conflict', 'shift position is already in use') from error
            if cursor.rowcount:
                inserted.append(roster.shift_id)
        return inserted

    def get_roster(self, shift_id):
        row = self.db.execute('SELECT receipt FROM openings WHERE shift_id = ?',
                              (shift_id,)).fetchone()
        if row is None:
            raise Problem('not_found', 'shift has no frozen roster')
        return build_roster(**json.loads(row['receipt'])['roster'])

    def save_opening(self, receipt):
        shift_id = receipt['roster']['shift_id']
        row = self.db.execute('SELECT receipt FROM openings WHERE shift_id = ?',
                              (shift_id,)).fetchone()
        if row is not None:
            previous = json.loads(row['receipt'])
            if previous != receipt:
                raise Problem('conflict', 'shift roster is already frozen')
            return previous
        self.db.execute('INSERT INTO openings VALUES (?, ?)', (shift_id, pack(receipt)))
        return receipt

    def successor_of(self, shift_id):
        row = self.db.execute('''
            SELECT shift_id FROM schedule
            WHERE position > (SELECT position FROM schedule WHERE shift_id = ?)
            ORDER BY position LIMIT 1
        ''', (shift_id,)).fetchone()
        return row['shift_id'] if row else None
