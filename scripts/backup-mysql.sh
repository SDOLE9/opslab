#!/usr/bin/env bash
# OpsLab MySQL 备份脚本（db01 -> 本地 + 远程 db02）
# 功能：mysqldump 一致性备份 opslab -> gzip -> 校验 -> scp 到 db02 -> 清理 7 天前旧备份
# 部署：/usr/local/bin/opslab-backup-mysql.sh，由 opslab-backup.timer 每天 02:00 触发
set -euo pipefail
umask 077   # 备份含业务数据，本地/远端文件权限均为 600

BACKUP_DIR="/data/backup/mysql"
REMOTE_USER="ops"
REMOTE_HOST="192.168.100.32"
REMOTE_DIR="/data/backup/mysql"
DB_NAME="opslab"
RETENTION_DAYS=7
MYCNF="/root/.opslab-backup.cnf"

TS="$(date +%Y%m%d-%H%M%S)"
FILE="opslab-${TS}.sql.gz"

mkdir -p "$BACKUP_DIR"
echo "[$(date '+%F %T')] 开始备份 ${DB_NAME} -> ${FILE}"

# --single-transaction：InnoDB 一致性快照，不锁表；--routines/--triggers/--events 保证对象完整
mysqldump --defaults-extra-file="$MYCNF" \
  --single-transaction --routines --triggers --events \
  --default-character-set=utf8mb4 "$DB_NAME" \
  | gzip -9 > "${BACKUP_DIR}/${FILE}.tmp"
mv "${BACKUP_DIR}/${FILE}.tmp" "${BACKUP_DIR}/${FILE}"

gzip -t "${BACKUP_DIR}/${FILE}"
( cd "$BACKUP_DIR" && sha256sum "$FILE" > "${FILE}.sha256" )

echo "[$(date '+%F %T')] 同步到 ${REMOTE_HOST}:${REMOTE_DIR}"
scp -q -o BatchMode=yes -o StrictHostKeyChecking=no \
  "${BACKUP_DIR}/${FILE}" "${BACKUP_DIR}/${FILE}.sha256" \
  "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/"
ssh -o BatchMode=yes -o StrictHostKeyChecking=no "${REMOTE_USER}@${REMOTE_HOST}" \
  "chmod 600 '${REMOTE_DIR}/${FILE}' '${REMOTE_DIR}/${FILE}.sha256'"

# 清理本地与远端超过保留期的备份
find "$BACKUP_DIR" -maxdepth 1 -type f \
  \( -name 'opslab-*.sql.gz' -o -name 'opslab-*.sql.gz.sha256' \) \
  -mtime +"${RETENTION_DAYS}" -delete
ssh -o BatchMode=yes -o StrictHostKeyChecking=no "${REMOTE_USER}@${REMOTE_HOST}" \
  "find '${REMOTE_DIR}' -maxdepth 1 -type f \( -name 'opslab-*.sql.gz' -o -name 'opslab-*.sql.gz.sha256' \) -mtime +${RETENTION_DAYS} -delete"

SIZE="$(du -h "${BACKUP_DIR}/${FILE}" | awk '{print $1}')"
echo "[$(date '+%F %T')] 备份完成: ${BACKUP_DIR}/${FILE} (${SIZE})"
