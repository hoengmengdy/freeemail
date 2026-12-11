"""Celery entry point.

    celery -A celery_worker:celery worker -l info
    celery -A celery_worker:celery beat -l info
"""
from app import create_app

flask_app = create_app()
celery = flask_app.extensions["celery"]
