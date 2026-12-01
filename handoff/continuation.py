from dataclasses import asdict, dataclass

from museum import Problem, text, write
from question.original import resolve_original_reference


@dataclass(frozen=True)
class ContinuationReceipt:
    operation_id: str
    book_id: str
    next_shift: str
    source_shift: str
    transfer_id: str
    question_id: str


def get_continuation_receipt(store, operation_id):
    row = store.get_continuation(text(operation_id, 'operation_id'))
    if row is None:
        raise Problem('not_found', 'formal continuation receipt is unknown')
    return ContinuationReceipt(**row)


def continue_transfer(store, questions, book_id, next_shift, transfer_id, operation_id):
    text(book_id, 'book_id')
    text(next_shift, 'next_shift')
    text(transfer_id, 'transfer_id')
    text(operation_id, 'operation_id')
    with write(store.db):
        previous = store.get_continuation(operation_id)
        if previous is not None:
            if (previous['book_id'], previous['next_shift'], previous['transfer_id']) != (
                    book_id, next_shift, transfer_id):
                raise Problem('conflict', 'continuation operation has different parameters')
            return previous
        eligible = store.get_eligibility(book_id, transfer_id)
        if eligible is None or eligible['next_shift'] != next_shift or eligible['consumed_by'] is not None:
            raise Problem('not_eligible', 'transfer is not available for that next shift')
        original = resolve_original_reference(questions, eligible['source_shift'], eligible['question_id'])
        receipt = ContinuationReceipt(operation_id, book_id, next_shift, original['shift_id'],
                                      transfer_id, original['question_id'])
        return store.consume_eligibility(asdict(receipt))
