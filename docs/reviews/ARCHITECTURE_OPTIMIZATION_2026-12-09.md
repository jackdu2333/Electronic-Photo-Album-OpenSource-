# 电子相框架构评审与系统优化方案（2026-12-09）

> **评审基线**：`main` @ `09c4316`（feat(react-ui): 同步线上 React 架构并合入样式 1/2/3/6/7 视觉升级），工作树干净。  
> **评审范围**：后端全部模块、React 前端全部模块、遗留模板/静态层、Electron 桌面端、Android TV 壳、Docker/宝塔两条部署链路、CI 三条工作流、136 个 pytest 用例与 7 个 E2E 工具。  
> **参照资料**：《电子相框 3.0 部署运维手册》（海问香·电子相册运维，2026-12-09 更新）、llm-wiki/projects/e-photo-frame 全部文档（含 2026-12-09 维护快照）、2核2G并发优化复盘。  
> **文档定位**：一次性评审记录，结论只对上述基线负责；执行改进后请以代码与 E2E 工件重新核实。



---

## 一、先说三个最重要的判断（结论先行）

1. **架构方向是对的，不需要推倒重来。** 「Flask 模块化单体 + SQLite(WAL) + React 19 展示引擎 + 多端壳」与产品定位（家庭私有、2核2G 小服务器、单机桌面、电视 WebView）高度匹配。SQL 下推采样、批量 upsert、原子领取锁、缩略图缓存这些关键工程点已经做得相当好。**达到"最佳工程状态"的路径是收敛和加固，不是换框架。**
2. **当前最大的风险不是性能，是"新旧双引擎并存的中间态"。** React 已接管全部 24 套主题，但 25 份旧 Jinja2 模板（约 1.5 万行）、旧 script.js（1184 行）、旧菜单脚本里的第二套切图导航仍然在仓库里，且**旧导航按钮与 React 存在真实的 DOM 双写冲突**。这是可维护性问题的总根源。
3. **线上运行版本已经落后于仓库两个大步骤。** 云服务器跑的是 `255fa38`（Jinja2 旧引擎），仓库 HEAD 是 React 引擎且**已移除旧引擎回退**；`static/frame/` 构建产物不进 git。按运维手册的 `git archive` 流程直接部署 HEAD 会让首页 503。**下一次部署必须走 Docker 或"先构建前端再打包"的新流程，这是 P0。**

---

## 二、整体架构现状（以代码为准）

### 2.1 模块划分

