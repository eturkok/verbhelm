#!/bin/sh
# Executed by the PostgreSQL entrypoint on the first initialization of an empty volume.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=app_password="$APP_PASSWORD" <<'SQL'
CREATE ROLE verbhelm_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE SCHEMA AUTHORIZATION verbhelm_app;
ALTER ROLE verbhelm_app SET search_path = verbhelm_app;
SQL
