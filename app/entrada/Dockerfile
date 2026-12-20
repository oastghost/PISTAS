# Build context is app. The entrance: one HTTPS address in front of the two frontends.
FROM nginx:1.27-alpine
RUN apk add --no-cache openssl
COPY entrada/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend/10-selfsigned.sh /docker-entrypoint.d/10-selfsigned.sh
RUN chmod +x /docker-entrypoint.d/10-selfsigned.sh
HEALTHCHECK --interval=5s --timeout=3s --retries=5 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
