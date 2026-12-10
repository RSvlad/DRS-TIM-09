"""Prikaz zahteva za ulogu autora: `role_request` za podnosioca, `admin_role_request` za administratora."""
from typing import Optional

from ...models.role_request import RoleRequest
from ...models.user import User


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


def _person(user: Optional[User]) -> Optional[dict]:
    if user is None:
        return None
    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "role": user.role.value,
    }


def admin_role_request(req: RoleRequest) -> dict:
    """Zahtev sa podacima o podnosiocu i administratoru koji je odlucio (`null` ako jos nije ili mu je nalog obrisan)."""
    return {
        **role_request(req),
        "user": _person(req.user),
        "decided_by": _person(req.decided_by),
    }
