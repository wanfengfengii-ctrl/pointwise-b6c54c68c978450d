import json
from dataclasses import asdict, dataclass

from desk.receipts import AcceptReceipt
from desk.sealing import SealOutcome
from handoff.reconciliation import reconcile_shift
from museum import Problem, text, write


@dataclass(frozen=True)
class CloseResult:
    operation_id: str
    shift_id: str
    status: str
    book: dict | None = None
    receipt_id: str | None = None

    def data(self):
        return {key: value for key, value in asdict(self).items() if value is not None}


def lookup_close(store, operation_id):
    row = store.get_close(text(operation_id, 'operation_id'))
    if row is None:
        raise Problem('not_found', 'close operation is unknown')
    if row['result'] is not None:
        return json.loads(row['result'])
    return CloseResult(operation_id, row['shift_id'], 'waiting').data()


def collect_outcomes(roster, desk_client):
    outcomes = {}
    for assignment in roster.desks:
        desk_id = assignment.desk_id
        try:
            document = desk_client(desk_id).get_sealed_outcome(roster.shift_id)
        except Problem as error:
            if error.code in ('unavailable', 'not_found'):
                continue
            raise
        if not isinstance(document, dict) or document.get('complete') is not True:
            continue
        try:
            values = dict(document)
            values['receipts'] = tuple(AcceptReceipt(**row) for row in values['receipts'])
            outcomes[desk_id] = SealOutcome(**values)
        except (KeyError, TypeError, ValueError):
            continue
    return outcomes


def close_shift(store, shifts, routing, questions, desk_client, shift_id, operation_id, checkpoint=None):
    text(shift_id, 'shift_id')
    text(operation_id, 'operation_id')
    with write(store.db):
        previous = store.get_close(operation_id)
        if previous is not None:
            bound = store.reserve_close(operation_id, shift_id)
            if bound['result'] is not None:
                return json.loads(bound['result'])
        roster = shifts.get_roster(shift_id)
        store.reserve_close(operation_id, shift_id)

    outcomes = collect_outcomes(roster, desk_client)
    if len(outcomes) != len(roster.desks):
        return lookup_close(store, operation_id)
    if checkpoint is not None:
        checkpoint('before_freeze', operation_id)

    with write(store.db):
        current = lookup_close(store, operation_id)
        if current['status'] == 'closed':
            return current
        sent = routing.list_sent_for_shift(shift_id)
        try:
            entries = reconcile_shift(roster, sent, outcomes, questions)
        except Problem as error:
            if error.code == 'unavailable':
                return current
            raise
        next_shift = shifts.successor_of(shift_id)
        if next_shift is None and any(entry.assignment == 'next' for entry in entries):
            raise Problem('no_successor', 'a pending transfer needs a scheduled next shift')
        book = {
            'book_id': f'book:{operation_id}',
            'source_shift': shift_id,
            'next_shift': next_shift,
            'seals': [{'desk_id': outcome.desk_id, 'operation_id': outcome.operation_id,
                       'sequence': outcome.sequence} for outcome in outcomes.values()],
            'entries': [asdict(entry) for entry in entries],
        }
        result = CloseResult(operation_id, shift_id, 'closed', book, f'close:{operation_id}').data()
        store.freeze_book(result)
        routing.mark_shift_reconciled(shift_id)
        return result
