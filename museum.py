import inspect
import json
import sqlite3
from contextlib import contextmanager
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


ERROR_STATUS = {
    'invalid': HTTPStatus.BAD_REQUEST,
    'not_found': HTTPStatus.NOT_FOUND,
    'conflict': HTTPStatus.CONFLICT,
    'uncovered': HTTPStatus.CONFLICT,
    'sealed': HTTPStatus.CONFLICT,
    'not_eligible': HTTPStatus.CONFLICT,
    'no_successor': HTTPStatus.CONFLICT,
    'unavailable': HTTPStatus.SERVICE_UNAVAILABLE,
}


class Problem(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise Problem('invalid', f'{field} must be a nonempty string')
    return value


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


@contextmanager
def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys = ON')
        yield db
    finally:
        db.close()


@contextmanager
def write(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


class LocalServer(ThreadingHTTPServer):
    daemon_threads = False


def serve_json(routes, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, value):
            body = pack(value).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            try:
                action = routes.get(self.path)
                if action is None:
                    raise Problem('not_found', 'unknown endpoint')
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= 262144:
                        raise ValueError('invalid length')
                    values = json.loads(self.rfile.read(length).decode('utf-8'))
                    if not isinstance(values, dict):
                        raise ValueError('expected an object')
                    inspect.signature(action).bind(**values)
                except (ValueError, TypeError) as error:
                    raise Problem('invalid', str(error)) from error
                result = action(**values)
            except Problem as error:
                self.reply(ERROR_STATUS[error.code], {'error': error.code, 'detail': error.detail})
            else:
                self.reply(HTTPStatus.OK, result)

    return LocalServer(('127.0.0.1', port), Handler)


class JsonClient:
    def __init__(self, port, timeout=12):
        self.port = port
        self.timeout = timeout

    def post(self, path, **values):
        connection = HTTPConnection('127.0.0.1', self.port, timeout=self.timeout)
        try:
            connection.request('POST', path, pack(values).encode('utf-8'),
                               {'Content-Type': 'application/json'})
            response = connection.getresponse()
            payload = json.loads(response.read().decode('utf-8'))
        except (OSError, HTTPException, ValueError) as error:
            raise Problem('unavailable', f'no JSON result from local service for {path}') from error
        finally:
            connection.close()
        if response.status != HTTPStatus.OK:
            if isinstance(payload, dict) and payload.get('error') in ERROR_STATUS:
                raise Problem(payload['error'], payload.get('detail', 'request failed'))
            raise Problem('unavailable', f'unexpected local HTTP status {response.status}')
        return payload
