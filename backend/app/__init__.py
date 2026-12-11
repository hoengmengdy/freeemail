"""MailBox Hub Flask application factory."""
from __future__ import annotations

import logging

import click
from flask import Flask, jsonify
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import get_config

from .extensions import cors, db, jwt, limiter, migrate, socketio


def _enable_sqlite_fk(dbapi_connection, _record):
    import sqlite3

    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_name: str | None = None, overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(get_config(config_name))
    if overrides:
        app.config.update(overrides)

    if not app.config["SECRET_KEY"] or not app.config["JWT_SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY and JWT_SECRET_KEY must be set (see .env.example).")
    if app.config["ENV_NAME"] == "production" and app.config["ALLOW_UNVERIFIED_DOMAINS"]:
        raise RuntimeError("ALLOW_UNVERIFIED_DOMAINS must not be enabled in production.")

    if app.config["TRUSTED_PROXY_COUNT"]:
        from werkzeug.middleware.proxy_fix import ProxyFix

        n = app.config["TRUSTED_PROXY_COUNT"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)

    logging.basicConfig(level=app.config["LOG_LEVEL"],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.json.sort_keys = False

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    limiter.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
                  supports_credentials=True)
    socketio.init_app(
        app,
        cors_allowed_origins=app.config["CORS_ORIGINS"],
        message_queue=app.config["SOCKETIO_MESSAGE_QUEUE"],
        async_mode="threading",
        logger=False,
        engineio_logger=False,
    )
    if not getattr(Engine, "_mbh_fk_listener", False):
        event.listen(Engine, "connect", _enable_sqlite_fk)
        Engine._mbh_fk_listener = True

    _register_jwt_callbacks(app)
    _register_blueprints(app)
    _register_security_headers(app)
    _register_cli(app)

    from .tasks.celery_app import make_celery

    make_celery(app)
    from .tasks import maintenance  # noqa: F401  (register tasks)
    from .sockets import register_socket_handlers

    register_socket_handlers(socketio)

    from .utils.errors import register_error_handlers

    register_error_handlers(app)

    if app.config["SERVERLESS"]:
        _register_request_maintenance(app)

    @app.teardown_appcontext
    def _shutdown_session(_exc=None):
        db.session.remove()

    return app


def _register_blueprints(app: Flask) -> None:
    from .routes.auth import bp as auth_bp
    from .routes.domains import bp as domains_bp
    from .routes.mailboxes import bp as mailboxes_bp
    from .routes.messages import bp as messages_bp
    from .routes.messages import otp_bp
    from .routes.push import bp as push_bp
    from .routes.system import bp as system_bp
    from .webhooks.routes import bp as webhooks_bp

    for bp in (auth_bp, domains_bp, mailboxes_bp, messages_bp, otp_bp, push_bp, system_bp,
               webhooks_bp):
        app.register_blueprint(bp)


def _register_jwt_callbacks(app: Flask) -> None:
    from .models import RevokedToken

    @jwt.token_in_blocklist_loader
    def _is_revoked(_header, payload):
        return db.session.get(RevokedToken, payload["jti"]) is not None

    def _unauth(message: str):
        return jsonify({"error": {"code": "unauthorized", "message": message}}), 401

    jwt.unauthorized_loader(lambda reason: _unauth("Authentication required."))
    jwt.invalid_token_loader(lambda reason: _unauth("Invalid session."))
    jwt.expired_token_loader(lambda h, p: _unauth("Session expired. Please sign in again."))
    jwt.revoked_token_loader(lambda h, p: _unauth("Session has been signed out."))


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'none'; frame-ancestors 'none'")
        return resp


def _register_request_maintenance(app: Flask) -> None:
    """Without Celery beat, run expiry on API traffic (at most every 30 seconds)."""
    import time

    from .tasks.maintenance import (
        cleanup_security_tables_impl,
        expire_mailboxes_impl,
        purge_expired_messages_impl,
    )

    last_run = {"purge": 0.0, "cleanup": 0.0}

    @app.before_request
    def _maintain():
        now = time.monotonic()
        if last_run["purge"] and now - last_run["purge"] < 30:
            return
        last_run["purge"] = now
        try:
            purge_expired_messages_impl()
            expire_mailboxes_impl()
            if not last_run["cleanup"] or now - last_run["cleanup"] > 3600:
                last_run["cleanup"] = now
                cleanup_security_tables_impl()
        except Exception:
            db.session.rollback()
            logging.getLogger("mailbox_hub").exception("Request-time maintenance failed")


def _register_cli(app: Flask) -> None:
    @app.cli.command("create-owner")
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_owner(email: str, password: str):
        """Create the single owner account from the command line."""
        from sqlalchemy import func, select

        from .models import User
        from .utils.security import hash_password, validate_password_strength
        from .utils.time import utcnow

        if (db.session.scalar(select(func.count(User.id))) or 0) > 0:
            raise click.ClickException("An owner account already exists.")
        if err := validate_password_strength(password):
            raise click.ClickException(err)
        db.session.add(User(email=email.strip().lower(), password_hash=hash_password(password),
                            password_changed_at=utcnow()))
        db.session.commit()
        click.echo(f"Owner {email} created.")

    @app.cli.command("purge-expired")
    def purge_expired():
        """Run message expiry once (normally done by Celery beat)."""
        from .tasks.maintenance import expire_mailboxes_impl, purge_expired_messages_impl

        click.echo(f"Purged {purge_expired_messages_impl()} messages; "
                   f"expired {expire_mailboxes_impl()} mailboxes.")