| 层      | 模块                                                                                                          | 职责                                                                                         | 规模                 |
| ------ | ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ | ------------------ |
| 入口     | `app.py` / `config.py` / `extensions.py`                                                                    | 应用工厂、.env 加载与校验、CSRF                                                                       | 238 / 225 / 23 行   |
| 认证     | `auth.py`                                                                                                   | Session + BasicAuth 双通道、pbkdf2 哈希、失败锁定                                                     | 336 行              |
| 路由     | `routes/`（8 蓝图）                                                                                             | main（壳页）、photos_v3（统一照片 API）、recommendation、ai、api（v2 兼容+天气+一言+主题）、messages、upload、health  | ~1520 行            |
| 服务     | `services/photo_service.py`                                                                                 | **Facade**：照片源注册/扫描/CRUD/受控读图                                                              | 584 行              |
| 服务     | `services/photo_source.py`                                                                                  | 照片源适配层（imported_copy / desktop_folder，抽象基类预留 iOS）                                          | 361 行              |
| 服务     | `services/database.py`                                                                                      | PhotoDAO / AppStateDAO / MessageDAO，WAL、批量事务、SQL 加权采样                                      | 1602 行             |
| 服务     | `services/recommendation.py`                                                                                | Memory Curator 五频道推荐（今日回忆/好久不见/小故事/高光/随缘），冷却池                                              | 473 行              |
| 服务     | `services/ai_service.py`                                                                                    | 可选 AI：照片理解、每日片单、自动分析队列（领取锁+退避重试）                                                           | 912 行              |
| 服务     | `services/image.py` / `metadata.py` / `theme_catalog.py`                                                    | 魔数校验+智能压缩 / EXIF 日期+JSON 迁移 / 主题单源+manifest 解析                                             | 252 / 242 / 101 行  |
| 遗留服务   | `services/photo_index.py`                                                                                   | v2 内存索引 + 后台重建器，**运行时已无调用方**（仅 `services/__init__.py` 仍导出）                                 | 379 行              |
| 前端     | `frontend/src/`（React 19 + TS + Vite 7）                                                                     | catalog（shared/themes.json 单源）→ FrameApp 按 mode 分发 5 类视图；theme/use*Model 数据钩子；admin/ 管理壳四页 | ~9100 行 TS/TSX     |
| 前端遗留   | `frontend/src/markup/`（24 套 HTML+CSS 快照）、`behaviors/inline/`（17 个 JS）、`runtime/start.ts`+`RuntimeTheme.tsx` | 迁移期资产：**CSS 仍在使用**（chrome.ts 注入）；HTML/JS 运行链已无人引用                                          | ~420KB             |
| 遗留模板   | `templates/`（26 份）+ `static/script.js`/`style.css`/`tv-remote.js`/`weather-widget.js`                       | 旧 Jinja2 引擎，**已不被任何路由渲染**（仅 frame_app.html 是 React 母版）                                     | ~15200 行           |
| 仍在用的遗留 | `static/unified-style-menu.js`                                                                              | 主题菜单/收藏（React 页仍加载）；**内含第二套照片导航**                                                          | 1273 行             |
| 桌面端    | `desktop/`（Electron）                                                                                        | 拉起本地 Flask（waitress 优先）、userData 数据目录、托盘、文件夹授权、BasicAuth 注入                                | main.js 804 行      |
| 电视端    | `android_project/`（Kotlin WebView 壳）                                                                        | 服务器地址配置、常亮、沉浸式、遥控按键桥、文件上传                                                                  | MainActivity 354 行 |
| 质量     | `tests/`（136 用例）+ `tools/e2e_*.py`（7 个，约 3300 行）                                                            | pytest 覆盖后端；E2E 产出 `output/e2e/*.json` 工件                                                  | —                  |

### 2.2 核心数据流

**读路径（展示）**：

```
浏览器/电视/桌面 → GET /?theme=styleN
  → auth.before_request（Session 或 BasicAuth）
  → theme_catalog 解析 shared/themes.json → frame_app.html 母版
      注入 manifest 里的 React 入口 JS/CSS + CSRF meta
  → React FrameApp 按 mode 分发：
      home/sequence 轮播 → GET /api/get_photo
          → AI 片单（启用时，DB 游标推进） or 五频道推荐
          → PhotoDAO SQL 内加权采样（不读全表）→ 记录播放历史+view_count
      curation 策展 → GET /api/gallery（SQL 分页+标签下推）→ /thumb 缩略图
      图片一律走 /api/photos/{id}/image → PhotoSource 路径边界校验 → send_file
```

**写路径（管理）**：

```
上传 /upload → 魔数校验 → 智能压缩（4K 封顶/3MB 目标）→ UUID 落盘
  → PhotoService.add_imported_photo 增量入库（已不再依赖 rescan）
元数据 /api/photos/{id}/content → 手动内容优先于 AI 结果（reviewed_* 字段合并）
AI /api/ai/... → 领取锁（task_status）→ 模型调用 → 人工审核状态不被覆盖
移除 DELETE /api/photos/{id} → removed_photos 持久化，rescan 不复活
```

**数据单源**：照片索引、播放历史、AI 结果、留言、应用状态全部在 SQLite；`photo_metadata.json`/`messages.json` 仅作一次性迁移来源（幂等标记防"清空复活"）。照片文件本体只读引用，id 用 `source_type_SHA256[:16]` 不暴露路径。

### 2.3 部署方式（三条链路并存）

