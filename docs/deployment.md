# 部署指南

本文档介绍 Digital Photo Frame 的多种部署方式。

---

## 部署方式对比

| 方式 | 适用场景 | 难度 | 推荐度 |
|------|----------|------|--------|
| **Docker 部署** | **容器化环境、家用 NAS、CI/CD** | **⭐⭐** | **⭐⭐⭐⭐⭐** |
| **Electron 桌面客户端** | **家庭 PC/Mac、旧电脑改造、直读本地相册** | **⭐** | **⭐⭐⭐⭐⭐** |
| 宝塔面板部署 | 阿里云/腾讯云云服务器 | ⭐⭐ | ⭐⭐⭐⭐ |
| 本地命令行运行 | 开发测试、本地调试 | ⭐ | ⭐⭐⭐ |
| Railway / Render | 快速云端演示、免费配额 | ⭐⭐⭐ | ⭐⭐ |

---

## 方式一：Docker 部署（推荐，全平台）

### 前置要求
- Docker 20.10+
- Docker Compose 2.0+

> **💡 说明**：项目的 `Dockerfile` 采用现代多阶段构建（Node 22 自动编译 React 19 前端展示引擎并生成 `static/frame/`，随后在 Python 3.11 环境中组装服务），无需宿主机预装 Node.js 或手动构建前端。

### 步骤

#### 1. 克隆项目
```bash
git clone https://github.com/jackdu2333/Electronic-Photo-Album-OpenSource-.git
cd Electronic-Photo-Album-OpenSource-
```

#### 2. 配置环境变量
```bash
cp .env.example .env
```

编辑 `.env` 文件，至少修改以下配置：
```bash
# 生成安全的 SECRET_KEY
# 在终端运行：python -c "import secrets; print(secrets.token_hex(32))"
SECRET_KEY=your-secret-key-here

# 修改管理员账户和密码
ADMIN_USERS=admin:your-secure-password

# 可选：宝宝信息
BABY_NAME=宝宝名字
BABY_BIRTHDAY=YYYY-MM-DD

# 推荐：7x24 运行时给 SQLite 预留锁等待时间
SQLITE_BUSY_TIMEOUT_MS=10000
```

#### 3. 创建数据目录
```bash
mkdir -p data logs
```

#### 4. 启动容器
```bash
docker-compose up -d
```

#### 5. 验证运行状态
```bash
docker-compose ps
docker-compose logs -f
```

#### 6. 访问应用
打开浏览器访问 `http://localhost:5000`（或你配置的端口）

---

## 方式二：本地桌面客户端（家庭 PC / Mac 极简使用）

适合希望把家中的 Mac Mini、旧笔记本或 Windows 迷你主机变成相框的用户。

### 特色
- 🚀 **内嵌后端**：桌面客户端内嵌 Flask 服务，首次启动全自动探测并配置 Python 虚拟环境与依赖。
- 📂 **直读本地照片**：直接选择电脑现有的相片目录（通过 `DESKTOP_PHOTO_FOLDERS`），无需将成千上万张照片重复上传或拷贝。

### 构建与运行

1. 进入桌面端目录：
```bash
cd desktop
npm install
```

2. 本地开发调试：
```bash
npm start
```

3. 打包安装包：
```bash
# macOS (DMG)
npm run build

# Windows (NSIS Installer)
npm run build:win

# Linux (AppImage / deb)
npm run build:linux
```

---

## 方式三：本地命令行运行（开发与调试）

### 前置要求
- Python 3.9+（推荐 3.11+）
- Node.js 18+（用于构建前端 React 展示引擎）

### 步骤

#### 1. 克隆项目
```bash
git clone https://github.com/jackdu2333/Electronic-Photo-Album-OpenSource-.git
cd Electronic-Photo-Album-OpenSource-
```

#### 2. 创建虚拟环境并安装 Python 依赖
```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
# 或
venv\Scripts\activate     # Windows

pip install -r requirements.txt
```

#### 3. 构建前端 React 展示引擎
```bash
cd frontend
npm install
npm run build      # 打包生成 static/frame/ 资产
cd ..
```

> **💡 前端引擎提示**：应用以 React 19 现代引擎呈现 20 套展示样式。旧展示模板与 `?engine=legacy` 回退已移除；若未构建前端资产，访问展示页将返回 503 明确提示，请务必先完成前端构建。

#### 4. 配置环境变量
```bash
cp .env.example .env
# 编辑 .env 文件
```

#### 5. 运行应用
```bash
python app.py
```

或使用 gunicorn（生产环境）：
```bash
gunicorn --bind 0.0.0.0:5000 --workers 3 --threads 4 --worker-class gthread app:app
```

#### 6. 访问应用
打开浏览器访问 `http://localhost:5000`

---

## 方式四：宝塔面板部署（云服务器）

适用于阿里云、腾讯云等云服务器用户。

**步骤概览**：
1. 安装 Python 3.11
2. 克隆项目并构建前端 (`cd frontend && npm install && npm run build`)
3. 创建虚拟环境与安装依赖
4. 配置环境变量
5. 宝塔 Python 项目管理器添加项目
6. Nginx 反向代理配置

