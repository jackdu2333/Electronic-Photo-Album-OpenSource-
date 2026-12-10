# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [3.2.0] - 2026-12-09

### Added

- 🚀 **部署打包脚本** `tools/build_deploy_package.sh`：先构建 React 前端、校验产物，再打出含 `static/frame/` 的交付包（排除照片/数据库/密钥），根治 `git archive` 漏掉前端产物导致首页 503 的问题
- 🩺 **健康检查新增前端产物项**：`/health` 增加 `frontend_assets` 检查，产物缺失时降级 unhealthy，部署后可凭此发现 503 隐患
- 🎚️ **幻灯片时长可配置生效**：`SLIDE_DURATION_SECONDS` 经母版 `data-slide-duration-ms` 下发，主屏与推荐单图轮播据此取值（序列主题 8 秒电影节奏保持独立）
- ⚡ **前端按需加载**：24 套主题样式各自成独立 chunk、按当前主题加载，五类视图按 mode 懒加载；展示页首屏 JS 由 367KB 降至约 265KB（未压缩），单个主题只承担自己那一份样式
- 🧪 **CI 端到端验收**：`python-ci` 新增 `e2e` job，复用前端构建产物起真实服务并运行 `e2e_frame_contracts` 与 `e2e_deploy_regression`，JSON 报告作为工件上传
- 🖼️ **缩略图缓存治理**：请求宽度归一到 160/320/480/960 四档（取最近档位），缓存键不再随任意 `w` 参数膨胀；新增 `tools/cleanup_thumbs.py` 清理 30 天未访问的缩略图（默认只出清单，`--apply` 才删除）
- 📈 **健康检查运行观测项**：`/health` 新增 `thumb_cache`（缓存文件数与体积）和 `ai_queue`（待分析 / 分析中 / 重试达上限的数量），取不到不影响整体健康判定

### Changed

- 🔒 **会话 Cookie 显式加固**：`SESSION_COOKIE_HTTPONLY=True`、`SESSION_COOKIE_SAMESITE=Lax`；「保持登录 30 天」按 `PERMANENT_SESSION_LIFETIME` 真正生效（此前硬编码 24 小时与 UI 承诺不符）
- 📉 **v2 全表列表接口收口**：`/api/all_photos`、`/api/images` 默认最多返回 500 条（`?limit=` 可调，上限 5000），并打 `Deprecation` 头提示迁移到 `/api/photos`、`/api/gallery`
- 🏷️ **版本号单源**：`/health` 与登录页版本号统一取自 `pyproject.toml`（经 `services/theme_catalog.app_version()`），消除多处硬编码漂移
- 🤖 **AI 自动分析单一执行器**：保留应用内后台线程为唯一执行器，退役 `deploy/systemd` 的重复 timer
- 🌤️ **天气接口进程内缓存**：`/api/weather-config` 10 分钟 TTL，多设备同时唤醒只出网一次；出网失败时返回上次成功的值并标记 `stale`，短时失联不再显示「暂无数据」
- 📚 **主题清单缓存**：`load_catalog()` 以文件修改时间为键缓存，免去每次请求的读盘解析，`themes.json` 改动后自动失效
- 📄 **序列主题分页**：sequence 主题改走 `/api/gallery`（每页 48 张，临近末尾预取下一页），不再把整册元数据一次拉进浏览器
- 🚦 **发版改为标签触发**：`release.yml` 只在推送 `v*` 标签时发版，不再每次 push 到 main 都发 prerelease；合并并移除重复的 `build.yml`
- 🧩 **测试解耦 import 副作用**：`conftest` 与上传测试改用应用工厂 `create_app()` 显式建实例、每个用例独立的临时目录，移除 `importlib.reload`，单用例可独立运行且无顺序依赖
- 🔐 **HTTPS 下会话 Cookie 可加 Secure 标记**：新增 `SESSION_COOKIE_SECURE` 配置（默认关闭，纯内网 HTTP 下开启会导致无法登录）；站点启用 HTTPS 后设为 `true`
- 📱 **安卓 WebView 关闭文件访问**：应用只加载远程服务器页面、不使用 `file://`，`allowFileAccess` 显式关闭以缩小攻击面（照片上传走系统选择器的 `content://`，不受影响）
- 📝 **安全文档补充部署边界**：`SECURITY.md` 写明"纯内网 HTTP 是明确取舍，公网或不受信网络必须经反向代理启用 HTTPS"，并说明当前没有多用户账户与静态加密
- 🧾 **周年判定口径对照测试**：对真实 SQL 表达式与 Python 实现做约 2500 组日期 × 8 个时刻的逐日比对，锁定两套实现的判定一致；窗口随当日时刻后移一天的既有行为与两种畸形日期的已知差异一并记录

