import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Thread

from desk.http import serve_desk
from handoff.server import serve_operations
from museum import JsonClient, Problem


class RunningService:
    def __init__(self, server):
        self.server = server
        self.port = server.server_port
        self.thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


class Hold:
    def __init__(self):
        self.entered = Event()
        self.released = Event()
        self.future = None

    def checkpoint(self):
        self.entered.set()
        if not self.released.wait(10):
            raise Problem('unavailable', 'test did not release the checkpoint')

    def finish(self):
        self.released.set()
        return self.future.result(timeout=12)


class Lab:
    def __init__(self, *, seed=True, open_default=True):
        self.seed = seed
        self.open_default = open_default
        self.holds = {}
        self.desk_ports = {}
        self.desks = {}
        self.operations = None

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pool = ThreadPoolExecutor(max_workers=4)
        try:
            self.start_operations()
            for desk_id in ('A', 'B'):
                self.start_desk(desk_id)
            if self.open_default:
                self.call('/open', shift_id='S01')
                self.call('/open', shift_id='S02')
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        for hold in self.holds.values():
            hold.released.set()
        self.pool.shutdown(wait=True)
        self.stop_desks()
        if self.operations is not None:
            self.operations.stop()
        self.tmp.cleanup()

    def checkpoint(self, stage, identity):
        hold = self.holds.get((stage, identity))
        if hold is not None:
            hold.checkpoint()

    def hold(self, stage, identity, path, **values):
        hold = Hold()
        self.holds[stage, identity] = hold
        hold.future = self.pool.submit(self.call, path, **values)
        if not hold.entered.wait(6):
            if hold.future.done():
                hold.future.result()
            raise AssertionError(f'request missed checkpoint {stage} for {identity}')
        return hold

    def start_operations(self, port=0):
        http = serve_operations(self.root / 'operations.sqlite', self.desk_ports, port,
                                seed=self.seed, checkpoint=self.checkpoint)
        self.operations = RunningService(http)
        self.client = JsonClient(self.operations.port, timeout=15)

    def restart_operations(self):
        port = self.operations.port
        self.operations.stop()
        self.operations = None
        self.start_operations(port)

    def start_desk(self, desk_id):
        http = serve_desk(self.root / f'{desk_id}.sqlite', desk_id, self.operations.port,
                          self.desk_ports.get(desk_id, 0))
        service = RunningService(http)
        self.desks[desk_id] = service
        self.desk_ports[desk_id] = service.port

    def stop_desk(self, desk_id):
        self.desks.pop(desk_id).stop()

    def restart_desk(self, desk_id):
        self.stop_desk(desk_id)
        self.start_desk(desk_id)

    def stop_desks(self):
        for desk_id in tuple(self.desks):
            self.stop_desk(desk_id)

    def call(self, path, **values):
        return self.client.post(path, **values)

    def register(self, question_id, exhibit, origin='A', original_text=None):
        return self.call('/register', shift_id='S01', question_id=question_id, origin_desk=origin,
                         exhibit=exhibit, original_text=original_text if original_text is not None else question_id)

    def send(self, question_id, destination, transfer_id, source='A'):
        return self.call('/transfer', shift_id='S01', question_id=question_id, source_desk=source,
                         destination_desk=destination, transfer_id=transfer_id)

    def accept(self, desk_id, transfer_id, operation_id):
        return self.call('/accept', shift_id='S01', desk_id=desk_id, transfer_id=transfer_id,
                         operation_id=operation_id)

    def hold_accept(self, stage, desk_id, transfer_id, operation_id):
        return self.hold(stage, transfer_id, '/accept', shift_id='S01', desk_id=desk_id,
                         transfer_id=transfer_id, operation_id=operation_id)

    def seal(self, desk_id):
        return self.call('/seal', shift_id='S01', desk_id=desk_id, operation_id=f'SEAL-{desk_id}')

    def close(self, operation_id='C'):
        return self.call('/close', shift_id='S01', operation_id=operation_id)

    def claim(self, transfer_id, operation_id, next_shift='S02', book_id='book:C'):
        return self.call('/continue', book_id=book_id, next_shift=next_shift, transfer_id=transfer_id,
                         operation_id=operation_id)

    def recommend(self, question_id):
        return self.call('/recommend', shift_id='S01', question_id=question_id)

    def receipt(self, desk_id, operation_id):
        return self.call('/receipt', desk_id=desk_id, operation_id=operation_id)

    def receipts(self, desk_id):
        return self.call('/receipts', shift_id='S01', desk_id=desk_id)['receipts']

    def answer(self, question_id, operation_id, basis, summary='已在展台演示'):
        return self.call('/answer', shift_id='S01', question_id=question_id,
                         operation_id=operation_id, summary=summary, basis=basis)


def accept_basis(desk_id, operation_id):
    return {'kind': 'accept', 'desk_id': desk_id, 'operation_id': operation_id}


def assignments(result):
    return {entry['transfer_id']: entry['assignment'] for entry in result['book']['entries']}


def emit(case_id, inputs, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    data = {'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
            'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
            'code_paths': code_paths, 'oracle': oracle}
    print('POINTWISE_SCENARIO ' + json.dumps(data, ensure_ascii=False, sort_keys=True), flush=True)
