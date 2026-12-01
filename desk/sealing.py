from dataclasses import dataclass

from desk.receipts import AcceptReceipt
from museum import Problem, text
from shift.roster import require_member


@dataclass(frozen=True)
class SealOutcome:
    shift_id: str
    desk_id: str
    operation_id: str
    sequence: int
    complete: bool
    receipts: tuple[AcceptReceipt, ...]


def seal_desk(store, read_roster, shift_id, operation_id):
    text(shift_id, 'shift_id')
    text(operation_id, 'operation_id')
    previous = store.get_seal_operation(operation_id)
    if previous is not None:
        if previous['shift_id'] != shift_id:
            raise Problem('conflict', 'seal operation has different parameters')
        return previous
    require_member(read_roster(shift_id), store.desk_id)
    return store.commit_seal(shift_id, operation_id)


def read_sealed_outcome(store, shift_id):
    result = store.read_accepts_through_seal(text(shift_id, 'shift_id'))
    if result is None:
        return None
    seal, rows = result
    return SealOutcome(**seal, complete=True, receipts=tuple(AcceptReceipt(**row) for row in rows))
