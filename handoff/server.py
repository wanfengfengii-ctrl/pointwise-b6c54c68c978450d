import argparse
from dataclasses import asdict
from functools import wraps

from desk.http import DeskHttpClient, serve_desk
from desk.receipts import AcceptReceipt, match_accept_receipt
from handoff.audit_store import AuditStore
from handoff.audit_windows import AuditWindows
from handoff.audited_acceptance import audited_accept, get_audit
from handoff.continuation import continue_transfer, get_continuation_receipt
from handoff.publication import close_shift, lookup_close
from handoff.store import HandoffStore
from museum import Problem, connect, serve_json, text
from question.answering import answer_question
from question.original import get_original_question
from question.registration import register_question
from question.store import QuestionStore
from routing.delivery import deliver_transfer
from routing.dispatch import transfer_question
from routing.recommendation import recommend
from routing.store import RoutingStore
from shift.opening import open_shift
from shift.roster import require_member
from shift.seed import initialize_shift_seeds
from shift.store import ShiftStore


class Operations:
    def __init__(self, db, desk_client, checkpoint, windows=None):
        self.shifts = ShiftStore(db)
        self.questions = QuestionStore(db)
        self.routing = RoutingStore(db)
        self.handoff = HandoffStore(db)
        self.audit = AuditStore(db)
        self.desk_client = desk_client
        self.checkpoint = checkpoint
        self.windows = windows if windows is not None else AuditWindows()

    def initialize(self):
        for store in (self.shifts, self.questions, self.routing, self.handoff, self.audit):
            store.initialize()

    def seed(self):
        return {'inserted': initialize_shift_seeds(self.shifts)}

    def open(self, shift_id, desks=None, position=None):
        return open_shift(self.shifts, shift_id, desks, position)

    def roster(self, shift_id):
        return self.shifts.get_roster(text(shift_id, 'shift_id')).data()

    def register(self, shift_id, origin_desk, question_id, original_text, exhibit):
        return register_question(self.questions, self.shifts, shift_id, origin_desk, question_id,
                                 original_text, exhibit)

    def original(self, shift_id, question_id):
        return get_original_question(self.questions, shift_id, question_id)

    def recommend(self, shift_id, question_id):
        return recommend(self.shifts, self.questions, self.routing, self.receipts, shift_id, question_id)

    def transfer(self, shift_id, question_id, source_desk, destination_desk, transfer_id):
        return transfer_question(self.routing, self.shifts, self.questions, shift_id, question_id,
                                 source_desk, destination_desk, transfer_id)

    def get_transfer(self, shift_id, transfer_id):
        text(shift_id, 'shift_id')
        sent = self.routing.get_transfer(text(transfer_id, 'transfer_id'))
        if sent is None or sent.shift_id != shift_id:
            raise Problem('not_found', 'formal send is unknown for this shift')
        return asdict(sent)

    def transfers(self, shift_id):
        self.roster(shift_id)
        return {'transfers': [asdict(sent) for sent in self.routing.list_sent_for_shift(shift_id)]}

    def delivery(self, shift_id, transfer_id):
        self.get_transfer(shift_id, transfer_id)
        return self.routing.delivery_progress(transfer_id)

    def accept(self, shift_id, desk_id, transfer_id, operation_id):
        self.require_desk(shift_id, desk_id)
        self.windows.wait_clear(text(shift_id, 'shift_id'))
        return deliver_transfer(self.routing, self.desk_client(desk_id), shift_id, desk_id,
                                transfer_id, operation_id, self.checkpoint).receipt

    def require_desk(self, shift_id, desk_id):
        require_member(self.shifts.get_roster(text(shift_id, 'shift_id')), desk_id)

    def receipt(self, desk_id, operation_id):
        return self.desk_client(desk_id).get_receipt(text(operation_id, 'operation_id'))

    def receipts(self, shift_id, desk_id):
        self.require_desk(shift_id, desk_id)
        return self.desk_client(desk_id).list_receipts(shift_id)

    def seal(self, shift_id, desk_id, operation_id):
        self.require_desk(shift_id, desk_id)
        return self.desk_client(desk_id).seal(shift_id, text(operation_id, 'operation_id'))

    def close(self, shift_id, operation_id):
        return close_shift(self.handoff, self.shifts, self.routing, self.questions, self.desk_client,
                           shift_id, operation_id, self.checkpoint)

    def lookup(self, operation_id):
        return lookup_close(self.handoff, operation_id)

    def continuation(self, book_id, next_shift, transfer_id, operation_id):
        return continue_transfer(self.handoff, self.questions, book_id, next_shift, transfer_id, operation_id)

    def continuation_receipt(self, operation_id):
        return asdict(get_continuation_receipt(self.handoff, operation_id))

    def answer(self, shift_id, question_id, operation_id, summary, basis):
        self.windows.wait_clear(text(shift_id, 'shift_id'))
        return answer_question(self.questions, self.verify_basis, shift_id, question_id,
                               operation_id, summary, basis)

    def audited_accept(self, shift_id, desk_id, transfer_id, operation_id):
        return audited_accept(self, shift_id, desk_id, transfer_id, operation_id)

    def audit_get(self, operation_id):
        return get_audit(self, operation_id)

    def verify_basis(self, original, basis):
        shift_id, question_id = original['shift_id'], original['question_id']
        kind = basis.get('kind')
        if kind == 'local' and set(basis) == {'kind', 'desk_id'}:
            desk_id = text(basis['desk_id'], 'desk_id')
            if desk_id == original['origin_desk'] and self.routing.has_local_basis(shift_id, question_id, desk_id):
                return shift_id
        elif kind == 'accept' and set(basis) == {'kind', 'desk_id', 'operation_id'}:
            desk_id = text(basis['desk_id'], 'desk_id')
            try:
                receipt = AcceptReceipt(**self.receipt(desk_id, basis['operation_id']))
            except Problem as error:
                if error.code != 'not_found':
                    raise
            else:
                if match_accept_receipt(receipt, shift_id, question_id, desk_id):
                    return shift_id
        elif kind == 'continue' and set(basis) == {'kind', 'operation_id'}:
            try:
                receipt = get_continuation_receipt(self.handoff, basis['operation_id'])
            except Problem as error:
                if error.code != 'not_found':
                    raise
            else:
                if (receipt.source_shift, receipt.question_id) == (shift_id, question_id):
                    return receipt.next_shift
        raise Problem('not_eligible', 'no matching formal handling basis')


