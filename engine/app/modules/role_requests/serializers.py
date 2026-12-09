"""Prikaz zahteva za ulogu autora. Admin pregled (#16) dodaje podatke o korisniku uz ovo."""
from typing import Optional

from ...models.role_request import RoleRequest


def _iso(value) -> Optional[str]:
    return value.isoformat() if value else None


def role_request(req: RoleRequest) -> dict:
    return {
        "id": req.id,
        "status": req.status.value,
        "rejection_reason": req.rejection_reason,
        "created_at": _iso(req.created_at),
        "decided_at": _iso(req.decided_at),
    }
