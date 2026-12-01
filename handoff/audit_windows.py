from threading import RLock


class AuditWindows:
    """In-process registry of audited acceptance windows.

    Ordinary first acceptances and answers that are routed through the operations
    service park while an audited acceptance is taking a snapshot for the same
    shift, so their durable effect cannot slip into the middle of a certificate.
    A lost process simply loses this best-effort gate; persisted rows still make
    every operation resumable with its original operation id and parameters.
    """

    def __init__(self):
        self._lock = RLock()
        self._active = {}
        self._drive_locks = {}

    def enter(self, shift_id):
        with self._lock:
            event = self._active.get(shift_id)
            if event is None:
                from threading import Event

                event = Event()
                self._active[shift_id] = event
            event.clear()

    def leave(self, shift_id):
        with self._lock:
            event = self._active.pop(shift_id, None)
        if event is not None:
            event.set()

    def wait_clear(self, shift_id):
        with self._lock:
            event = self._active.get(shift_id)
        if event is not None:
            event.wait(10)

    def drive_lock(self, shift_id):
        with self._lock:
            lock = self._drive_locks.get(shift_id)
            if lock is None:
                lock = RLock()
                self._drive_locks[shift_id] = lock
            return lock