| 链路               | 现状                                                                                                 | 关键事实                                                                                                  |
| ---------------- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| **云服务器（生产）**     | 阿里云 2核1.8G，宝塔 + Supervisor + Gunicorn(127.0.0.1:5004, gthread 2×4) + Nginx 反代                      | 代码目录与数据目录解耦（`/www/wwwroot/photo_frame/` 共享数据，.env 桥接）；**线上仍是 255fa38 旧 Jinja2 引擎**；手册明确禁止 proxy_cache |
| **Docker（仓库推荐）** | 多阶段：Node22 构建 React → Python3.11-slim + venv；非 root；HEALTHCHECK；启动前 `tools/initial_scan.py` 显式扫描一次 | `PHOTO_SCAN_ON_STARTUP=false` 防多 worker 重复扫描；requirements.lock 固定版本                                   |
| **桌面/本地**        | Electron 拉起 waitress(127.0.0.1)，数据落 userData；打包模式首启自建 venv + pip install（300s 超时）                  | Android TV 是纯 WebView 壳指向云服务器，明文 HTTP                                                                 |

---

## 三、问题清单（按维度，全部经代码核实）

### A. 架构设计

| #  | 问题                                                                                                                                                                     | 证据                                                                                                         | 影响                                                                                     |
| -- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| A1 | **双引擎中间态未收敛**：React 已全量接管，但旧模板/旧脚本全部保留且入库                                                                                                                              | `routes/main.py` 只渲染 `frame_app.html` 与管理壳；`templates/` 26 份中 25 份无路由引用；README 自称"已移除旧 Jinja2 模板回退"与仓库实物矛盾 | 每次改主题要同时想"模板改哪份、markup 改哪份"；评审/入库/搜索全被双份资产污染                                           |
| A2 | **DOM 双写冲突（真实 bug）**：`unified-style-menu.js` 的 `initPhotoNavForTheme` 对 style7–12 注入"上一张/下一张"按钮，点击直接 `fetch /api/get_photo` 并 `applyPhotoUrlToDom` 改 `#main-photo.src` | `static/unified-style-menu.js:901-960,1240`；React 的 `useRecommendModel` 同时管理同一 `<img>`                     | 菜单切图绕过 React 状态：历史栈错乱、caption/日期不更新、`view_count`/冷却池被重复消费；与运维手册"isNavigating 全局锁"的约定相悖 |
| A3 | **v2 兼容层无退出机制**：`/api/all_photos`、`/api/images` 仍全表返回；`photo_index.py` 379 行运行链已死但 `services/__init__.py` 仍导出                                                          | `routes/api.py:171-262`；grep 全仓无 `start_background_rebuilder` 调用方                                          | 死代码拖着 DB/JSON 双写语义；全表接口在照片增长后是内存与带宽放大器                                                 |
| A4 | **配置项与实现脱节**：`SLIDE_DURATION_SECONDS` 无任何消费方（前端轮播硬编码 5min）；`ENABLE_BACKGROUND_INDEX_REBUILD`/`INDEX_REBUILD_INTERVAL_SECONDS` 对应的后台重建器已无人启动                            | grep `slide_duration` 零命中；`useRecommendModel.ts:191` 硬编码 `5*60*1000`；运维手册 .env 仍配着这两个变量                    | 用户改配置不生效，运维手册教用户配"无效旋钮"                                                                |
| A5 | **AI 自动分析双执行器**：app 内 daemon 线程（默认 60s）与 `deploy/systemd` timer（5min，flock）同时存在                                                                                        | `app.py:158-175`；`deploy/systemd/photo-frame-ai-auto.*`                                                    | 领取锁保证了不重复调模型（设计正确），但两套调度并存浪费查询、日志混乱、文档说不清谁是权威                                          |
| A6 | **全局单例 + import 副作用**：`config = Config()`、`app = create_app()` 在 import 时执行；DB 路径靠 `set_db_file` 全局变量注入                                                                | `config.py:225`、`app.py:229`、`tests/conftest.py` 被迫 `importlib.reload(app)`                                | 测试脆弱（reload 顺序敏感）、无法多实例、桌面端与 CLI 工具都要小心 import 顺序                                      |

### B. 代码质量与正确性

