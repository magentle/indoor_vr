# VR 空间协作平台（统一服务）

此文件夹已经合并 FastAPI 后端与 Web Planner。FastAPI 在一个端口同时提供：

- `/planner/`：Web Planner（`#/demo` 为无需登录的固定示例场景）
- `/api/*`：登录、扫描上传、公共房间、布局与家具代理
- `/ws`：Web 与 Unity 共用的房间级 WebSocket
- `/load_model`、`/load_thumbnail/*`：兼容现有 Unity 加载器的资源接口

## 文档

部署、协议与运维文档的入口是 [`docs/INDEX.md`](docs/INDEX.md)。
最常用的两篇：`docs/quest3-build.md`（头显打包与验收清单）、`docs/automatic-database-migration.md`（启动期自动迁移）。
脚本入口、写入风险和更新后的同步检查见 [`scripts/README.md`](scripts/README.md)。

## Windows 部署

容器部署使用 `deploy.env.example`，入口为 `python start.py deploy check/up/update/status`（每次选择一个 action）；本地环境检查使用 `python start.py doctor --online`。首次配置、持久化、更新与未验收项见[部署指南](docs/server-deployment.md)。现有 Windows 直接运行方式继续保留。

新服务器的配置、数据迁移与验收清单见 [服务器部署指南](docs/server-deployment.md)。

1. 复制 `.env.example` 为 `.env`，填写 MySQL、JWT、Blender 和校园家具接口。
2. 确保已安装 Python 3.11+、Node.js 22.12+、MySQL 客户端（`mysqldump`）和 Blender。
3. 在 PowerShell 中运行：

```powershell
python start.py
```

终端会显示操作菜单。首次部署或拉取更新后，先停止旧服务，再选 **2：首次部署 / 更新并启动**；仅启动已部署的版本，选 **1：启动服务**。也可以显式传入命令，直接执行而无需回答菜单：

| 命令 | 用途 |
|---|---|
| `python start.py setup` | 检查家具清单，准备项目虚拟环境、安装依赖、构建 Planner 并启动；可用 `--skip-planner-build` 复用现有网页构建 |
| `python start.py setup --build-only` | 安装依赖、重建 Planner、预编译后端，但不启动服务或迁移数据库 |
| `python start.py serve` | 只启动服务，不安装依赖或重建网页 |
| `python start.py db check` / `db backup` / `db migrate` | 检查结构、备份或应用待执行的迁移；手动迁移前停止旧服务 |
| `python start.py manifest check` / `manifest rebuild` | 校验清单或重新生成清单及报告 |
| `python start.py verify collab` / `verify unity` | 使用临时数据库验证协同或 Unity 联机协议 |

`python start.py --help` 显示命令帮助。无交互终端时，无参数启动仍等同于 `serve`，自动化建议显式指定子命令。旧入口 `.\scripts\setup_and_start.ps1` 会转发给 `setup`，仍支持 `-SkipPlannerBuild`，但不再允许跳过待执行迁移的备份。

启动会检查待执行的数据库迁移。有迁移时先备份，备份失败会停止；不再在部署与启动阶段重复执行迁移。

局域网用户访问 `http://<服务器IP>:15005/planner/`。防火墙只需放行配置的单一端口（默认 `15005`）。

## 已确认的权限与同步规则

- 所有已登录用户可以查看和加入公共房间；房间只能在 Web 端创建。
- 只有房间创建者可以删除房间；房间内所有用户都可以操作或删除家具。
- 所有人可保存和应用布局；布局创建者或房主可覆盖、改名和删除布局。
- 应用布局会由服务器立即替换整个房间家具状态，并向 Web/VR 广播全量快照。
- 同一家具采用“先操作先获得控制权”的短时软锁；断开或松手后释放。
- 扫描上传模型是房间外壳；家具只能来自校园家具服务，两类资源不会混用。

## 系统示例户型

Planner 创建房间时会同时显示“系统示例户型（只读）”和“我的扫描户型”。系统示例来自 `planner/public/assets/models/` 中 Demo 已使用的 15 个固定 GLB；没有完成扫描的用户也能直接选择示例建房。系统示例可以被多个普通房间共享，但不能删除或覆盖；删除房间不会删除示例文件。首次升级需运行迁移 `002_system_demo_scenes`。

升级到可协同编辑的示例家具时，部署或启动会应用尚未执行的迁移 `004_demo_furniture_compatibility`。迁移会保留旧房间原模型中的完整烘焙家具；新建示例房间才会将这些家具转换为可同步、可拖动的对象。不要对旧房间直接发送“隐藏全部内置家具”的同步清单。只有存在 demo 家具行的房间才会被标记为 `demo_furniture_initialized`，其余房间保持原样。

日常部署不需要单独运行迁移。若要在服务停止时手工迁移，请使用已安装项目依赖的虚拟环境：

```powershell
python start.py db migrate
```

**模型新增列仍需编写对应迁移**：`Base.metadata.create_all` 只创建缺失的表，不会给已有表加列。启动会验证结构，发现仍然缺列时停止启动。详见[自动数据库升级](docs/automatic-database-migration.md)。

## 预设家具清单与热重载

`data/demo_furniture_manifest.json` 是离线产物（由 `scripts/build_demo_furniture_manifest.py` 生成），服务启动后在首次用到时读一次并缓存。部署了新清单不必重启，登录后调用即可：

