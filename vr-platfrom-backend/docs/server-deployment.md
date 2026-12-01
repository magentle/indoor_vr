# 服务器部署

## Docker Compose 入口

当前提供 Compose 单机方案。2026-11-26 已在本机 Docker Desktop 的 Linux x86_64 引擎完成镜像构建、新库迁移、注册建房、布局保存、OBJ 转 GLB、V-HACD 碰撞、备份和更新；应用及 MySQL 容器重建后，账号会话、房间、布局、模型及碰撞文件保留。真实容器内 Web/Unity 类型协议客户端握手、快照与姿态中继通过；这不是 Quest 硬件验收。云主机、IFC 工具和实际校园上游仍需分别验收。

### 环境与配置

- Linux x86_64 Docker Engine + Compose v2（支持 `up --wait`）；Windows 使用 Docker Desktop Linux 容器模式。ARM 服务器暂不支持此 Blender 镜像。
- 建议预留 4 核、8–16 GiB 内存、20 GiB 以上磁盘；这是规划值，不是经过压测的最低配置。大型扫描仍可能需要更多内存。
- 复制 `deploy.env.example` 为 `deploy.env`，分别生成数据库密码、root 密码和至少 32 字符的 JWT 密钥。该文件不提交 Git，也不复制进镜像。默认仅绑定 127.0.0.1。
- 内网演示可改 `BIND_IP=0.0.0.0` 并限定防火墙；公网前置 HTTPS/WSS 和访问控制。旧 Unity 模型接口仍有历史匿名访问边界，不应无防护暴露公网。
- 校园家具、AI URL 可留空；配置后仍要求服务器自身能访问校园网。容器内数据库使用服务名 `db`，不能照搬本机的 localhost。
- Blender 随镜像安装；IFC 需另外提供 Linux 可执行文件 `external-tools/IfcConvert` 并赋予执行权限。没有该工具时 IFC 上传不能验收，不影响其他服务启动。

### 首次启动

```powershell
python start.py deploy init
# 检查并调整 deploy.env 的网络地址，再执行：
python start.py deploy check
python start.py deploy up
python start.py deploy status
python start.py deploy logs
```

部署包装命令只需要宿主机 Python 标准库与 Docker，不要求安装项目 Python 依赖或 Node。纯 Docker 主机也可运行：

```sh
docker compose --env-file deploy.env config --quiet
docker compose --env-file deploy.env up -d --build --wait --wait-timeout 240
```

启动前验证密钥占位值；应用在 production 模式也拒绝开发密钥和 root 业务账号。MySQL 就绪后启动应用；应用保留迁移前备份和 schema 检查。数据库、模型、上传、缓存及备份用命名卷持久化。只暴露应用端口，不暴露 MySQL。必须保持单 app 实例。

### 更新、备份和恢复

```powershell
python start.py deploy backup
# 停止上传，等所有模型转换结束，再拉取/切换经过验证的代码版本。
python start.py deploy update
```

update 依次构建新镜像、停止旧 app、用新镜像备份现有数据库、启动并等待就绪。构建失败不会停止旧应用；备份失败不会执行后续替换，但应用已停止，需处理错误后重新启动。更新有停机时间，不承诺零停机。不要在本地转换队列仍有任务时更新；内存队列无法跨重启保留。当前不启用 Redis/Celery，避免依赖探测导致切换至未验收的转换路径。

每次发布建议将 APP_VERSION 改为 Git 短提交号。备份后用 `docker compose --env-file deploy.env cp app:/app/backups ./exported-backups` 导出 SQL 到宿主机；还需独立备份 uploads/models 卷。不要执行 `down -v` 或卷清理命令。卷不是异机备份。

首次容器启动是新数据库，**不会自动搬入本机 MySQL 数据**。迁移旧环境前停写，导出 SQL、uploads 和 models；在独立测试环境完成恢复演练后再切换。更改环境文件中的 MySQL 密码不会修改已有数据库账号密码，必须先在数据库中安全修改。代码回滚也不能自动回滚数据库结构，恢复应配套使用相应版本的 SQL 与文件。

### 环境检查与验收

本地直接运行使用 `.env`；`python start.py doctor` 检查配置、前端构建、工具与目录，`--online` 额外检查 MySQL 和校园服务 TCP。不会打印密码或迁移数据库。容器内可用 `docker compose --env-file deploy.env exec app python start.py doctor --online`。工具缺失按警告报告，必须根据需支持的上传类型处理。

- `/api/health` 为进程存活；`/api/ready` 检查数据库可查询，不要求可选校园服务在线。
- 新库启动、旧库备份迁移、重启后的模型与布局保留必须分别验证。
- 用同一房间测试 Web/Quest 创建、拖放、删除、保存加载和断线重连。
- 上传 OBJ/贴图 ZIP/GLB 实测转换与碰撞，支持 IFC 时增加 IFC 样本。
- 做一次真实更新并验证失败备份不继续部署；不要只以 YAML 校验或单元测试替代验收。

