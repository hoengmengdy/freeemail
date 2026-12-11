#!/bin/sh
# Issue the first Let's Encrypt certificate (run once on the VPS after `docker compose up -d`).
#   ./scripts/obtain-certificate.sh you@example.com
set -e
EMAIL="${1:?usage: obtain-certificate.sh <email>}"
. ./.env
docker compose run --rm --entrypoint "" certbot sh -c "rm -rf /etc/letsencrypt/live/${APP_DOMAIN} /etc/letsencrypt/archive/${APP_DOMAIN} /etc/letsencrypt/renewal/${APP_DOMAIN}.conf"
docker compose run --rm --entrypoint "" certbot certbot certonly --webroot -w /var/www/certbot \
  -d "${APP_DOMAIN}" --email "$EMAIL" --agree-tos --no-eff-email --non-interactive
docker compose exec nginx nginx -s reload
echo "Certificate installed for ${APP_DOMAIN}."
