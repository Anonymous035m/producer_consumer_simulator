"""backend.py - thin ctypes wrapper around backend/producer_consumer.dll.

All semaphore logic lives in C. This module only loads the DLL, declares the
function signatures and converts results to Python values. Every call is made
with ctypes.CDLL, which releases the GIL while the C function runs, so a
blocking wait in a worker thread never freezes the GUI.
"""
import ctypes
import os
import sys

# return codes (must match producer_consumer.h)
OK, TIMEOUT, ABORTED, BAD_ARG, BUSY, NOT_INIT, ERROR = 0, 1, -1, -2, -3, -4, -5
PRODUCER, CONSUMER = 0, 1
READY, RUNNING, BLOCKED = 0, 1, 2
STATE_NAMES = {READY: "READY", RUNNING: "RUNNING", BLOCKED: "BLOCKED"}
MIN_CAPACITY, MAX_CAPACITY = 3, 10

# event codes
(EV_START, EV_BLOCKED, EV_WAKE, EV_SEM_WAIT, EV_MUTEX_ACQ, EV_ITEM, EV_MUTEX_REL,
 EV_SEM_SIGNAL, EV_DONE, EV_TIMEOUT, EV_RESET, EV_ABORTED) = range(1, 13)


def resource_path(*parts):
    """Folder of the source tree, or PyInstaller's temp folder when frozen."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def default_library_path():
    override = os.environ.get("PC_BACKEND_LIB")      # used only for development/testing
    if override:
        return override
    return resource_path("backend", "producer_consumer.dll")


class Backend:
    def __init__(self, path=None):
        path = path or default_library_path()
        if not os.path.isfile(path):
            raise FileNotFoundError(
                "Backend library not found:\n%s\n\nRun build.bat (or compile it as described in README.md)." % path)
        self.path = path
        self.lib = ctypes.CDLL(path)
        c_int, c_pi = ctypes.c_int, ctypes.POINTER(ctypes.c_int)
        L = self.lib
        L.initialize_simulation.argtypes = [c_int];  L.initialize_simulation.restype = c_int
        L.reset_simulation.argtypes = [c_int];       L.reset_simulation.restype = c_int
        L.shutdown_simulation.argtypes = [];         L.shutdown_simulation.restype = None
        for fn in (L.produce_item, L.consume_item):
            fn.argtypes = [c_int, c_int, c_int, c_pi, c_pi]
            fn.restype = c_int
        L.get_buffer_state.argtypes = [c_pi, c_int, c_pi, c_pi, c_pi]
        L.get_buffer_state.restype = c_int
        L.get_semaphore_values.argtypes = [c_pi, c_pi, c_pi]
        L.get_semaphore_values.restype = c_int
        L.get_actor_state.argtypes = [c_int, c_int]
        L.get_actor_state.restype = c_int
        L.poll_event.argtypes = [c_pi]
        L.poll_event.restype = c_int
        self._ev = (ctypes.c_int * 5)()              # only touched from the GUI thread

    # -- lifecycle ---------------------------------------------------------
    def init(self, capacity):
        return self.lib.initialize_simulation(capacity)

    def reset(self, capacity):
        return self.lib.reset_simulation(capacity)

    def shutdown(self):
        self.lib.shutdown_simulation()

    # -- operations (blocking: call from worker threads only) -------------
    def _op(self, fn, ident, timeout_ms, hold_ms):
        item, slot = ctypes.c_int(0), ctypes.c_int(-1)
        rc = fn(ident, timeout_ms, hold_ms, ctypes.byref(item), ctypes.byref(slot))
        return rc, item.value, slot.value

    def produce(self, ident, timeout_ms=-1, hold_ms=0):
        return self._op(self.lib.produce_item, ident, timeout_ms, hold_ms)

    def consume(self, ident, timeout_ms=-1, hold_ms=0):
        return self._op(self.lib.consume_item, ident, timeout_ms, hold_ms)

    # -- non-blocking queries ---------------------------------------------
    def buffer_state(self):
        slots = (ctypes.c_int * MAX_CAPACITY)()
        i, o, c = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        cap = self.lib.get_buffer_state(slots, MAX_CAPACITY, ctypes.byref(i), ctypes.byref(o), ctypes.byref(c))
        if cap <= 0:
            return None
        return {"cap": cap, "slots": list(slots)[:cap], "in": i.value, "out": o.value, "count": c.value}

    def semaphores(self):
        e, f, m = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        if self.lib.get_semaphore_values(ctypes.byref(e), ctypes.byref(f), ctypes.byref(m)) != OK:
            return None
        return e.value, f.value, m.value

    def actor_state(self, kind, ident):
        return self.lib.get_actor_state(kind, ident)

    def poll_events(self, limit=400):
        out = []
        while len(out) < limit and self.lib.poll_event(self._ev):
            out.append(tuple(self._ev))
        return out
