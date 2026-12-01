# 脚本用途与维护边界

日常从后端目录运行 `python start.py` 打开交互菜单，或运行 `python start.py --help` 查看自动化命令。这里保留独立实现和专项工具，不要批量执行本目录中的脚本。

| 类别 | 脚本或入口 | 执行边界 |
|---|---|---|
| 示例数据迁移 | `data_transfer.py` | 入口 `start.py data export/import`；包含私有账号哈希，import 默认只读，--apply 增量写入前必须备份。仅接受可信包。 |
| 容器部署 | `deployment.py` | 由 `start.py deploy` 调用；init 生成私有配置，check 只检查，up/update 会更改服务；stop 不删除卷。 |
| 部署验收 | `verify_deployment.py` | 必须指定独立回环地址和 --allow-test-writes；seed 会创建测试数据，check 验证更新后数据与协议。禁止用于正式业务环境。 |
| 部署与数据库 | `setup_and_start.ps1`、`migrate.py`、`backup_database.ps1`、`check_schema.py` | 统一入口：`start.py setup`、`start.py db …`。PowerShell 文件仅供旧调用兼容。迁移不会跨机器复制用户数据。 |
| 示例家具清单 | `build_demo_furniture_manifest.py` | 根据 Web GLB 离线重建 `data/` 下的清单、规则和报告；`--check` 只校验。 |
| 历史房间补录 | `seed_demo_furniture.py` | 不属于部署流程。仅在确需补录旧房间时执行，先用 `--dry-run --room <房间 ID>` 查看候选范围。 |
| 酒店模型生产 | `build_hotel_*.py`、`render_hotel_standard_preview.py` | Blender 工具。生成时可能覆盖同名 GLB；部署机器直接使用 Git 中的成品。 |
| 示例房间与资产审计 | `audit*`、`planner/scripts/verify-room-repairs.mjs` | 检查模型、数据库路径或生成审计报告，不修改房间模型。Unity 房间导出工具位于 `SmartLayout/Assets/Editor/CompleteRooms/`。 |
| 回归验证与设备诊断 | `verify_*.py`、`quest-memory-check.ps1` | 协议验证使用临时 SQLite。Quest 内存脚本默认检查正式包，不是预览包。 |

## 防止更新漏同步

1. **修改示例模型**：重新生成家具清单，确认模型和 `data/demo_furniture_manifest.json`、`data/demo_furniture_rules.json`、`data/demo_furniture_report.txt` 随同一次变更提交。酒店空房也应有清单条目，但 `items` 为空。
2. **提交前检查**：运行 `python start.py manifest check`；`setup` 也会先做这项检查，失败则停止部署。CI 工作流目前配置为手动触发；也可按[项目 README](../README.md)为每个 clone 启用提交检查。
3. **部署代码更新**：拉取代码后重建 Planner 并重启后端。只拉代码不会更新正在提供的前端产物，也不会刷新运行中的清单缓存。
4. **部署配置**：`.env` 不随 Git 同步。新增配置时对照 `.env.example` 补到服务机器再重启，不要提交凭据。外部 AI 服务的网络可达性需要单独验证。