| #  | 问题                                                                                                                              | 证据                                                                   | 影响                                                               |
| -- | ------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- | ---------------------------------------------------------------- |
| B1 | **留言无长度上限**：`/api/send` 不校验 content 长度/类型，任意大 JSON 直接入库                                                                         | `routes/messages.py:70-103`（对比：照片元数据有 500/200/2000 上限）               | 认证用户可写入 MB 级留言；`keep_last=200` 只限行数不限字节                          |
| B2 | **Session Cookie 未显式加固**：无 `SESSION_COOKIE_SAMESITE`/`SECURE` 配置；`remember_me` 30 天与 `authenticate()` 24h 硬校验并存，语义打架            | grep 全仓无 SESSION_COOKIE\_*；`auth.py:303` vs `app.py:87`              | SameSite 默认 Lax 尚可，但 HTTPS 后无 Secure 标记；"记住我"实际只记 24h，产品语义与实现不一致 |
| B3 | **上传部分失败静默**：批量上传中间一张 MIME 失败直接 return 400，已落盘文件不回滚也不报告                                                                         | `routes/upload.py:48-53`                                             | 用户以为全部失败，实际半数已入库；重试产生重复照片                                        |
| B4 | **`rescan` 无并发防护**：POST /api/photo-sources/rescan 可与启动扫描/另一请求并发执行，两个全量扫描交错写库                                                    | `routes/photos_v3.py:330-348`；对比 v2 有 `_rebuild_lock`，v3 没有继承        | SQLite BEGIN IMMEDIATE 保证不脏写，但重复 IO/长事务在 2核2G 上放大锁等待             |
| B5 | **健康检查版本硬编码**：`'version': '3.0.1'` 与 pyproject 一致纯属巧合，README 已写 v3.2.0，CHANGELOG 停在 3.1.0                                       | `routes/health.py:32`、`pyproject.toml:7`、`README.md:13`              | 三处版本口径漂移，运维无法凭 /health 判断线上代码代际                                  |
| B6 | **`_today_weight_sql` 的 SQL 复杂度失控**：anniversary 因子用 9 个占位符的 julianday 表达式在 SQL 里复刻 Python 的负数向下取整语义                             | `services/recommendation.py:200-232`                                 | 正确性靠注释维持，没有等价性测试保护这段"口径复刻"；SQLite 升级或改时区极易悄悄变味                   |
| B7 | **`markup/` 快照与 `templates/` 双份主题资产无同步校验**：`extract_theme_markup.py` 是一次性提取工具，之后两边各自演化（12-09 的样式升级只改了 templates，markup 是否同步无检查） | `tools/extract_theme_markup.py`；12-09 快照明确记录"只改模板与 script.js，无文档无测试" | React 页的 CSS 来自 markup，旧模板升级可能没进 React——**线上视觉与仓库视觉可能不一致**       |

### C. 性能（对照 2核1.8G 约束）

| #  | 问题                                                                                                                       | 证据                                                                                                        | 影响                                         |
| -- | ------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| C1 | **主 bundle 418KB（未 gzip）单文件**：24 套主题的 CSS 全量 eager 打进 index bundle，React+全部视图+全部主题样式一次加载                                 | `assets.ts` `import.meta.glob(..., eager: true)`；`static/frame/assets/index-Dmupqd4-.js` 418KB + 共享 222KB | 电视 WebView 冷启动解析压力大；只用 1 套主题却付出 24 套的代价    |
| C2 | **sequence 主题全表拉取**：`useSequenceModel` 直接 `GET /api/photos` 不带 limit，整册元数据进浏览器                                           | `useSequenceModel.ts:186`                                                                                 | 与"策展分页不读全表"的既定原则冲突；千张照片时 JSON 数百 KB        |
| C3 | **天气接口无服务端缓存**：`/api/weather-config` 每次请求都同步 urllib 访问 Open-Meteo（timeout 5s），首页/推荐/序列各挂 30min 定时器 + visibilitychange 触发 | `routes/api.py:301-329`；对比一言有当日缓存                                                                         | 多设备同时唤醒时重复外呼；Open-Meteo 慢时占住 gthread 线程 5s |
| C4 | **缩略图缓存无淘汰**：`cache/thumbs/{id}_{w}.jpg` 只增不减，w 参数 160–960 连续可变更放大缓存键空间                                                  | `routes/photos_v3.py:102-126`                                                                             | 40G 磁盘照片持续增长（已用 37%），缩略图无限膨胀无人清理           |
| C5 | **`/api/theme` 每次全量读盘解析 JSON**：`load_catalog()` 无缓存，首页每次渲染+菜单每次加载都 open/json.load                                        | `services/theme_catalog.py:15-19`                                                                         | 量小但高频；顺手可修                                 |
| C6 | **每请求新建 SQLite 连接**：无连接复用，每次 3 条 PRAGMA                                                                                  | `services/database.py:200-225`                                                                            | 单机低并发下可接受（WAL+busy_timeout 已兜底），列为观察项而非必改项 |


