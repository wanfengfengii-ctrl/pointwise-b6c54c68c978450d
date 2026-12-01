from dataclasses import asdict, dataclass

from desk.receipts import match_accept_receipt
from museum import Problem
from question.original import resolve_original_reference


@dataclass(frozen=True)
class ReconciledTransfer:
    transfer_id: str
    question_id: str
    source_desk: str
    destination_desk: str
    send_sequence: int
    assignment: str
    original: dict
    accept_receipt: dict | None


def reconcile_shift(roster, sent, outcomes, questions):
    expected_desks = {desk.desk_id for desk in roster.desks}
    if set(outcomes) != expected_desks:
        raise Problem('unavailable', 'both formal desk outcomes are required')
    sent_by_id = {transfer.transfer_id: transfer for transfer in sent}
    accepted = {}
    for desk_id, outcome in outcomes.items():
        if (outcome.complete is not True or outcome.shift_id != roster.shift_id
                or outcome.desk_id != desk_id or type(outcome.sequence) is not int
                or outcome.sequence <= 0):
            raise Problem('unavailable', 'invalid formal desk boundary')
        local_sequences = set()
        for receipt in outcome.receipts:
            transfer = sent_by_id.get(receipt.transfer_id)
            if (transfer is None or desk_id != transfer.destination_desk
                    or receipt.transfer_id in accepted
                    or not match_accept_receipt(receipt, roster.shift_id, transfer.question_id, desk_id)
                    or type(receipt.sequence) is not int
                    or not 0 < receipt.sequence < outcome.sequence
                    or receipt.sequence in local_sequences):
                raise Problem('unavailable', 'desk receipt does not match the sealed send scope')
            local_sequences.add(receipt.sequence)
            accepted[receipt.transfer_id] = asdict(receipt)

    result = []
    for transfer in sent:
        original = resolve_original_reference(questions, roster.shift_id, transfer.question_id,
                                               transfer.source_desk)
        receipt = accepted.get(transfer.transfer_id)
        result.append(ReconciledTransfer(
            transfer.transfer_id, transfer.question_id, transfer.source_desk, transfer.destination_desk,
            transfer.sequence, 'original' if receipt is not None else 'next', original, receipt,
        ))
    return result
