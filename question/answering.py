from dataclasses import asdict, dataclass

from museum import Problem, text, write
from question.original import get_original_question


@dataclass(frozen=True)
class AnswerReceipt:
    operation_id: str
    shift_id: str
    question_id: str
    work_shift: str
    summary: str
    basis: dict


def answer_question(store, verify_basis, shift_id, question_id, operation_id, summary, basis):
    original = get_original_question(store, shift_id, question_id)
    text(operation_id, 'operation_id')
    text(summary, 'summary')
    if not isinstance(basis, dict):
        raise Problem('invalid', 'basis must be an object')
    request = {'shift_id': shift_id, 'question_id': question_id, 'summary': summary, 'basis': basis}
    previous = store.replay_answer(operation_id, request)
    if previous is not None:
        return previous

    # Remote receipt evidence is immutable. Local authority is checked in the save transaction.
    local = basis.get('kind') == 'local'
    if not local:
        work_shift = verify_basis(original, basis)
    with write(store.db):
        previous = store.replay_answer(operation_id, request)
        if previous is not None:
            return previous
        if local:
            work_shift = verify_basis(original, basis)
        receipt = AnswerReceipt(operation_id, shift_id, question_id, work_shift, summary, basis)
        return store.save_answer(request, asdict(receipt))
