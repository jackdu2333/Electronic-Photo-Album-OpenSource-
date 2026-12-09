# Digital Photo Frame - 数字电子相框

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![Docker](https://img.shields.io/badge/Docker-Available-2496ED.svg)
<!-- 后端服务兼容 Python 3.9+（与 pyproject.toml 的 requires-python 一致）；桌面客户端推荐 3.11+ -->
![Flask](https://img.shields.io/badge/Flask-3.0+-red.svg)

一个开源的智能电子相框系统，支持照片幻灯片展示、留言板、智能推荐、多主题切换等功能。适合家庭使用，可将旧平板、电视或显示器改造成智能相框。

**项目文档**：[文档导航](docs/README.md) · [产品发心、定位与设计原则](docs/product/01-产品发心定位与设计原则.md) · [照片风格与用户体验图鉴](docs/product/02-照片风格与用户体验图鉴.md)

> **最新版本**: v3.2.0 (2026-09-29) — React 19 展示引擎 + 23 套全系主题 + 画册拼版/画廊展墙/记忆台现代策展 + 统一样式数据源

![Digital Photo Frame Demo](docs/images/preview.png)
![User Photo Frame Demo](docs/images/user_preview.png)

---

## ✨ 功能特性

### 🖼️ 照片展示

- **智能推荐算法 V3.0**: Memory Curator 多频道策展引擎（今日回忆 / 好久不见 / 小故事 / 高光时刻 / 随缘漫游），播放冷却池避免重复，可解释推荐理由
- **多格式支持**: JPG, PNG, WebP, HEIC (iOS)
- **自动压缩**: 上传时智能压缩至指定大小，4K 分辨率上限
- **EXIF 保留**: 自动提取拍摄日期，保留照片元数据

### 🎨 多主题与现代展示引擎

- **23 套多样化展示风格**: 涵盖主屏系列（5套）、沉浸系列（15套）与策展系列（3套），沉浸系列新增画册拼版（Editorial）、画廊展墙（Gallery Wall）、自由记忆台（Memory Board），含 Hi-Fi黑胶、空间折光、建筑折纸、家庭录像带、生活便当、拍立得便签等丰富视觉
- **现代前端架构**: 基于 React 19 + TypeScript + Vite 构建高性能渲染层，展示页统一采用 React 引擎，已移除旧 Jinja2 模板回退
- **单源主题配置 (SSOT)**: 前后端统一由 `shared/themes.json` 与 `/api/theme` 驱动，菜单动态排序下发
- **环境色自适应**: 从照片提取主色调，动态应用到 UI 面板
- **统一样式切换器**: 左上角浮层快捷唤出，连续序号展示，支持键盘无障碍与快速切换
- **大屏与移动端适配**: 横屏/竖屏自适应，大屏 4K 防烧屏优化与 Android TV 遥控切换

### 💬 互动功能

- **留言板**: 家庭成员可留言互动，智能滚动定位
- **个性化问候**: 根据登录用户显示称呼
- **宝宝年龄**: 可选显示宝宝年龄（拍照时）

### 🌤️ 实用信息

- **天气显示**: 实时显示当地天气（Open-Meteo API，SSL 验证修复）
- **时钟日历**: 显示时间、日期
- **多用户支持**: 支持多账户登录管理，密码哈希加密

### 📱 客户端

- **桌面客户端 (Electron)**: macOS / Windows / Linux 原生应用，内嵌 Flask 后端，支持本地文件夹直接读取（推荐系统已安装 Python 3.11+，最低支持 3.9；后端服务本身兼容 3.9+）
- **响应式设计**: 适配各种屏幕尺寸（桌面/手机/平板）
- **Android TV 支持**: 遥控器方向键切换照片
- **全屏展示**: 支持沉浸式全屏模式
- **低亮度优化**: 提高暗部对比度，强化文字可读性

---

## 🚀 快速开始

### 方式一：Docker 部署（推荐）

1. 克隆项目：

```bash
git clone https://github.com/jackdu2333/Electronic-Photo-Album-OpenSource-.git
cd Electronic-Photo-Album-OpenSource-
```

2. 配置环境变量：

```bash
cp .env.example .env
# 编辑 .env 文件，修改配置
```

3. 启动容器：

```bash
docker-compose up -d
```

4. 访问应用：

打开浏览器访问 `http://localhost:5000`

首次运行前必须在 `.env` 中设置 `ADMIN_USERS`，例如：

```text
ADMIN_USERS=admin:ChangeMe123!
```

生产环境请改为自己的强密码。

### 方式二：本地运行

1. 安装依赖：

```bash
pip install -r requirements.txt
```

2. 运行应用：

```bash
python app.py
```

3. 访问 `http://localhost:5000`

### 方式三：云平台一键部署

#### Railway

&nbsp;

![Deploy on Railway](https://railway.app/button.svg)

#### Render

&nbsp;

![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)

### 方式四：桌面客户端（macOS / Windows）

> **⚠️ 前置要求：系统需已安装 Python 3.9+（推荐 3.11+）**
>
> 桌面客户端采用 Electron 外壳 + 内嵌 Flask 后端的架构。首次启动时会自动检测系统 Python 并创建虚拟环境（venv）、安装后端依赖。
> 如果系统未安装 Python，启动时会提示用户手动安装。
>
> - **macOS**: `brew install python@3.11` 或从 [python.org](https://www.python.org/downloads/) 下载
> - **Windows**: 从 [python.org](https://www.python.org/downloads/) 下载安装，安装时勾选 "Add Python to PATH"

1. 从 [Releases](https://github.com/jackdu2333/Electronic-Photo-Album-OpenSource-/releases) 下载对应平台的安装包，或克隆项目自行构建：

```bash
cd desktop
npm install
```

2. 打包应用：

```bash
# macOS
npm run build

# Windows
npm run build:win

# Linux
npm run build:linux
```

3. 首次启动时，应用会自动创建 Python 虚拟环境并安装后端依赖（需联网，耗时约 1-3 分钟）。

---

## ⚙️ 配置说明

复制 `.env.example` 为 `.env` 并修改配置：

```bash
# ====================
# 基础配置
# ====================
FLASK_DEBUG=false
SECRET_KEY=your-secret-key-change-me

# ====================
# 用户认证
# ====================
ADMIN_USERS=admin:your-password

# ====================
# 宝宝/家庭配置（可选）
# ====================
BABY_NAME=宝宝名字        # 界面显示的宝宝称呼
BABY_BIRTHDAY=2025-01-01  # 宝宝生日，用于计算年龄

# ====================
# 天气配置
# ====================
WEATHER_LAT=31.3041    # 纬度
WEATHER_LON=120.5954   # 经度
WEATHER_ENABLED=true   # 是否启用天气

# ====================
# 照片推荐算法配置
# ====================
TAG_WEIGHTS=宝宝：1.8，露营：1.5，旅行：1.3
SLIDE_DURATION_SECONDS=300  # 每张展示时长（秒）
```

完整配置项请参考 [配置文档](docs/configuration.md)

---

## 📁 项目结构

```
digital-photo-frame/
├── app.py                    # Flask 主应用（双引擎路由调度）
├── config.py                 # 配置管理模块
├── auth.py                   # 认证与 Session 管理
├── requirements.txt          # Python 生产依赖
├── requirements-dev.txt      # Python 开发测试依赖
├── Dockerfile                # 多阶段 Docker 构建（Node.js + Python）
├── docker-compose.yml        # Docker Compose 生产编排
├── .env.example              # 环境变量模板
├── frontend/                 # React 19 + TypeScript + Vite 现代展示引擎
│   ├── src/                  # 前端源码（多风格渲染器、统一菜单、状态流）
│   ├── package.json          # 前端依赖配置
│   └── vite.config.ts        # Vite 打包配置（构建输出至 static/frame/）
├── shared/                   # 前后端共享数据源
│   └── themes.json           # 20 套主题配置单一事实源 (SSOT)
├── desktop/                  # Electron 桌面客户端
│   ├── main.js               # 主进程（Flask 服务管理 + IPC）
│   ├── preload.js            # 预加载脚本
│   ├── renderer/             # 渲染进程页面
│   └── package.json          # Electron 构建配置
├── routes/                   # API 路由模块
│   ├── api.py                # 核心 API（天气、主题目录、照片、状态）
│   ├── health.py             # Kubernetes 兼容健康检查接口
│   ├── messages.py           # 留言板 API
│   ├── photos_v3.py          # v3 照片源 API（CRUD + 图片读取）
│   ├── recommendation.py     # 推荐算法路由
│   └── upload.py             # 上传 API
├── services/                 # 业务逻辑层
│   ├── database.py           # 数据库服务（含播放历史）
│   ├── image.py              # 图片处理服务
│   ├── metadata.py           # 元数据服务
│   ├── photo_index.py        # 照片索引服务（兼容层）
│   ├── photo_service.py      # v3 统一照片服务
│   ├── photo_source.py       # 照片源抽象层（桌面本地/上传导入）
│   ├── recommendation.py     # Memory Curator 推荐引擎
│   └── theme_catalog.py      # 主题清单与前端构建资产管理
├── templates/
│   ├── frame_app.html        # React 19 现代展示引擎母版
│   ├── index.html            # 主页面（传统 Jinja2 兼容回退）
│   ├── admin.html            # 后台管理
│   ├── login.html            # 登录页面
│   └── manage.html           # 相册整理与源管理页面
├── static/
│   ├── frame/                # React 前端构建产物 (manifest.json, js, css)
│   ├── script.js             # 传统页面脚本
│   ├── style.css             # 样式表
│   └── photos/               # 照片存储目录
├── data/                     # 数据持久化目录（Docker 卷挂载）
└── docs/                     # 项目文档目录
    ├── README.md             # 文档导航与定位
    ├── product/              # 产品方向、风格体验与需求规格
    ├── reviews/              # 按基线保存的评审报告
    ├── history/              # 旧版本方案与交接记录
    ├── deployment.md         # 部署指南（Docker、本地、桌面端、云平台）
    └── configuration.md      # 完整配置参数说明
```

---

## 🎯 核心功能详解

### 智能推荐算法 V3.0 — Memory Curator

多频道策展引擎，让相册像"懂回忆的人"：

```
频道配比（默认）：
  今日回忆 20%  — 往年今天、同月季节照片加权
  好久不见 20%  — 低 view_count 老照片优先
  小故事   20%  — 延续上一张的标签/月份故事（2-4 张一组）
  高光时刻 25%  — 高权重标签照片优先
  随缘漫游 15%  — 随机 + 低曝光补偿
```

核心机制：
- **播放冷却池**：最近 30 张不重复推荐
- **缺失过滤**：`missing=true` 的照片自动排除
- **可解释推荐**：每次返回 `recommend_channel` + `recommend_reason`
- **播放历史**：`photo_play_history` 表记录频道、理由、时间
- **向后兼容**：旧数据自动迁移 v3 字段，前端无感切换

### 🎨 20 套展示风格体系

系统支持 **20 套独立展示主题**，划分为三大系列：

- **主屏系列**：适合常亮摆放与基础家庭信息同屏
  - `style1` 经典相框（居中信息布局）、`style2` 沉浸相框（右下浮动信息卡，默认）、`style3` 艺术展签、`style4` 悬浮卡片、`style6` 极简留白
- **沉浸系列**：单图强化、氛围营造与轻交互
  - `style7` 日式禅意、`style8` 赛博朋克、`style9` 和风木质、`style10` 北欧极简、`style11` 复古胶片、`style12` 悬浮画框
  - `style16` 艺术画廊、`style17` Hi-Fi 黑胶唱片（唱片封套与复古仪表）、`style18` 空间折光光轨（3D 棱镜折光与环形时间轨）、`style19` 建筑折纸双平面（景深错位与建筑留白）、`style20` 家庭录像带（REC 取景器与走带时间码）、`style21` 生活便当（磁贴网格）
- **策展系列**：多图流动与叙事交互
  - `style13` 瀑布流、`style14` 全景卷轴、`style15` 拍立得便签墙

所有主题统一由 `shared/themes.json` 维护，支持 URL 参数快速预览（如 `/?theme=style20`）；展示页已全面切为 React 引擎，旧模板与 `?engine=legacy` 回退已移除。

### 环境色自适应主题

从当前照片提取主色调，动态应用到 UI 面板：

```javascript
// 提取逻辑
1. 采样照片 40x40 像素区域
2. 计算平均色、最亮色、最暗色
3. 混合预设配色生成主题变量
4. 应用到 CSS 自定义属性
```

### 图片处理流程

1. **上传**: 支持拖拽上传，最大 200MB（可配置）
2. **压缩**: 智能压缩至 3MB 内（可配置），保留 EXIF
3. **元数据**: 自动提取拍摄日期，支持手动编辑
4. **存储**: 本地存储，SQLite 索引

---

## 🔧 常见问题

### Q: 如何修改天气显示的地理位置？

A: 在 `.env` 中修改 `WEATHER_LAT` 和 `WEATHER_LON` 为你所在位置的经纬度。

### Q: 如何禁用宝宝年龄显示？

A: 在 `.env` 中留空 `BABY_NAME` 和 `BABY_BIRTHDAY` 即可。

### Q: 如何调整照片展示时长？

A: 修改 `SLIDE_DURATION_SECONDS` 配置项（单位：秒）。

### Q: 照片存储在哪个目录？

A: Docker 部署时为 `./data/photos`，本地运行为 `./static/photos`。

### Q: 桌面客户端启动后提示找不到 Python？

A: 桌面客户端内嵌 Flask 后端，首次启动需要系统已安装 Python（最低 3.9，推荐 3.11+）。请按提示安装 Python：
- **macOS**: `brew install python@3.11`
- **Windows**: 从 [python.org](https://www.python.org/downloads/) 下载，安装时务必勾选 **"Add Python to PATH"**

安装完成后重启应用即可，环境会自动创建。

### Q: 如何备份数据？

A: 备份以下文件：

- `photos.db` - 数据库
- `photo_metadata.json` - 照片元数据
- `messages.json` - 留言数据
- `static/photos/` - 照片文件

---

## 🛠️ 开发指南

### 本地开发环境

```bash
# 1. 安装后端 Python 依赖
pip install -r requirements.txt
pip install -r requirements-dev.txt

# 2. 安装并构建前端 React 展示引擎
cd frontend
npm install
npm run build      # 打包产物至 static/frame/
cd ..

# 3. 开发模式启动应用
export FLASK_DEBUG=true
python app.py

# 4. 运行全量测试套件（100 tests passed）
pytest -v
```

### 代码格式化与质量检查

```bash
# 后端格式化与检查
black .
ruff check .

# 前端类型检查
cd frontend && npm run typecheck && cd ..
```

---

## 📝 更新日志

详见 [CHANGELOG.md](CHANGELOG.md)

### v3.1.0 (2026-09-29)

**React 现代展示引擎与 20 套全系主题**：
- 🚀 **React 19 + TS + Vite 重构**：展示层全面采用现代组件化架构，展示页纯 React 渲染，已移除旧 Jinja2 模板回退
- 🎨 **20 套主题全系成型**：扩充并规范 Style 1~4、Style 6~21，覆盖主屏系列（5套）、沉浸系列（12套）与策展系列（3套），新增 Style 17（Hi-Fi黑胶唱片）、Style 18（空间折光光轨）、Style 19（建筑折纸双平面）、Style 20（家庭录像带）、Style 21（生活便当）
- 🏛️ **主题单源治理 (SSOT)**：所有主题清单、分组与展示排序统一收敛于 `shared/themes.json`，由 `services/theme_catalog.py` 与 `/api/theme` 提供动态能力，统一样式菜单自动响应
- 🔒 **照片读写全面收口**：读写、缩略图与索引查询统一至 `PhotoService`，补齐 v3 上传记录、遥控切图与主题偏好持久化
- ♿ **真实性与无障碍质量加固**：清除天气与日期的虚构占位，修复键盘 Tab 焦点不可见、提升低对比度文本、规范 `<main>` 语义结构
- 🧪 **测试扩充**：自动化测试套件扩充至 100 项，保持 100% 通过率

### v3.0.1 (2026-06-13)

**验收评审修复**：
- 🐛 修复：推荐频道降级到随机漫游时 `recommend_channel` 未同步更新为 `random`
- 🐛 修复：`desktop/package.json` 依赖版本与 `package-lock.json` 不一致（对齐 electron ^42.4.0, electron-builder ^26.15.2）
- 🐛 修复：Windows 下 venv Python 路径硬编码 `bin/python`（新增 `getVenvPython()` 跨平台 helper）
- ♻️ 重构：`findPython()` 项目 venv 检测统一使用 `getVenvPython()`
- 📦 补充：`.gitignore` 新增 `output/` 规则

### v3.0.0 (2026-06-12)

**Memory Curator 推荐引擎**：
- ✨ 新增：v3.0 多频道推荐（今日回忆 / 好久不见 / 小故事 / 高光时刻 / 随缘漫游）
- ✨ 新增：播放冷却池，最近 30 张不重复
- ✨ 新增：`recommend_channel` + `recommend_reason` 可解释推荐
- ✨ 新增：`photo_play_history` 播放历史表
- ✨ 新增：低曝光补偿、故事连续性、往年今天加权
- ✨ 优化：`view_count` 按 photo id 自增（兼容旧 url 模式）

**本地桌面客户端 (Electron)**：
- ✨ 新增：macOS / Windows 原生桌面应用
- ✨ 新增：内嵌 Flask 后端，首次启动自动创建 Python venv
- ✨ 新增：本地文件夹直接读取（无需上传到服务器）
- ✨ 新增：v3 照片源抽象层（DesktopFolder / ImportedCopy）
- ✨ 新增：温馨相框风格 app 图标

**v3 照片模型**：
- ✨ 新增：`id`、`display_url`、`source_type`、`missing` 等 v3 字段
- ✨ 新增：`PhotoService` 统一照片服务（替代旧 `PhotoIndexService`）
- ✨ 新增：`/api/photos/<id>/image` 图片读取路由
- ✨ 新增：旧数据自动迁移（`migrate_v3_records`）
- 🐛 修复：云端部署完全向后兼容，零配置升级

### v2.0.3 (2026-03-31)

**Android TV / 安卓端**：
- ✨ 优化：移除原生层常驻“更换地址”按钮，避免与网页展示层入口重叠
- ✨ 优化：服务器地址修改入口并入网页设置菜单与独立主题样式菜单
- 🐛 修复：首页竖屏设置图标与样式切换入口重叠的问题

### v2.0.2 (2026-03-31)

**登录与会话体验**：
- ✨ 新增：登录页支持“保持登录 30 天”
- ✨ 新增：首页、独立主题页、管理后台统一补齐退出登录入口
- ✨ 优化：登录页切回标准表单提交流程，更利于浏览器/系统密码管理器接管账号密码保存

**Android TV / 安卓端**：
- ✨ 新增：首次启动输入服务器地址，地址仅保存在设备本地
- ✨ 新增：已连接后可随时修改服务器地址，遥控器支持菜单键重新配置
- 🐛 修复：安卓端不再写死服务器地址与 `admin/password`

**主题与展示细节**：
- 🐛 修复：日式禅意主题右侧题签压缩每日一句、重复展示日期的问题
- 🐛 修复：日式禅意主题左下角“记忆”印章在平板上显示不全的问题

### v2.0.1 (2026-03-23)

**展示与样式中心**：
- ✨ 新增：7-16 独立主题整合进统一样式菜单
- ✨ 新增：样式菜单自动隐藏、分组展示、连续排序
- ✨ 新增：瀑布流 / 全景卷轴 / 拍立得墙 / 艺术画廊四套策展样式
- ✨ 新增：大屏端多分辨率适配与长时播放场景优化

**照片元数据与便签**：
- ✨ 新增：`note_title` / `note_body` 元数据读写
- ✨ 新增：style15 拍立得墙便签编辑、自动保存与手动保存
- ✨ 新增：style16 艺术画廊直接读取便签标题与正文
- ✨ 新增：每日一言接口与样式内文案展示

**体验优化**：
- 🐛 修复：部分样式缺失拍摄时间与“记忆打捞”提示
- 🐛 修复：多图样式一次性加载全部照片导致的大相册卡顿
- 🐛 修复：style15 编辑弹窗保存区偶发不显示、CSRF 缺失、图片预览空白
- 🐛 修复：style16 信息区标签重复显示
 

### v2.0.0 (2026-03-20)

**UI/UX 升级**：
- ✨ 新增：三套主题 UI（经典分栏 / 沉浸全屏/画廊展签）
- ✨ 新增：环境色自适应主题（从照片提取主色调）
- ✨ 新增：隐藏式样式切换器（左上角唤出）
- ✨ 新增：登录页重设计（产品感入口页面）
- ✨ 新增：移动端横屏/竖屏适配优化
- 🐛 修复：留言区滚动定位逻辑（只在底部时自动吸附）
- 🐛 修复：样式二横图被信息区遮挡问题
- 🐛 修复：低亮度场景下文字可读性

**核心功能增强**：
- ✨ 新增：智能推荐算法 V2.0（季节加权 + 深海打捞）
- ✨ 新增：宝宝年龄计算显示
- ✨ 新增：照片预加载机制
- ✨ 新增：强制展示模式（10 分钟优先展示）

**架构与稳定性**：
- ✨ 新增：配置模块化，所有硬编码转为环境变量
- ✨ 新增：Docker 一键部署支持
- ✨ 新增：天气 API SSL 验证修复
- ✨ 新增：SQLite busy timeout 可配置
- 🐛 修复：深海打捞算法参数可配置
- 🐛 修复：宝宝信息前端可配置
- 🐛 修复：静态资源认证拦截问题

**认证与安全**：
- ✨ 新增：密码 PBKDF2-SHA256 哈希加密
- ✨ 新增：登录失败锁定（5 次失败锁定 5 分钟）
- ✨ 新增：Session 24 小时自动过期
- ✨ 新增：密码强度验证

### v1.6.0 (2026-02)

- ✨ 新增：宝宝年龄显示
- ✨ 新增：深海打捞彩蛋功能

---

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

详见 [贡献指南](docs/CONTRIBUTING.md)

---

## 📄 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

---

## 🙏 致谢

- [Flask](https://flask.palletsprojects.com/) - Web 框架
- [Pillow](https://pillow.readthedocs.io/) - 图片处理
- [Open-Meteo](https://open-meteo.com/) - 天气 API
- [pillow-heif](https://github.com/bigcat88/pillow-heif) - HEIC 支持
- [Inter Font](https://rsms.me/inter/) - 字体

---

## 📧 联系方式

- 作者：[jackdu](https://github.com/jackdu2333)
- 项目地址：[GitHub Repository](https://github.com/jackdu2333/Electronic-Photo-Album-OpenSource-)

---

**Enjoy your memories! 📸**