可复跑的隔离验收工具为 `scripts/verify_deployment.py`。只在独立测试项目和端口使用；seed 会写入测试账户、房间、布局与一个立方体模型，state 包含私有测试 token，应放入忽略目录：

```powershell
python scripts/verify_deployment.py seed --base-url http://127.0.0.1:15105 --state test_output/acceptance-state.json --allow-test-writes
# 更新或重建测试容器后：
python scripts/verify_deployment.py check --base-url http://127.0.0.1:15105 --state test_output/acceptance-state.json --allow-test-writes
```

同一主机上使用不同 COMPOSE_PROJECT_NAME 和 PORT 隔离测试与正式部署。不要随意改现有部署的项目名，以免选到不同数据卷。

Python 运行依赖冻结于 `requirements-runtime.lock`，已通过 Python 3.14 Linux x86_64 镜像构建。前端使用 package-lock.json + npm ci。镜像包含程序与版本资产，不包含 .env、数据库、上传、备份、APK 或宿主机虚拟环境。

Windows 已开系统代理但 Docker 构建仍无法连接 auth.docker.io 时，可在当前终端设置 HTTP_PROXY/HTTPS_PROXY 指向已有代理后重试。不要将个人代理写进镜像，也不要盲目更换非官方镜像源。校园业务地址应保留在 NO_PROXY 中。

后端和 Web Planner 使用同一个进程、同一个端口。Unity/Quest 单独打包，连接服务器的局域网地址。不要把整个开发目录或本机的 `.venv`、`node_modules` 复制到服务器。

## 1. 准备服务器

### 迁移现有示例房间（私有数据包）

源机器先备份，再导出有效的 demo 房间、关联账户（含密码哈希）、家具、布局和已缓存家具资产：

```powershell
python start.py db backup
python start.py data export test_output/private-demo-rooms.zip
```

不导出无户型的旧房间、停用房间、私人扫描房间或在线会话。包内对版本资产只记录 SHA-256，目标镜像须包含相同模型；用户模型和缓存文件按需嵌入。保留原 ID、房主、布局作者和账号密码，不创建默认弱密码账户。**此包是私有数据库备份的一部分，不得提交 Git 或放入网页资源目录。** 通过受控通道单独传到服务器。

目标先启动完成 schema 迁移，暂停用户编辑并备份目标库，再复制包并交给应用用户读取：

```sh
docker compose --env-file deploy.env exec -T app python start.py db backup
docker compose --env-file deploy.env cp private-demo-rooms.zip app:/tmp/private-demo-rooms.zip
docker compose --env-file deploy.env exec --user root app chown 10001:10001 /tmp/private-demo-rooms.zip
docker compose --env-file deploy.env exec -T app python start.py data import /tmp/private-demo-rooms.zip
# 上一步为只读预检；通过后才写入：
docker compose --env-file deploy.env exec -T app python start.py data import /tmp/private-demo-rooms.zip --apply
```

导入仅新增，不覆盖目标现有记录；账号同名、同邮件或同 ID 内容冲突、模型不匹配时中止，不能靠重新导入覆盖后续用户编辑。家具自增主键由目标生成，object_id 保持不变。再次导入未变化的数据应全部跳过。已有业务数据还需保留 SQL 备份；迁移包不替代完整灾备。只导入自己导出的可信包，不接受来源不明的 ZIP。

本机 2026-11-26 已将 6 个有效示例房间、62 件家具、2 个布局和 4 个关联账号增量迁入 15105 容器，补充 246 个缓存文件；5 个系统户型使用镜像内同版本模型。原账号登录、列表、模型下载及逐房间联机快照通过，旧测试数据保留。未迁入私人扫描与无户型历史房间。

- 建议用 Windows 先部署：当前随仓库提供的 IfcConvert 是 Windows 程序。Linux 安装原生 Blender、IfcConvert 和 mysqldump 后，填写其绝对路径；未在 Linux 服务器上完成验收。
- 安装 Python 3.11+（本机验证 3.14）、Node.js 22.12+、MySQL 8 和 mysqldump。转换扫描模型时还需要 Blender；不需要在服务器安装 Unity。
- 建立空 MySQL 数据库和项目专用账号，给该库所需的读写、迁移和备份权限；本机的业务数据不会随 Git 同步。
- 从仓库取后端目录，按下表准备文件。不要漏掉 `planner/public/assets/`：服务器模型下载和家具清单校验也读这里的 Web 源 GLB，不能只带 `planner/dist/`。

