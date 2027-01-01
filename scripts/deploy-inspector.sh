#!/usr/bin/env bash
# OpsLab Inspector 发布脚本（在 Jenkins 主机 app02 上以 jenkins 用户运行）
# 用法：bash deploy-inspector.sh <release_id> <source_inspector_dir>
# 流程：打包源码 -> scp 到 app01/app02 -> 解压到 /opt/opslab/releases/<id> -> 切换 current 软链
#       -> 重启 systemd 服务 -> 健康检查（GET /login 必须 200）-> 任一节点失败则全部回滚
set -euo pipefail

RELEASE="${1:?用法: deploy-inspector.sh <release_id> <source_dir>}"
SRC_DIR="${2:?用法: deploy-inspector.sh <release_id> <source_dir>}"
NODES="192.168.100.21 192.168.100.22"
SSH_OPTS="-o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=5"
TARBALL="/tmp/opslab-inspector-${RELEASE}.tar.gz"

echo "发布版本: ${RELEASE}"
echo "源码目录: ${SRC_DIR}"

# 打包（排除本地虚拟环境、本地配置、数据库、缓存）
tar -C "${SRC_DIR}" \
  --exclude='__pycache__' --exclude='*.pyc' --exclude='.venv' \
  --exclude='.env' --exclude='opslab.db' --exclude='.pytest_cache' \
  -czf "${TARBALL}" .

# 1) 分发并解压到每个节点的 releases/<id>/inspector
# 注意：目标文件名用 .tgz 与本地 TARBALL（.tar.gz）区分，避免 Jenkins 与部署目标为同一台机器时 scp 源/目标同名冲突
for h in ${NODES}; do
  echo "--- [分发] ${h} ---"
  ssh ${SSH_OPTS} ops@${h} "sudo mkdir -p /opt/opslab/releases/${RELEASE}/inspector"
  scp -q ${SSH_OPTS} "${TARBALL}" "ops@${h}:/tmp/opslab-inspector-${RELEASE}.tgz"
  ssh ${SSH_OPTS} ops@${h} "sudo tar -xzf /tmp/opslab-inspector-${RELEASE}.tgz -C /opt/opslab/releases/${RELEASE}/inspector && sudo chown -R opslab:opslab /opt/opslab/releases/${RELEASE} && sudo rm -f /tmp/opslab-inspector-${RELEASE}.tgz"
done
rm -f "${TARBALL}"

# 2) 切换软链 + 重启 + 健康检查；任一失败回滚所有节点
declare -A PREV
for h in ${NODES}; do
  PREV[${h}]=$(ssh ${SSH_OPTS} ops@${h} "readlink -f /opt/opslab/current 2>/dev/null || true")
done

for h in ${NODES}; do
  echo "--- [切换] ${h} -> releases/${RELEASE} ---"
  ssh ${SSH_OPTS} ops@${h} "sudo ln -sfn /opt/opslab/releases/${RELEASE} /opt/opslab/current && sudo systemctl restart opslab-inspector"
done

sleep 3
FAILED=0
for h in ${NODES}; do
  CODE=$(ssh ${SSH_OPTS} ops@${h} "curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:5000/login || true")
  if [ "${CODE}" = "200" ]; then
    echo "--- [健康检查] ${h} HTTP ${CODE} OK ---"
  else
    echo "--- [健康检查] ${h} HTTP ${CODE} 失败！ ---"
    FAILED=1
  fi
done

if [ "${FAILED}" -ne 0 ]; then
  echo "===== 健康检查失败，开始回滚 ====="
  for h in ${NODES}; do
    if [ -n "${PREV[${h}]:-}" ]; then
      echo "回滚 ${h} -> ${PREV[${h}]}"
      ssh ${SSH_OPTS} ops@${h} "sudo ln -sfn ${PREV[${h}]} /opt/opslab/current && sudo systemctl restart opslab-inspector"
    fi
  done
  sleep 2
  for h in ${NODES}; do
    echo -n "回滚后 ${h}: HTTP "
    ssh ${SSH_OPTS} ops@${h} "curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 http://127.0.0.1:5000/login || true"
  done
  exit 1
fi

echo "===== 发布成功: ${RELEASE}（app01 + app02 健康检查均 200） ====="
