import json
from dataclasses import asdict, dataclass

from museum import Problem, text, write
from shift.roster import build_roster


@dataclass(frozen=True)
class OpeningReceipt:
    receipt_id: str
    roster: dict


def open_shift(store, shift_id, desks=None, position=None):
    text(shift_id, 'shift_id')
    with write(store.db):
        slot = store.get_slot(shift_id)
        if slot is None:
            if position is None:
                raise Problem('not_found', 'shift has no scheduled position')
            roster = build_roster(shift_id, position, desks)
            store.fill_missing_seeds((roster,))
        else:
            expected_position = slot['position']
            if position is not None and (type(position) is not int or position != expected_position):
                raise Problem('conflict', 'shift position is fixed')
            coverage = json.loads(slot['defaults']) if desks is None else desks
            roster = build_roster(shift_id, expected_position, coverage)
        receipt = OpeningReceipt(f'open:{shift_id}', roster.data())
        return store.save_opening(asdict(receipt))
