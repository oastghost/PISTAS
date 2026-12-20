# Build context is app. Builds the React app and serves it over HTTPS.
# Two containers run this image (frontend1, frontend2). Each one passes the API to the load balancers (nginx, nginx2).
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM nginx:1.27-alpine
RUN apk add --no-cache openssl
COPY --from=web /web/dist /usr/share/nginx/html
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend/10-selfsigned.sh /docker-entrypoint.d/10-selfsigned.sh
RUN chmod +x /docker-entrypoint.d/10-selfsigned.sh
HEALTHCHECK --interval=5s --timeout=3s --retries=5 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
