#!/usr/bin/env sh
# Creates the test database used by backend tests inside the Compose Postgres.
set -e
docker compose exec -T db psql -U "${POSTGRES_USER:-lifeos}" -d postgres -c "CREATE DATABASE lifeos_test;" || true
