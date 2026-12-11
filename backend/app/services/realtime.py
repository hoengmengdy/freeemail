"""Socket.IO helpers. Events are delivered only to the owner's private room."""
import logging

from ..extensions import socketio

log = logging.getLogger(__name__)


def user_room(user_id) -> str:
    return f"user:{user_id}"


def emit_to_user(user_id, event: str, payload: dict) -> None:
    try:
        socketio.emit(event, payload, to=user_room(user_id), namespace="/")
    except Exception:  # realtime must never break message ingestion
        log.exception("Failed to emit %s to user %s", event, user_id)
