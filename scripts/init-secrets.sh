#!/usr/bin/env sh
# Creates the Docker secret files used by docker-compose.prod.yml. Run on the production server, from
# the repo root. Existing files are never overwritten (re-running is safe). Nothing is printed.
#   secrets/postgres_password  generated (40 random alphanumeric characters)
#   secrets/secret_key         generated (64 random alphanumeric characters)
#   secrets/groq_api_key       empty: write your key from https://console.groq.com/keys into it
#   secrets/smtp_password      empty: write it only if SMTP is enabled
# IMPORTANT: postgres_password is applied only when the database volume is first created. Changing the
# file later does not change the database password (use ALTER ROLE ... PASSWORD, then update the file).
set -eu
umask 022
mkdir -p secrets
chmod 700 secrets
# $1 random characters from [A-Za-z0-9] (~5.95 bits each: 48 chars ≈ 285 bits)
rand() { LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c "$1"; }
gen() { [ -s "secrets/$1" ] && echo "kept      secrets/$1" || { rand "$2" > "secrets/$1"; echo "generated secrets/$1"; }; }
empty() { [ -e "secrets/$1" ] && echo "kept      secrets/$1" || { : > "secrets/$1"; echo "created   secrets/$1 (empty - fill in if needed)"; }; }
gen postgres_password 40
gen secret_key 64
empty groq_api_key
empty smtp_password
# The directory (700) keeps other host users out. The files must stay readable (644) because Compose
# bind-mounts them with host permissions and the containers read them as non-root users
# (postgres = uid 999, backend = uid 1000).
chmod 644 secrets/*
