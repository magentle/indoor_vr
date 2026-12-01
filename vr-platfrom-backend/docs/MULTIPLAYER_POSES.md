# 多 VR / Web 用户姿态同步

已接入现有房间 WebSocket，不新增数据库表，不修改家具协议。

## 消息

客户端发送 `player_pose`，包含 `pose.head` 和可选 `pose.left/right`。每个部位为 `pos:{x,y,z}`、`rot:{x,y,z,w}`。姿态使用 Unity 世界坐标，前方为 +Z，头/手高度不贴地。

服务器从已认证连接填充 clientId、userId、username、clientType，忽略客户端伪造身份/房间；仅向同房间其他连接广播。客户端每 250 ms 发送一次，服务器最短转发间隔为 200 ms。坐标必须有限且绝对值不超过 10000，四元数归一化。姿态仅保存在连接内存，presence_full 携带最近 5 秒姿态供后加入者恢复。

同账号多设备使用不同 clientId，分别显示。离线/切换时清理角色；停止发送超过 5 秒隐藏标记。并发握手在 welcome/sync_full/presence_full 完成前不接收其他客户端广播，避免初始消息乱序。

## Unity

RemotePlayerSync 在工作区运行。相机发送头部姿态；左右手由 XRNode 的 isTracked、devicePosition、deviceRotation 获取，并通过 CameraFloorOffsetObject 转为世界坐标。未追踪的手发送 null。

远端用户为无碰撞、无实时阴影的头/手标记，挂在 Players 下，显示名称、VR/Web 和连接短标识。指数平滑，不修改本地头显姿态。角色不注册为家具，也不参与布局保存。

## Web

RemotePlayers 在正式 RoomScene 中发送相机视点并显示其他客户端。网页相机不是人体站位，可位于房间外上方，明确标识 Web。转换沿用家具的 X 镜像，并补偿 Three 相机 -Z 与 Unity +Z 的朝向差异；姿态 Y 高度原样保留。

poseStore 为非持久化状态，离房/断开清空。旧 WebSocket 回调按 socket 实例隔离。生产前端已重新构建至 planner/dist。

## 验收

- 后端姿态与现有协作测试：10 passed。
- Web 坐标/朝向单元测试：2 passed；tsc 与生产构建通过。
- Unity 2022.3 实际编译通过。
- 真实 Unity + 两个独立 WebSocket 模拟客户端（unity/web，同一账号）：Unity 在线人数 3，远端头位分别为 (-0.8,1.65,-1.5)、(0.8,1.65,-1.5)，VR 手标记可见。
- 模拟客户端共接收到 3 个不同发送者的姿态，证明 Unity 也在发送；两者断开后 Unity 在线人数回到 1，远端对象 0。
- 新握手隔离代码启用后再次运行双客户端测试成功。
- 姓名标签缩小、关闭阴影并作本地视觉复查。工作区补无实时阴影基础照明。

## 未覆盖

没有两台真实头显，不能把模拟姿态测试说成硬件追踪验收。真实浏览器页面内角色画面仍需人工验收；本轮 Web 验证为类型检查、构建、坐标单元测试以及 web 类型协议客户端。校园家具服务不可达时，家具资产生成/保存仍独立受限。