### Fixed

- 🐛 **拆除主题菜单双写导航**：移除 `unified-style-menu.js` 中绕过 React 状态直接改写主图的第二套切图按钮（style7–12），切图统一归 React，修复历史栈错乱与冷却池重复消费
- 🛡️ **留言长度上限**：`/api/send` 校验留言为文本且不超过 500 字，防止超大写入撑爆数据库与前端渲染
- 🔁 **rescan 并发互斥**：全量扫描加进程内锁 + 跨进程 flock，API 触发时若已有扫描进行返回 409，启动扫描始终执行
- 📤 **上传部分成功语义**：批量上传逐张处理，单张失败不再中断整批，返回 `files` + `failed` 明细，全部失败才 400
- 📁 **上传前确保目录存在**：落盘前创建 `UPLOAD_FOLDER`，目录缺失（新部署、数据目录被清理）时不再静默保存失败
- 🔍 **E2E 工具可在无 venv / 无 .env 环境运行**：子进程改用当前解释器，工具自身补齐进程内导入所需的环境变量；修复契约 E2E 异常中断时被误判为通过的问题

### Removed

- 🧹 **废弃无效配置**：移除 `INDEX_REBUILD_INTERVAL_SECONDS`、`ENABLE_BACKGROUND_INDEX_REBUILD`（v3 增量入库后后台重建器不再启用）
- 🧹 **仓库瘦身**（跟踪文件 857 → 174，体积 24.8MB → 6.0MB）：移除根目录 7 份历史评审与 `v3.0 版本升级实施部署文档/`（与 `docs/reviews`、`docs/history` 下的副本逐字节一致）；移除 `deploy/releases/` 三份仓库快照的源码部分（内容均可在 git 历史中找回），其中未入库的线上前端构建产物另存于仓库外备份
- 📦 **依赖锁文件只含运行时依赖**：`requirements.lock` 剔除 black、ruff、pytest、coverage 及其专属依赖（27 → 14 个包），Docker 与离线交付不再安装开发工具；版本号沿用此前冻结结果
- 🗑️ **旧 Jinja2 引擎资产退役**（78 文件 / 约 2.3 万行）：删除 25 份旧主题模板（保留 React 母版 `frame_app.html`）、`static/script.js`、`style.css`、`tv-remote.js`、`weather-widget.js`、`login-preview/`；前端死代码链 `RuntimeTheme`/`runtime/start`/`recommend`/`sequence`/`curation`/`behaviors/inline`、19 份 markup HTML 快照与 `externals.json`/`body-attrs.json`；死服务 `services/photo_index.py` 与一次性迁移工具 `extract_theme_markup.py`。退役前经 `e2e_legacy_compare` 基线验收（47/48，唯一 False 为既有 phone style1 响应式检测超时），删除后复验无回归

---

## [3.1.0] - 2026-09-29

### Added

- 🚀 **React 19 + TypeScript + Vite 展示引擎**：相框展示层全面迁入现代组件化技术栈，构建产物至 `static/frame/`，支持热更新与模块化样式开发
- 🚀 **展示页纯 React 化**：展示层全面迁移至 React 引擎（`frame_app.html`），移除旧 Jinja2 模板与 `?engine=legacy` 回退机制
- 🎨 **20 套全系展示风格**：扩充并规范 20 套展示样式，划分为主屏、沉浸与策展三大系列；新增 Style 17（Hi-Fi 黑胶唱片）、Style 18（空间折光光轨）、Style 19（建筑折纸双平面）、Style 20（家庭录像带）、Style 21（生活便当）
- 🏛️ **主题单源事实治理 (SSOT)**：所有主题清单、展示排序、分组定义及文案统一收口于 `shared/themes.json`，后端通过 `services/theme_catalog.py` 与 `/api/theme` 动态下发，统一样式菜单动态渲染，彻底杜绝前后端主题列表漂移
- 🔒 **照片读写全面收口 PhotoService**：全站照片索引、文件读写、缩略图生成与 API 统一由 `PhotoService` 接管，补齐 v3 上传记录同步、遥控切图响应与 `/api/theme` 主题偏好持久化保存

### Changed

- 🔄 **主题分组重排**：Style 16~21 统一归入「沉浸系列」，连续展示编号 No.01~No.20，内部兼容保留原始 style ID
- 🔄 **构建体系升级**：`Dockerfile` 升级为 Node 22 + Python 3.11 多阶段构建，容器启动前自动编译前端展示包

### Fixed

