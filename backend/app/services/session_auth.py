import uuid
from typing import Optional

from flask import session


def get_authenticated_owner_id() -> Optional[str]:
    """Return the validated owner UUID from the signed HttpOnly session, or None."""
    raw_owner_id = session.get("owner_id")
    if not isinstance(raw_owner_id, str) or not raw_owner_id.strip():
        return None
    try:
        return str(uuid.UUID(raw_owner_id.strip()))
    except ValueError:
        return None


def get_or_create_owner_id() -> str:
    """Return the current owner UUID or mint a new signed HttpOnly session identity."""
    existing = get_authenticated_owner_id()
    if existing is not None:
        return existing

    owner_id = str(uuid.uuid4())
    session.permanent = True
    session["owner_id"] = owner_id
    return owner_id
