#!/bin/bash
# Initialisation du cluster PostgreSQL local (exécuté une seule fois à la création du volume).
# - base "cod"    : données métier, propriétaire cod_owner, runtime cod_app (RLS)
# - base "authdb" : service d'authentification GoTrue (schéma auth)
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
  CREATE ROLE cod_owner LOGIN PASSWORD '${DB_OWNER_PASSWORD}';
  CREATE ROLE cod_app LOGIN PASSWORD '${DB_APP_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  CREATE DATABASE cod OWNER cod_owner;
  CREATE DATABASE cod_test OWNER cod_owner;

  CREATE ROLE supabase_auth_admin LOGIN PASSWORD '${AUTH_DB_PASSWORD}' NOINHERIT;
  CREATE DATABASE authdb OWNER supabase_auth_admin;
SQL

for db in cod cod_test; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" <<-SQL
    REVOKE ALL ON SCHEMA public FROM PUBLIC;
    ALTER SCHEMA public OWNER TO cod_owner;
    GRANT USAGE ON SCHEMA public TO cod_app;
    REVOKE CREATE ON SCHEMA public FROM cod_app;
SQL
done

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname authdb <<-SQL
  CREATE SCHEMA IF NOT EXISTS auth AUTHORIZATION supabase_auth_admin;
  ALTER ROLE supabase_auth_admin SET search_path = auth;
  -- Rôles attendus par certaines migrations GoTrue (sans connexion)
  DO \$\$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN CREATE ROLE anon NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN CREATE ROLE service_role NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dashboard_user') THEN CREATE ROLE dashboard_user NOLOGIN; END IF;
  END \$\$;
SQL
