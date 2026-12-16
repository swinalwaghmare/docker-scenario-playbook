#!/bin/sh
set -e
echo "Starting with environment: ${APP_ENV:-dev}"
APP_ENV="${APP_ENV:-dev}" envsubst '$APP_ENV' < /config/config.template.yaml > /tmp/config.yaml
exec docker-entrypoint.sh "$@"