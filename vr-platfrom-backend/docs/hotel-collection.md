# 酒店空房模板（2026-10-23）

新增三个独立模板，不覆盖旧场景或家具布局：

| ID | 外框尺寸 | 用途 |
|---|---|---|
| Hotel_compact | 4.2 × 6.4 × 2.8 m | 紧凑大床客房，入口侧卫浴 |
| Hotel_twin | 5.4 × 6.6 × 2.8 m | 双床客房，较宽家具布置区 |
| Hotel_suite | 6.4 × 8 × 2.8 m | 带起居/睡眠隐私隔断的套房 |

面积为外框近似面积，并非扣除墙体后的净使用面积。属于原创演示户型，不是酒店施工图复刻或建筑规范认证。

## 资源与实现

- 使用现有 AtmosphericHouse 的 Floor_wooden_A、Wall_A_plaster、Floor_tiles_B 贴图，不引入新的第三方模型。
- 包含完整外墙、顶面、封闭入口门、窗框、采光玻璃、侧帘、踢脚线、卫浴隔断与淋浴固定围护；无可移动家具。
- 玻璃采用 glTF 标准透明混合（alpha 0.18），保留天空盒可见性；不使用屏幕空间折射。墙面、地板和瓷砖增加法线贴图，分别使用 0.92、0.48、0.32 粗糙度。
- GLB 共用同一坐标框架，地面为 Y=0，带 __RoomFrameMin/Max。
- 每套模型约 670 KB，碰撞文件约 29 KB；贴图最大 1024 像素，JPEG 85。
- 碰撞文件保持墙段独立凸网格，不将整间房合并成一个阻塞内部空间的凸包。
- 模型：planner/public/assets/models/Hotel_*.glb；碰撞：planner/public/assets/collisions/Hotel_*.glb。
- 当前运行服务的 models 目录已复制对应碰撞文件。新代码的模型接口也提供受限于这三个系统模板的静态碰撞路径回退，供其他机器部署使用。
- `scripts/build_hotel_collection.py` 可用 Blender 重新生成模型与剖切预览；脚本依赖相邻 SmartLayout 目录中的已有贴图，运行服务不依赖该目录。

## 数据与验证

- 数据库迁移 006 仅插入三个新模板，已有 ID 不更新；执行前已备份数据库。
- 网页生产构建通过，111 项前端测试通过；6 项酒店资源/迁移测试通过。
- 运行中的 /load_model 接口已验证三个模型与三个碰撞文件全部返回 200。
- Blender 剖切预览已经检查；本轮未在 Quest 真机中验收，也没有重新打包 APK。实际光照、墙面切换和家具拖动仍需设备内验证。

## Unity 光照预览

- `SmartLayout/Assets/HotelPreviews/Hotel_compact.unity`、`Hotel_twin.unity`、`Hotel_suite.unity` 可直接打开，不需要登录服务器。
- 预览 GLB 放在非 Resources 目录，不加入构建场景列表，不随 Quest 自动打包；运行时仍下载后端共用模型。
- `Tools/SmartLayout/Rebuild Hotel Preview Scenes` 从后端模型重建这些预览场景。
- 预览和实际房间使用同一 `PrototypeRoomEnvironment` 光照配置：天空盒反射、环境补光、主灯与两个向下照射的宽角无阴影聚光灯，避免点光源在天花板产生强烈亮斑。
- 透明窗玻璃和淋浴屏风关闭实心投影，保留原有 glTF PBR 材质。
- 最低画质原先完全禁用附加灯光；现允许每物体最多两盏逐像素灯，不增加附加灯阴影开销。
- 原先只有 Hotel_standard 配置补光，现覆盖所有 demo-Hotel_ 模板。

## 参考尺度

按常见酒店入口侧卫浴、末端采光、主房间可布置家具的组织方式制作；此前参考的 Marriott Berlin 32㎡客房资料与 Hyatt Tokyo 客房平面用于功能尺度参考，不使用其模型或贴图。