```powershell
curl.exe -X POST http://<服务器IP>:15005/api/demo/catalogue/reload -H "Authorization: Bearer <token>"
```

返回重载结果，包括场景数 `scenes`、家具单元数 `units`、场景 ID 列表 `sceneIds` 与重载时间 `reloadedAt`。需要登录，未带 token 返回 `401`。

**清单缺失或解析失败时不再静默降级**：`_catalogue()` 直接抛 `DemoCatalogueError`（不再退回空清单），消息里带文件路径与重建提示；重载接口把它转成 `503` 并把同一段说明放进 `detail`。空清单和「这个版本本来就没有示例房间」在行为上无法区分，静默退回只会让示例房间的可编辑家具悄悄消失。`app/api/room.py` 仍会吞掉建房阶段的 seeding 失败（房间本身已提交，不能因此回滚），但会记 `logger.exception`。

## Unity 客户端

Unity 项目位于同一仓库的 [`SmartLayout/`](../SmartLayout/README.md)。在场景中的 `RoomManager` 组件把 `backendUrl` 设置为统一服务地址，例如：

```text
http://192.168.1.20:15005
```

也可在运行前写入 `PlayerPrefs` 键 `backend_url`。VR 面板登录后会显示公共房间列表，由用户明确选择加入；面板中的“保存布局”和“加载布局”使用服务器权威快照。

## 校园家具接口与离线行为

在 `.env` 中配置：

```dotenv
FURNITURE_SERVICE_URL=http://校园家具服务器:端口
FURNITURE_LIST_PATH=/api/furniturelist
FURNITURE_MODEL_PATH=/load_model_glb
FURNITURE_THUMBNAIL_PATH=
```

接口路径均可调整。目录、GLB 和缩略图会按需缓存在 `cache/furniture/`。离开校园网后，已经缓存的内容仍可使用；从未缓存的内容会返回 `503`，扫描上传与房间联机功能不受影响。

## 验证命令

```powershell
# 家具清单护栏：必须等于对 GLB 的现场重建（GLB 重导出后最容易漏的一步）
python start.py manifest check

# 后端测试（自带 sqlite 夹具，不需要 MySQL）
.\.venv\Scripts\python.exe -m pytest -q --ignore=tests\e2e_test.py

# 前端
cd planner
npm test
npm run lint
npx tsc --noEmit
npm run build
```

数据库迁移会记录 `schema_migrations`，重复检查不会重新执行已登记的迁移。参考 SQL 位于 `migrations/001_room_scoped_collaboration.sql`。

## CI 护栏

仓库根的 `.gitea/workflows/ci.yml` 定义了三个 job（Gitea Actions）：

> ⚠ **当前只支持手动触发**（`workflow_dispatch`）。服务端至今没有带 `ubuntu-latest` 标签的 act_runner，
> push 触发只会让每个提交挂三个红叉——job 全部停在 "Waiting to run" 直到被取消，那是基础设施状态、不是代码信号。
> 注册好 runner（或改用 `runs-on: self-hosted`）后，把文件里的 `on:` 恢复成 `[push, pull_request, workflow_dispatch]` 即可。
> 在 runner 就绪之前，同一条护栏由下面的本地 pre-commit 钩子负责。

| job | 内容 | 本地等价命令 |
| --- | --- | --- |
| `manifest-guard` | `--check` + `tests/test_demo_furniture_manifest.py`，只装 pytest | `python start.py manifest check` |
| `backend-tests` | 全量 pytest | `.\.venv\Scripts\python.exe -m pytest -q --ignore=tests\e2e_test.py` |
| `frontend-tests` | vitest 单元测试 | `cd planner; npm test` |

手动触发：Gitea 仓库页 → Actions → `CI` → Run workflow，或本地跑上面三条等价命令。

`manifest-guard` 不装重依赖（`trimesh` / `vhacdx` 只在实际转换模型时才导入）。Unity 客户端不在此工作流范围内；请用 Unity Test Runner 或在 `SmartLayout/` 中运行 `.\run-tests.ps1`。

### 本地 pre-commit 钩子（可选，推荐）

服务端 runner 未就绪时 CI 不会拦截任何东西；钩子让同一条护栏在**提交时**就生效，全量耗时约 3 秒，且只用标准库（系统 Python 也能跑）。每个 clone 启用一次：

```powershell
git config core.hooksPath .githooks
```

钩子先跑 `--check`，再跑清单回归用例，任一步失败即阻止提交。临时绕过用 `git commit --no-verify`，或设环境变量 `SKIP_MANIFEST_GUARD=1`；用 `MANIFEST_GUARD_PYTHON` 可指定解释器。

### `--check` 失败意味着什么

`data/demo_furniture_manifest.json` 与 `planner/public/assets/models/*.glb` 不再对应，通常是 GLB 被重新导出但清单没有重建。此时两端客户端都解析不出烘焙 locator，预设家具会**静默**变成不可隐藏、不可拖动、不可删除，而界面看起来完全正常。修复：

```powershell
python start.py manifest rebuild
```

然后一起提交 `data/` 下的三个产物：`demo_furniture_manifest.json`、`demo_furniture_report.txt`、`demo_furniture_rules.json`。
