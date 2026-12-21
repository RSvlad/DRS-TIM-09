"""Zamene za Redis u testovima: `FakeRedis` (u memoriji, sa TTL-om) i `BrokenRedis` (nedostupan Redis)."""
from redis.exceptions import ConnectionError as RedisConnectionError


class FakeRedis:
    """Podskup Redis komandi koje koriste breaker i kes, sa TTL-om po laznom satu."""

    def __init__(self):
        self.now = 0.0
        self.data = {}
        self.expires = {}

    def advance(self, seconds):
        self.now += seconds

    def _alive(self, key):
        if key in self.expires and self.expires[key] <= self.now:
            self.data.pop(key, None)
            self.expires.pop(key, None)
        return key in self.data

    def get(self, key):
        return self.data[key] if self._alive(key) else None

    def exists(self, key):
        return int(self._alive(key))

    def set(self, key, value, ex=None, nx=False):
        if nx and self._alive(key):
            return None
        self.data[key] = str(value)
        self.expires.pop(key, None)
        if ex is not None:
            self.expires[key] = self.now + ex
        return True

    def incr(self, key):
        value = int(self.get(key) or 0) + 1
        self.data[key] = str(value)
        return value

    def delete(self, *keys):
        removed = sum(1 for key in keys if self._alive(key))
        for key in keys:
            self.data.pop(key, None)
            self.expires.pop(key, None)
        return removed

    def ttl(self, key):
        if not self._alive(key):
            return -2
        if key not in self.expires:
            return -1
        return int(self.expires[key] - self.now)

    def scan_iter(self, match="*", count=None):
        prefix = match.rstrip("*")
        return [key for key in list(self.data) if key.startswith(prefix) and self._alive(key)]

    def pipeline(self):
        return FakePipeline(self)


class FakePipeline:
    """Skuplja komande i izvrsava ih na `execute()`, kao redis-py pipeline."""

    def __init__(self, redis):
        self.redis = redis
        self.commands = []

    def __getattr__(self, name):
        def queue(*args, **kwargs):
            self.commands.append((name, args, kwargs))
            return self
        return queue

    def execute(self):
        return [getattr(self.redis, name)(*args, **kwargs) for name, args, kwargs in self.commands]


class BrokenRedis:
    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise RedisConnectionError("Redis nije dostupan")
        return fail
