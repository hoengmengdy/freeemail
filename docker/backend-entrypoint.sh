#!/bin/sh
set -e

case "$1" in
  web)
    echo "Applying database migrations..."
    flask --app wsgi db upgrade
    # Flask-SocketIO in threading mode: one process, many threads.
    # Scale horizontally with more containers + sticky sessions; events are
    # shared through the Redis message queue.
    exec gunicorn --worker-class gthread -w 1 --threads "${GUNICORN_THREADS:-100}" \
      --bind 0.0.0.0:5000 --timeout 60 --graceful-timeout 30 \
      --access-logfile - --forwarded-allow-ips="*" wsgi:app
    ;;
  worker)
    exec celery -A celery_worker:celery worker --loglevel="${LOG_LEVEL:-info}" --concurrency="${CELERY_CONCURRENCY:-2}"
    ;;
  beat)
    exec celery -A celery_worker:celery beat --loglevel="${LOG_LEVEL:-info}" --schedule /tmp/celerybeat-schedule
    ;;
  *)
    exec "$@"
    ;;
esac
