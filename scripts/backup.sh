#!/usr/bin/env bash
# backup.sh — Hive platform daily backup
#
# What it backs up:
#   1. PostgreSQL database (pg_dump → compressed SQL)
#   2. projects/ directory (MEMORY.md, config.yaml, date-logs, SCOUTS_REGISTRY.md)
#
# Retention: keeps last 7 days; older files are deleted automatically.
#
# Usage:
#   ./scripts/backup.sh [BACKUP_DIR]
#
#   BACKUP_DIR defaults to /var/backups/hive (override via $HIVE_BACKUP_DIR or arg)
#
# Cron (runs daily at 02:15 local time — off-peak, avoids the :00/:30 surge):
#   15 2 * * * /opt/openhive/scripts/backup.sh >> /var/log/hive-backup.log 2>&1
#
# Required env vars (can be set in .env or the cron environment):
#   DB_HOST      — Postgres host        (default: localhost)
#   DB_PORT      — Postgres port        (default: 5432)
#   DB_NAME      — Database name        (default: hive)
#   DB_USER      — Database user        (default: hive)
#   DB_PASSWORD  — Database password    (required)
#   HIVE_PROJECTS_DIR — path to projects/ dir (default: ./.runtime/projects)

set -euo pipefail

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BACKUP_DIR="${1:-${HIVE_BACKUP_DIR:-/var/backups/hive}}"
TIMESTAMP="$(date +%Y-%m-%dT%H%M%S)"
RETAIN_DAYS=7

DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-hive}"
DB_USER="${DB_USER:-hive}"
DB_PASSWORD="${DB_PASSWORD:?DB_PASSWORD must be set}"

PROJECTS_DIR="${HIVE_PROJECTS_DIR:-$(dirname "$0")/../.runtime/projects}"

DB_BACKUP_DIR="${BACKUP_DIR}/db"
PROJECTS_BACKUP_DIR="${BACKUP_DIR}/projects"

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

mkdir -p "${DB_BACKUP_DIR}" "${PROJECTS_BACKUP_DIR}"

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

log "Starting Hive backup (timestamp: ${TIMESTAMP})"

# ---------------------------------------------------------------------------
# 1. PostgreSQL dump
# ---------------------------------------------------------------------------

DB_FILE="${DB_BACKUP_DIR}/hive-${TIMESTAMP}.sql.gz"

log "Dumping database ${DB_NAME}@${DB_HOST}:${DB_PORT} → ${DB_FILE}"

PGPASSWORD="${DB_PASSWORD}" pg_dump \
    --host="${DB_HOST}" \
    --port="${DB_PORT}" \
    --username="${DB_USER}" \
    --no-password \
    --format=plain \
    --clean \
    --if-exists \
    "${DB_NAME}" | gzip --best > "${DB_FILE}"

log "Database dump complete: $(du -sh "${DB_FILE}" | cut -f1)"

# ---------------------------------------------------------------------------
# 2. projects/ directory (MEMORY.md, config.yaml, date-logs, registries)
# ---------------------------------------------------------------------------

PROJ_FILE="${PROJECTS_BACKUP_DIR}/projects-${TIMESTAMP}.tar.gz"

if [ -d "${PROJECTS_DIR}" ]; then
    log "Archiving projects directory → ${PROJ_FILE}"
    tar --create --gzip \
        --file="${PROJ_FILE}" \
        --directory="$(dirname "${PROJECTS_DIR}")" \
        "$(basename "${PROJECTS_DIR}")"
    log "Projects archive complete: $(du -sh "${PROJ_FILE}" | cut -f1)"
else
    log "WARNING: projects directory not found at ${PROJECTS_DIR}, skipping"
fi

# ---------------------------------------------------------------------------
# 3. Retention — delete files older than RETAIN_DAYS
# ---------------------------------------------------------------------------

log "Pruning backups older than ${RETAIN_DAYS} days"

find "${DB_BACKUP_DIR}" -name "hive-*.sql.gz" -mtime "+${RETAIN_DAYS}" -delete
find "${PROJECTS_BACKUP_DIR}" -name "projects-*.tar.gz" -mtime "+${RETAIN_DAYS}" -delete

# Report remaining files
DB_COUNT=$(find "${DB_BACKUP_DIR}" -name "hive-*.sql.gz" | wc -l | tr -d ' ')
PROJ_COUNT=$(find "${PROJECTS_BACKUP_DIR}" -name "projects-*.tar.gz" | wc -l | tr -d ' ')

log "Backup complete. DB files retained: ${DB_COUNT}, project archives retained: ${PROJ_COUNT}"
