from dataclasses import asdict, dataclass

from museum import write
from question.load import count_open_questions
from question.original import get_original_question
from shift.coverage import covered_desks


@dataclass(frozen=True)
class Recommendation:
    shift_id: str
    question_id: str
    desk_id: str
    reason: str
    loads: dict
    basis: dict | None


def recommend(shifts, questions, routing, read_receipts, shift_id, question_id):
    original = get_original_question(questions, shift_id, question_id)
    candidates = covered_desks(shifts.get_roster(shift_id), original['exhibit'])
    origin = original['origin_desk']
    loads = count_open_questions(questions, shift_id, candidates, read_receipts)
    if loads:
        winner = min(loads, key=lambda load: (load.open_questions, load.desk_id)).desk_id
        reason = 'lowest_open_load'
    else:
        winner, reason = origin, 'no_coverage'
    basis = None
    if winner == origin:
        with write(routing.db):
            routing.remember_local(shift_id, question_id, origin)
        basis = {'kind': 'local', 'desk_id': origin}
    result = Recommendation(shift_id, question_id, winner, reason,
                            {load.desk_id: load.open_questions for load in loads}, basis)
    return asdict(result)
