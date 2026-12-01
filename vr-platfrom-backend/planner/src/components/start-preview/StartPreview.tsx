import { useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowRight, ArrowUpRight, Box, Check, ChevronRight, CircleHelp, DoorOpen, Layers3, LockKeyhole, LogIn, LogOut, Monitor, Radio, RefreshCw, ScanLine, Sparkles, Users, WifiOff, X } from 'lucide-react';
import AuthModal from '../AuthModal';
import useStore from '../../store/useStore';
import InfoDialog from './InfoDialog';
import SpaceIllustration from './SpaceIllustration';
import { useStartHealth, useStartRooms } from './useStartData';
import './start-preview.css';

type Guide = 'vr' | 'furniture' | null;

export default function StartPreview() {
  const token = useStore((state) => state.token);
  const user = useStore((state) => state.user);
  const setAuthOpen = useStore((state) => state.setAuthModalOpen);
  const enterRoom = useStore((state) => state.enterRoom);
  const logout = useStore((state) => state.logout);
  const { rooms, loading, error, refresh } = useStartRooms(token);
  const health = useStartHealth();
  const [selection, setSelection] = useState<{ id: string; token: string | null } | null>(null);
  const [guide, setGuide] = useState<Guide>(null);
  const [notice, setNotice] = useState('');
  const roomPanel = useRef<HTMLElement>(null);
  const joining = useRef(false);
  const selected = selection?.token === token ? rooms.find((room) => room.id === selection.id) : undefined;

  useEffect(() => {
    setSelection(null);
    joining.current = false;
  }, [token]);

  useEffect(() => {
    const previousTitle = document.title;
    document.title = 'SmartLayout XR · 开始页预览';
    return () => { document.title = previousTitle; };
  }, []);

  function focusRooms() {
    if (!token) { setAuthOpen(true); return; }
    roomPanel.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    roomPanel.current?.focus({ preventScroll: true });
  }

  function joinSelected() {
    if (joining.current || !selected || loading || error) return;
    if (!useStore.getState().token) { setAuthOpen(true); return; }
    joining.current = true;
    enterRoom(selected);
  }

  return (
    <div className="start-preview">
      <a href="#sp-rooms" className="sp-skip" onClick={(event) => { event.preventDefault(); focusRooms(); }}>跳到公共房间</a>
      <div className="sp-shell">
        <header className="sp-header">
          <a className="sp-brand" href="#/start-preview" aria-label="SmartLayout 开始页">
            <span className="sp-brand-mark"><Box size={25} strokeWidth={1.5} /></span>
            <span><strong>SmartLayout<span> XR</span></strong><small>空间设计 · 不止于屏幕</small></span>
          </a>
          <nav className="sp-navigation" aria-label="主要导航">
            <span className="sp-nav-active">工作空间</span>
            <a href="#/vr-preview">VR 操作版 <ArrowUpRight size={13} /></a>
            <a href="#/demo">示例体验 <ArrowUpRight size={13} /></a>
            <a href="#/">原版大厅 <ArrowUpRight size={13} /></a>
          </nav>
          <div className="sp-header-actions">
            <span className="sp-preview-badge">DESIGN PREVIEW <span>01</span></span>
            {token ? <><span className="sp-account" title={user?.username}><span>{(user?.username || 'U').slice(0, 1).toUpperCase()}</span><span>{user?.username || '已登录'}</span></span><button className="sp-icon-button" aria-label="退出登录" onClick={logout}><LogOut size={17} /></button></>
              : <button className="sp-account-button" onClick={() => setAuthOpen(true)}>登录 / 注册 <ArrowRight size={16} /></button>}
          </div>
        </header>

        <main className="sp-main">
          <div className="sp-section-line"><span><i /> YOUR NEXT SPACE STARTS HERE</span><span>WEB + UNITY VR</span></div>
          <div className="sp-workspace">
            <div className="sp-left">
              <section className="sp-hero" aria-labelledby="sp-hero-title">
                <div className="sp-hero-orbit" aria-hidden="true" />
                <div className="sp-hero-copy">
                  <span className="sp-eyebrow"><span /> 真实空间，无限可能</span>
                  <h1 id="sp-hero-title">把空间构想，<br /><em>变成共同体验。</em></h1>
                  <p>从扫描户型到家具布局，在网页中规划，<br className="sp-desktop-break" />在 VR 中感受。让每一个想法，都有真实尺度。</p>
                  <div className="sp-hero-actions"><button className="sp-button sp-button-primary" onClick={focusRooms}>进入协作空间 <ArrowRight size={18} /></button><a className="sp-button sp-button-outline" href="#/demo">先体验示例 <ArrowUpRight size={16} /></a></div>
                  <div className="sp-hero-proof"><span><Monitor size={14} /> Web 规划</span><i /><span><ScanLine size={14} /> VR 交互</span><i /><span><Users size={14} /> 多人共创</span></div>
                </div>
                <SpaceIllustration />
                <div className="sp-hero-bottom"><span>DESIGN IN SYNC.</span><span><span className="sp-live-line" /> 空间概念示意 · 非实时场景</span></div>
              </section>

              <section className="sp-capabilities" aria-labelledby="sp-capabilities-title">
                <div className="sp-subheading"><h2 id="sp-capabilities-title">从这里，开始探索</h2><span>一个空间，多种可能 <ArrowDown size={13} /></span></div>
                <div className="sp-feature-grid">
                  <button className="sp-feature" onClick={focusRooms}><span className="sp-feature-top"><Users size={22} strokeWidth={1.5} /><span>01</span></span><strong>多人协同</strong><p>进入同一房间，<br />一起调整共享布局。</p><span className="sp-feature-link">浏览公共房间 <ArrowUpRight size={15} /></span></button>
                  <button className="sp-feature" onClick={() => setGuide('vr')}><span className="sp-feature-top"><ScanLine size={22} strokeWidth={1.5} /><span>02</span></span><strong>VR 沉浸交互</strong><p>走入设计之中，<br />感受空间的真实尺度。</p><span className="sp-feature-link">查看连接指南 <ArrowUpRight size={15} /></span></button>
                  <a className="sp-feature" href="#/"><span className="sp-feature-top"><Layers3 size={22} strokeWidth={1.5} /><span>03</span></span><strong>扫描户型</strong><p>上传自己的空间，<br />也可从示例户型开始。</p><span className="sp-feature-link">前往户型管理 <ArrowUpRight size={15} /></span></a>
                  <button className="sp-feature" onClick={() => setGuide('furniture')}><span className="sp-feature-top"><Sparkles size={22} strokeWidth={1.5} /><span>04</span></span><strong>家具布局生成</strong><p>服务端家具资源，<br />串联灵感与布局。</p><span className="sp-feature-link">了解布局工具 <ArrowUpRight size={15} /></span></button>
                </div>
              </section>
              <div className="sp-workflow"><span>YOUR WORKFLOW</span><span>导入户型 <ChevronRight size={13} /> 布置家具 <ChevronRight size={13} /> 多端协同 <ChevronRight size={13} /> 保存方案</span></div>
            </div>

            <aside id="sp-rooms" ref={roomPanel} tabIndex={-1} className="sp-room-panel" aria-labelledby="sp-rooms-title">
              <div className="sp-room-heading"><div><span className="sp-kicker">COLLABORATION</span><h2 id="sp-rooms-title">公共协作房间<span className="sp-room-count">{token && !loading && !error ? String(rooms.length).padStart(2, '0') : '—'}</span></h2></div><button className="sp-icon-button" title="刷新房间" aria-label="刷新房间" disabled={!token || loading} onClick={refresh}><RefreshCw size={17} className={loading ? 'sp-spin' : ''} /></button></div>
              <div className="sp-room-status"><span><i /> {token && !loading && !error ? `${rooms.reduce((sum, room) => sum + room.online_count, 0)} 位成员在线` : '连接彼此，创造空间'}</span><span>PUBLIC</span></div>

              <div className="sp-room-body" aria-busy={loading} aria-live="polite">
                {!token ? <div className="sp-room-empty"><div className="sp-empty-visual"><Box size={48} strokeWidth={.85} /><span><LockKeyhole size={15} /></span></div><h3>你的下一次共创<br />从这里开始</h3><p>登录后，查看并加入公共房间。<br />让 Web 与 VR 共享同一份设计。</p><button className="sp-button sp-button-primary" onClick={() => setAuthOpen(true)}><LogIn size={16} /> 登录并探索房间</button><span className="sp-empty-footnote">还没有账号？可在登录窗口注册</span></div>
                  : loading && rooms.length === 0 ? <div className="sp-room-empty" role="status"><RefreshCw className="sp-spin" size={28} /><h3>正在发现空间</h3><p>正在读取服务器上的公共房间…</p></div>
                    : error ? <div className="sp-room-empty"><WifiOff size={34} /><h3>暂时无法获取房间</h3><p role="alert">{error}</p><button className="sp-button sp-button-outline" onClick={refresh}>重试 <RefreshCw size={15} /></button></div>
                      : rooms.length === 0 ? <div className="sp-room-empty"><DoorOpen size={40} strokeWidth={1.2} /><h3>留白，也是一种开始</h3><p>目前还没有公共房间。<br />用扫描户型或固定示例创建第一个。</p><a className="sp-button sp-button-primary" href="#/">创建一个房间 <ArrowUpRight size={16} /></a><a className="sp-text-link" href="#/demo">先看看示例空间</a></div>
                        : <div className="sp-room-list" aria-label="选择公共房间">{rooms.map((room, index) => <button key={room.id} className={`sp-room-row ${selected?.id === room.id ? 'is-selected' : ''}`} aria-pressed={selected?.id === room.id} disabled={loading} onClick={() => setSelection({ id: room.id, token })}><span className="sp-room-avatar"><Box size={22} strokeWidth={1.1} /><small>{String(index + 1).padStart(2, '0')}</small></span><span className="sp-room-info"><strong>{room.name}</strong><span>{room.scene_name || room.scene_id}</span><small>{room.online_count} 人在线{room.scene_is_system ? ' · 示例户型' : ''}</small></span><span className="sp-room-check">{selected?.id === room.id ? <Check size={14} /> : <ChevronRight size={14} />}</span></button>)}</div>}
              </div>

              <div className="sp-room-join"><div><span>{selected ? '已选择空间' : '准备好一起设计了吗？'}</span><strong>{selected?.name || '选择房间，即可加入协作'}</strong></div><button className="sp-button sp-button-primary" disabled={!token || !selected || loading || Boolean(error)} onClick={joinSelected}>加入所选房间 <ArrowRight size={17} /></button><p><LockKeyhole size={11} /> 共享布局 · 仅房间创建者可删除房间</p></div>
              <button className="sp-room-help" onClick={() => setGuide('vr')}><CircleHelp size={14} /> 如何让 VR 加入同一房间？ <ArrowUpRight size={13} /></button>
            </aside>
          </div>

          <section className="sp-demo-strip"><div className="sp-demo-icon"><Layers3 size={24} strokeWidth={1.4} /></div><div><h2>从一个熟悉的空间开始</h2><p>Bedroom girl、Kitchen 等固定示例，带你熟悉空间与布局操作。</p></div><a href="#/demo">探索示例场景 <ArrowUpRight size={17} /></a></section>
        </main>

        <footer className="sp-footer"><span>SMARTLAYOUT XR <span className="sp-footer-slash">/</span> 3D 扫描场景多人协作系统</span><div><button className={`sp-health is-${health.status}`} disabled={health.status === 'checking'} onClick={health.retry} title={`统一后端：${location.origin}。点击重新检查。`}><span /> {health.status === 'checking' ? '正在检查后端' : health.status === 'online' ? '后端服务可达' : '后端暂不可达'}</button><span className="sp-footer-divider" /><button className="sp-footer-help" onClick={() => setNotice('这是 Web 开始页视觉预览。现有大厅和编辑器保持不变；确认效果后，再迁移至 Unity UI Toolkit。')}>关于本次预览 <CircleHelp size={13} /></button></div></footer>
      </div>

      {notice && <div className="sp-notice" role="status"><p>{notice}</p><button className="sp-icon-button" aria-label="关闭提示" onClick={() => setNotice('')}><X size={17} /></button></div>}
      {guide && <InfoDialog title={guide === 'vr' ? '让 Web 与 VR 相遇在同一房间' : '从家具资源，到你的布局方案'} onClose={() => setGuide(null)}>{guide === 'vr' ? <><p>此网页用于规划和协作。VR 体验由现有 Unity 客户端提供，不会从浏览器自动启动 Unity。</p><ol><li><span>01</span><div><strong>连接同一个后端</strong><p>Unity 中填写可访问的服务器地址。其他设备不能使用本机的 127.0.0.1。</p></div></li><li><span>02</span><div><strong>登录并选择同一个公共房间</strong><p>Web 与 VR 可以使用各自账号。房间内会显示已连接成员。</p></div></li><li><span>03</span><div><strong>一起调整并保存布局</strong><p>家具移动、绕 Y 轴旋转与删除同步到共享状态。保存/加载布局沿用现有面板。</p></div></li></ol><div className="sp-dialog-note"><Radio size={17} /> 本页的后端健康状态不代表 VR 设备或 WebSocket 已连接。</div></> : <><p>家具与扫描户型是两类资源：扫描模型作为房间外壳；家具从服务器家具库拉取。</p><ol><li><span>01</span><div><strong>先进入一个正式房间</strong><p>选择已有公共房间，或在原版大厅使用自己的扫描模型、固定示例户型创建房间。</p></div></li><li><span>02</span><div><strong>使用现有家具库与 AI 布局侧栏</strong><p>根据服务可用性查询家具并生成布局。本预览页不执行生成，也不展示虚构结果。</p></div></li><li><span>03</span><div><strong>在两端查看，保存你的方案</strong><p>保持底部贴地、地面范围内移动、仅绕 Y 轴旋转和原始缩放。保存/加载继续使用现有布局功能。</p></div></li></ol><div className="sp-dialog-note"><Sparkles size={17} /> 家具和 AI 服务是否可用，以进入房间后的实际请求结果为准。</div></>}</InfoDialog>}
      <AuthModal />
    </div>
  );
}
