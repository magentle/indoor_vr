import { useEffect, useState } from 'react';
import { FolderOpen, RefreshCw, Save, Trash2, X } from 'lucide-react';
import { applyLayout, deleteLayout, listLayouts, overwriteLayout, saveLayout } from '../api/platform';
import useStore from '../store/useStore';
import type { LayoutInfo } from '../types';

export default function LayoutControls() {
  const room = useStore((state) => state.activeRoom);
  const user = useStore((state) => state.user);
  const [open, setOpen] = useState(false);
  const [layouts, setLayouts] = useState<LayoutInfo[]>([]);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function refresh() {
    if (!room) return;
    try {
      setLayouts(await listLayouts(room.id));
      setError('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '加载失败');
    }
  }

  useEffect(() => { if (open) void refresh(); }, [open, room?.id]);
  if (!room) return null;

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    try { await action(); await refresh(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '操作失败'); }
    finally { setBusy(false); }
  }

  return (
    <>
      {/* 图标样式跟 RightHeader 里那一排保持一致 */}
      <button
        onClick={() => setOpen(true)}
        title="保存与加载布局"
        className="cursor-pointer hover:opacity-70 text-black hover:text-blue-600 transition-colors"
      >
        <FolderOpen size={22} strokeWidth={2} />
      </button>
      {open && <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/35" onMouseDown={() => setOpen(false)}>
        <div className="w-[560px] max-w-[calc(100vw-32px)] rounded-2xl bg-white p-6 shadow-2xl" onMouseDown={(event) => event.stopPropagation()}>
          <div className="flex items-center justify-between"><div><h2 className="text-xl font-black">保存与加载布局</h2><p className="text-sm text-gray-500">加载会立即替换房间内所有共享家具。</p></div><button onClick={() => setOpen(false)}><X /></button></div>
          <form className="mt-5 flex gap-2" onSubmit={(event) => { event.preventDefault(); void run(async () => { await saveLayout(room.id, name); setName(''); }); }}>
            <input required value={name} onChange={(event) => setName(event.target.value)} placeholder="新布局名称" className="flex-1 rounded-lg border px-3" />
            <button disabled={busy} className="flex items-center gap-2 rounded-lg bg-black px-4 py-2 font-bold text-white"><Save size={16} /> 保存当前状态</button>
          </form>
          {error && <div className="mt-3 rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}</div>}
          <div className="mt-4 max-h-80 space-y-2 overflow-y-auto">
            {layouts.map((layout) => {
              const manager = layout.created_by === user?.id || room.created_by === user?.id;
              return <div key={layout.id} className="flex items-center gap-2 rounded-xl border p-3"><div className="min-w-0 flex-1"><div className="truncate font-bold">{layout.name}</div><div className="text-xs text-gray-500">{layout.furniture_data.length} 件家具</div></div><button disabled={busy} onClick={() => void run(() => applyLayout(layout.id))} className="rounded-lg bg-blue-600 px-3 py-2 text-sm font-bold text-white">加载</button>{manager && <><button title="用当前状态覆盖" disabled={busy} onClick={() => void run(() => overwriteLayout(layout.id))} className="rounded-lg border p-2"><RefreshCw size={16} /></button><button title="删除布局" disabled={busy} onClick={() => void run(() => deleteLayout(layout.id))} className="rounded-lg border p-2 text-red-600"><Trash2 size={16} /></button></>}</div>;
            })}
            {layouts.length === 0 && <div className="py-8 text-center text-gray-400">尚未保存布局</div>}
          </div>
        </div>
      </div>}
    </>
  );
}
