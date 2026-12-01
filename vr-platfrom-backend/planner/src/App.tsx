import { lazy, Suspense, useEffect, useState } from 'react';
import AuthModal from './components/AuthModal';
import RightHeader from './components/RightHeader';
import RoomLobby from './components/RoomLobby';
import Sidebar from './components/sidebar/Sidebar';
import Toolbar from './components/Toolbar';
import RoomScene from './scene/RoomScene';
import useStore from './store/useStore';
import { resolvePlannerPage } from './navigation/pageRoute';

const StartPreview = lazy(() => import('./components/start-preview/StartPreview'));
const VRPreview = lazy(() => import('./components/vr-preview/VRPreview'));

function usePageHash() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => setHash(location.hash);
    addEventListener('hashchange', update);
    return () => removeEventListener('hashchange', update);
  }, []);
  return hash;
}

export default function App() {
  const hash = usePageHash();
  const activeRoom = useStore((state) => state.activeRoom);
  const leaveRoom = useStore((state) => state.leaveRoom);
  const page = resolvePlannerPage(hash, Boolean(activeRoom));
  const demo = page === 'demo';

  useEffect(() => {
    if (demo && activeRoom) leaveRoom();
  }, [demo, activeRoom, leaveRoom]);

  if (page === 'vr-preview') {
    return <Suspense fallback={<div role="status" className="grid h-screen place-items-center bg-[#172d32] text-white">正在载入 VR 操作原型…</div>}><VRPreview /></Suspense>;
  }

  if (page === 'start-preview') {
    return <Suspense fallback={<div role="status" className="grid h-screen place-items-center bg-[#09121e] text-white">正在载入开始页…</div>}><StartPreview /></Suspense>;
  }

  if (page === 'lobby') {
    return <><RoomLobby /><AuthModal /></>;
  }

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-white font-sans text-[#111]">
      <Sidebar />
      <div className="relative z-30 flex min-w-0 flex-1 flex-col bg-[#e5e5e5]">
        <RightHeader demo={demo} />
        <main className="relative flex-1 overflow-hidden">
          <RoomScene />
          <Toolbar />
        </main>
      </div>
      <AuthModal />
    </div>
  );
}
