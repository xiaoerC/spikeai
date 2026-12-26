#!/usr/bin/env bash
set -euo pipefail

# 幂等初始化 SpikeAI v2 数据库扩展（pgvector / uuid-ossp）与运行时最小权限角色（spikeai_app）。
# 运行时角色与迁移 Owner 账号（spikeai_migrator）严格隔离：无建表/DDL 权限。

APP_USER="${POSTGRES_APP_USER:-spikeai_app}"
APP_PASSWORD="${POSTGRES_APP_PASSWORD:-}"
TARGET_DB="${POSTGRES_DB:-spikeai_v2}"
MIGRATOR_USER="${POSTGRES_USER:-spikeai_migrator}"

if [ -z "${APP_PASSWORD}" ]; then
  echo "[spikeai-pg-init] POSTGRES_APP_PASSWORD 未配置，拒绝创建运行时应用角色" >&2
  exit 1
fi

if ! [[ "${APP_USER}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
  echo "[spikeai-pg-init] POSTGRES_APP_USER 含非法标识符字符: ${APP_USER}" >&2
  exit 1
fi

if ! [[ "${MIGRATOR_USER}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
  echo "[spikeai-pg-init] POSTGRES_USER 含非法标识符字符: ${MIGRATOR_USER}" >&2
  exit 1
fi

ESCAPED_PASSWORD="${APP_PASSWORD//\'/\'\'}"
ESCAPED_DB="${TARGET_DB//\"/\"\"}"

psql -v ON_ERROR_STOP=1 --username "${MIGRATOR_USER}" --dbname "${TARGET_DB}" <<EOSQL
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
EOSQL

if [ "${APP_USER}" = "${MIGRATOR_USER}" ]; then
  echo "[spikeai-pg-init] POSTGRES_APP_USER 与 POSTGRES_USER 相同，跳过独立运行时角色创建"
  exit 0
fi

psql -v ON_ERROR_STOP=1 --username "${MIGRATOR_USER}" --dbname "${TARGET_DB}" <<EOSQL
SELECT CASE
  WHEN EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '${APP_USER}') THEN
    format(
      'ALTER ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION',
      '${APP_USER}',
      '${ESCAPED_PASSWORD}'
    )
  ELSE
    format(
      'CREATE ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION',
      '${APP_USER}',
      '${ESCAPED_PASSWORD}'
    )
END
\gexec

GRANT CONNECT ON DATABASE "${ESCAPED_DB}" TO "${APP_USER}";
GRANT USAGE ON SCHEMA public TO "${APP_USER}";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "${APP_USER}";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "${APP_USER}";
ALTER DEFAULT PRIVILEGES FOR ROLE "${MIGRATOR_USER}" IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "${APP_USER}";
ALTER DEFAULT PRIVILEGES FOR ROLE "${MIGRATOR_USER}" IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO "${APP_USER}";
EOSQL
