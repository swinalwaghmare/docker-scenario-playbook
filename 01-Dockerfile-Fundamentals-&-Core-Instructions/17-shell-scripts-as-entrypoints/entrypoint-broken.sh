#!/bin/sh
set -e
echo "Starting with environment: ${APP_ENV:-dev}"
exec "$@"