"""Short lived, single-process cache for read-only game facts, not manager records."""
from threading import RLock
from time import monotonic


class ReadUnavailable(Exception):
    pass


class BatchReadCache:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = RLock()
        self.entries = {}

    def read(self, keys, loader, ttl=5, force=False):
        keys = list(dict.fromkeys(keys))
        if not keys:
            return {}
        if ttl <= 0:
            return loader(keys)
        # Hold the lock through the read: overlapping list/detail requests wait
        # for the same result instead of starting another database query.
        with self.lock:
            now = self.clock()
            self.entries = {k: v for k, v in self.entries.items() if v[0] > now}
            if force:
                for key in keys:
                    self.entries.pop(key, None)
            missing = [key for key in keys if key not in self.entries]
            if any(self.entries[key][2] for key in keys if key in self.entries):
                raise ReadUnavailable()
            if missing:
                try:
                    loaded = loader(missing)
                    values = {key: loaded[key] for key in missing}
                except Exception as exc:
                    expires = self.clock() + ttl
                    for key in missing:
                        self.entries[key] = (expires, None, True)
                    raise ReadUnavailable() from exc
                expires = self.clock() + ttl
                for key, value in values.items():
                    self.entries[key] = (expires, value, False)
            return {key: self.entries[key][1] for key in keys}

    def clear(self):
        with self.lock:
            self.entries.clear()
