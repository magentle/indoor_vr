# SmartLayout Unity 客户端

使用 Unity **2022.3.45f1c1**、URP、OpenXR 与 XR Interaction Toolkit。后端和网页位于同仓库的 [vr-platfrom-backend](../vr-platfrom-backend/README.md)。

## 本地运行

1. 用 Unity Hub 打开本目录（包含 `Assets/`、`Packages/` 和 `ProjectSettings/`）。编辑器版本以 `ProjectSettings/ProjectVersion.txt` 为准。
2. 先启动后端。在 Unity 中打开 `Assets/Scenes/StartPage.unity`，进入 Play。
3. 在登录界面填写后端地址。编辑器与服务同机可用 `http://127.0.0.1:15005`；Quest 头显应填写服务器的局域网地址。公共房间列表和家具目录由统一后端提供。

正式场景流程为 `StartPage` → `WelcomeLobby` → `RoomWorkspace`。构建场景列表以 `ProjectSettings/EditorBuildSettings.asset` 为准，场景职责见[独立大厅与房间工作区](../vr-platfrom-backend/docs/SEPARATED_SCENES.md)。

## 测试与打包

- EditMode 测试在 `Assets/Tests/EditMode/`，可在 Unity Test Runner 中运行；也可关闭编辑器后运行 `.\run-tests.ps1 -UnityPath "C:\...\Editor\Unity.exe"`，显式选择项目版本。批处理脚本读取 NUnit XML，零用例或失败会返回非零，报告默认写入 `Logs/UnityTests/`。
- Quest 3 独立包通过 **Tools → SmartLayout → Build Quest 3 APK** 构建。Android 工具链、ADB 安装与真机验收见 [Quest 3 打包指南](../vr-platfrom-backend/docs/quest3-build.md)。
