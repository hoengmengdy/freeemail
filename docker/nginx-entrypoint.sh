#!/bin/sh
# Create a temporary self-signed certificate on first boot so Nginx can start
# before Let's Encrypt has issued the real one. Certbot replaces it.
set -e
LIVE="/etc/letsencrypt/live/${APP_DOMAIN}"
if [ ! -f "$LIVE/fullchain.pem" ]; then
  echo "No certificate for ${APP_DOMAIN} yet - creating a temporary self-signed one."
  mkdir -p "$LIVE"
  openssl req -x509 -nodes -newkey rsa:2048 -days 2 \
    -keyout "$LIVE/privkey.pem" -out "$LIVE/fullchain.pem" \
    -subj "/CN=${APP_DOMAIN}" >/dev/null 2>&1
fi
# Pick up renewed certificates periodically.
( while :; do sleep 12h; nginx -s reload 2>/dev/null || true; done ) &
