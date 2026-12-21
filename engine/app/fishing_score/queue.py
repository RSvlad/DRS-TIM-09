"""Atomarno preuzimanje, oporavak i zavrsetak poslova u Redis-u."""
from __future__ import annotations

import json
import uuid
from typing import Optional, Tuple

from . import JOB_KEY, PENDING_TTL, QUEUE_KEY, RESULT_TTL

PROCESSING_KEY = "fishing-score:processing"
LEASE_SECONDS = 30

# Preuzimanje iz reda i upis roka su jedna operacija. Prekid veze posle skripte
# ostavlja posao u sorted set-u, odakle ga drugi worker moze vratiti.
_CLAIM = """
local id = redis.call('RPOP', KEYS[1])
if not id then return false end
local key = ARGV[1] .. id
local raw = redis.call('GET', key)
if not raw then return false end
local job = cjson.decode(raw)
if job.status ~= 'queued' then return false end
local now = tonumber(redis.call('TIME')[1])
job.status = 'running'
job.lease = ARGV[2]
redis.call('SET', key, cjson.encode(job), 'EX', ARGV[3])
redis.call('ZADD', KEYS[2], now + tonumber(ARGV[4]), id)
return id
"""

_RECOVER = """
local now = tonumber(redis.call('TIME')[1])
local ids = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', now, 'LIMIT', 0, 100)
for _, id in ipairs(ids) do
    local key = ARGV[1] .. id
    local raw = redis.call('GET', key)
    if raw then
        local job = cjson.decode(raw)
        if job.status == 'running' then
            job.status = 'queued'
            job.lease = nil
            redis.call('SET', key, cjson.encode(job), 'EX', ARGV[2])
            redis.call('LPUSH', KEYS[2], id)
        end
    end
    redis.call('ZREM', KEYS[1], id)
end
return #ids
"""

# Rezultat starog worker-a se odbacuje ako je posao vec ponovo preuzet.
_COMPLETE = """
local raw = redis.call('GET', KEYS[1])
if not raw then return 0 end
local job = cjson.decode(raw)
if job.status ~= 'running' or job.lease ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
redis.call('ZREM', KEYS[2], ARGV[4])
return 1
"""

JOB_PREFIX = JOB_KEY.format("")


def recover_jobs(client) -> int:
    return client.eval(_RECOVER, 2, PROCESSING_KEY, QUEUE_KEY, JOB_PREFIX, PENDING_TTL)


def claim_job(client) -> Optional[Tuple[str, str]]:
    lease = uuid.uuid4().hex
    job_id = client.eval(_CLAIM, 2, QUEUE_KEY, PROCESSING_KEY, JOB_PREFIX, lease, PENDING_TTL, LEASE_SECONDS)
    return (job_id, lease) if job_id else None


def complete_job(client, job_id: str, lease: str, result: dict) -> bool:
    return bool(client.eval(_COMPLETE, 2, JOB_KEY.format(job_id), PROCESSING_KEY,
                            lease, json.dumps(result), RESULT_TTL, job_id))
