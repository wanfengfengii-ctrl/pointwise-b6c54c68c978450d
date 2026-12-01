from museum import Problem, text, write


# Problems that may resolve on a later retry with the same operation id and parameters.
TRANSIENT_CODES = frozenset({'unavailable', 'not_found'})


def waiting_body(operation_id, shift_id):
    return {'status': 'waiting', 'operation_id': operation_id, 'shift_id': shift_id}


def find_transfer_receipt(client, shift_id, transfer_id):
    """Read whether a desk already holds a formal receipt for a formal send."""
    document = client.list_receipts(shift_id)
    receipts = document.get('receipts') if isinstance(document, dict) else None
    if not isinstance(receipts, list):
        raise Problem('unavailable', 'desk receipt view is incomplete')
    for row in receipts:
        if isinstance(row, dict) and row.get('transfer_id') == transfer_id:
            return row
    return None


def build_certificate(operations, shift_id, desk_id, transfer_id, operation_id, receipt):
    roster = operations.shifts.get_roster(shift_id)
    desk_ids = [assignment.desk_id for assignment in roster.desks]
    questions = {}
    loads = {}
    answered = operations.questions.list_answered(shift_id)
    for member in desk_ids:
        document = operations.desk_client(member).list_receipts(shift_id)
        if not isinstance(document, dict) or document.get('shift_id') != shift_id \
                or document.get('desk_id') != member or not isinstance(document.get('receipts'), list):
            raise Problem('unavailable', 'desk receipt view is incomplete')
        rows = document['receipts']
        per_question = {}
        for row in rows:
            if not isinstance(row, dict) or row.get('shift_id') != shift_id or row.get('desk_id') != member:
                raise Problem('unavailable', 'desk receipt view has a different identity')
            question_id = row.get('question_id')
            op = row.get('operation_id')
            if not isinstance(question_id, str) or not question_id.strip() \
                    or not isinstance(op, str) or not op.strip():
                raise Problem('unavailable', 'desk receipt view is invalid')
            if question_id in answered:
                continue
            per_question.setdefault(question_id, []).append(op)
        entries = [
            {'question_id': question_id, 'accept_operation_ids': sorted(set(per_question[question_id]))}
            for question_id in sorted(per_question)
        ]
        questions[member] = entries
        loads[member] = len(entries)
    return {
        'status': 'ready',
        'shift_id': shift_id,
        'operation_id': operation_id,
        'accept_receipt': receipt,
        'loads': loads,
        'questions': questions,
    }


def audited_accept(operations, shift_id, desk_id, transfer_id, operation_id):
    text(shift_id, 'shift_id')
    text(desk_id, 'desk_id')
    text(transfer_id, 'transfer_id')
    text(operation_id, 'operation_id')
    audit = operations.audit
    windows = operations.windows

    with windows.drive_lock(shift_id):
        with write(audit.db):
            existing = audit.get(operation_id)
            if existing is not None:
                if (existing['shift_id'], existing['desk_id'], existing['transfer_id']) != (
                        shift_id, desk_id, transfer_id):
                    raise Problem('conflict', 'audit operation is bound to different parameters')
                certificate = audit.get_certificate(operation_id)
                if certificate is not None:
                    return certificate
            else:
                operations.require_desk(shift_id, desk_id)
                sent = operations.routing.get_transfer(transfer_id)
                if sent is None or sent.shift_id != shift_id:
                    raise Problem('not_found', 'formal send is unknown for this shift')
                if sent.destination_desk != desk_id:
                    raise Problem('conflict', 'request is not for the destination desk')
                audit.insert_waiting(operation_id, shift_id, desk_id, transfer_id)

        client = operations.desk_client(desk_id)
        try:
            operations.windows.wait_clear(shift_id)
            prior = find_transfer_receipt(client, shift_id, transfer_id)
            if prior is not None:
                current = audit.get(operation_id)
                own_retry = (current is not None and current['stage'] == 'delivering'
                             and prior.get('operation_id') == operation_id)
                if not own_retry:
                    # An ordinary (or another) first acceptance already persisted: no backdating.
                    with write(audit.db):
                        audit.remove(operation_id)
                    raise Problem('conflict', 'ordinary first acceptance already completed')
                # Our own acceptance already persisted on an earlier attempt: rebuild its snapshot.
                receipt = prior
            else:
                with write(operations.routing.db):
                    operations.routing.record_delivery_progress(transfer_id)
                with write(audit.db):
                    audit.mark_delivering(operation_id)
                windows.enter(shift_id)
                try:
                    receipt = client.accept(shift_id, transfer_id, operation_id)
                finally:
                    windows.leave(shift_id)
                if not isinstance(receipt, dict) or receipt.get('operation_id') != operation_id \
                        or receipt.get('transfer_id') != transfer_id or receipt.get('desk_id') != desk_id \
                        or receipt.get('shift_id') != shift_id:
                    raise Problem('unavailable', 'desk returned an unexpected acceptance receipt')
            with write(operations.routing.db):
                operations.routing.record_delivery_progress(transfer_id, receipt)
            certificate = build_certificate(operations, shift_id, desk_id, transfer_id,
                                            operation_id, receipt)
            with write(audit.db):
                audit.save_certificate(operation_id, certificate)
            return certificate
        except Problem as error:
            if error.code in TRANSIENT_CODES:
                # The request stays bound as waiting and resumes with the same id and parameters.
                return waiting_body(operation_id, shift_id)
            # Definitive disqualifications never consume the shift's successful slot.
            with write(audit.db):
                audit.remove(operation_id)
            raise


def get_audit(operations, operation_id):
    text(operation_id, 'operation_id')
    audit = operations.audit
    row = audit.get(operation_id)
    if row is None:
        raise Problem('not_found', 'audited acceptance operation is unknown')
    certificate = audit.get_certificate(operation_id)
    if certificate is not None:
        return certificate
    return waiting_body(operation_id, row['shift_id'])
