from museum import text, write
from shift.roster import require_member


def register_question(store, shifts, shift_id, origin_desk, question_id, original_text, exhibit):
    original = {
        'shift_id': text(shift_id, 'shift_id'),
        'question_id': text(question_id, 'question_id'),
        'origin_desk': text(origin_desk, 'origin_desk'),
        'original_text': text(original_text, 'original_text'),
        'exhibit': text(exhibit, 'exhibit'),
    }
    with write(store.db):
        require_member(shifts.get_roster(shift_id), origin_desk)
        return store.save_original(original)
