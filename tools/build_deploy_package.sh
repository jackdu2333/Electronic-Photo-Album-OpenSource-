#!/usr/bin/env bash
#
# 部署打包脚本 —— 根治「git archive 不含前端构建产物导致首页 503」。
#
# 展示页只由 React 引擎渲染，构建产物 static/frame/ 不进 git（见 .gitignore）。
# 直接用 `git archive HEAD` 打包会漏掉它，部署后首页返回 503。本脚本强制
# 「先构建前端 → 校验产物 → 再打包」，并把 static/frame/ 一并纳入交付包。
#
# 用法：
#   bash tools/build_deploy_package.sh            # 构建并打包到 output/deploy/
#   SKIP_BUILD=1 bash tools/build_deploy_package.sh   # 复用已有构建产物（须已存在）
#
# 产物：output/deploy/photo-frame-deploy-<sha>-<timestamp>.tar.gz
# 打包后按脚本末尾的「部署验收清单」在服务器侧核对。
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

SHA="$(git rev-parse --short HEAD 2>/dev/null || echo nogit)"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_DIR="$REPO/output/deploy"
PKG="$OUT_DIR/photo-frame-deploy-${SHA}-${STAMP}.tar.gz"
mkdir -p "$OUT_DIR"

echo "==> [1/4] 构建 React 前端"
if [[ "${SKIP_BUILD:-0}" == "1" ]]; then
    echo "    SKIP_BUILD=1，复用已有构建产物"
else
    ( cd frontend && npm ci && npm run build )
fi

echo "==> [2/4] 校验前端构建产物"
if [[ ! -f static/frame/manifest.json ]]; then
    echo "    ✗ 缺少 static/frame/manifest.json —— 前端未构建成功，终止打包。" >&2
    exit 1
fi
if ! ls static/frame/assets/index-*.js >/dev/null 2>&1; then
    echo "    ✗ 缺少 static/frame/assets/index-*.js —— 前端产物不完整，终止打包。" >&2
    exit 1
fi
echo "    ✓ manifest.json 与 index 入口产物就绪"

echo "==> [3/4] 打包交付物（含 static/frame，排除数据/密钥/依赖）"
# 交付包只含运行所需代码与前端产物；照片、数据库、密钥、日志、虚拟环境一律排除。
# COPYFILE_DISABLE 是 macOS 与 GNU tar 通吃的写法：macOS 上不把扩展属性打成 ._ 文件，
# 在 Linux 上只是个被忽略的环境变量（`--disable-copyfile` 是 BSD tar 专属，GNU tar 会报错）。
COPYFILE_DISABLE=1 tar \
    --exclude='.git' \
    --exclude='venv' --exclude='.venv' \
    --exclude='frontend/node_modules' --exclude='desktop/node_modules' \
    --exclude='static/photos' --exclude='uploads' \
    --exclude='*.db' --exclude='*.db-shm' --exclude='*.db-wal' \
    --exclude='photo_metadata.json' --exclude='messages.json' \
    --exclude='.env' \
    --exclude='logs' --exclude='cache' --exclude='output' \
    --exclude='__pycache__' --exclude='.pytest_cache' --exclude='.ruff_cache' \
    --exclude='.workbuddy' --exclude='.playwright-mcp' \
    --exclude='desktop/dist' --exclude='android_project/.gradle' \
    --exclude='android_project/app/build' --exclude='deploy/releases' \
    -czf "$PKG" \
    app.py config.py auth.py extensions.py \
    routes services models shared templates static \
    requirements.txt requirements.lock pyproject.toml \
    Dockerfile docker-compose.yml .dockerignore .env.example \
    tools/initial_scan.py tools/manage_users.py tools/ai_auto_analyze.py

echo "==> [4/4] 完成"
echo "    交付包：$PKG"
echo "    大小：$(du -h "$PKG" | cut -f1)"
cat <<'EOF'

──────────────── 部署验收清单（服务器侧） ────────────────
1. 备份当前版本（保留 .env / logs / 数据目录不动）：
     tar -czf backups/before-$(date +%Y%m%d%H%M%S).tar.gz <代码目录>
2. 解包覆盖代码目录，但【不要覆盖 .env】：
     tar -xzf photo-frame-deploy-*.tar.gz -C <代码目录>
3. 多 worker 部署确认 .env 含 PHOTO_SCAN_ON_STARTUP=false，并在启动前执行一次：
     <venv>/bin/python tools/initial_scan.py
4. 安装/更新依赖（requirements.lock 固定版本）后重启服务。
5. 健康检查必须全绿，尤其 frontend_assets：
     curl -s http://127.0.0.1:<port>/health | grep frontend_assets
   期望 "frontend_assets": "ok"；若 error 说明前端产物缺失，首页会 503。
6. 首页应返回 200 且含 frame-root（React 挂载点），而非 503 纯文本：
     curl -s http://127.0.0.1:<port>/ | grep frame-root
──────────────────────────────────────────────────────────
EOF