### D. 可维护性与工程流程

| # | 问题 | 证据 | 影响 |
| --- | --- | --- | --- |
| D1 | **部署链路与产物脱节（P0）**：`static/frame/` 在 .gitignore；运维手册第 12 节 `git archive HEAD` 打包**不含前端产物**；HEAD 已无旧引擎回退 | `.gitignore` `static/frame/`；`routes/main.py:60-63` 产物缺失返回 503 | **按现行手册部署 HEAD = 首页 503**。Docker 链路是对的，但生产用的是手册链路 |
| D2 | **CI 不跑 E2E**：三条 workflow 只有 ruff+pytest+前端构建；7 个 E2E 工具（含 Playwright）全部本地手动 | `.github/workflows/python-ci.yml`；grep e2e/playwright 零命中 | 用户约定的"E2E 是唯一测试机制+可重复工件"没有制度化；UI 回归靠 grep 字符串断言（test_ui_regressions 断言 CSS 文本存在，不验证渲染） |
| D3 | **仓库根目录堆 7 份历史评审 + 中文目录旧方案**，与 `docs/reviews/`、`docs/history/` 的归档副本**同文双份入库** | git ls-files 确认根目录与 docs/ 下各一份 | 违背 docs/README 自己定的"只维护一个事实入口"；入库/检索被过期结论污染 |
| D4 | **`deploy/releases/` 三份 7.4MB 全量代码快照入库**（共 22MB），含旧版全部源码 | `git ls-files deploy/` | 仓库体积×4；快照里还有 `.playwright-mcp/` 调试日志；回滚应该用 git tag 而不是源码复制 |
| D5 | **requirements.lock 混入开发依赖**：pytest/ruff/black/coverage 等 5 项进生产镜像 | `requirements.lock`；Dockerfile `pip install -r requirements.lock` | 镜像变大、攻击面变大；lock 应只含运行时依赖 |
| D6 | **Android 明文 HTTP + release 工作流重复**：`usesCleartextTraffic="true"`（家庭内网可理解但未文档化取舍）；`build.yml` 与 `release.yml` 的 build-android job 完全重复 | `AndroidManifest.xml:25`；两条 workflow 逐行同构 | 每次 push 双份 APK 构建烧 CI 分钟；明文取舍应写进 SECURITY.md |
| D7 | **Electron 首启 pip install 依赖公网**：打包模式在用户机器上现建 venv（300s 超时），无离线兜底 | `desktop/main.js:137-195` | 弱网/无 Python 用户首启失败率高；这是桌面端"开箱即用"承诺的最大缺口 |
| D8 | **测试对 import 副作用的依赖**：conftest 用 `importlib.reload(app)` + 环境变量前置，test_ui_regressions 在模块顶部 setenv | `tests/conftest.py:44-50` | 测试顺序耦合，`pytest -k` 单跑某些文件会踩配置残留 |

### E. 安全（增量发现，多数基础已扎实）

已有良好实践：pbkdf2:600000、登录失败锁定+有界字典、路径边界校验（pathlib 防兄弟前缀）、魔数校验、AI Key 仅 HTTPS/本机提交、凭据文件 0600 原子写、CSRF 先认证后校验、Electron sandbox+contextIsolation、Android SSL 错误 cancel。增量问题：