| 分类 | 路径 | 服务器处理方式 |
|---|---|---|
| 程序与构建输入 | `app/`、`blender/`、`celery_app/`、`data/`、`migrations/`、`scripts/`、`start.py`、`requirements.txt`、`planner/` 源码、锁文件和 `planner/public/` | 从对应版本的仓库取；Windows 需要 IFC 转换时保留 `tools/`，也可配置外部工具 |
| 同版本可生成文件 | `.venv/`、`planner/node_modules/`、`planner/dist/` | Python 和 Node 依赖在服务器重装；`dist/` 在服务器重建，或使用同版本的前端构建，不复制旧包 |
| 服务配置与业务数据 | `.env`、MySQL、`uploads/`、`models/`、`cache/furniture/`、数据库备份 | 按目标环境配置；业务数据按下文配套迁移，备份独立保管。不要纳入代码压缩包 |
| 开发与历史资料 | 兄弟目录 `SmartLayout/`、`Transmogrifier/`（转换参考）、`test_models/`、`test_output/`（ADB、截图、APK 等）、Python 缓存 | 不随服务器运行包复制；Unity / Quest 构建和人工验证单独维护 |

## 2. 填写一个配置文件

在后端根目录将 [.env.example](../.env.example) 复制为 `.env`。服务、数据库工具和转换 worker 都从该位置读取；已存在的进程环境变量优先。不提交 `.env`。

| 设置 | 填写内容 |
|---|---|
| `HOST`、`PORT`、`SERVER_URL` | 内网演示默认监听 `0.0.0.0:15005`，公开给 Web/Quest 的地址按实际网络配置 |
| `DB_HOST`、`DB_PORT`、`DB_NAME`、`DB_USER`、`DB_PASSWORD` | 对应服务器上的 MySQL 库和专用账号；密码含 URL 特殊字符也可用 |
| `MYSQLDUMP_PATH` | 若工具不在 PATH，填写 mysqldump 的可执行文件路径；待执行迁移需要备份成功才能继续 |
| `JWT_SECRET` | 用随机值替换模板/开发默认值，例如运行 `python -c "import secrets; print(secrets.token_urlsafe(48))"` 后将结果私下填入，不写进日志或 Git。更换后原登录令牌会失效 |
| `FURNITURE_SERVICE_URL`、`AI_LAYOUT_SERVICE_URL`、`NO_PROXY` | 使用实际可达地址。校园主机走系统代理可能超时；将对应主机加入 `NO_PROXY`，保留原例外。如果服务管理器已设置 `NO_PROXY`，同步更新其值 |
| `AI_LAYOUT_RESPONSE_TIMEOUT_SECONDS` | 当前部署模板为 240 秒；这是读取超时，不能替代网络连通性 |
| `BLENDER_PATH`、`IFCCONVERT_PATH` | 服务器上对应的可执行文件路径。Windows 文件路径可使用单引号 |
| `REDIS_HOST`、`REDIS_PORT` | 小规模单机可不运行 Redis，转换自动使用本地队列；启用 Redis 时需同时部署转换 worker |

迁移旧服务器时，配套转移 **MySQL 备份、`uploads/`、`models/`**，保留相对路径和文件名；家具缓存 `cache/furniture/` 可选迁移以支持校园接口临时不可用。不要把这些当历史垃圾清掉。

## 3. 构建、启动与验证

```powershell
python start.py setup --build-only
python start.py serve
```

第一条校验家具清单，安装 Python 与 Web 依赖，重建 `planner/dist` 并预编译 Python，不连接业务数据库、不启动服务。也可用 `python start.py setup` 一次完成构建和启动。部署更新前先停止旧服务。第二条启动时会检查待执行的迁移，有迁移才先备份并执行，结构校验通过后才接收请求。

发布时保持后端为单进程实例：联机状态和家具操作锁在进程内。不要单纯加 Uvicorn worker 横向扩展。生产入口建议用服务管理器托管；若超出受信任内网，需要 HTTPS/WSS、访问限制和私有扫描资源权限验收，再开放服务。

验收顺序：

1. 服务器执行 `python start.py db check`，访问 `/api/health` 和 `/planner/`，确认服务器防火墙和局域网访问。
2. 登录网页，分别打开示例房间、扫描房间；下载一项校园家具，实际请求一次 AI 布局。
3. 运行 `python start.py verify unity` 和 `python start.py verify collab`；它们使用临时测试环境，不替代 Quest 佩戴验收。
4. 使用与后端同一代码版本的新 Quest 包，填局域网服务器地址，从 Web 和头显各加入同一房间，测试家具拖放、旋转、保存加载和多人同步。

本地归档中的测试样本、旧 Quest APK、验收截图和 Unity 源码快照不是服务器运行文件。需要复测时，按归档内保留的原相对路径恢复所需样本或截图，不要把旧的 Unity 源码快照整体覆盖到现行项目，也不要把历史 SQL 备份恢复到正在使用的库来做测试。
