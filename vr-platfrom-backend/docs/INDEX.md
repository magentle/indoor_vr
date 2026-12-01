# 文档索引

这里保留部署、维护和功能说明。已完成的实施计划、旧路线稿和一次性验收记录从工作树移除；如需追溯，可查 Git 历史。

## 现行文档

| 文档 | 主题 |
|---|---|
| [server-deployment.md](server-deployment.md) | 服务配置、构建、业务数据迁移和部署验收 |
| [automatic-database-migration.md](automatic-database-migration.md) | 启动期自动迁移：锁、备份、执行、schema 护栏 |
| [hotel-collection.md](hotel-collection.md) | 酒店空房模板：尺寸、资源、碰撞、光照预览 |
| [quest3-build.md](quest3-build.md) | Quest 3 打包、安装、网络与验收清单 |
| [furniture-properties-design.md](furniture-properties-design.md) | 共享家具属性：重力、竖直、附着、自动贴墙 |
| [CHECKPOINT_SYNC.md](CHECKPOINT_SYNC.md) | 家具低频检查点同步与整房快照的取舍 |
| [MULTIPLAYER_POSES.md](MULTIPLAYER_POSES.md) | 多端姿态同步的消息格式与坐标系 |
| [SEPARATED_SCENES.md](SEPARATED_SCENES.md) | 独立大厅与房间工作区场景划分 |
| [office-interaction-design.md](office-interaction-design.md) | Office 演示场景的可编辑单元与拖拽约束 |

## 参考数据

- `previews/furniture-panel.png` — 家具属性面板截图。
- `asset-audit/README.md` — 一次约 3.0 GB 资源清理的账目记录。
- `complete-room-native-audit.json` — 房间节点审计原始数据。

## 维护约定

维护说明与对应代码一起更新；临时过程记录不要另建长期维护文档。
