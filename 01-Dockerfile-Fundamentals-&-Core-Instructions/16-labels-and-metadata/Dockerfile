FROM nginx:1.25-alpine

ARG BUILD_DATE=unknown
ARG GIT_COMMIT=unknown
ARG VERSION=1.0.0

LABEL org.opencontainers.image.title="My Web App"
LABEL org.opencontainers.image.version="${VERSION}"
LABEL org.opencontainers.image.created="${BUILD_DATE}"
LABEL org.opencontainers.image.revision="${GIT_COMMIT}"
LABEL org.opencontainers.image.source="https://github.com/swinalwaghmare/docker-scenario-playbook"
LABEL org.opencontainers.image.vendor="Apex INC"

COPY nginx.conf /etc/nginx/nginx.conf
COPY dist/ /usr/share/nginx/html/
EXPOSE 80