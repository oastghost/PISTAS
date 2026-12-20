# Build context is app. Load balancer between the frontends and the 3 backends. Internal only.
# Two containers run this image: nginx and nginx2, both active.
FROM nginx:1.27-alpine
COPY nginx/nginx.conf /etc/nginx/nginx.conf
HEALTHCHECK --interval=5s --timeout=3s --retries=5 CMD wget -q -O /dev/null http://127.0.0.1/gateway-health || exit 1