| # | 问题 | 证据 |
| --- | --- | --- |
| E1 | 运维手册明文记录了生产 SECRET_KEY、管理员密码、公网 IP、面板地址——**手册本身成为泄密面**（笔记库若同步/分享即泄露） | 手册第 2/5 节 |
| E2 | `auth.check_auth` 对排除路径直接 return True，但 `require_basic_auth` 已做同样排除——双份白名单逻辑漂移风险 | `auth.py:104-109,168-169` |
| E3 | 桌面端 `desktop-config.json` 明文存随机密码与 secret_key（userData 目录，权限未显式收紧） | `desktop/main.js:48-74` |
| E4 | B1（留言无上限）同时是 DoS 面；B2（Cookie  flags）同时是会话安全面 | 见上 |

---

## 四、优化方案（按优先级，每项带验收标准）

> 排序原则：**先保生产正确性（P0）→ 再收敛架构消灭双态（P1）→ 然后性能与工程化（P2）→ 最后锦上添花（P3）**。每项都是最小充分改动，不引入新框架、新服务、新依赖（除注明外）。

### P0 —— 本周必须做（生产正确性与泄密止血）

**P0-1 修复部署链路断裂（D1）**
- 做法（二选一，推荐 a）：
  a. **生产切换到 Docker 链路**：服务器装 Docker，用仓库 docker-compose（数据目录用 .env 指向 `/www/wwwroot/photo_frame/` 不变，Nginx 反代容器端口）。共享数据目录设计原样保留，回滚=切镜像 tag。
  b. 保留裸跑：部署脚本改为「本地 `npm run build` → 把 `static/frame/` 一起打进 tar → scp」，并在手册第 7/12 节更新流程；`/health` 增加 `frontend_assets: ok/missing` 检查项，部署验收清单加 `curl / 返回 200 且含 frame-root`。
- 验收：在测试目录模拟手册流程部署 HEAD，首页 200；E2E `e2e_deploy_regression.py` 通过并留工件。
- 同时把 `PHOTO_SCAN_ON_STARTUP=false` 写进生产 .env（手册当前没配，2 worker 会重复全量扫描）。

**P0-2 拆除 DOM 双写冲突（A2）**
- 做法：删除 `unified-style-menu.js` 中 `initPhotoNavForTheme` 及其调用（约 60 行），切图入口统一归 React（键盘/遥控/自动轮播已有统一路径）；菜单脚本只保留主题菜单+收藏职责。
- 验收：style7–12 页面上不再出现 `#unified-photo-nav`；E2E 断言连续切图 10 次 `view_count` 增量=10、无重复播放记录。

**P0-3 手册脱敏（E1）**
- 做法：手册中 SECRET_KEY/密码替换为 `<见服务器 .env>` 占位；真实值只留在服务器与密码管理器。公网 IP/面板地址建议一并收敛。**此项涉及哥哥的笔记库，改动前先给哥哥过目。**
- 验收：笔记库全文搜索不再命中生产密钥字符串。

**P0-4 留言上限 + Cookie 加固（B1/B2）**
- 做法：`/api/send` 校验 content 为 str 且 ≤500 字（与产品留言场景匹配）；`app.py` 显式 `SESSION_COOKIE_SAMESITE='Lax'`、`SESSION_COOKIE_HTTPONLY=True`，HTTPS 就绪后加 SECURE；`remember_me` 语义对齐（要么真 30 天——把 24h 硬校验改为读 `PERMANENT_SESSION_LIFETIME`，要么去掉记住我选项，推荐前者）。
- 验收：pytest 新增边界用例；E2E 验证 501 字留言 400、正常留言入库。

### P1 —— 两周内（架构收敛，消灭双态）

**P1-1 旧引擎资产退役（A1/A3/B7 合并处理）**
- 前置：先跑 `tools/e2e_legacy_compare.py` 确认 React 与旧模板视觉等价（这正是该工具存在的意义），不一致处把 12-09 的模板升级**补进 markup CSS**（B7 的视觉漂移在此一并修复）。
- 然后一次性删除：`templates/` 下 25 份旧模板（保留 frame_app.html）、`static/script.js`、`static/tv-remote.js`、`static/weather-widget.js`、`static/style.css`（先确认管理壳无引用，grep 已确认无）、`frontend/src/behaviors/inline/`、`frontend/src/markup/*.html`（CSS 保留）、`runtime/start.ts`+`RuntimeTheme.tsx`、`services/photo_index.py` 及 `services/__init__.py` 导出、`markup/externals.json`/`body-attrs.json`（无消费方）。
- `test_ui_regressions.py` 中对 script.js 的字符串断言改为对 React 组件的 E2E 行为断言。
- 验收：全仓 grep 无 `engine=legacy`/旧模板名引用；pytest 全绿；7 个 E2E 全绿；仓库瘦身约 2 万行。
- **删除属高风险操作：执行前出清单给哥哥确认，并先打 tag 备份。**

