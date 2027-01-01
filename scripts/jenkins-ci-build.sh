#!/usr/bin/env bash
# Jenkins 构建脚本（freestyle job "opslab-deploy" 的 Execute shell 调用）
# 阶段：获取代码 -> 语法检查 -> 部署 app01/app02（含健康检查与失败回滚）
set -euo pipefail

echo "============================================================"
echo "OpsLab Inspector CI/CD  build=${BUILD_NUMBER:-local}  workspace=${WORKSPACE:-/tmp/opslab-ci}"
echo "============================================================"

WS="${WORKSPACE:-/tmp/opslab-ci}"
mkdir -p "${WS}"

echo "===== [Stage 1/3] 获取代码（本地 Git 镜像 /srv/git/opslab.git） ====="
rm -rf "${WS}/src"
git clone -q /srv/git/opslab.git "${WS}/src"
cd "${WS}/src"
echo "当前提交: $(git log -1 --oneline)"

echo "===== [Stage 2/3] 语法检查（venv Python 3.9 + ast.parse，不写 pyc 避免权限问题） ====="
/opt/opslab/venv/bin/python - <<'PY'
import ast, pathlib, sys
bad = 0
for p in sorted(pathlib.Path("inspector").rglob("*.py")):
    try:
        ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
    except SyntaxError as e:
        print(f"语法错误 {p}: {e}")
        bad = 1
sys.exit(bad)
PY
echo "语法检查通过（inspector/**/*.py 全部可解析）"

echo "===== [Stage 3/3] 部署到 app01 / app02（含健康检查与回滚） ====="
bash scripts/deploy-inspector.sh "${BUILD_NUMBER:-local}" "${WS}/src/inspector"

echo "============================================================"
echo "构建部署完成: build=${BUILD_NUMBER:-local}"
echo "============================================================"
