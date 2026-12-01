// src/components/RightToolbar.tsx
import React from 'react';
import useStore from '../store/useStore';
import { Copy, RotateCw, Trash2, Maximize2, Edit3 } from 'lucide-react';
import {
  sendCreateFurniture,
  sendDragUpdate,
  sendDragEnd,
  sendDeleteFurniture,
} from '../hooks/useCollabSync';

interface RightToolbarProps {
  /** 数值面板是否展开（由 RoomScene 持有状态） */
  inspectorOpen: boolean;
  onToggleInspector: () => void;
}

export default function RightToolbar({
  inspectorOpen,
  onToggleInspector,
}: RightToolbarProps) {
  const selectedItemId = useStore((state) => state.selectedItemId);
  const removePlacedItem = useStore((state) => state.removePlacedItem);
  const duplicateItem = useStore((state) => state.duplicateItem);
  const rotateItem = useStore((state) => state.rotateItem);

  // 如果没有选中任何家具，就不渲染工具栏
  if (!selectedItemId) return null;

  return (
    // 绝对定位在屏幕右侧居中
    <div className="absolute right-6 top-1/2 -translate-y-1/2 flex flex-col gap-4 z-50">
      <ToolbarButton
        icon={<Edit3 size={20} />}
        label={inspectorOpen ? '收起' : '编辑'}
        active={inspectorOpen}
        onClick={onToggleInspector}
      />
      <ToolbarButton
        icon={<Maximize2 size={20} />}
        label="缩放"
        onClick={() => console.log('缩放待开发')}
      />
      <ToolbarButton
        icon={<Copy size={20} />}
        label="复制"
        onClick={() => {
          duplicateItem(selectedItemId);
          const items = useStore.getState().placedItems;
          const newItem = items[items.length - 1];
          if (newItem) {
            const yaw = newItem.rotation?.[1] || 0;
            sendCreateFurniture(
              newItem.model_id,
              {
                x: newItem.position[0],
                y: newItem.position[1],
                z: newItem.position[2],
              },
              { x: 0, y: yaw, z: 0 },
              newItem.instanceId,
              newItem.properties,
            );
          }
        }}
      />
      <ToolbarButton
        icon={<RotateCw size={20} />}
        label="旋转"
        onClick={() => {
          rotateItem(selectedItemId);
          const item = useStore
            .getState()
            .placedItems.find((p) => p.instanceId === selectedItemId);
          if (item) {
            const objectId = item.objectId || selectedItemId;
            const rotY = item.rotation ? item.rotation[1] : 0;
            sendDragUpdate(
              objectId,
              { x: item.position[0], y: item.position[1], z: item.position[2] },
              { x: 0, y: rotY, z: 0 },
            );
            sendDragEnd(objectId);
          }
        }}
      />
      <ToolbarButton
        icon={<Trash2 size={20} />}
        label="删除"
        onClick={() => {
          const objectId =
            useStore
              .getState()
              .placedItems.find((p) => p.instanceId === selectedItemId)
              ?.objectId || selectedItemId;
          removePlacedItem(selectedItemId);
          sendDeleteFurniture(objectId);
        }}
      />
    </div>
  );
}

// 内部复用的小按钮组件
interface ToolbarButtonProps {
  icon: React.ReactNode;
  label: string;
  onClick: () => void;
  /** 开关型按钮的"已开启"状态，用品牌蓝区分 */
  active?: boolean;
}

function ToolbarButton({ icon, label, onClick, active }: ToolbarButtonProps) {
  return (
    <button
      onClick={(e) => {
        // 🛑 核心细节：阻止事件冒泡！
        // 如果不加这个，点击按钮时会穿透点到地板上，导致选中状态被取消，按钮消失！
        e.stopPropagation();
        onClick();
      }}
      className={`w-12 h-12 rounded-full shadow-xl flex items-center justify-center text-white hover:scale-110 transition-all duration-200 group relative ${active ? 'bg-[#5b91c1] hover:bg-[#4792d8]' : 'bg-[#1e1e1e] hover:bg-black'}`}
    >
      {icon}
      {/* 悬浮提示 Tooltip (Hover 时出现在按钮左侧) */}
      <span className="absolute right-14 bg-black text-white text-xs px-2 py-1 rounded opacity-0 group-hover:opacity-100 whitespace-nowrap pointer-events-none transition-opacity">
        {label}
      </span>
    </button>
  );
}
