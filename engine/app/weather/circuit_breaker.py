"""Circuit breaker sa stanjem u Redis-u, deljen izmedju svih engine procesa i racunara.

Stanja:
- closed: pozivi idu ka servisu; uzastopne greske se broje.
- open: posle `failure_threshold` uzastopnih gresaka pozivi se odmah odbijaju (servis se ne zove)
  sve dok ne prodje `recovery_seconds`.
- half_open: vreme oporavka je isteklo; JEDAN probni poziv sme do servisa. Uspeh zatvara krug,
  greska ga ponovo otvara na `recovery_seconds`.

Kljucevi u Redis-u (`<name>` je ime servisa, npr. `open-meteo`):
- `circuit:<name>:failures`  broj uzastopnih gresaka (INCR); uspesan poziv ga brise.
- `circuit:<name>:open`      postoji dok je krug otvoren; TTL = vreme oporavka.
- `circuit:<name>:probe`     zakljucava probni poziv u half_open stanju (SET NX, kratki TTL).

Stanje se izvodi iz kljuceva: postoji `open` -> open; inace broj gresaka >= prag -> half_open;
inace closed. Vreme meri Redis (TTL), pa satovi na razlicitim racunarima ne uticu na prelaze.

Ako Redis nije dostupan, breaker ne blokira: poziv ide ka servisu (timeout i dalje vazi), a
greska se samo upisuje u log. Prognoza ne sme da padne zato sto Redis ne radi.
"""
from __future__ import annotations

import logging
from typing import Callable, TypeVar

import redis
from redis.exceptions import RedisError

log = logging.getLogger(__name__)

T = TypeVar("T")

CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Krug je otvoren (ili probni poziv vec traje), pa servis nije pozvan."""

    def __init__(self, name: str, retry_after: int) -> None:
        super().__init__("Circuit breaker '{}' je otvoren, sledeci pokusaj za {} s.".format(name, retry_after))
        self.name = name
        self.retry_after = retry_after


class CircuitBreaker:
    def __init__(self, client: redis.Redis, name: str, *, failure_threshold: int,
                 recovery_seconds: int, probe_seconds: int) -> None:
        if failure_threshold < 1 or recovery_seconds < 1 or probe_seconds < 1:
            raise ValueError("Prag gresaka, vreme oporavka i trajanje probe moraju biti >= 1.")
        self.redis = client
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self.probe_seconds = probe_seconds
        prefix = "circuit:{}".format(name)
        self.failures_key = prefix + ":failures"
        self.open_key = prefix + ":open"
        self.probe_key = prefix + ":probe"

    # --- stanje ---

    def state(self) -> str:
        if self.redis.exists(self.open_key):
            return OPEN
        if self.failures() >= self.failure_threshold:
            return HALF_OPEN
        return CLOSED

    def failures(self) -> int:
        return int(self.redis.get(self.failures_key) or 0)

    def _seconds_left(self, key: str) -> int:
        ttl = self.redis.ttl(key)
        return max(int(ttl), 1)

    # --- poziv ---

    def call(self, func: Callable[[], T], *, is_failure: Callable[[BaseException], bool] = lambda exc: True) -> T:
        """Poziva `func` kroz breaker.

        Izuzetak za koji `is_failure` vrati True broji se kao greska servisa (timeout, 5xx...). Ostali
        izuzeci (npr. 400 zbog loseg zahteva) znace da je servis odgovorio, pa se racunaju kao uspeh
        za breaker, a izuzetak se svejedno prosledjuje dalje.
        """
        try:
            probe = self._before_call()
        except RedisError:
            log.warning("Circuit breaker '%s': Redis nije dostupan, poziv ide bez breaker-a.", self.name,
                        exc_info=True)
            return func()

        try:
            result = func()
        except Exception as exc:
            # (BaseException, npr. prekid procesa, ne menja stanje; zakljucana proba sama istekne.)
            if is_failure(exc):
                self._guarded(self._on_failure, probe)
            else:
                self._guarded(self._on_success, probe)
            raise
        self._guarded(self._on_success, probe)
        return result

    def _before_call(self) -> bool:
        """Vraca True ako je ovaj poziv probni (half_open); baca CircuitOpenError ako poziv nije dozvoljen."""
        state = self.state()
        if state == OPEN:
            raise CircuitOpenError(self.name, self._seconds_left(self.open_key))
        if state == HALF_OPEN:
            # Samo jedan proces dobija probni poziv; ostali cekaju njegov ishod.
            if self.redis.set(self.probe_key, "1", nx=True, ex=self.probe_seconds):
                log.info("Circuit breaker '%s': half_open, probni poziv.", self.name)
                return True
            raise CircuitOpenError(self.name, self._seconds_left(self.probe_key))
        return False

    def _on_success(self, probe: bool) -> None:
        if probe:
            self.redis.delete(self.failures_key, self.probe_key)
            log.info("Circuit breaker '%s': probni poziv uspeo, krug zatvoren.", self.name)
        else:
            self.redis.delete(self.failures_key)

    def _on_failure(self, probe: bool) -> None:
        if probe:
            # Broj gresaka ostaje >= prag, pa posle novog vremena oporavka opet sledi half_open.
            self.redis.set(self.open_key, "1", ex=self.recovery_seconds)
            self.redis.delete(self.probe_key)
            log.warning("Circuit breaker '%s': probni poziv nije uspeo, krug ponovo otvoren na %s s.",
                        self.name, self.recovery_seconds)
            return
        failures = int(self.redis.incr(self.failures_key))
        # NX: zakasnele greske poziva zapocetih pre otvaranja ne produzavaju vec otvoren krug.
        if failures >= self.failure_threshold and self.redis.set(self.open_key, "1", nx=True,
                                                                  ex=self.recovery_seconds):
            log.warning("Circuit breaker '%s': %s uzastopnih gresaka, krug otvoren na %s s.",
                        self.name, failures, self.recovery_seconds)

    def _guarded(self, action: Callable[[bool], None], probe: bool) -> None:
        try:
            action(probe)
        except RedisError:
            log.warning("Circuit breaker '%s': Redis nije dostupan, ishod poziva nije upisan.", self.name,
                        exc_info=True)
