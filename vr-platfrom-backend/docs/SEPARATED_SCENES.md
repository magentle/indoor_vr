# 独立大厅与房间工作区

## 场景职责

- Assets/Scenes/WelcomeLobby.unity：从已验收 Empty Platform 的实时场景复制，保留当前未保存编辑、大厅布景和 XR 操作环境。
- Assets/Scenes/RoomWorkspace.unity：独立工作场景，不含迎宾布景；每次加入或切换房间使用 Single 加载，彻底卸载上一个场景。
- Assets/AtmosphericHouse/Empty Platform.unity：保留原场景，未覆盖。
- StartPage 桌面入口和 VR 入口现在指向 WelcomeLobby。新增两个场景均加入 Build Settings。

工作区 WorkspaceContent 包含 RoomShells、SharedFurniture、Players、UserInterface。ObjLoaderManager 的 ObjStore 指向 SharedFurniture；只读户型加载完成后转入 RoomShells。现有加载器查找共享家具的直接子节点逻辑保持兼容。

NetworkManager、RoomManager 沿用现有 DontDestroyOnLoad，登录会话不清除。XR、菜单、加载器与布局服务随新场景重建，避免旧场景对象引用。动态远端玩家呈现仍沿用现有网络实现，未在本轮新增用户形态。

## 切换流程

房间菜单 → 切换房间 → 选择目标 → 验证元数据 → 断开旧连接 → 加载干净工作区 → 下载户型 → 连接目标 → 显示操作面板。

离开或加载失败返回 WelcomeLobby。切换不创建布局快照、不应用布局、不删除服务器家具；需要保存命名方案时，先使用“保存布局”。已保存数据不因切换而删除。

## 同步修改

- RoomSceneFlow：集中维护场景名、工作区加载、返回大厅与容器定位。
- RoomManager：跨场景加载及错误恢复；新工作区 Start 完成后再触发加载事件。
- VRMenuController：加入切换入口、订阅跨场景加载状态、在新工作区重建菜单。
- StartPageRoomBootstrap：旧引导对象销毁后不再处理异步完成回调或二次跳转。
- PrototypeRoomEnvironment：出生碰撞检查覆盖户型与共享家具两个容器。
- ObjLoaderManager：Play 模式不再自动导出编辑器缓存。实际卧室首次加载暴露 GPU-only 贴图 EncodeToPNG 异常，同时该旧导出会修改运行时材质；导出不再作为加入房间步骤。

## 验收与边界

已用授权账号验证新大厅进入厨房、卧室真实资源加载和联机确认；加载错误能返回大厅，状态退出 joining。测试期间没有修改服务器布局/家具数据。

最终往返结果：卧室 → 厨房时旧卧室对象不存在，RoomShells=1、NetworkManager=1、ObjLoaderManager=1；离开后回到独立大厅。重试后卧室首次加载成功，XR Origin=1。

仍需实际头显与校园家具服务验证多人生成/编辑时切换的完整体验。异步家具下载中的切换受现有菜单 busy 状态限制，网络模型的异步回调仍由现有连接代次保护负责。

Unity 客户端源码以仓库的 `SmartLayout/Assets/` 为准。编辑器工具 Tools/SmartLayout/Create Separated Room Scenes 仅用于首次创建，已有目标场景时拒绝覆盖。
