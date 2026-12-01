from dataclasses import asdict

from museum import Problem, text, write
from question.original import resolve_original_reference
from shift.coverage import covers_exhibit
from shift.roster import require_member


def transfer_question(routing, shifts, questions, shift_id, question_id, source_desk,
                      destination_desk, transfer_id):
    text(transfer_id, 'transfer_id')
    text(source_desk, 'source_desk')
    text(destination_desk, 'destination_desk')
    text(shift_id, 'shift_id')
    text(question_id, 'question_id')
    with write(routing.db):
        if routing.get_transfer(transfer_id) is None:
            original = resolve_original_reference(questions, shift_id, question_id, source_desk)
            roster = shifts.get_roster(shift_id)
            require_member(roster, source_desk)
            if source_desk == destination_desk:
                raise Problem('invalid', 'transfer requires the other desk')
            if not covers_exhibit(roster, destination_desk, original['exhibit']):
                raise Problem('uncovered', 'destination does not cover the exhibit')
        transfer = routing.commit_transfer(transfer_id, shift_id, question_id, source_desk, destination_desk)
        return asdict(transfer)