**P1-2 v2 兼容 API 收口（A3）**
- `/api/all_photos`、`/api/images` 加 `limit` 默认 500 + 弃用响应头 `Deprecation`；确认桌面端/管理页均已走 v3 后，下一个版本删除。
- 验收：E2E 断言默认响应 ≤500 条；管理页功能回归通过。

**P1-3 配置与实现对齐（A4/A5/B5）**
- `SLIDE_DURATION_SECONDS`：经 `/api/status` 或母版 data 属性下发给前端，替换硬编码 5min；
- 后台重建：明确删除 `ENABLE_BACKGROUND_INDEX_REBUILD`/`INDEX_REBUILD_INTERVAL_SECONDS` 两个无效配置（v3 增量入库后已无必要），同步修订运维手册 .env 样例；
- AI 自动分析：**保留 app 内线程为唯一执行器**（桌面端也受益），systemd timer 退役；或反之——二选一，文档写死；
- 版本号单源：pyproject 为权威，`/health` 用 `importlib.metadata.version()` 读取，登录页版本 pill 从 `/health` 取；CHANGELOG 补 3.2.0 段落。
- 验收：改 `SLIDE_DURATION_SECONDS=60` 后 E2E 观测 60s 切图；/health 版本与 pyproject 一致。

**P1-4 rescan 并发锁 + 上传原子性（B3/B4）**
- rescan 加进程内 `threading.Lock` + 跨进程 flock（复用 photo_index 里现成的锁文件模式，代码随 P1-1 删除前先迁移）；
- 批量上传改为逐张收集结果，返回 `{saved: [...], failed: [{name, reason}]}`，失败不影响已成功项。
- 验收：并发双 rescan E2E 无交错写；上传混合有效/无效文件的 E2E 断言部分成功语义。

### P2 —— 一个月内（性能与工程化）

**P2-1 前端按需加载（C1/C2）**
- `assets.ts` 的 CSS glob 改 `eager: false` + 按 theme.id 动态 import（Vite 自动分包）；视图组件按 mode `React.lazy`；目标：首屏 JS ≤150KB（gzip 前）。
- sequence 主题改走 `/api/gallery` 分页（与 curation 同一后端路径），本地维护播放游标。
- 验收：构建产物 manifest 显示主题 CSS 独立 chunk；E2E 断言 sequence 首请求带 limit；Lighthouse/DevTools 冷启动 JS 体积对比工件。

**P2-2 服务端小缓存（C3/C5）**
- 天气：进程内 TTL 10min 缓存（与一言同款模式），失败保留上次值+stale 标记；
- `load_catalog()` 用 `functools.lru_cache` + mtime 失效。
- 验收：连续 10 次 /api/weather-config 只出网 1 次（E2E 计数）。

**P2-3 缩略图治理（C4）**
- 宽度归一到 {320, 480, 960} 三档；启动时/每日清理 30 天未访问的缓存文件（atime 或 mtime）。
- 验收：请求 w=500 落到 480 档；清理函数 dry-run 输出清单。

**P2-4 CI 制度化 E2E（D2）**
- python-ci 增加 job：装 Playwright → 起服务 → 跑 `e2e_frame_contracts.py` + `e2e_deploy_regression.py` → upload-artifact 上传 `output/e2e/*.json`。前端构建 job 产物供 E2E 复用。
- 合并 `build.yml` 进 `release.yml`（D6），release 改为 tag 触发而非每次 push（当前每次 push 都发 prerelease，tag 列表已被 latest-* 淹没）。
- 验收：PR 页面可见 E2E 工件；push 不再自动发 release。

