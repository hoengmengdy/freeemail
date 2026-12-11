# --- Build the React frontend ---------------------------------------------------
FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Serve it with Nginx (also the reverse proxy for the API) -------------------
FROM nginx:1.27-alpine
RUN apk add --no-cache openssl
COPY --from=build /src/dist /usr/share/nginx/html
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY docker/nginx-entrypoint.sh /docker-entrypoint.d/05-bootstrap-cert.sh
RUN chmod +x /docker-entrypoint.d/05-bootstrap-cert.sh