- 🐛 **UI/UX 与数据真实性整改**：清除主屏与推荐主题中天气未配置时的假数据占位（`--°C` / 假 emoji），修正照片无拍摄日期时错误回填为今天的虚构问题
- 🐛 **无障碍与交互修复**：修复输入框 `outline:none` 导致的 Tab 焦点不可见问题，修复低对比度文本（登录框 placeholder、管理页次级文字等），增加 `<main>` 语义化 landmark
- 🐛 **React 迁移质量修复**：修复快速切图时的异步竞态与键盘方向键穿透等问题
- 🧪 **自动化测试扩充**：测试套件扩充至 100 项，测试通过率 100%

---

## [3.0.1] - 2026-06-13

### Fixed

- 🐛 **推荐频道降级修复**：当推荐频道降级为随机漫游时，同步更新 `recommend_channel` 为 `random`
- 🐛 **桌面端依赖版本对齐**：`desktop/package.json` 对齐 Electron 42.4.0 与 electron-builder 26.15.2
- 🐛 **Windows 虚拟环境路径修复**：新增跨平台 `getVenvPython()`，解决 Windows 下硬编码 `bin/python` 问题
- ♻️ **Python 探测重构**：`findPython()` 项目 venv 检测统一收口使用 `getVenvPython()`
- 📦 **规则补充**：`.gitignore` 补充 `output/` 输出规则

---

## [3.0.0] - 2026-06-12

### Added

- 🧠 **Memory Curator 推荐引擎 V3.0**：
  - 5 大策展频道：今日回忆 (20%)、好久不见 (20%)、小故事 (20%)、高光时刻 (25%)、随缘漫游 (15%)
  - 播放冷却池：最近 30 张推荐照片防重复
  - 可解释推荐：每次推荐附带 `recommend_channel` 与 `recommend_reason`
  - 播放历史记录：新建 `photo_play_history` 表记录展示历史
- 🖥️ **本地桌面客户端 (Electron Edition)**：
  - 支持 macOS、Windows、Linux 原生桌面运行
  - 内嵌 Flask 后端，首次启动全自动探测并创建 Python 虚拟环境与依赖安装
  - 本地文件夹直读模式（通过 `DESKTOP_PHOTO_FOLDERS`，免上传服务器）
- 🗃️ **V3 照片模型与照片源抽象**：
  - 引入 `PhotoSource` 抽象（支持 DesktopFolder 本地挂载与 ImportedCopy 导入存储）
  - 新增 `PhotoService` 统一服务层与 `/api/photos/<id>/image` 高性能图片路由
  - 旧版数据自动平滑迁移

---

## [2.1.0] - 2026-06-02

### Security

- 🔒 **修复 SSL 证书验证**：`_fetch_json()` 和天气 API 生产环境恢复默认证书链，消除 MITM 风险
- 🔒 **修复 XSS 漏洞**：前端日期叠加层和文件预览从 `innerHTML` 改为 `textContent` + DOM API
- 🔒 **修复模板注入**：`CURRENT_USER` 使用 `|tojson` 过滤器替代字符串拼接
- 🔒 **修复时序攻击**：明文密码回退使用 `hmac.compare_digest` 常量时间比较
- 🔒 **修复存储型 XSS**：留言 sender/content 入库前 `html.escape()` 转义
- 🔒 **SECRET_KEY 安全**：docker-compose 移除不安全默认值，缺少时启动失败

### Performance

- ⚡ **推荐算法优化**：单次推荐从最多 3 次全量 DB 查询降至 1 次
- ⚡ **元数据缓存**：`_merge_note_fields` 添加 mtime 检查，文件未变时跳过 JSON 解析
- ⚡ **图片压缩优化**：移除 `smart_compress` 重复 resize，节省峰值内存
- ⚡ **事务保护**：深海打捞 SELECT + UPDATE 包在 `BEGIN IMMEDIATE` 事务内

### Architecture

- 🏗️ **线程安全**：`PhotoMetadataService._metadata` 添加 RLock 保护并发读写
- 🏗️ **双写一致性**：`add_photo()` 改为先写 DB 再写内存，避免不一致
- 🏗️ **异常精确化**：Migration 异常从 `except Exception` 改为 `sqlite3.OperationalError`
- 🏗️ **公开 API**：`_getexif()` 替换为 Pillow 公开 `getexif()`

### Frontend

