
# SmartLayout Web Planner

此目录是统一服务的 Web 前端。从同一仓库进入 `vr-platfrom-backend/planner/`，不需要另行克隆上游项目。

## 开发与构建

```bash
npm ci
npm run dev
npm test
npm run build
```

生产构建输出到 `dist/`，由 FastAPI 从 `/planner/` 提供。联调、部署及后端配置见[统一服务说明](../README.md)。
