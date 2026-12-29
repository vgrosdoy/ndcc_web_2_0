import enum
import logging

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

audit_log = logging.getLogger("ndcc.audit")

SENSITIVE = {"password_hash"}
IGNORED = {"created_at", "uploaded_at"}
LABEL_FIELDS = ("hostname", "username", "name", "filename")
MAX_LEN = 200
_registered = False


# ---------- Contexte ----------
def current_actor() -> str:
    """Utilisateur connecté, ou « système » hors requête (démarrage, scripts)."""
    try:
        from nicegui import app

        storage = app.storage.user
        user_id = storage.get("user_id")
        if user_id:
            return storage.get("username") or f"user#{user_id}"
    except Exception:
        pass
    return "système"


def client_ip() -> str:
    try:
        from nicegui import context

        return context.client.request.client.host
    except Exception:
        return "?"


def record(action: str, message: str = "", actor: str | None = None, level: int = logging.INFO) -> None:
    """Écrit manuellement un événement (connexion, déconnexion, opération en masse...)."""
    audit_log.log(level, "%s | %s | %s", actor or current_actor(), action, message)


# ---------- Mise en forme ----------
def _fmt(value) -> str:
    if isinstance(value, enum.Enum):
        value = value.name
    text = repr(value)
    return text if len(text) <= MAX_LEN else text[: MAX_LEN - 1] + "…"


def _label(obj) -> str:
    state = inspect(obj)
    name = next((state.dict[f] for f in LABEL_FIELDS if state.dict.get(f)), None)
    text = f"{type(obj).__name__} #{state.dict.get('id')}"
    return f"{text} « {name} »" if name else text


def _values(obj) -> str:
    """Valeurs d'un objet créé (sans charger d'attribut depuis la base)."""
    state = inspect(obj)
    parts = []
    for attr in state.mapper.column_attrs:
        key = attr.key
        value = state.dict.get(key)
        if key == "id" or key in IGNORED or value is None:
            continue
        parts.append(f"{key}=<masqué>" if key in SENSITIVE else f"{key}={_fmt(value)}")
    return ", ".join(parts)


def _changes(obj) -> str:
    """Champs modifiés : ancienne -> nouvelle valeur."""
    state = inspect(obj)
    parts = []
    for attr in state.mapper.column_attrs:
        history = state.attrs[attr.key].history
        if not history.has_changes():
            continue
        old = history.deleted[0] if history.deleted else None
        new = history.added[0] if history.added else None
        if old == new:
            continue
        if attr.key in SENSITIVE:
            parts.append(f"{attr.key}=<modifié>")
        else:
            parts.append(f"{attr.key}: {_fmt(old)} -> {_fmt(new)}")
    return ", ".join(parts)


# ---------- Écouteurs SQLAlchemy ----------
def _after_flush(session, flush_context) -> None:
    pending = session.info.setdefault("audit_pending", [])
    for obj in session.new:
        pending.append(("CREATE", _label(obj), _values(obj)))
    for obj in session.dirty:
        if session.is_modified(obj, include_collections=False):
            changes = _changes(obj)
            if changes:
                pending.append(("UPDATE", _label(obj), changes))
    for obj in session.deleted:
        pending.append(("DELETE", _label(obj), ""))


def _after_commit(session) -> None:
    pending = session.info.pop("audit_pending", [])
    if not pending:
        return
    actor = current_actor()
    for action, label, detail in pending:
        audit_log.info("%s | %s | %s%s", actor, action, label, f" : {detail}" if detail else "")


def _after_soft_rollback(session, previous_transaction) -> None:
    session.info.pop("audit_pending", None)


def register() -> None:
    global _registered
    if _registered:
        return
    event.listen(Session, "after_flush", _after_flush)
    event.listen(Session, "after_commit", _after_commit)
    event.listen(Session, "after_soft_rollback", _after_soft_rollback)
    _registered = True