from museum import Problem, text


def get_original_question(store, shift_id, question_id):
    text(shift_id, 'shift_id')
    text(question_id, 'question_id')
    original = store.get_original(shift_id, question_id)
    if original is None:
        raise Problem('not_found', 'original question is unknown')
    return original


def resolve_original_reference(store, shift_id, question_id, origin_desk=None):
    original = get_original_question(store, shift_id, question_id)
    if origin_desk is not None and original['origin_desk'] != origin_desk:
        raise Problem('conflict', 'original question has a different source desk')
    return original
