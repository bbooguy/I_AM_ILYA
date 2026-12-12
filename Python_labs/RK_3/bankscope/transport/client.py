import threading
import time

import httpx


class TransportError(Exception):
    pass


class Client:
    def __init__(self, services: dict, timeout: float = 3, concurrency: int = 5, transport=None):
        self.services = services
        self._http = httpx.Client(timeout=timeout, transport=transport, trust_env=False, follow_redirects=False)
        self._gate = threading.BoundedSemaphore(concurrency)
        self.requests = 0

    def request(self, service: str, method: str, path: str, *, token=None, **kwargs):
        headers = dict(kwargs.pop("headers", {}))
        if token:
            headers["Authorization"] = f"Bearer {token}"
        attempts = 2 if method.upper() == "GET" else 1
        for attempt in range(attempts):
            try:
                with self._gate:
                    started = time.perf_counter()
                    response = self._http.request(method, self.services[service].rstrip("/") + path,
                                                  headers=headers, **kwargs)
                    self.requests += 1
                    return response, (time.perf_counter() - started) * 1000
            except httpx.RequestError as error:
                if attempt + 1 == attempts:
                    raise TransportError(type(error).__name__) from None

    def close(self):
        self._http.close()
