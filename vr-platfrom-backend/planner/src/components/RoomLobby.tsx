import { useEffect, useState } from 'react';
import {
  ArrowRight,
  Box,
  ChevronDown,
  Clock,
  DoorOpen,
  LogIn,
  LogOut,
  Map,
  RefreshCw,
  Trash2,
  Upload,
  Users,
} from 'lucide-react';
import {
  createRoom,
  deleteRoom,
  listRooms,
  listScenes,
  uploadScene,
} from '../api/platform';
import useStore from '../store/useStore';
import type { RoomInfo, SceneInfo } from '../types';

const fieldClass =
  'w-full rounded-xl border border-gray-200 bg-gray-50 px-3.5 py-2.5 text-sm font-medium text-gray-800 outline-none transition-colors placeholder:text-gray-400 focus:border-[#157fe2] focus:bg-white focus:ring-4 focus:ring-[#d1e9ff]/70';

const primaryButton =
  'inline-flex items-center justify-center gap-2 rounded-full bg-[#5b91c1] px-5 py-2.5 text-sm font-bold text-white transition-colors hover:bg-[#4792d8] disabled:cursor-not-allowed disabled:bg-gray-200 disabled:text-gray-400';

const softButton =
  'inline-flex items-center justify-center gap-2 rounded-full border border-gray-200 bg-[#d1e9ff] px-5 py-2.5 text-sm font-bold text-black transition-colors hover:bg-[#95bee6] disabled:cursor-not-allowed disabled:border-gray-100 disabled:bg-gray-100 disabled:text-gray-400';

const statusLabel: Record<SceneInfo['status'], string> = {
  uploaded: '待转换',
  processing: '转换中',
  completed: '已完成',
  failed: '转换失败',
};

const statusTone: Record<SceneInfo['status'], string> = {
  uploaded: 'bg-gray-100 text-gray-500',
  processing: 'bg-amber-50 text-amber-700',
  completed: 'bg-green-50 text-green-700',
  failed: 'bg-red-50 text-red-600',
};

function formatDate(value?: string) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

/** Compact account menu, drawn the same way as the one in the room header. */
function AccountMenu() {
  const user = useStore((state) => state.user);
  const logout = useStore((state) => state.logout);
  if (!user) return null;
  return (
    <div className="relative flex h-full items-center py-4 group">
      <button
        className="flex cursor-pointer items-center gap-1.5 text-sm font-bold text-gray-800 transition-colors hover:text-[#0058a3]"
        title={`你好，${user.username}`}
      >
        你好，{user.username}
        <ChevronDown
          size={14}
          className="text-gray-400 transition-transform duration-200 group-hover:rotate-180"
        />
      </button>
      <div className="invisible absolute right-0 top-full z-50 w-36 pt-2 opacity-0 transition-all duration-200 group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100">
        <div className="overflow-hidden rounded-xl border border-gray-100 bg-white shadow-lg">
          <button
            onClick={logout}
            className="flex w-full cursor-pointer items-center gap-2 px-4 py-3 text-left text-sm font-bold text-gray-600 transition-colors hover:text-[#157fe2]"
          >
            <LogOut size={16} />
            退出登录
          </button>
        </div>
      </div>
    </div>
  );
}

