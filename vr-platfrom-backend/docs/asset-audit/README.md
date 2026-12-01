# 项目资产与场景审计（2026-09-14）

本次首先将 main 从 `b51ec65` 快进至 `c63db21`。远端更新涉及 Web 房间墙体/天花板视角隐藏、模型处理和回归测试。拉取后的前端测试 45 项全部通过。

## 清理结果

共将 377 个文件、2,993,553,847 字节（约 2.99 GB）移到项目外：

- `SmartLayout/Assets/JCI54553582702_obj.glb` 及 `.meta`：无静态 GUID 引用、无名称代码引用，且不在 Resources/StreamingAssets 下。
- `SmartLayout/Assets/JJI54551359989_obj.glb` 及 `.meta`：相同检查结果。
- `SmartLayout/web/`：2026-06 的 Windows Player 构建输出，包含 EXE、UnityPlayer.dll、Managed 等，并非 Planner 网页源码。
- `SmartLayout/build/`：2026-07 的 Windows Player 构建输出。

归档位置：`D:/BaiduNetdiskDownload/unity-development-asset-archive-20260914`。归档根目录的 `manifest.csv` 包含每个文件的原相对路径、长度和 SHA-256；移动后逐文件重新计算哈希并全部通过。恢复时根据相对路径移回项目，模型和 `.meta` 必须一起恢复，目标存在同名文件时先比较。

这减少了项目工作目录的体积；归档仍占磁盘空间，Git 历史中的旧二进制也仍然存在。没有重写 Git 历史。

根 `.gitignore` 增加 `/SmartLayout/web/`，避免以后重新收录此构建目录。构建列表删除了不存在且已禁用的 `Assets/Scenes/VRScene.unity` 记录。

## 当前资产情况

Unity Assets 中剩余 4,808 个资产文件（不含 `.meta`），共 5,306,748,924 字节，约 5.31 GB。

| 静态引用分类 | 文件数 | 字节数 | 含义 |
|---|---:|---:|---|
| runtime_or_dynamic | 318 | 473054537 | 构建场景、项目设置、Resources/StreamingAssets 等根及其 GUID 依赖 |
| other_scene_dependency | 74 | 3888068 | 其他场景依赖，未落在前一类中 |
| referenced_outside_scene_roots | 3373 | 4368022440 | 有引用，但无法从上述运行根证明可达；大量为素材包和 Prefab 资源 |
| code_or_plugin_keep | 87 | 649697 | 脚本、插件或 Shader，需要编译/运行级判断 |
| editor_tool | 25 | 230049 | 编辑器工具 |
| unresolved_no_static_reference | 931 | 460904133 | 未找到静态引用的待评估项，不等同于可删除 |

Planner public 中有 26 个文件，约 935.61 MB，其中包含 22 个 GLB。Web 示例仍可能通过数据库场景路径和动态名称加载，因此“没有源码字面量引用”的模型没有删除。

后端运行数据和测试数据共 875 个文件、约 2.71 GB；已只读查询本机 MySQL 的 scenes 路径，匹配结果见 backend-data.csv。测试输入约 2.12 GB，后端 models 约 566 MB。用户上传、转换模型、数据库相关文件、测试输入及恢复备份均保留。

Unity Library 约 6.88 GB，为导入和编译缓存，已被 Git 忽略。Unity 正在使用项目，因此本次保留缓存；删除它只会迫使重新导入，并不能永久缩小源资产。

## Scene 使用情况

实际存在 10 个 `.unity` 文件。当前入口流程为 `StartPage → WelcomeLobby → RoomWorkspace`，退出房间回到 WelcomeLobby。

| Scene | 构建状态 | 用途与处理 |
|---|---|---|
| StartPage | 启用、首场景 | UI Toolkit 开始页；VR 可跳转大厅，保留 |
| WelcomeLobby | 启用 | 当前大厅，保留 |
| RoomWorkspace | 启用 | 联机房间承载场景，保留 |
| Empty Platform | 启用 | 历史大厅/编辑器构建和场景拆分源，保留以支持现有编辑工具 |
| StartScene | 禁用 | 历史布局场景，仍有资源依赖，保留待专门迁移 |
| WebScene | 禁用 | 历史 Unity 场景，并非当前 React Planner，保留 |
| House_clean_day | 未加入 | AtmosphericHouse 素材场景，保留源工程 |
| XR Starter Assets/DemoScene | 未加入 | XR 示例场景，保留包内资源关系 |
| SampleScene | 未加入 | 历史测试场景，保留 |
| BeforeSurfacePolish | 未加入 | 大厅编辑前备份，保留恢复用途 |

原构建配置还有一个不存在的 VRScene 禁用项，已清除。没有删除任何实际存在的 Scene，也没有更改当前场景跳转逻辑。

## 清单与复跑

- `unity-assets.csv`：每个 Unity 资产的大小、类型、Git 跟踪状态、直接引用者和分类。
- `unity-scenes.csv`：所有场景的构建状态、代码引用及静态依赖闭包大小。各场景可共享依赖，不能直接相加。
- `web-assets.csv`：所有 Planner public 文件及源码字面量引用。
- `backend-data.csv`：后端模型/上传/缓存/测试/备份清单及数据库场景匹配。
- `disk-usage.csv`：包含被忽略目录在内的两项目一级目录磁盘占用。
- `summary.json`：机器可读统计。

从后端目录执行 `node scripts/audit_assets.cjs` 可重建报告。脚本只读扫描项目与数据库并写报告，不删除资源。

审计基于 Unity 文本序列化 GUID、导入设置、场景构建列表、代码中的场景名和保守动态目录根；它不是 Unity BuildReport，也不能覆盖全部二进制序列化、反射、运行时字符串、包内引用和手动编辑用途。没有静态引用仅列为候选，不作为批量删除依据。此次清理项还经过单独名称/GUID 检查和旧构建用途核对。