- 🎨 **定时器清理**：所有 `setInterval` 返回值存入变量，支持后续清除
- 🎨 **消息轮询退避**：留言轮询改为指数退避（30s → 300s），减少网络异常时带宽浪费
- 🎨 **命名空间保护**：Android TV 函数改为 `window.PhotoFrame.*`，保留向后兼容
- 🎨 **冗余代码清理**：移除重复 MutationObserver 和无意义条件分支
- 🎨 **图片加载兜底**：前景图添加 `onerror`，加载失败 3 秒后跳下一张
- 🎨 **语言属性修正**：`lang="en"` → `lang="zh-CN"`

### Deployment

- 🐳 **新增 .dockerignore**：排除 .git/.env/__pycache__/tests，减少镜像体积
- 🐳 **Gunicorn 可配置化**：workers/threads/timeout 支持环境变量覆盖
- 🐳 **Compose V2**：移除过时 `version: '3.8'` 声明
- 🐳 **SHA256**：锁文件名哈希从 SHA1 升级为 SHA256

### Fixed

- 🐛 排序 key 混合类型：`images` API 使用 `(date or '0000-00-00', url)` 元组排序
- 🐛 DB timeout 逻辑：`max()` 改为直接使用传入值

---

## [2.0.1] - 2026-03-23

### Added

- ✨ 新增统一样式菜单，整合 `style7` 到 `style16` 的独立主题入口
- ✨ 新增策展类视图：瀑布流、全景卷轴、拍立得墙、艺术画廊
- ✨ 新增照片便签字段 `note_title` / `note_body` 的 API 与前端展示
- ✨ 新增每日一言多源回退接口
- ✨ 新增拍立得墙便签编辑的自动保存与手动保存双通道

### Changed

- 🔄 样式菜单改为分组排序、自动隐藏、连续展示编号
- 🔄 style16 艺术画廊优先显示便签标题与正文，并优化信息层级
- 🔄 多图样式改为分批/按需加载，适配大相册与大屏持续展示
- 🔄 拍立得墙默认便签改为温度型内置文案池

### Fixed

- 🐛 修复多个样式缺失拍摄时间、便签字段与“记忆打捞”提示的问题
- 🐛 修复 style15 便签编辑缺失 CSRF、保存栏偶发消失、预览图空白的问题
- 🐛 修复 style16 标签重复显示的问题
- 🐛 修复部分主题切换、切图按钮与菜单互通体验不一致的问题

---

## [2.0.0] - 2026-03-20

### Added

**UI/UX 升级**：
- ✨ **多主题 UI 系统**: 新增 6 套主题风格
  - `style-1`: 经典分栏布局（稳定、通用）
  - `style-2`: 沉浸全屏相框风（默认）
  - `style-3`: 画廊展签风（审美展示）
  - `style-4`: Floating Glass 浮空玻璃卡片
  - `style-5`: Edge accent 边缘风格
  - `style-6`: Poster 海报风格
- ✨ **环境色自适应主题**: 从照片提取主色调动态应用到 UI 面板
- ✨ **隐藏式样式切换器**: 左上角 hotspot 触发，选择保存至 localStorage
- ✨ **登录页重设计**: 产品感入口页面，桌面端/移动端视觉提升

**核心功能**：
- ✨ **智能推荐算法 V2.0**: 双轨制分发
- ✨ **宝宝年龄计算**: 自动计算拍照时的年龄
- ✨ **照片预加载机制**: 提前 1.5 秒预加载下一张
- ✨ **强制展示模式**: 支持单张照片 10 分钟优先展示

**认证与安全**：
- ✨ **密码 PBKDF2-SHA256 哈希加密**
- ✨ **登录失败锁定**: 5 次失败锁定 5 分钟
- ✨ **Session 管理**: 24 小时自动过期
- ✨ **密码强度验证**

**部署与运维**：
- ✨ **宝塔面板部署指南**: 新增 `docs/Baota-deployment.md`
- ✨ **SQLite busy timeout 可配置**
- ✨ **天气 API SSL 验证修复**

**文档**：
- 📄 新增 `docs/auth.md` 认证配置说明
- 📄 新增 `docs/Baota-deployment.md` 宝塔部署指南

### Changed

**优化**：
- 🔄 留言区滚动定位逻辑：只在接近底部时自动吸附
- 🔄 样式二横图展示：增加左侧安全边距
- 🔄 低亮度场景优化：提高暗部对比度，强化文字可读性
- 🔄 移动端适配：横屏/竖屏独立优化规则

**架构改进**：
- 🔄 推荐算法配置化
- 🔄 压缩参数可配置
- 🔄 幻灯片时长可配置
- 🔄 深海打捞参数化

### Fixed

**UI 修复**：
- 🐛 样式二信息面板圆角/越界问题
- 🐛 样式二横图被左侧信息区遮挡
- 🐛 留言栏无法上下滑动
- 🐛 左侧信息区留白过大

