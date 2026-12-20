"""Redis kes lista koje zavise od lokacija, ocena i omiljenih (#24): popularne lokacije i top autori.

Kljucevi (svi imaju TTL; opis za odbranu je u docs/redis-kes.md):

- `cache:lists:version`                         oznaka tekuce verzije podataka; TTL = VERSION_TTL_SECONDS
- `cache:lists:<verzija>:popular:rating`        TTL = POPULAR_LOCATIONS_CACHE_TTL_SECONDS
- `cache:lists:<verzija>:popular:favorites`     TTL = POPULAR_LOCATIONS_CACHE_TTL_SECONDS
- `cache:lists:<verzija>:authors:top`           TTL = TOP_AUTHORS_CACHE_TTL_SECONDS

Invalidacija postavlja novu nasumicnu verziju: stari kljucevi se vise ne citaju i sami isteknu. Obicno brisanje
kljuceva imalo bi trku: zahtev koji je procitao bazu PRE izmene mogao bi da upise staru listu POSLE brisanja, pa bi
ona vazila do isteka TTL-a. Ovde takav zahtev upisuje pod starom verzijom, koju vise niko ne cita.

Ako Redis nije dostupan, lista se racuna iz baze, a izmena podataka ne pada.
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Callable, List, Optional, Tuple

from redis.exceptions import RedisError

from ...redis_client import get_redis

log = logging.getLogger(__name__)

PREFIX = "cache:lists:"
VERSION_KEY = PREFIX + "version"
VERSION_TTL_SECONDS = 24 * 3600  # istek verzije je bezbedan: pravi se nova, pa se lista samo ponovo izracuna


def invalidate_location_caches() -> None:
    """Ponistava sve kesirane liste. Zove se POSLE commit-a svake izmene koja utice na njih: dodavanje, izmena i
    brisanje lokacije, ocena, omiljene, brisanje naloga i izmena profila autora (ime i slika su u listama)."""
    try:
        get_redis().set(VERSION_KEY, uuid.uuid4().hex, ex=VERSION_TTL_SECONDS)
    except RedisError:
        # Izmena je vec sacuvana u bazi, pa zahtev ne sme da padne; starost liste tada ogranicava njen TTL.
        log.warning("Kes lista: Redis nije dostupan, invalidacija nije uradjena.", exc_info=True)


def cached_list(name: str, ttl: int, load: Callable[[], List[dict]]) -> Tuple[List[dict], bool]:
    """Lista `name` iz kesa, ili iz `load()` (uz upis u kes). Vraca `(lista, da li je iz kesa)`."""
    key = None
    try:
        # Verzija mora da se procita pre baze (vidi opis trke na vrhu fajla).
        key = "{}{}:{}".format(PREFIX, _current_version(), name)
        items = _decode(get_redis().get(key), key)
        if items is not None:
            return items, True
    except RedisError:
        key = None  # ne pokusavati upis, da zahtev ne ceka jos jedan timeout
        log.warning("Kes lista: Redis nije dostupan, lista %s se racuna iz baze.", name, exc_info=True)

    items = load()
    if key is not None:
        try:
            get_redis().set(key, json.dumps(items, ensure_ascii=False), ex=ttl)
        except RedisError:
            log.warning("Kes lista: Redis nije dostupan, lista %s nije sacuvana.", name, exc_info=True)
    return items, False


def _current_version() -> str:
    redis = get_redis()
    version = redis.get(VERSION_KEY)
    if version is None:
        version = uuid.uuid4().hex
        if not redis.set(VERSION_KEY, version, ex=VERSION_TTL_SECONDS, nx=True):
            # Drugi zahtev je u medjuvremenu postavio verziju; koristi se njegova.
            version = redis.get(VERSION_KEY) or version
    return version


def _decode(raw: Optional[str], key: str) -> Optional[List[dict]]:
    if raw is None:
        return None
    try:
        items = json.loads(raw)
    except ValueError:
        items = None
    if not isinstance(items, list):
        log.warning("Kes lista: kljuc %s nema ispravan podatak, preskace se.", key)
        return None
    return items