export default function RoomLobby() {
  const token = useStore((state) => state.token);
  const user = useStore((state) => state.user);
  const enterRoom = useStore((state) => state.enterRoom);
  const setAuthOpen = useStore((state) => state.setAuthModalOpen);
  const [rooms, setRooms] = useState<RoomInfo[]>([]);
  const [scenes, setScenes] = useState<SceneInfo[]>([]);
  const [roomName, setRoomName] = useState('');
  const [sceneId, setSceneId] = useState('');
  const [upload, setUpload] = useState<File | null>(null);
  const [uploadName, setUploadName] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const systemScenes = scenes
    .filter((scene) => scene.isSystem && scene.status === 'completed')
    .sort((left, right) => left.name.localeCompare(right.name));
  const completedUserScenes = scenes.filter(
    (scene) => !scene.isSystem && scene.status === 'completed',
  );
  const recentScenes = scenes.filter((scene) => !scene.isSystem).slice(0, 5);
  const onlineTotal = rooms.reduce(
    (sum, room) => sum + (room.online_count || 0),
    0,
  );

  async function refresh() {
    if (!token) return;
    setError('');
    setLoading(true);
    try {
      const [nextRooms, nextScenes] = await Promise.all([
        listRooms(),
        listScenes(),
      ]);
      setRooms(nextRooms);
      setScenes(nextScenes);
      setSceneId((current) => {
        if (
          nextScenes.some(
            (scene) => scene.id === current && scene.status === 'completed',
          )
        ) {
          return current;
        }
        return (
          nextScenes.find(
            (scene) => !scene.isSystem && scene.status === 'completed',
          )?.id ||
          nextScenes.find(
            (scene) => scene.isSystem && scene.status === 'completed',
          )?.id ||
          ''
        );
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, [token]);

  async function handleUpload(event: React.FormEvent) {
    event.preventDefault();
    if (!upload) return;
    setBusy(true);
    try {
      await uploadScene(
        upload,
        uploadName || upload.name.replace(/\.[^.]+$/, ''),
      );
      setUpload(null);
      setUploadName('');
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '上传失败');
    } finally {
      setBusy(false);
    }
  }

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const room = await createRoom(roomName, sceneId);
      setRoomName('');
      await refresh();
      enterRoom(room);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '创建失败');
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(room: RoomInfo) {
    if (!confirm(`删除房间“${room.name}”？家具和布局也会被清除。`)) return;
    try {
      await deleteRoom(room.id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '删除失败');
    }
  }

  return (
    // The room editor locks the document to h-screen; the lobby instead owns its
    // own scroll container so older rooms stay reachable on any viewport height.
    <div className="h-screen w-screen overflow-y-auto overscroll-contain bg-[#f6f6f6] text-gray-900">
      <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-gray-100 bg-white px-5 lg:px-8">
        <div className="flex min-w-0 items-center gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#d1e9ff] text-[#0058a3]">
            <Box size={20} strokeWidth={1.7} />
          </span>
          <div className="min-w-0 leading-tight">
            <div className="truncate text-sm font-black tracking-tight">
              SmartLayout XR
            </div>
            <div className="truncate text-[11px] font-medium text-gray-400">
              VR 空间协作平台
            </div>
          </div>
        </div>

        <nav
          className="hidden items-center gap-1 text-sm font-bold text-gray-500 md:flex"
          aria-label="主要导航"
        >
          <a
            href="#/"
            aria-current="page"
            className="rounded-full bg-[#d1e9ff] px-4 py-2 text-[#0058a3]"
          >
            公共房间
          </a>
          <a
            href="#/start-preview"
            className="rounded-full px-4 py-2 transition-colors hover:bg-gray-50 hover:text-[#0058a3]"
          >
            开始页预览
          </a>
          <a
            href="#/demo"
            className="rounded-full px-4 py-2 transition-colors hover:bg-gray-50 hover:text-[#0058a3]"
          >
            示例体验
          </a>
        </nav>

        <div className="flex shrink-0 items-center gap-3">
          {token ? (
            <AccountMenu />
          ) : (
            <button onClick={() => setAuthOpen(true)} className={softButton}>
              <LogIn size={16} /> 登录 / 注册
            </button>
          )}
        </div>
      </header>

      {!token ? (
        <main className="mx-auto flex min-h-[calc(100vh-64px)] max-w-6xl flex-col items-center justify-center gap-12 px-6 py-16 lg:flex-row lg:justify-between">
          <div className="max-w-xl">
            <div className="mb-4 inline-flex items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-bold text-[#0058a3] shadow-sm">
              <span className="h-1.5 w-1.5 rounded-full bg-[#157fe2]" /> Web 与
              VR 实时同步
            </div>
            <h1 className="text-4xl font-black leading-tight tracking-tight sm:text-5xl">
              上传扫描户型，
              <br />
              邀请同学一起布置空间。
            </h1>
            <p className="mt-5 text-base leading-8 text-gray-600 sm:text-lg">
              家具由校园服务器统一提供；扫描模型只作为房间外壳。正式房间需要登录，示例场景可直接体验。
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button
                onClick={() => setAuthOpen(true)}
                className={primaryButton}
              >
                登录或注册 <ArrowRight size={17} />
              </button>
              <a href="#/demo" className={softButton}>
                先看看示例
              </a>
            </div>
          </div>
          <div className="grid h-72 w-full max-w-80 place-items-center rounded-[40px] bg-gradient-to-br from-[#d1e9ff] to-[#5b91c1] shadow-xl">
            <DoorOpen size={96} strokeWidth={1.2} className="text-white" />
          </div>
        </main>
      ) : (
        <main className="mx-auto grid max-w-7xl gap-6 px-5 py-8 lg:grid-cols-[minmax(0,1fr)_360px] lg:px-8">
          <section className="min-w-0">
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-widest text-gray-400">
                  Public Rooms
                </span>
                <h1 className="mt-1 flex items-center gap-2 text-2xl font-black tracking-tight">
                  公共房间
                  <span className="rounded-full border border-gray-200 bg-white px-2.5 py-0.5 text-xs font-bold text-gray-500">
                    {rooms.length}
                  </span>
                </h1>
                <p className="mt-1 text-sm text-gray-500">
                  所有已登录用户均可查看并加入，按创建时间从新到旧排列。
                </p>
              </div>
              <div className="flex items-center gap-3">
                <span className="hidden items-center gap-1.5 rounded-full bg-white px-3 py-2 text-xs font-bold text-green-700 shadow-sm sm:inline-flex">
                  <Users size={14} /> {onlineTotal} 人在线
                </span>
                <button
                  onClick={() => void refresh()}
                  disabled={loading}
                  className="grid h-10 w-10 place-items-center rounded-full border border-gray-200 bg-white text-gray-600 transition-colors hover:border-[#157fe2] hover:text-[#0058a3] disabled:opacity-60"
                  title="刷新房间列表"
                  aria-label="刷新房间列表"
                >
                  <RefreshCw
                    size={18}
                    className={loading ? 'animate-spin' : undefined}
                  />
                </button>
              </div>
            </div>

            {error && (
              <div
                className="mb-5 flex items-center justify-between gap-3 rounded-2xl border border-red-100 bg-red-50 px-4 py-3 text-sm font-medium text-red-700"
                role="alert"
              >
                <span>{error}</span>
                <button
                  onClick={() => void refresh()}
                  className="shrink-0 rounded-full bg-white px-3 py-1.5 text-xs font-bold text-red-700"
                >
                  重试
                </button>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              {rooms.map((room) => (
                <article
                  key={room.id}
                  className="flex flex-col rounded-2xl border border-gray-100 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h2 className="truncate text-lg font-black tracking-tight">
                        {room.name}
                      </h2>
                      <p className="mt-1 flex items-center gap-1.5 truncate text-sm text-gray-500">
                        <Map size={14} className="shrink-0 text-gray-400" />
                        <span className="truncate">
                          {room.scene_name || room.scene_id}
                        </span>
                      </p>
                    </div>
                    <span
                      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-bold ${
                        room.online_count > 0
                          ? 'bg-green-50 text-green-700'
                          : 'bg-gray-100 text-gray-500'
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${room.online_count > 0 ? 'bg-green-500' : 'bg-gray-400'}`}
                      />
                      {room.online_count} 在线
                    </span>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                    {room.scene_is_system && (
                      <span className="rounded-full bg-indigo-50 px-2.5 py-1 font-bold text-indigo-700">
                        示例户型
                      </span>
                    )}
                    {room.created_by === user?.id && (
                      <span className="rounded-full bg-[#d1e9ff] px-2.5 py-1 font-bold text-[#0058a3]">
                        我创建的
                      </span>
                    )}
                    {formatDate(room.created_at) && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-gray-50 px-2.5 py-1 font-medium text-gray-500">
                        <Clock size={12} /> {formatDate(room.created_at)}
                      </span>
                    )}
                  </div>

                  <div className="mt-4 flex gap-2 border-t border-gray-100 pt-4">
                    <button
                      onClick={() => enterRoom(room)}
                      className={`${softButton} flex-1`}
                    >
                      加入房间 <ArrowRight size={15} />
                    </button>
                    {room.created_by === user?.id && (
                      <button
                        onClick={() => void handleDelete(room)}
                        className="grid h-10 w-10 shrink-0 place-items-center rounded-full border border-gray-200 text-gray-400 transition-colors hover:border-red-200 hover:bg-red-50 hover:text-red-600"
                        title="仅创建者可删除"
                        aria-label={`删除房间 ${room.name}`}
                      >
                        <Trash2 size={16} />
                      </button>
                    )}
                  </div>
                </article>
              ))}

              {rooms.length === 0 && !loading && (
                <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-gray-300 bg-white/70 px-6 py-14 text-center sm:col-span-2">
                  <span className="grid h-14 w-14 place-items-center rounded-2xl bg-[#d1e9ff] text-[#0058a3]">
                    <DoorOpen size={26} strokeWidth={1.4} />
                  </span>
                  <h2 className="text-base font-black">还没有公共房间</h2>
                  <p className="max-w-sm text-sm text-gray-500">
                    在右侧选择系统示例户型，创建第一个协作房间。
                  </p>
                </div>
              )}
              {rooms.length === 0 && loading && (
                <div
                  className="flex items-center justify-center gap-3 rounded-2xl border border-gray-100 bg-white px-6 py-14 text-sm font-medium text-gray-500 sm:col-span-2"
                  role="status"
                >
                  <RefreshCw size={18} className="animate-spin" />{' '}
                  正在读取公共房间…
                </div>
              )}
            </div>
          </section>

          <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
            <form
              onSubmit={handleCreate}
              className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm"
            >
              <div className="flex items-center gap-2.5">
                <span className="grid h-9 w-9 place-items-center rounded-xl bg-[#d1e9ff] text-[#0058a3]">
                  <DoorOpen size={17} strokeWidth={1.7} />
                </span>
                <div>
                  <h2 className="text-sm font-black tracking-tight">
                    创建房间
                  </h2>
                  <p className="text-[11px] text-gray-400">
                    选择户型后立即进入协作
                  </p>
                </div>
              </div>

              <label
                className="mt-4 block text-xs font-bold text-gray-500"
                htmlFor="room-name"
              >
                房间名称
              </label>
              <input
                id="room-name"
                required
                value={roomName}
                onChange={(event) => setRoomName(event.target.value)}
                placeholder="例如：主卧"
                className={`${fieldClass} mt-1.5`}
              />

              <label
                className="mt-3 block text-xs font-bold text-gray-500"
                htmlFor="room-scene"
              >
                房间户型
              </label>
              <select
                id="room-scene"
                required
                value={sceneId}
                onChange={(event) => setSceneId(event.target.value)}
                className={`${fieldClass} mt-1.5 cursor-pointer`}
              >
                <option value="">选择房间户型</option>
                {systemScenes.length > 0 && (
                  <optgroup label="系统示例户型（只读）">
                    {systemScenes.map((scene) => (
                      <option key={scene.id} value={scene.id}>
                        {scene.name}
                        {scene.metadata?.floor
                          ? ` · ${scene.metadata.floor}`
                          : ''}
                      </option>
                    ))}
                  </optgroup>
                )}
                {completedUserScenes.length > 0 && (
                  <optgroup label="我的扫描户型">
                    {completedUserScenes.map((scene) => (
                      <option key={scene.id} value={scene.id}>
                        {scene.name}
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>

              <button
                disabled={busy || !sceneId || !roomName.trim()}
                className={`${primaryButton} mt-4 w-full`}
              >
                创建并进入 <ArrowRight size={16} />
              </button>
            </form>

            <form
              onSubmit={handleUpload}
              className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm"
            >
              <div className="flex items-center gap-2.5">
                <span className="grid h-9 w-9 place-items-center rounded-xl bg-[#d1e9ff] text-[#0058a3]">
                  <Upload size={17} strokeWidth={1.7} />
                </span>
                <div>
                  <h2 className="text-sm font-black tracking-tight">
                    上传扫描户型
                  </h2>
                  <p className="text-[11px] text-gray-400">
                    上传后自动转换为 GLB
                  </p>
                </div>
              </div>

              <label
                className="mt-4 block text-xs font-bold text-gray-500"
                htmlFor="scan-name"
              >
                扫描名称（可选）
              </label>
              <input
                id="scan-name"
                value={uploadName}
                onChange={(event) => setUploadName(event.target.value)}
                placeholder="默认使用文件名"
                className={`${fieldClass} mt-1.5`}
              />

              <label className="mt-3 flex cursor-pointer items-center justify-between gap-2 rounded-xl border border-dashed border-gray-300 bg-gray-50 px-3.5 py-3 text-sm text-gray-500 transition-colors hover:border-[#157fe2] hover:bg-white hover:text-[#0058a3]">
                <span className="truncate">
                  {upload ? upload.name : '选择文件（obj / fbx / ifc / zip）'}
                </span>
                <Upload size={16} className="shrink-0" />
                <input
                  type="file"
                  className="hidden"
                  onChange={(event) =>
                    setUpload(event.target.files?.[0] || null)
                  }
                />
              </label>

              <button
                disabled={busy || !upload}
                className={`${softButton} mt-4 w-full`}
              >
                {busy ? '处理中…' : '上传并开始转换'}
              </button>

              {recentScenes.length > 0 && (
                <div className="mt-4 space-y-1.5 border-t border-gray-100 pt-3">
                  <div className="text-[11px] font-bold uppercase tracking-widest text-gray-400">
                    我的扫描
                  </div>
                  {recentScenes.map((scene) => (
                    <div
                      key={scene.id}
                      className="flex items-center justify-between gap-2 text-xs"
                    >
                      <span className="truncate text-gray-600">
                        {scene.name}
                      </span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 font-bold ${statusTone[scene.status]}`}
                      >
                        {statusLabel[scene.status]}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </form>
          </aside>
        </main>
      )}
    </div>
  );
}
