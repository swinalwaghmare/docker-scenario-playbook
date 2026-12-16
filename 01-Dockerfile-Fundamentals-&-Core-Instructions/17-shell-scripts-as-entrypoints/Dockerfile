FROM postgres:15-alpine

ARG SCRIPT=entrypoint-fixed.sh

RUN apk add --no-cache gettext

COPY docker-entrypoint-initdb.d/ /docker-entrypoint-initdb.d/

COPY config.template.yaml /config/config.template.yaml

COPY --chmod=755 ${SCRIPT} /entrypoint.sh

VOLUME ["/var/lib/postgresql/data"]

EXPOSE 5432

ENTRYPOINT [ "/entrypoint.sh" ]

CMD ["postgres"]