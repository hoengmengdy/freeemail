"""WSGI / development entry point.

Development:  python wsgi.py
Production:   gunicorn -w 1 --threads 100 -b 0.0.0.0:5000 wsgi:app
(Flask-SocketIO with threading + simple-websocket; scale out with more
containers sharing the Redis message queue and sticky sessions.)
"""
import os

from app import create_app
from app.extensions import socketio

app = create_app()

if __name__ == "__main__":
    socketio.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5100")),
                 debug=app.config["DEBUG"], allow_unsafe_werkzeug=True)
