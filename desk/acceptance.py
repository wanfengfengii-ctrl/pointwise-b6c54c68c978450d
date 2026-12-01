from dataclasses import asdict

from desk.receipts import AcceptReceipt, get_accept_receipt
from museum import Problem, text
from routing.store import SentTransfer


def accept_transfer(store, read_send, shift_id, transfer_id, operation_id):
    text(shift_id, 'shift_id')
    text(transfer_id, 'transfer_id')
    previous = get_accept_receipt(store, operation_id)
    if previous is not None:
        if (previous.shift_id, previous.transfer_id, previous.desk_id) != (shift_id, transfer_id, store.desk_id):
            raise Problem('conflict', 'accept operation has different parameters')
        return previous
    sent = SentTransfer(**read_send(shift_id, transfer_id))
    if (sent.shift_id, sent.transfer_id, sent.destination_desk) != (shift_id, transfer_id, store.desk_id):
        raise Problem('conflict', 'request is not for the formal destination desk')
    row = store.commit_acceptance(shift_id, transfer_id, sent.question_id, operation_id)
    return AcceptReceipt(**row)
