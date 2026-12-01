import { Suspense, useCallback, useEffect, useState } from 'react';
import { Canvas } from '@react-three/fiber';
import { OrbitControls, Environment } from '@react-three/drei';
import { useThree } from '@react-three/fiber';
import { GLTFExporter } from 'three-stdlib';
import useStore from '../store/useStore';
import RoomBox from './RoomBox';
import CameraRig from './CameraRig';
import DraggableFurniture from './DraggableFurniture';
import * as THREE from 'three';
import RightToolbar from '../components/RightToolbar';
import FurnitureInspector from '../components/FurnitureInspector';
import { useCollabSync, sendDeleteFurniture } from '../hooks/useCollabSync';
import rooms from './rooms';
import ScanRoom from './ScanRoom';
import EmptyRoomCanvas from './EmptyRoomCanvas';
import RemotePlayers from './RemotePlayers';
import { isBlankRoom } from '../constants/rooms';

const log = (msg: string, data?: unknown) =>
  console.log(
    `[RoomScene] ${msg}`,
    data ?? '',
    `+${Date.now() - performance.now()}ms`,
  );

export default function RoomScene() {
  useCollabSync();

  // 导出状态管理 ('idle' | 'exporting' | 'success' | 'error')
  const [exportStatus, setExportStatus] = useState<
    'idle' | 'exporting' | 'success' | 'error'
  >('idle');
  // 从 Store 获取 3D 场景需要的数据和方法
  const placedItems = useStore((state) => state.placedItems);
  const currentScene = useStore((state) => state.currentScene);
  const activeRoom = useStore((state) => state.activeRoom);
  const viewMode = useStore((state) => state.viewMode);
  const sceneLoading = useStore((state) => state.sceneLoading);
  const setSceneLoading = useStore((state) => state.setSceneLoading);

  const isDragging = useStore((state) => state.isDragging);

  // Stable identity, because SceneLoadDetector's 200 ms timer restarts whenever
  // its callback changes — an inline arrow here would keep the overlay up for as
  // long as the scene keeps re-rendering.
  const finishLoading = useCallback(
    () => setSceneLoading(false),
    [setSceneLoading],
  );

  //  获取删除和取消选中的方法
  const selectedItemId = useStore((state) => state.selectedItemId);
  const removePlacedItem = useStore((state) => state.removePlacedItem);
  const setSelectedItemId = useStore((state) => state.setSelectedItemId);

  // 数值面板默认收起，由 RightToolbar 的"编辑"按钮开合
  const [inspectorOpen, setInspectorOpen] = useState(false);
  // 换选/取消选中就收起，免得面板停在上一个家具上
  useEffect(() => {
    setInspectorOpen(false);
  }, [selectedItemId]);

  useEffect(() => {
    log(`currentScene changed to "${currentScene}"`);
  }, [currentScene]);

  //  监听全局键盘 Delete 和 Backspace 键
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (['input', 'textarea'].includes(target.tagName.toLowerCase())) {
        return;
      }

      if ((e.key === 'Delete' || e.key === 'Backspace') && selectedItemId) {
        const objectId =
          useStore
            .getState()
            .placedItems.find((item) => item.instanceId === selectedItemId)
            ?.objectId || selectedItemId;
        removePlacedItem(selectedItemId);
        if (activeRoom) sendDeleteFurniture(objectId);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [selectedItemId, removePlacedItem]);

  return (
    <div className="relative w-full h-full overflow-hidden">
      {/* 场景切换 Loading 遮罩 */}
      {sceneLoading && (
        <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-white/0">
          <div className="flex flex-col items-center gap-3">
            <div className="w-10 h-10 border-[3px] border-gray-200 border-t-[#157fe2] rounded-full animate-spin" />
            <span className="text-sm font-medium text-gray-500">
              场景加载中...
            </span>
          </div>
        </div>
      )}

      <FurnitureInspector
        open={inspectorOpen}
        onClose={() => setInspectorOpen(false)}
      />

      <Canvas
        orthographic
        camera={{ position: [15, 15, 15], zoom: 50 }}
        shadows
        dpr={[1, 2]}
        gl={{
          antialias: true,
          toneMapping: THREE.ACESFilmicToneMapping,
          // Retain surface colour/texture contrast instead of washing it out.
          toneMappingExposure: 1.0,
        }}
      >
        <CameraRig />
        <RemotePlayers />

        <SceneExporter onStatusChange={setExportStatus} />

        {/* <DebugObstacles /> */}

        <color attach="background" args={['#edf0f5']} />
        {/* <fog attach="fog" args={['#cfd7e3', 22, 64]} /> */}

        <ambientLight intensity={0.18} />
        {/* <hemisphereLight args={['#ffffff', '#888888', 1]} /> */}
        <directionalLight
          position={[-4, 8, 6]}
          target-position={[0, 0, 0]}
          intensity={0.8}
          color="#ffffff"
          castShadow={viewMode !== 'top'}
          shadow-mapSize={[2048, 2048]}
          shadow-bias={-0.0002}
        />

        <OrbitControls
          makeDefault
          mouseButtons={{
            LEFT: THREE.MOUSE.ROTATE,
            MIDDLE: THREE.MOUSE.DOLLY,
            RIGHT: THREE.MOUSE.PAN,
          }}
          maxPolarAngle={Math.PI / 2 + 0.1}
          minDistance={3}
          maxDistance={24}
          enabled={!isDragging}
        />

        {/* 环境 + 家具 */}
        <Suspense fallback={null}>
          <Environment files="./assets/indoor.hdr" environmentIntensity={0.6} />
          {placedItems.map((item) => (
            <DraggableFurniture
              key={item.instanceId}
              instanceId={item.instanceId}
              initialPosition={item.position}
              model_id={item.model_id}
              rotation={item.rotation}
            />
          ))}
        </Suspense>

        {/* ==================== 仅渲染当前房间 ==================== */}
        {activeRoom ? (
          <Suspense fallback={null}>
            {isBlankRoom(activeRoom.scene_id) ? (
              <>
                <SceneLoadDetector onLoaded={finishLoading} />
                <EmptyRoomCanvas />
              </>
            ) : (
              // ScanRoom fetches the room itself rather than suspending, so it
              // reports back when the model is in the scene instead.
              <ScanRoom
                sceneId={activeRoom.scene_id}
                onFloorClick={() => setSelectedItemId(null)}
                onReady={finishLoading}
              />
            )}
          </Suspense>
        ) : (
          rooms
            .filter((r) => r.id === currentScene)
            .map((room) => (
              <Suspense key={room.id} fallback={null}>
                {/* 场景加载完成时清除 loading 状态 */}
                <SceneLoadDetector onLoaded={finishLoading} />
                {room.id === 'ai_empty_room' ? (
                  <EmptyRoomCanvas />
                ) : (
                  <RoomBox
                    glbUrl={`./assets/models/${room.glbFile}`}
                    sceneId={room.id}
                    visible
                    onFloorClick={() => setSelectedItemId(null)}
                  />
                )}
              </Suspense>
            ))
        )}
      </Canvas>
      <RightToolbar
        inspectorOpen={inspectorOpen}
        onToggleInspector={() => setInspectorOpen((open) => !open)}
      />

      {/* ====================  导出交互反馈遮罩 ==================== */}
      {exportStatus !== 'idle' && (
        <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/15 backdrop-blur-[2px] transition-all select-none animate-in fade-in duration-200">
          <div className="flex flex-col items-center bg-white border border-neutral-200/80 px-8 py-7 rounded-2xl shadow-xl min-w-[280px] text-neutral-900">
            {exportStatus === 'exporting' && (
              <>
                {/* 宜家蓝极简细环转圈 */}
                <div className="w-8 h-8 border-2 border-neutral-200 border-t-[#0058a3] rounded-full animate-spin mb-4" />
                <div className="text-sm font-semibold text-neutral-900 tracking-tight">
                  正在准备模型文件
                </div>
                <div className="text-xs text-neutral-500 mt-1.5 font-normal">
                  正在整理场景网格与材质貼图...
                </div>
              </>
            )}

            {exportStatus === 'success' && (
              <>
                <div className="w-9 h-9 rounded-full bg-neutral-100 flex items-center justify-center mb-3.5 text-neutral-900">
                  <svg
                    className="w-4 h-4"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                    strokeWidth={2.5}
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M5 13l4 4L19 7"
                    />
                  </svg>
                </div>
                <div className="text-sm font-semibold text-neutral-900 tracking-tight">
                  场景已准备就绪
                </div>
                <div className="text-xs text-neutral-500 mt-1.5 font-normal">
                  GLB 文件已开始下载
                </div>
              </>
            )}

            {exportStatus === 'error' && (
              <>
                <div className="w-9 h-9 rounded-full bg-neutral-100 flex items-center justify-center mb-3.5 text-neutral-900">
                  <svg
                    className="w-4 h-4"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                    strokeWidth={2.5}
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      d="M6 18L18 6M6 6l12 12"
                    />
                  </svg>
                </div>
                <div className="text-sm font-semibold text-neutral-900 tracking-tight">
                  未能导出模型
                </div>
                <div className="text-xs text-neutral-500 mt-1.5 font-normal">
                  请检查网络或控制台日志
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// 场景加载检测：当 Suspense 解析完成、此组件挂载时，清除全局 loading 状态
function SceneLoadDetector({ onLoaded }: { onLoaded: () => void }) {
  useEffect(() => {
    // 微延迟确保渲染完成，避免闪烁
    const timer = setTimeout(onLoaded, 200);
    return () => clearTimeout(timer);
  }, [onLoaded]);
  return null;
}

// 监听事件并导出 GLB 的隐形组件（带状态反馈与抗死机延迟）
function SceneExporter({
  onStatusChange,
}: {
  onStatusChange: (status: 'idle' | 'exporting' | 'success' | 'error') => void;
}) {
  const { scene } = useThree();

  useEffect(() => {
    let isProcessing = false;

    const handleExport = () => {
      // 防止用户多次连续点击导致重复打包卡死
      if (isProcessing) return;
      isProcessing = true;

      // 1. 立即通知外部弹窗展示 Loading 动画
      onStatusChange('exporting');

      // 2. 🔑 核心关键：延迟 100ms 再执行密集运算，给浏览器留出渲染 Loading 弹窗的时间
      setTimeout(() => {
        try {
          const exporter = new GLTFExporter();

          exporter.parse(
            scene,
            (result) => {
              const blob = new Blob([result as ArrayBuffer], {
                type: 'application/octet-stream',
              });
              const url = URL.createObjectURL(blob);

              const link = document.createElement('a');
              link.style.display = 'none';
              link.href = url;
              link.download = `room_design_${Date.now()}.glb`;

              document.body.appendChild(link);
              link.click();

              document.body.removeChild(link);
              URL.revokeObjectURL(url);

              // 导出成功提示
              onStatusChange('success');
              setTimeout(() => {
                onStatusChange('idle');
                isProcessing = false;
              }, 2000);
            },
            (error) => {
              console.error('导出 GLB 失败:', error);
              onStatusChange('error');
              setTimeout(() => {
                onStatusChange('idle');
                isProcessing = false;
              }, 3000);
            },
            { binary: true },
          );
        } catch (err) {
          console.error('打包流程异常:', err);
          onStatusChange('error');
          setTimeout(() => {
            onStatusChange('idle');
            isProcessing = false;
          }, 3000);
        }
      }, 120);
    };

    document.addEventListener('export-scene-to-glb', handleExport);
    return () =>
      document.removeEventListener('export-scene-to-glb', handleExport);
  }, [scene, onStatusChange]);

  return null;
}