**核心修复**：
- 🐛 静态资源认证问题：`/static/photos/` 路径白名单
- 🐛 前端配置注入
- 🐛 天气坐标暴露
- 🐛 深海打捞 CSS 缺失

### Removed

**Breaking Changes**：
- ⚠️ 移除硬编码的宝宝名，需通过 `BABY_NAME` 配置
- ⚠️ 移除硬编码的苏州天气坐标，需通过 `WEATHER_LAT/LON` 配置

---

### Migration Guide

从 v1.x 升级到 v2.0：

1. **备份数据**（重要！）
   ```bash
   cp photos.db photos.db.backup
   cp photo_metadata.json photo_metadata.json.backup
   cp messages.json messages.json.backup
   cp -r static/photos static/photos.backup
   ```

2. **更新代码**
   ```bash
   git pull
   ```

3. **安装新依赖**
   ```bash
   pip install -r requirements.txt
   ```

4. **更新环境变量**
   ```bash
   cp .env.example .env
   # 编辑 .env，确保新增以下变量：
   # - SQLITE_BUSY_TIMEOUT_MS=10000
   # - SLIDE_DURATION_SECONDS=300
   # - DEEP_SEA_PROBABILITY=0.05
   ```

5. **重启服务**
   ```bash
   # Docker
   docker-compose restart

   # 宝塔/本地
   systemctl restart photo_frame
   ```

**注意事项**：
- ⚠️ 不要覆盖 `.env` 文件中的密码配置
- ⚠️ 不要覆盖 `photos.db` 等数据文件
- ⚠️ 首次启动会自动升级数据库结构

---

## [1.6.0] - 2026-02-06

### Added
- ✨ 宝宝年龄显示功能
- ✨ 深海打捞彩蛋功能（老照片随机展示）
- ✨ 多用户个性化问候语

### Changed
- 🔄 优化前端照片推荐算法至 V2.0（双轨制分发）
- 🔄 引入 SQLite 进行照片元数据持久化

---

## [1.5.0] - 2026-02-05

### Added
- ✨ 照片管理页面智能搜索功能
- ✨ Android App 图标更新

### Changed
- 🔄 优化前端照片排序逻辑

---

## [1.0.0] - 2025-xx-xx

### Added
- 🎉 初始版本发布
- ✨ 基础照片幻灯片展示
- ✨ 留言板功能
- ✨ 后台管理功能
- ✨ Android 客户端

---

## Version History

| Version | Release Date | Key Features |
|---------|--------------|--------------|
| 3.1.0   | 2026-09-29   | React 19 展示引擎、20 套全系主题、主题单源治理 (SSOT)、UI/UX 与真实性质量硬化 |
| 3.0.1   | 2026-06-13   | 推荐降级修复、Electron 依赖对齐、跨平台 Python 探测修复 |
| 3.0.0   | 2026-06-12   | Memory Curator 推荐引擎 V3.0、Electron 桌面客户端、V3 照片模型与照片源抽象 |
| 2.1.0   | 2026-06-02   | 安全加固（SSL/XSS/CSRF/时序攻击）、性能提升与 Docker 优化 |
| 2.0.1   | 2026-03-23   | 统一样式菜单、4套策展样式、照片便签系统 |
| 2.0.0   | 2026-03-20   | 多主题 UI、环境色自适应、认证升级、宝塔部署 |
| 1.6.0   | 2026-02-06   | 宝宝年龄、深海打捞 |
| 1.5.0   | 2026-02-05   | 智能搜索、新图标 |
| 1.0.0   | 2025-xx-xx   | 初始发布 |

---

## Upcoming Features

### v3.2.0 (计划中)
- [ ] 移动端专属手势（滑动手势切图与多点缩放）
- [ ] 批量标签编辑与多选移动/归档
- [ ] Web 端直接管理桌面客户端本地照片源
- [ ] 离线天气与网络断连离线缓存增强

### v4.0.0 (长期规划)
- [ ] 本地端侧 AI 人脸聚类与智能回忆生成
- [ ] 多相框家庭局域网组网与同步展示
- [ ] 跨平台移动端配套管理 App (React Native / Flutter)

---

[2.0.0]: https://github.com/YOUR_USERNAME/digital-photo-frame/releases/tag/v2.0.0
[1.6.0]: https://github.com/YOUR_USERNAME/digital-photo-frame/releases/tag/v1.6.0
[1.5.0]: https://github.com/YOUR_USERNAME/digital-photo-frame/releases/tag/v1.5.0
[1.0.0]: https://github.com/YOUR_USERNAME/digital-photo-frame/releases/tag/v1.0.0
