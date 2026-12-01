"""Small process-local display cache. Never use it for authorization or writes."""
from collections import OrderedDict
from copy import deepcopy
from threading import RLock
from time import monotonic


class ReadCache:
    def __init__(self, ttl=60, maximum=128, clock=monotonic):
        self.ttl, self.maximum, self.clock = ttl, maximum, clock
        self._entries = OrderedDict()
        self._lock = RLock()

    def get(self, key):
        with self._lock:
            record = self._entries.get(key)
            if record is None:
                return None
            expires, value = record
            if self.clock() >= expires:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return deepcopy(value)

    def put(self, key, value):
        if self.ttl <= 0:
            return
        with self._lock:
            self._entries[key] = (self.clock() + self.ttl, deepcopy(value))
            self._entries.move_to_end(key)
            while len(self._entries) > self.maximum:
                self._entries.popitem(last=False)

    def remember(self, key, loader):
        # One loader per cache miss, including simultaneous requests. Return
        # copies so sorting or presentation changes cannot modify cached data.
        with self._lock:
            value = self.get(key)
            if value is not None:
                return value
            value = loader()
            self.put(key, value)
            return deepcopy(value)

    def invalidate(self, prefix=()):
        with self._lock:
            for key in list(self._entries):
                if key[:len(prefix)] == prefix:
                    del self._entries[key]