**P2-5 仓库瘦身（D3/D4/D5）**
- 根目录 7 份历史评审与 `v3.0 版本升级实施部署文档/` 删除（docs/ 下已有归档副本，git 历史可追溯）；
- `deploy/releases/` 22MB 快照移出 git（保留 latest-release.json 校验清单机制，快照改放服务器 backups/）；
- requirements.lock 重新生成：`pip freeze` 排除 dev 组（或改用 `pip-compile pyproject.toml` 只编译运行时依赖）。
- **删除前出清单给哥哥确认。**
- 验收：仓库 clone 体积下降 ≥60%；Docker 镜像 pip list 无 pytest/ruff。

**P2-6 测试解耦 import 副作用（A6/D8，最小步）**
- 不重构全局单例（收益/风险比不佳），只做：conftest 改为 `create_app()` 显式传参 + fixture 内 `set_db_file`，去掉 `importlib.reload`；`app.py` 模块级 `app = create_app()` 保留（gunicorn 入口需要）但测试不再 import 它。
- 验收：`pytest tests/test_routes.py -k xxx` 单文件单用例可独立通过；随机顺序（pytest-randomly）全绿。

### P3 —— 择机（体验与长期健康）

- **P3-1 Electron 离线运行时**：打包内嵌 python-build-standalone 或改用 PyInstaller 冻结 Flask 为单二进制，消灭首启 pip install（D7）。这是桌面端发布质量的下一个大台阶，改动面大，单独立项。
- **P3-2 anniversary SQL 等价性保护（B6）**：为 `anniversary_factor_sql` 写 Python/SQL 双实现对照测试（随机 1 万日期断言一致），锁住口径后再考虑简化。
- **P3-3 Android 明文取舍文档化（D6）**：SECURITY.md 写明"家庭内网 HTTP 是明确取舍，公网部署必须 HTTPS"；WebView `allowFileAccess` 收紧为 false（上传走 content URI，不需要 file 访问）。
- **P3-4 观测性**：/health 已有雏形，补 `frontend_assets`、`thumb_cache_size`、`ai_queue_depth` 三个字段，运维手册监控节引用之。
- **P3-5 连接复用观察项（C6）**：若未来照片规模 >5000 或并发设备 >10，再评估 thread-local 连接池；当前不动。

---

## 五、明确不建议做的事（避免过度工程）

| 诱惑 | 不做的理由 |
| --- | --- |
| 换 PostgreSQL/MySQL | SQLite WAL + 单写者模型完全匹配家庭规模；迁移成本与运维负担远超收益 |
| 换 FastAPI/异步重写 | gthread 2×4 已解决 IO 阻塞（有实战复盘佐证）；同步 Flask 生态与现有 136 用例是资产 |
| 引入 Redis/消息队列 | AI 领取锁用 SQLite 已正确解决互斥；外部组件违背"单机开箱即用"定位 |
| 微服务/前后端分离部署 | 一个 Nginx + 一个 Gunicorn 是 2核2G 的最优解 |
| 自研主题 DSL/配置化主题引擎 | 24 套主题已是产品资产而非技术债，React 组件化 + themes.json 单源足够 |
| 全面重写 auth 为 OAuth/JWT | 家庭私有场景 Session+BasicAuth 双通道是合理最小方案 |

---

## 六、执行节奏建议（敏捷视角）

```
第 1 周   P0-1 部署链路（含生产切 Docker 决策）→ P0-2 双写拆除 → P0-4 留言/Cookie
          ↳ 每项完成即跑对应 E2E 留工件，生产部署等哥哥明确指令
第 2-3 周 P1-1 旧资产退役（先 legacy_compare 等价性验收，删除清单过审）
          P1-2/3/4 兼容收口、配置对齐、并发锁
第 4 周起 P2 按 2-4-5-1-2-3 顺序（先 CI 制度化和瘦身，让后续改动都有护栏）
P3        单独立项，不阻塞主线
```

**唯一结论：Approve with conditions。** 架构骨架批准保留；条件是按 P0→P1 顺序完成双态收敛与部署链路修复，在此之前不建议向仓库添加任何新主题/新功能（每个新功能都在给双态付双倍税）。

---

*评审人：Delores · 基线 09c4316 · 全部问题点均附代码证据，执行前请按当时 HEAD 复核。*