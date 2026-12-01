import { useState } from 'react';
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  LogOut,
  Map,
  Save,
  User,
  Users,
} from 'lucide-react';
import LayoutControls from './LayoutControls';
import rooms, { floorOrder } from '../scene/rooms';
import useStore from '../store/useStore';

/**
 * Scene picker, drawn the way the original planner draws it: the trigger carries
 * the map icon and turns blue while open, and the menu is a card with a
 * "House Structure" heading over the floor tree.
 */
function DemoScenePicker() {
  const currentScene = useStore((state) => state.currentScene);
  const setCurrentScene = useStore((state) => state.setCurrentScene);
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const current = rooms.find((room) => room.id === currentScene);

  return (
    <div className="relative flex items-center h-full py-4 ml-2">
      <button
        onClick={() => setOpen((value) => !value)}
        className={`flex items-center gap-2 text-sm font-bold transition-colors px-4 py-2 rounded-lg border cursor-pointer select-none
          ${open ? 'bg-blue-50 border-blue-200 text-[#0058a3]' : 'bg-gray-50 border-gray-100 text-gray-700 hover:text-[#0058a3]'}`}
      >
        <Map size={16} className={open ? 'text-[#0058a3]' : 'text-gray-400'} />
        {current?.label || '未命名场景'}
        <ChevronDown
          size={14}
          className={`transition-transform duration-200 ml-1 ${open ? 'rotate-180 text-[#0058a3]' : 'text-gray-400'}`}
        />
      </button>

      {open && (
        <>
          {/* 隐形全屏遮罩：点击菜单外部任意区域即可关闭菜单 */}
          <button
            aria-label="关闭场景菜单"
            className="fixed inset-0 z-40 cursor-default"
            onClick={() => setOpen(false)}
          />

          <div className="absolute top-[85%] left-0 pt-2 w-64 z-50">
            <div className="bg-white border border-gray-100 rounded-xl shadow-xl p-3 max-h-[60vh] overflow-y-auto flex flex-col">
              <div className="font-bold text-xs mb-3 text-gray-400 uppercase tracking-widest pl-2">
                House Structure
              </div>

              {floorOrder.map((floor) => {
                const floorRooms = rooms.filter((room) => room.floor === floor);
                if (floorRooms.length === 0) return null;

                const floorLabel = floorRooms[0]?.floorLabel || floor;
                const isExpanded = expanded[floor] ?? true;
                const floorHasActive = floorRooms.some(
                  (room) => room.id === currentScene,
                );

                return (
                  <div key={floor} className="mb-1">
                    <button
                      onClick={() =>
                        setExpanded((state) => ({
                          ...state,
                          [floor]: !isExpanded,
                        }))
                      }
                      className={`flex items-center gap-1.5 w-full text-left py-2 px-2 rounded-lg text-sm font-bold transition-colors hover:bg-gray-50 cursor-pointer ${
                        floorHasActive ? 'text-black' : 'text-gray-400'
                      }`}
                    >
                      {isExpanded ? (
                        <ChevronDown size={14} />
                      ) : (
                        <ChevronRight size={14} />
                      )}
                      {floor} {floorLabel}
                    </button>

                    {isExpanded && (
                      <div className="flex flex-col gap-0.5 mt-0.5">
                        {floorRooms.map((room) => (
                          <button
                            key={room.id}
                            onClick={() => {
                              setCurrentScene(room.id);
                              setOpen(false);
                            }}
                            className={`flex items-center gap-2 w-full text-left py-2 pl-8 pr-2 rounded-lg text-sm transition-colors cursor-pointer
                              ${
                                room.id === currentScene
                                  ? 'bg-blue-50 text-[#157fe2] font-bold'
                                  : 'hover:bg-gray-50 text-gray-600'
                              }`}
                          >
                            {room.id === currentScene ? (
                              <span className="w-1.5 h-1.5 rounded-full bg-[#157fe2] shrink-0" />
                            ) : (
                              <span className="w-1.5 h-1.5 shrink-0" />
                            )}
                            <span className="truncate">{room.label}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default function RightHeader({ demo }: { demo: boolean }) {
  const sidebar = useStore((state) => state.isSidebarOpen);
  const toggleSidebar = useStore((state) => state.toggleSidebar);
  const activeRoom = useStore((state) => state.activeRoom);
  const leaveRoom = useStore((state) => state.leaveRoom);
  const connected = useStore((state) => state.collabConnected);
  const presence = useStore((state) => state.presence);
  const user = useStore((state) => state.user);
  const logout = useStore((state) => state.logout);
  const setAuthModalOpen = useStore((state) => state.setAuthModalOpen);

  function exportScene() {
    if (!useStore.getState().placedItems.length)
      return alert('房间内还没有家具。');
    document.dispatchEvent(new CustomEvent('export-scene-to-glb'));
  }

  const iconButton =
    'cursor-pointer hover:opacity-70 text-black hover:text-blue-600 transition-colors';

  return (
    <header
      className={`h-16 bg-white border-b border-gray-100 flex items-center justify-between shrink-0 z-30 relative transition-all duration-300 ${sidebar ? 'px-6' : 'pr-6 pl-14'}`}
    >
      <button
        onClick={toggleSidebar}
        className={`absolute top-1/2 -translate-y-1/2 w-10 h-10 bg-white border border-gray-200 rounded-full flex items-center justify-center shadow-sm hover:bg-gray-50 z-30 cursor-pointer transition-all duration-300 ${sidebar ? '-left-5' : 'left-5'}`}
        title={sidebar ? '收起侧栏' : '展开侧栏'}
      >
        {sidebar ? <ChevronLeft size={24} /> : <ChevronRight size={24} />}
      </button>

      <div className="flex items-center gap-2 ml-4 min-w-0">
        {demo ? (
          <DemoScenePicker />
        ) : (
          <>
            <Map size={16} className="shrink-0 text-gray-400" />
            <div className="min-w-0">
              <div className="truncate font-bold text-gray-800">
                {activeRoom?.name || '未命名房间'}
              </div>
              <div className="truncate text-xs text-gray-400">
                户型：{activeRoom?.scene_name || activeRoom?.scene_id}
              </div>
            </div>
            <button
              onClick={leaveRoom}
              className="ml-2 shrink-0 cursor-pointer rounded-full border border-gray-200 bg-[#d1e9ff] px-4 py-2 text-sm font-bold text-black transition-colors hover:bg-[#95bee6]"
            >
              返回大厅
            </button>
          </>
        )}
      </div>

      <div className="flex items-center gap-6">
        <div className="flex items-center gap-5 text-black">
          {/* 协作状态：原版是图标 + 角标（绿=已连接，黄=连接中），在线人数挂在图标下方 */}
          {!demo && (
            <div
              className="relative group cursor-pointer hover:opacity-70"
              title={`${connected ? `已连接，在线 ${presence.length} 人` : '连接中...'}${
                presence.length
                  ? `\n${presence.map((item) => `${item.username} (${item.clientType})`).join('\n')}`
                  : ''
              }`}
            >
              <Users size={22} strokeWidth={2} />
              <span
                className={`absolute top-0 right-0 w-2.5 h-2.5 rounded-full border border-white ${connected ? 'bg-green-500' : 'bg-yellow-400'}`}
              />
              {connected && presence.length > 0 && (
                <span className="absolute -bottom-4 left-1/2 -translate-x-1/2 text-[10px] font-bold text-green-600 whitespace-nowrap">
                  {presence.length}
                </span>
              )}
            </div>
          )}

          {!demo && <LayoutControls />}

          {demo && (
            <button
              className={iconButton}
              onClick={() => useStore.getState().saveCurrentScene()}
              title="在浏览器中保存示例状态"
            >
              <Save size={22} strokeWidth={2} />
            </button>
          )}
          <button className={iconButton} onClick={exportScene} title="导出 GLB">
            <Download size={22} strokeWidth={2} />
          </button>
        </div>

        <div className="flex items-center gap-4 border-l border-gray-200 pl-6">
          {user ? (
            // 已登录：悬浮下拉框，鼠标移上去箭头翻转
            <div className="relative group flex items-center h-full py-4">
              <button
                className="flex items-center gap-1.5 text-sm font-bold text-gray-800 hover:text-[#0058a3] transition-colors cursor-pointer"
                title={`你好，${user.username}`}
              >
                你好，{user.username}
                <ChevronDown
                  size={14}
                  className="text-gray-400 group-hover:rotate-180 transition-transform duration-200"
                />
              </button>

              {/* top 的 pt-2 是鼠标从按钮移进菜单的过渡区，去掉菜单会闪 */}
              <div className="absolute top-full right-0 pt-2 w-36 opacity-0 invisible group-hover:opacity-100 group-hover:visible group-focus-within:opacity-100 group-focus-within:visible transition-all duration-200 z-50">
                <div className="bg-white border border-gray-100 rounded-xl shadow-lg overflow-hidden">
                  <button
                    onClick={logout}
                    className="w-full text-left px-4 py-3 text-sm text-gray-600 hover:text-[#157fe2] flex items-center gap-2 font-bold transition-colors cursor-pointer"
                  >
                    <LogOut size={16} />
                    退出登录
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <button
              onClick={() => setAuthModalOpen(true)}
              className="flex items-center gap-2 bg-[#d1e9ff] text-black border border-gray-200 rounded-full px-5 py-2 font-bold cursor-pointer transition-colors hover:bg-[#95bee6] text-sm"
            >
              <User size={16} /> Login
            </button>
          )}
        </div>

        {demo && (
          <a
            href="#/"
            className="whitespace-nowrap rounded-full bg-[#5b91c1] px-5 py-2 text-sm font-bold text-white transition-colors hover:bg-[#4792d8]"
          >
            正式房间
          </a>
        )}
      </div>
    </header>
  );
}
