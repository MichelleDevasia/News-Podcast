from threading import Lock
from time import monotonic, sleep

class ProviderQuota:
    def __init__(self, interval=0):
        self.interval = interval
        self.lock = Lock()
        self.network_lock = Lock()
        self.next_request = 0
        self.blocked_until = 0
        self.remaining = None

    def ready(self, cost=1):
        with self.lock:
            if monotonic() < self.blocked_until or (self.remaining is not None and self.remaining < max(2, cost)):
                return False
            delay = self.next_request - monotonic()
            if delay > 0:
                sleep(delay)
            self.next_request = monotonic() + self.interval
            return True

    def observe(self, response):
        headers = {key.lower(): value for key, value in response.headers.items()}
        if "x-api-quota-left" in headers:
            try:
                self.remaining = float(headers["x-api-quota-left"])
            except (ValueError, TypeError):
                pass
        if response.status_code in (402, 429):
            try:
                delay = min(86400, max(60, float(headers.get("retry-after", 3600))))
            except (ValueError, TypeError):
                delay = 3600
            self.blocked_until = monotonic() + delay