OPERATIONS_ROUTES = {
    '/seed': 'seed', '/open': 'open', '/roster': 'roster', '/register': 'register',
    '/original': 'original', '/recommend': 'recommend', '/transfer': 'transfer',
    '/transfer/get': 'get_transfer', '/transfers': 'transfers', '/delivery': 'delivery',
    '/accept': 'accept', '/receipt': 'receipt', '/receipts': 'receipts', '/seal': 'seal',
    '/close': 'close', '/lookup': 'lookup', '/continue': 'continuation',
    '/continuation/receipt': 'continuation_receipt', '/answer': 'answer',
    '/accept/audited': 'audited_accept', '/accept/audit/get': 'audit_get',
}


def serve_operations(db_path, desk_ports, port=0, *, seed=True, checkpoint=None):
    def desk_client(desk_id):
        text(desk_id, 'desk_id')
        if desk_id not in desk_ports:
            raise Problem('unavailable', 'desk has no configured local endpoint')
        return DeskHttpClient(desk_ports[desk_id])

    windows = AuditWindows()
    with connect(db_path) as db:
        operations = Operations(db, desk_client, checkpoint, windows)
        operations.initialize()
        if seed:
            operations.seed()

    def route(method_name):
        method = getattr(Operations, method_name)

        @wraps(method)
        def invoke(**values):
            with connect(db_path) as db:
                return method(Operations(db, desk_client, checkpoint, windows), **values)

        # Expose the bound method's signature without putting a request on the warmup connection.
        invoke.__signature__ = inspect_route_signature(method)
        return invoke

    return serve_json({path: route(method) for path, method in OPERATIONS_ROUTES.items()}, port)


def inspect_route_signature(method):
    from inspect import signature

    original = signature(method)
    return original.replace(parameters=list(original.parameters.values())[1:])


def main():
    parser = argparse.ArgumentParser(description='Run a loopback museum service')
    modes = parser.add_subparsers(dest='mode', required=True)
    operations = modes.add_parser('operations')
    desk = modes.add_parser('desk')
    for mode in (operations, desk):
        mode.add_argument('--db', required=True)
        mode.add_argument('--port', type=int, required=True)
    operations.add_argument('--desk', action='append', default=[], metavar='ID=PORT')
    desk.add_argument('--desk-id', required=True)
    desk.add_argument('--operations-port', type=int, required=True)
    args = parser.parse_args()
    if args.mode == 'operations':
        ports = {}
        for item in args.desk:
            desk_id, separator, raw_port = item.partition('=')
            try:
                parsed_port = int(raw_port)
            except ValueError:
                parser.error('--desk must be ID=PORT')
            if not separator or not desk_id.strip() or desk_id in ports or not 0 < parsed_port <= 65535:
                parser.error('--desk needs a unique ID and valid port')
            ports[desk_id] = parsed_port
        server = serve_operations(args.db, ports, args.port)
    else:
        server = serve_desk(args.db, args.desk_id, args.operations_port, args.port)
    with server:
        print(f'{args.mode} http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
