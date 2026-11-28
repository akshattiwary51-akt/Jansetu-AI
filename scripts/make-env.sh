#!/bin/sh
# Writes a .env with random secrets. Refuses to overwrite.
set -eu
cd "$(dirname "$0")/.."
[ -e .env ] && { echo ".env already exists"; exit 1; }
rand() { openssl rand -hex "$1"; }
umask 077
cat > .env <<ENV
APP_ENV=development
SECRET_KEY=$(rand 32)
JWT_SECRET_KEY=$(rand 32)
POSTGRES_PASSWORD=$(rand 16)
MINIO_ROOT_USER=jansetu-$(rand 4)
MINIO_ROOT_PASSWORD=$(rand 16)
DEMO_PASSWORD=Demo-$(rand 6)-1
COOKIE_SECURE=false
WEB_PORT=8080
ENV
echo "Created .env. Demo password: $(grep '^DEMO_PASSWORD=' .env | cut -d= -f2)"