**详细步骤请参考**: [宝塔面板部署指南](Baota-deployment.md)

---

## 方式五：Railway 云平台部署

### 步骤

#### 1. 准备 Railway 账户
访问 [Railway](https://railway.app/) 注册并登录

#### 2. 创建新项目
1. 点击 "New Project"
2. 选择 "Deploy from GitHub repo"
3. 授权并选择你的仓库

#### 3. 配置环境变量
在 Railway 面板中添加以下变量：
- `SECRET_KEY`: 随机生成的密钥
- `ADMIN_USERS`: 管理员账户
- `BABY_NAME`: 宝宝名字（可选）
- `BABY_BIRTHDAY`: 宝宝生日（可选）
- `WEATHER_LAT`: 纬度
- `WEATHER_LON`: 经度

#### 4. 配置持久化存储
添加 Volume：
- Mount Path: `/app/data`
- 或添加 PostgreSQL/Railway 数据库

#### 5. 部署
Railway 会自动构建和部署，完成后会提供公网 URL

---

## 方式六：Render 云平台部署

### 步骤

#### 1. 准备 Render 账户
访问 [Render](https://render.com/) 注册并登录

#### 2. 创建 Web Service
1. 点击 "New +" → "Web Service"
2. 连接你的 GitHub 仓库

#### 3. 配置
- **Name**: digital-photo-frame
- **Region**: 选择最近的地区
- **Branch**: main
- **Root Directory**: 留空
- **Runtime**: Python 3
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `gunicorn --bind 0.0.0.0:$PORT app:app`

#### 4. 环境变量
添加与 Railway 相同的环境变量

#### 5. 部署
点击 "Create Web Service"，等待部署完成

---

## 反向代理配置

### Nginx 配置示例

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # 允许上传大文件 (根据需要调整)
        client_max_body_size 200M;
    }

    # 静态资源不经过认证层（重要！）
    location ~* ^/static/photos/ {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
    }
}
```

### Caddy 配置示例

```caddyfile
your-domain.com {
    reverse_proxy localhost:5000
}
```

---

## HTTPS 配置

### 使用 Let's Encrypt

```bash
# 安装 certbot
sudo apt install certbot python3-certbot-nginx

# 获取证书
sudo certbot --nginx -d your-domain.com
```

---

## 数据备份

### Docker 部署
```bash
# 备份数据目录
tar -czf backup-$(date +%Y%m%d).tar.gz data/
```

### 本地部署
备份以下文件和目录：
```bash
# 数据库
photos.db
photo_metadata.json
messages.json

# 照片文件
static/photos/

# 日志（可选）
logs/
```

---

## 运行期监控建议

如果你准备把这个项目长期跑在旧平板、迷你主机或家用服务器上，建议至少关注下面三类指标：

### 1. 索引重建耗时
- 关注日志里后台索引重建是否越来越慢
- 如果重建耗时持续上升，通常说明照片数量变多了，或者磁盘性能开始变差
- 建议定期查看 `logs/app.log`

### 2. 数据库错误次数
- 重点观察是否频繁出现 `database is locked`、`SQLite` 相关异常或写入失败
- 如果偶发出现，可以适当提高 `SQLITE_BUSY_TIMEOUT_MS`
- 如果频繁出现，说明设备性能、并发量或存储介质可能已经接近瓶颈

### 3. 磁盘剩余空间
- 健康检查接口 `/health` 已经会返回剩余空间状态
- 建议定期访问或接入监控，避免照片目录、日志目录或数据库把磁盘写满
- 长时间运行设备最好至少保留几 GB 可用空间

一个简单的家用巡检习惯是：
- 每周看一次 `docker-compose logs` 或 `logs/app.log`
- 每月确认一次 `/health`
- 当上传速度变慢、留言失败或照片更新不及时时，优先检查数据库错误和磁盘空间

---

## 故障排查

### 容器无法启动
```bash
# 查看日志
docker-compose logs

# 检查端口占用
docker-compose ps
```

### 数据库错误
```bash
# 删除并重建数据库（注意备份！）
rm photos.db
docker-compose restart
```

### 权限问题
```bash
# 修复目录权限
sudo chown -R $USER:$USER data/ logs/
```

---

## 性能优化

### 生产环境建议
1. 使用 gunicorn 代替 Flask 内置服务器
2. 配置 Nginx 作为反向代理
3. 启用 Redis 缓存（如支持）
4. 定期备份数据

### 资源配置
| 规模 | CPU | 内存 | 适用场景 |
|------|-----|------|----------|
| 小型 | 1 核 | 512MB | 家庭使用，<1000 张照片 |
| 中型 | 2 核 | 1GB  | 小型企业，<10000 张照片 |
| 大型 | 4 核 | 2GB  | 多用户使用，>10000 张照片 |

---

## 更新应用

### Docker 部署
```bash
git pull
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

### 本地部署
```bash
git pull
pip install -r requirements.txt
# 重启服务
```

---

如有问题，请在 GitHub 提交 Issue 或查看 [常见问题](../README.md#常见问题)
