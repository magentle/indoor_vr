import { useEffect, useReducer, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Armchair, Box, Check, ChevronLeft, ChevronRight, DoorOpen, FolderOpen, Headset, LayoutGrid, Monitor, MousePointer2, Play, Plus, Save, Sofa, Users, X } from 'lucide-react';
import { createPreviewState, previewReducer, previewRooms } from './previewState';
import type { FurnitureKind } from './previewState';
import './vr-preview.css';

const furniture = [
  { kind: 'chair' as FurnitureKind, label: '休闲椅', Icon: Armchair },
  { kind: 'sofa' as FurnitureKind, label: '双人沙发', Icon: Sofa },
  { kind: 'table' as FurnitureKind, label: '小茶几', Icon: Box },
];
const pageTitles = { home: '进入你的空间', rooms: '选择一个房间', menu: '房间操作', furniture: '添加家具', layouts: '加载布局', 'confirm-load': '替换当前布局？' };

export default function VRPreview() {
  const [state, dispatch] = useReducer(previewReducer, undefined, createPreviewState);
  const [roomPage, setRoomPage] = useState(0);
  const [layoutPage, setLayoutPage] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const room = previewRooms.find((entry) => entry.id === state.roomId);
  const roomState = state.roomId ? state.rooms[state.roomId] : undefined;
  const layouts = roomState?.layouts ?? [];
  const pending = layouts.find((entry) => entry.id === state.pendingLayout);

  useEffect(() => {
    const previousTitle = document.title;
    document.title = 'SmartLayout XR · VR 操作原型';
    const onKey = (event: KeyboardEvent) => {
      if (event.repeat || event.altKey || event.ctrlKey || event.metaKey) return;
      if (event.key === 'Escape') { event.preventDefault(); dispatch({ type: 'back' }); }
      if (event.key.toLowerCase() === 'm') { event.preventDefault(); dispatch({ type: 'toggle-menu' }); }
    };
    window.addEventListener('keydown', onKey);
    return () => { document.title = previousTitle; window.removeEventListener('keydown', onKey); };
  }, []);

  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, [state.page, state.hidden]);

  function enterRoom(id: string) { setLayoutPage(0); dispatch({ type: 'enter', roomId: id }); }

  return (
    <div className="vr-preview">
      <div className="vrp-environment" aria-hidden="true">
        <div className="vrp-window" /><div className="vrp-light" /><div className="vrp-floor" />
        <div className="vrp-room-line" /><div className="vrp-plant"><i /><i /><i /><span /></div>
        <div className="vrp-bench" />
      </div>
      <header className="vrp-preview-bar">
        <a href="#/start-preview" className="vrp-brand"><Box size={22} /><span>SmartLayout <b>XR</b></span></a>
        <span className="vrp-version"><Headset size={15} /> VR 内部操作 · HTML 原型</span>
        <a className="vrp-web-link" href="#/start-preview"><Monitor size={16} /> Web 版 <ArrowRight size={15} /></a>
      </header>

      <main className="vrp-stage">
        <div className="vrp-stage-label"><span /> 专注于空间，只留下必要的操作</div>
        {state.hidden ? (
          <section className="vrp-closed" aria-label="面板已收起">
            <Headset size={38} strokeWidth={1.3} /><h1 tabIndex={-1} ref={heading}>空间，留给你。</h1>
            <p>菜单已收起 · 此处仅演示面板交互，不渲染真实房间</p>
            <button className="vrp-primary" onClick={() => dispatch({ type: 'toggle-menu' })}><LayoutGrid size={23} /> 打开菜单 <span>M</span></button>
          </section>
        ) : (
          <section className="vrp-panel" aria-labelledby="vrp-title">
            <header className="vrp-panel-header">
              <span className="vrp-panel-brand"><Headset size={23} /><span>SMARTLAYOUT <b>XR</b></span></span>
              <span className="vrp-mode"><i /> 交互演示</span>
            </header>
            <div className="vrp-heading-row">
              <div><p className="vrp-overline">{room ? `${room.scene} / 房间内菜单` : 'YOUR SPACE, YOUR PACE'}</p><h1 id="vrp-title" tabIndex={-1} ref={heading}>{pageTitles[state.page]}</h1></div>
              {state.page !== 'home' && <button className="vrp-back" aria-label={state.page === 'menu' ? '收起菜单' : '返回上一级'} onClick={() => dispatch({ type: 'back' })}>{state.page === 'menu' ? <X size={25} /> : <ArrowLeft size={25} />}</button>}
            </div>

            <div className="vrp-content">
              {state.page === 'home' && <>
                <p className="vrp-description">从一个熟悉的房间，开始你的第一次布置。</p>
                <button className="vrp-start" onClick={() => enterRoom('bedroom')}><span className="vrp-action-icon"><Play size={30} fill="currentColor" /></span><span><strong>开始体验</strong><small>少女卧室 · 示例场景</small></span><ArrowRight size={29} /></button>
                <button className="vrp-room-choice" onClick={() => dispatch({ type: 'navigate', page: 'rooms' })}><LayoutGrid size={27} /><span>选择房间</span><small>示例 / 公共房间</small><ChevronRight size={24} /></button>
                <p className="vrp-quiet-note">上传户型与账户管理，请在 Web 端完成。</p>
              </>}

              {state.page === 'menu' && <>
                <div className="vrp-room-summary"><span><DoorOpen size={20} /> {room?.name}</span><span>{roomState?.furniture.length ?? 0} 件演示家具</span></div>
                <button className="vrp-continue vrp-primary" onClick={() => dispatch({ type: 'toggle-menu' })}><Play size={25} fill="currentColor" /><span>继续布置</span><small>收起面板，回到空间</small><ArrowRight size={26} /></button>
                <div className="vrp-action-grid">
                  <button onClick={() => dispatch({ type: 'navigate', page: 'furniture' })}><Armchair size={33} strokeWidth={1.5} /><strong>添加家具</strong></button>
                  <button onClick={() => dispatch({ type: 'save' })}><Save size={33} strokeWidth={1.5} /><strong>保存布局</strong></button>
                  <button onClick={() => { setLayoutPage(0); dispatch({ type: 'navigate', page: 'layouts' }); }}><FolderOpen size={33} strokeWidth={1.5} /><strong>加载布局</strong></button>
                </div>
                <button className="vrp-leave" onClick={() => dispatch({ type: 'leave' })}><DoorOpen size={20} /> 离开房间</button>
              </>}

              {state.page === 'rooms' && <>
                <p className="vrp-description">选择即可进入。公共房间仅演示入口，不连接真实用户。</p>
                <div className="vrp-list">{previewRooms.slice(roomPage * 3, roomPage * 3 + 3).map((entry) => <button key={entry.id} onClick={() => enterRoom(entry.id)}><span className="vrp-list-icon">{entry.kind === '示例空间' ? <DoorOpen size={25} /> : <Users size={25} />}</span><span><strong>{entry.name}</strong><small>{entry.scene} · {entry.kind}</small></span><ChevronRight size={25} /></button>)}</div>
                <Pagination page={roomPage} count={previewRooms.length} onChange={setRoomPage} />
              </>}

              {state.page === 'furniture' && <>
                <p className="vrp-description">点选一次，添加一件。这里只演示操作，不加载服务器模型。</p>
                <div className="vrp-list">{furniture.map(({ kind, label, Icon }) => <button key={kind} onClick={() => dispatch({ type: 'add', kind })}><span className="vrp-list-icon"><Icon size={30} /></span><span><strong>{label}</strong><small>演示家具</small></span><Plus size={26} /></button>)}</div>
                <div className="vrp-sub-status"><Box size={18} /> 当前布局：{roomState?.furniture.length ?? 0} 件家具</div>
              </>}

              {state.page === 'layouts' && <>
                <p className="vrp-description">{room?.name} · 已保存 {layouts.length} 个布局</p>
                <div className="vrp-list">{layouts.slice(layoutPage * 3, layoutPage * 3 + 3).map((layout) => <button key={layout.id} onClick={() => dispatch({ type: 'choose-layout', id: layout.id })}><span className="vrp-list-icon"><FolderOpen size={27} /></span><span><strong>{layout.name}</strong><small>{layout.furniture.length} 件家具 · 本次演示</small></span><ChevronRight size={25} /></button>)}</div>
                <Pagination page={layoutPage} count={layouts.length} onChange={setLayoutPage} />
              </>}

              {state.page === 'confirm-load' && <>
                <div className="vrp-load-preview"><FolderOpen size={39} strokeWidth={1.4} /><strong>{pending?.name}</strong><span>{pending?.furniture.length} 件家具</span></div>
                <p className="vrp-load-warning">当前房间的家具将被整套替换。<br />未保存的修改不会保留。</p>
                <div className="vrp-confirm-actions"><button onClick={() => dispatch({ type: 'back' })}>返回</button><button className="vrp-primary" onClick={() => dispatch({ type: 'confirm-load' })}><Check size={23} /> 确认加载</button></div>
              </>}
            </div>

            <footer className="vrp-panel-footer"><div className="vrp-notice" role="status" aria-live="polite">{state.notice ? <><Check size={17} /><span>{state.notice}</span></> : <><MousePointer2 size={17} /><span>指向按钮 · 点击确认</span></>}</div><span className="vrp-local-label">本地预览</span></footer>
          </section>
        )}
        <div className="vrp-input-guide"><span><MousePointer2 size={15} /> 鼠标模拟射线 · 点击模拟扳机</span><span><kbd>Esc</kbd> 返回</span><span><kbd>M</kbd> 开关菜单</span></div>
      </main>
      <footer className="vrp-preview-footer"><span>VR PANEL STUDY <b>02</b></span><span>演示数据 · 刷新重置 · 尚未接入 Unity / 真实联机</span></footer>
    </div>
  );
}

function Pagination({ page, count, onChange }: { page: number; count: number; onChange: (page: number) => void }) {
  const pages = Math.max(1, Math.ceil(count / 3));
  return <nav className="vrp-pagination" aria-label="列表分页"><button aria-label="上一页" disabled={page === 0} onClick={() => onChange(page - 1)}><ChevronLeft size={25} /> 上一页</button><span>{page + 1} / {pages}</span><button aria-label="下一页" disabled={page + 1 >= pages} onClick={() => onChange(page + 1)}>下一页 <ChevronRight size={25} /></button></nav>;
}
