"""Socket.IO connection handling. Only an authenticated owner may connect."""
import logging

from flask import request
from flask_jwt_extended import decode_token
from flask_socketio import ConnectionRefusedError, join_room

from .extensions import db
from .models import RevokedToken
from .services.realtime import user_room

log = logging.getLogger(__name__)


def on_connect(auth=None):
    token = request.cookies.get("access_token_cookie")
    if not token:
        raise ConnectionRefusedError("unauthorized")
    try:
        claims = decode_token(token)
    except Exception:
        raise ConnectionRefusedError("unauthorized")
    try:
        if db.session.get(RevokedToken, claims.get("jti")):
            raise ConnectionRefusedError("unauthorized")
    finally:
        db.session.remove()
    join_room(user_room(claims["sub"]))
    return True


def on_ping(*_args):
    return {"pong": True}


def register_socket_handlers(socketio) -> None:
    """Attach handlers to the server created by the latest ``init_app``."""
    socketio.on_event("connect", on_connect)
    socketio.on_event("ping", on_ping)
