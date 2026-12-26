from copy import deepcopy
from threading import Lock
from time import monotonic

class TTLCache:
    def __init__(self, ttl=900, limit=256):
        self.ttl, self.limit = ttl, limit
        self.data = {}
        self.lock = Lock()

    def get(self, key):
        with self.lock:
            value = self.data.get(key)
            if value and value[0] > monotonic():
                return deepcopy(value[1])
            self.data.pop(key, None)
        return None

    def put(self, key, value):
        with self.lock:
            if len(self.data) >= self.limit:
                self.data.pop(next(iter(self.data)))
            self.data[key] = (monotonic() + self.ttl, deepcopy(value))

discovery_cache = TTLCache()
enrichment_cache = TTLCache(ttl=1800)
