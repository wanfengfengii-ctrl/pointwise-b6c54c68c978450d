from dataclasses import dataclass

from museum import text


@dataclass(frozen=True)
class AcceptReceipt:
    operation_id: str
    shift_id: str
    transfer_id: str
    question_id: str
    desk_id: str
    sequence: int


def get_accept_receipt(store, operation_id):
    row = store.get_acceptance(text(operation_id, 'operation_id'))
    return AcceptReceipt(**row) if row is not None else None


def match_accept_receipt(receipt, shift_id, question_id, desk_id):
    return receipt is not None and (receipt.shift_id, receipt.question_id, receipt.desk_id) == (
        shift_id, question_id, desk_id)


def list_desk_receipts(store, shift_id):
    return [AcceptReceipt(**row) for row in store.list_acceptances(shift_id)]
