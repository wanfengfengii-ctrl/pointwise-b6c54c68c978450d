from dataclasses import dataclass

from desk.http import DeskHttpClient
from museum import Problem, text, write


@dataclass(frozen=True)
class DeliveryOutcome:
    transfer_id: str
    receipt: dict


def deliver_transfer(routing, client: DeskHttpClient, shift_id, desk_id, transfer_id,
                     operation_id, checkpoint=None):
    text(shift_id, 'shift_id')
    text(desk_id, 'desk_id')
    text(transfer_id, 'transfer_id')
    text(operation_id, 'operation_id')
    sent = routing.get_transfer(transfer_id)
    if sent is None or sent.shift_id != shift_id:
        raise Problem('not_found', 'formal send is unknown for this shift')
    if sent.destination_desk != desk_id:
        raise Problem('conflict', 'request is not for the destination desk')
    if checkpoint is not None:
        checkpoint('before_delivery', transfer_id)
    with write(routing.db):
        routing.record_delivery_progress(transfer_id)
    receipt = client.accept(shift_id, transfer_id, operation_id)
    if checkpoint is not None:
        checkpoint('before_ack', transfer_id)
    with write(routing.db):
        routing.record_delivery_progress(transfer_id, receipt)
    return DeliveryOutcome(transfer_id, receipt)
