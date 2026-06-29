from functools import wraps
from typing import Callable, TypeVar

from flask import abort, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

F = TypeVar("F", bound=Callable)


def hash_secret(value: str) -> str:
    return generate_password_hash(value)


def verify_secret(stored_hash: str | None, value: str) -> bool:
    if not stored_hash:
        return False
    return check_password_hash(stored_hash, value)


def is_safe_next_url(next_url: str | None) -> bool:
    return bool(next_url and next_url.startswith("/") and not next_url.startswith("//"))


def require_system_admin(view: F) -> F:
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("system_admin_id"):
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for("admin.login", next=next_url))
        return view(*args, **kwargs)

    return wrapped  # type: ignore[return-value]


def require_event_input(view: F) -> F:
    @wraps(view)
    def wrapped(event_code: str, *args, **kwargs):
        auth = session.get("event_auth", {})
        if not isinstance(auth, dict) or event_code not in auth:
            return redirect(url_for("event.login", event_code=event_code, next=request.path))
        return view(event_code, *args, **kwargs)

    return wrapped  # type: ignore[return-value]


def get_inputter_name(event_code: str) -> str:
    auth = session.get("event_auth", {})
    if isinstance(auth, dict):
        data = auth.get(event_code) or {}
        if isinstance(data, dict):
            return str(data.get("inputter_name") or "").strip()
    return ""


def set_event_auth(event_code: str, inputter_name: str) -> None:
    auth = session.get("event_auth", {})
    if not isinstance(auth, dict):
        auth = {}
    auth[event_code] = {"inputter_name": inputter_name}
    session["event_auth"] = auth


def clear_event_auth(event_code: str) -> None:
    auth = session.get("event_auth", {})
    if isinstance(auth, dict) and event_code in auth:
        auth.pop(event_code, None)
        session["event_auth"] = auth
