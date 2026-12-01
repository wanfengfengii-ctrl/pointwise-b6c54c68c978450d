from dataclasses import dataclass

from desk.receipts import AcceptReceipt
from museum import Problem


@dataclass(frozen=True)
class DeskLoad:
    desk_id: str
    open_questions: int


def count_open_questions(store, shift_id, desks, read_receipts):
    accepted = {}
    for desk_id in desks:
        document = read_receipts(shift_id, desk_id)
        if (not isinstance(document, dict) or document.get('shift_id') != shift_id
                or document.get('desk_id') != desk_id or not isinstance(document.get('receipts'), list)):
            raise Problem('unavailable', 'desk receipt view is incomplete')
        try:
            receipts = [AcceptReceipt(**row) for row in document['receipts']]
        except (TypeError, ValueError) as error:
            raise Problem('unavailable', 'desk receipt view is invalid') from error
        if any(row.shift_id != shift_id or row.desk_id != desk_id for row in receipts):
            raise Problem('unavailable', 'desk receipt view has a different identity')
        accepted[desk_id] = {row.question_id for row in receipts}
    answered = store.list_answered(shift_id)
    return tuple(DeskLoad(desk_id, len(accepted[desk_id] - answered)) for desk_id in desks)
