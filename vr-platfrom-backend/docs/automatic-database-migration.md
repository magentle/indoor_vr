# 自动数据库升级

启动 FastAPI 时（包括 `python start.py serve` 和直接运行 uvicorn），服务先创建缺失表，
然后获取当前数据库的迁移锁，检查 `schema_migrations`，仅执行尚未登记的迁移。
有待执行迁移时，先通过 mysqldump 备份到 `backups/`，备份失败不继续升级。
升级后执行 schema_guard 检查，通过后才开始接受请求。

部署：拉取代码后运行 `python start.py setup`，由启动流程完成迁移，无需独立执行。
停止旧服务后，也可用 `python start.py db migrate` 手工运行相同的受锁保护的迁移。
服务器须配置数据库 DDL 权限，以及可用的 mysqldump；可用 `MYSQLDUMP_PATH`
环境变量指定程序。无需每次手工执行 migrate.py。

本功能同步表结构和系统模板，不会复制另一台机器的用户/房间/布局数据。
保留全部酒店迁移和 AI 空房间尺寸迁移的完整版本名，包括相同的数字前缀；
迁移历史以完整名称区分，不能重命名已部署版本。

## 新增非空列时必须给数据库默认值

`Column(..., default=False, nullable=False)` 里的 `default` 只在 Python 侧生效，
`create_all` 生成的 DDL 是 `NOT NULL` 且**没有 DEFAULT**。如果某条迁移用裸 SQL
`INSERT INTO` 写老数据而又不带这一列，MySQL 严格模式会以 `1364 Field 'x' doesn't
have a default value` 拒绝——迁移在启动期执行，于是**全新机器第一次启动就失败**。

`rooms.demo_furniture_initialized` 踩过一次：老库的该列由迁移 004 用
`DEFAULT FALSE` 加上，pytest 又在 sqlite 上用 `create_all` 建表、从不跑迁移，
所以只有「空 MySQL + 首次启动」这个组合会暴露。

规则：新增 `NOT NULL` 列时，要么加 `server_default`，要么让每个裸 SQL
`INSERT` 显式写入它。护栏是 `tests/test_migration_insert_contract.py`
（静态比对 ORM 声明与 `scripts/migrate.py` 的 INSERT 列清单，不需要 MySQL）。
手工复验方式：

```bash
mysql -e "CREATE DATABASE boot_probe CHARACTER SET utf8mb4"
DB_NAME=boot_probe PORT=15099 python start.py serve   # 应打印 [Schema] N tables OK
mysql -e "DROP DATABASE boot_probe"
```

MySQL DDL 可能隐式提交；失败不代表全部回滚。保留备份、查看启动错误并修复后
重试。不要在自动升级时并行运行手工迁移，也不要让旧版服务继续写入同一数据库。
首次升级建议维护窗口执行。新增表的 create_all 在迁移备份前进行，仅创建缺失表。
