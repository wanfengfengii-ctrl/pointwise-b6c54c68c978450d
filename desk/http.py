from dataclasses import asdict

from desk.acceptance import accept_transfer
from desk.receipts import get_accept_receipt, list_desk_receipts
from desk.sealing import read_sealed_outcome, seal_desk
from desk.store import DeskStore
from museum import JsonClient, Problem, connect, serve_json, text
from shift.roster import build_roster, require_member


class DeskHttpClient(JsonClient):
    def accept(self, shift_id, transfer_id, operation_id):
        return self.post('/accept', shift_id=shift_id, transfer_id=transfer_id, operation_id=operation_id)

    def seal(self, shift_id, operation_id):
        return self.post('/seal', shift_id=shift_id, operation_id=operation_id)

    def get_receipt(self, operation_id):
        return self.post('/receipt', operation_id=operation_id)

    def list_receipts(self, shift_id):
        return self.post('/receipts', shift_id=shift_id)

    def get_sealed_outcome(self, shift_id):
        return self.post('/sealed', shift_id=shift_id)


def serve_desk(db_path, desk_id, operations_port, port=0):
    text(desk_id, 'desk_id')
    operations = JsonClient(operations_port)
    with connect(db_path) as db:
        DeskStore(db, desk_id).initialize()

    def read_send(shift_id, transfer_id):
        return operations.post('/transfer/get', shift_id=shift_id, transfer_id=transfer_id)

    def read_roster(shift_id):
        return build_roster(**operations.post('/roster', shift_id=shift_id))

    def accept(shift_id, transfer_id, operation_id):
        with connect(db_path) as db:
            return asdict(accept_transfer(DeskStore(db, desk_id), read_send, shift_id,
                                          transfer_id, operation_id))

    def receipt(operation_id):
        with connect(db_path) as db:
            result = get_accept_receipt(DeskStore(db, desk_id), operation_id)
        if result is None:
            raise Problem('not_found', 'formal accept receipt is unknown')
        return asdict(result)

    def receipts(shift_id):
        require_member(read_roster(text(shift_id, 'shift_id')), desk_id)
        with connect(db_path) as db:
            result = list_desk_receipts(DeskStore(db, desk_id), shift_id)
        return {'shift_id': shift_id, 'desk_id': desk_id, 'receipts': [asdict(row) for row in result]}

    def seal(shift_id, operation_id):
        with connect(db_path) as db:
            return seal_desk(DeskStore(db, desk_id), read_roster, shift_id, operation_id)

    def sealed(shift_id):
        with connect(db_path) as db:
            result = read_sealed_outcome(DeskStore(db, desk_id), shift_id)
        return asdict(result) if result is not None else None

    return serve_json({'/accept': accept, '/receipt': receipt, '/receipts': receipts,
                       '/seal': seal, '/sealed': sealed}, port)
