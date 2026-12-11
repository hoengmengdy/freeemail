"""Celery application bound to the Flask app context.

Run a worker:   celery -A celery_worker:celery worker -l info
Run the beat:   celery -A celery_worker:celery beat -l info
"""
from celery import Celery, Task


def make_celery(app) -> Celery:
    class FlaskTask(Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery_app = Celery(app.import_name, task_cls=FlaskTask)
    celery_app.conf.update(
        broker_url=app.config["CELERY_BROKER_URL"],
        result_backend=app.config["CELERY_RESULT_BACKEND"],
        task_always_eager=app.config["CELERY_TASK_ALWAYS_EAGER"],
        task_eager_propagates=True,
        task_ignore_result=True,
        timezone="UTC",
        enable_utc=True,
        broker_connection_retry_on_startup=True,
        beat_schedule={
            "purge-expired-messages": {
                "task": "mailbox_hub.purge_expired_messages",
                "schedule": float(app.config["PURGE_INTERVAL_SECONDS"]),
            },
            "expire-mailboxes": {
                "task": "mailbox_hub.expire_mailboxes",
                "schedule": 60.0,
            },
            "cleanup-security-tables": {
                "task": "mailbox_hub.cleanup_security_tables",
                "schedule": 3600.0,
            },
        },
    )
    celery_app.set_default()
    app.extensions["celery"] = celery_app
    return celery_app
