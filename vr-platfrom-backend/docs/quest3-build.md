# Quest 3 独立运行开发包

## 首次构建与安装结果

### 2026-10-23 启动内存修复（构建完成，待真机验证）

- 真机日志确认系统低内存杀进程：SmartLayout 报告用量从 4,953,792 kB 上升至 6,080,296 kB，随后 `lowmemorykiller` 因 low watermark / swap low 结束应用。存储空间充足，不能把此问题归因于网络或磁盘不足。
- 上一版把 glTF Shader Graph 放入 Always Included，连 Built-in 管线的大量无用变体也被保留。Android 缓存中 `globalgamemanagers.assets` 和 `unity_builtin_extra` 各接近 1 GB。
- 改为 Resources 下的材质特性组合引用，保留 glTFast URP 生成器实际使用的透明、裁切、遮蔽、自发光、UV、透射与清漆特性；移除 glTF、URP Lit/Unlit 的全变体强制保留。场景原有材质仍由场景引用保留。
- 构建剔除 glTF 的 Built-in Forward/ForwardAdd/Deferred/Vertex、Meta 及原有烘焙/调试组合；不删模型、不改变房间或共享家具数据。
- 修正构建配置后旧 SerializedObject 覆盖新配置的问题，versionCode 至少为 3。
- 构建 Succeeded，用时 00:07:04；APK 964,341,593 字节（约 920 MiB），相比前版 2,523,583,424 字节减少约 62%。核对包名 `com.smartlayout.vr`、versionCode 3、ARM64、minSdk 29、targetSdk 35 正确。
- Android 构建缓存 `globalgamemanagers.assets` 为 6,353,524 字节，`unity_builtin_extra` 为 589,020 字节；旧包对应数据分别为 985,694,612 和 979,938,416 字节。
- APK SHA256：`33FB68935D6B3C7475D1311F69CCDA0804EFFF8005D72E44ACB21D34040FF8DE`。
- 此次构建后 ADB 设备列表仍为空，未覆盖安装，未验证启动峰值或 Office。不能把包体缩小等同于实机验收通过。
- 恢复 USB 调试连接并执行 `adb install -r` 后，可运行 `scripts/quest-memory-check.ps1 -Launch -Samples 12` 连续采样。报告位于已忽略的 `test_output/quest-memory/`；脚本不会清空头显日志或应用数据。佩戴状态与实际房间加载仍需人工配合。

### 2026-10-19 Shader 修复包

- 修复运行时 URP/ glTFast Shader 的构建引用，增加家具加载完整异常日志。
- 移除错误纳入保留列表的 `Hidden/Internal-Colored` 内部 DontSave 资源；上一轮耗时构建实际失败，不能使用其旧 APK 判定修复完成。
- 本轮构建结果 Succeeded，用时 00:09:23，APK 大小 2,523,583,424 字节；ADB 覆盖安装返回 Success。
- 材质保留导致开发包增大，后续需收敛材质变体。安装后检查时头显处于 Asleep，Office 实际加载仍需佩戴复测。

- Unity 构建结果：Succeeded，构建用时约 12 分钟。
- APK 文件大小：910,278,153 字节（约 868 MiB）。
- 已通过 ADB 安装到连接的 Quest 3，返回 Success。
- 已验证：ARM64、minSdk 29、targetSdk 35、网络权限存在；编辑器输入模式在构建后恢复原值 Both，APK 使用新 Input System。
- 已发送启动请求，但检查时头显处于 Asleep 状态，尚未完成佩戴后的运行和交互验收。
- 不固定服务器地址，不包含用户登录令牌；在头显登录面板自行填写。

## 本项目的打包入口

- 编辑器：Unity 2022.3.45f1c1，安装 Android Build Support、SDK、NDK 和 OpenJDK。
- 兼容 NDK：r23b（23.1.7779620）。本机 Unity 实际使用项目下 `Library/QuestNDK`（用户工具目录的副本），通过 Unity External Tools 指定；不提交工具链。清理 Library 后需要重新指定或安装 NDK，其他电脑建议由 Unity Hub 安装标准工具链。
- 在 Build Settings 切换 Android，等待资源导入结束。
- `Tools > SmartLayout > Configure Quest 3` 配置 ARM64、IL2CPP、OpenXR、Quest 支持、Touch 手柄与联网权限。
- `Tools > SmartLayout > Build Quest 3 APK` 构建开发包，保留当前启用的场景列表。
- 输出：Unity 项目下 `Builds/Quest3/SmartLayout-Quest3.apk`；结果与失败信息记录在同目录 `build-result.txt`。
- 包名：`com.smartlayout.vr`。开发包使用开发签名，不用于商店发布。

## 安装

头显启用开发者模式、USB 调试并授权电脑后：

```powershell
adb devices -l
adb install -r SmartLayout-Quest3.apk
adb shell monkey -p com.smartlayout.vr -c android.intent.category.LAUNCHER 1
```

如果已安装的同包名应用使用不同签名，不要直接卸载（会丢失应用本地数据）；先确认旧包和数据处理方式。

## 网络与验收

独立运行表示头显本地渲染，不代表离线。登录、家具服务与多人房间仍需要后端。服务器地址在登录界面配置，不能使用 `127.0.0.1` 或 `localhost`（除非明确配置了开发用 ADB 端口转发）。

当前开发设置允许 HTTP，适用于受信任校园网演示；正式部署应使用 HTTPS/WSS。首次安装不复制电脑上的登录令牌或密码。

真机依次检查启动进入大厅、手柄射线、登录、房间加载、家具拖拽与停稳同步、属性面板、Web 与第二台 VR 协同。编辑器测试无法替代头显帧率、内存、图形兼容性测试。
