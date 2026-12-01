import { useEffect, useState, type ReactNode } from 'react';
import {
  Box,
  Lock,
  RotateCcw,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import useStore from '../store/useStore';
import { sendDragUpdate, sendDragEnd } from '../hooks/useCollabSync';
import { defaultProperties } from '../scene/furnitureProperties';
import { applyFurnitureConstraints } from '../scene/commitFurniture';
import { getDemoOriginalPose } from '../scene/demoOriginalPose';
import { isDemoPrefab } from '../scene/roomShellRegistry';
import type { FurnitureProperties } from '../types';

const RAD_TO_DEG = 180 / Math.PI;
const DEG_TO_RAD = Math.PI / 180;

// 格式化函数定义在模块作用域，保证引用稳定（NumberField 的 effect 依赖它）
const meters = (n: number) => n.toFixed(2);
const degrees = (n: number) => n.toFixed(1);

/** 把角度收敛到 (-180, 180]，270° 显示成 -90°，读起来更像"旋转角度"而不是累计值 */
function normalizeDeg(deg: number) {
  const wrapped = ((((deg + 180) % 360) + 360) % 360) - 180;
  return wrapped === -180 ? 180 : wrapped;
}

const ATTACHMENTS: {
  value: FurnitureProperties['attachment'];
  label: string;
}[] = [
  { value: 'free', label: '自由' },
  { value: 'floor', label: '地面' },
  { value: 'wall', label: '墙面' },
  { value: 'ceiling', label: '吸顶' },
];

interface NumberFieldProps {
  label: string;
  /** 显示单位的数值（位置是米，旋转是度） */
  value: number;
  step: number;
  /** 单位后缀，传空串则不显示（位置行把单位放到分组标题上，省空间） */
  unit: string;
  format: (n: number) => string;
  /** 每次数值合法时实时回调，驱动 store 与 3D */
  onInput: (n: number) => void;
  /** 输入结束（失焦 / 回车）时回调，用于同步协作房间 */
  onSettle: () => void;
  disabled?: boolean;
}

/**
 * 受控数字输入框。store 里的数值和"用户正在敲的字符串"是两回事：
 * 键入 "1." 或 "-" 的中间态不能被解析结果覆盖回去，所以聚焦期间不回写文本，
 * 只在失焦时把非法/空文本还原成当前值。type="number" 顺带带来上下箭头步进。
 */
function NumberField({
  label,
  value,
  step,
  unit,
  format,
  onInput,
  onSettle,
  disabled,
}: NumberFieldProps) {
  const [text, setText] = useState(() => format(value));
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    if (!editing) setText(format(value));
  }, [value, editing, format]);

  return (
    <label className="block min-w-0">
      <span className="mb-0.5 block text-[9px] font-bold text-gray-400">
        {label}
      </span>
      <span className="relative block">
        <input
          type="number"
          step={step}
          value={text}
          disabled={disabled}
          onChange={(event) => {
            const next = event.target.value;
            setText(next);
            // 空串和半角负号这类中间态的 Number() 结果是 0 / NaN，先不提交
            if (next.trim() === '') return;
            const parsed = Number(next);
            if (Number.isFinite(parsed)) onInput(parsed);
          }}
          onFocus={() => setEditing(true)}
          onBlur={() => {
            setEditing(false);
            const parsed = Number(text);
            if (text.trim() === '' || !Number.isFinite(parsed))
              setText(format(value));
            else onSettle();
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter') event.currentTarget.blur();
          }}
          className={`w-full rounded-lg border border-gray-200 bg-gray-50 py-1 pl-1.5 text-[10px] tabular-nums text-gray-800 transition-colors hover:bg-gray-100 focus:border-[#157fe2] focus:bg-white focus:outline-none disabled:cursor-not-allowed disabled:opacity-50 ${
            unit ? 'pr-5' : 'pr-1.5'
          }`}
        />
        {unit && (
          <span className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 text-[9px] text-gray-400">
            {unit}
          </span>
        )}
      </span>
    </label>
  );
}

/** 分组标题：小图标 + 文字，和正文拉开层次 */
function SectionTitle({
  icon,
  children,
}: {
  icon: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="mb-1 flex items-center gap-1 text-[9px] font-black uppercase tracking-wider text-gray-400">
      {icon}
      {children}
    </div>
  );
}

/** 开关：原生 checkbox 藏起来，保留键盘和表单语义 */
function Toggle({
  label,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label
      className={`-mx-1 flex items-center justify-between gap-2 rounded-md px-1 py-[3px] ${
        disabled ? 'opacity-50' : 'cursor-pointer hover:bg-gray-50'
      }`}
    >
      <span className="text-[10px] font-medium text-gray-600">{label}</span>
      <span
        className={`relative h-4 w-7 shrink-0 rounded-full transition-colors ${
          checked ? 'bg-[#157fe2]' : 'bg-gray-300'
        }`}
      >
        <span
          className={`absolute top-0.5 h-3 w-3 rounded-full bg-white shadow transition-all ${
            checked ? 'left-3.5' : 'left-0.5'
          }`}
        />
      </span>
      <input
        type="checkbox"
        className="sr-only"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
    </label>
  );
}

/**
 * 选中家具时的数值面板：显示位置 / 朝向 / 物体属性，可直接键入或步进微调。
 * 写入路径和拖拽完全一致（store 按 instanceId 改，协作按 objectId 发），
 * 所以面板改出来的位置和拖动出来的位置在另一端看来没有区别。
 *
 * 默认收起，由 RightToolbar 的"编辑"按钮开合（见 RoomScene），免得一选中家具就有一块面板挡着场景。
 */
export default function FurnitureInspector({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const selectedItemId = useStore((state) => state.selectedItemId);
  const updateItemPosition = useStore((state) => state.updateItemPosition);
  const updateItemRotation = useStore((state) => state.updateItemRotation);
  const activeRoom = useStore((state) => state.activeRoom);
  const clientId = useStore((state) => state.clientId);
  const lockedBy = useStore((state) => state.lockedBy);
  const [propertyError, setPropertyError] = useState('');

  const item = useStore((state) =>
    state.placedItems.find(
      (placed) => placed.instanceId === state.selectedItemId,
    ),
  );

  // 别人正在拖时不能改，和 DraggableFurniture 的 canEdit 同一套判据
  const lockOwner = selectedItemId ? lockedBy[selectedItemId] : undefined;
  const lockedByOther = Boolean(lockOwner && lockOwner !== clientId);

  // 预设家具在壳里烘焙时的位姿；目录家具没有这个概念
  const demoOriginal =
    item && isDemoPrefab(item.model_id)
      ? getDemoOriginalPose(item.model_id)
      : null;

  /** 把当前 store 里的最新值播给别人（objectId 是服务端的身份，本地新建时还没有） */
  function syncToServer() {
    if (!selectedItemId) return;
    const existing = useStore
      .getState()
      .placedItems.find((p) => p.instanceId === selectedItemId);
    if (!existing || lockedByOther) return;
    let current;
    try {
      current = applyFurnitureConstraints(existing);
      setPropertyError('');
    } catch (error) {
      setPropertyError(String(error));
      return;
    }
    if (!activeRoom) return;
    const objectId = current.objectId || current.instanceId;
    sendDragUpdate(
      objectId,
      {
        x: current.position[0],
        y: current.position[1],
        z: current.position[2],
      },
      {
        x: current.rotation[0],
        y: current.rotation[1],
        z: current.rotation[2],
      },
    );
    sendDragEnd(objectId);
  }

  /** 实时改 store —— 与 store 里的值比较用 getState()，不依赖渲染时机 */
  function applyPosition(index: 0 | 1 | 2, value: number) {
    if (!selectedItemId) return;
    const current = useStore
      .getState()
      .placedItems.find((p) => p.instanceId === selectedItemId);
    if (!current) return;
    const next: [number, number, number] = [...current.position];
    next[index] = value;
    try {
      applyFurnitureConstraints({ ...current, position: next });
      setPropertyError('');
    } catch (error) {
      setPropertyError(String(error));
    }
  }

  function applyYawDeg(deg: number) {
    if (!selectedItemId) return;
    updateItemRotation(selectedItemId, [
      item?.rotation?.[0] ?? 0,
      deg * DEG_TO_RAD,
      item?.rotation?.[2] ?? 0,
    ]);
  }

  /**
   * 预设家具回到壳里烘焙时的位置。刻意不走 `applyFurnitureConstraints`：
   * 书架上、台面上、吊在空中的家具原始 y 本来就不是地面，走重力约束会被拉回地面。
   */
  function restoreDemoPose() {
    if (!item || !demoOriginal || lockedByOther) return;
    updateItemPosition(item.instanceId, demoOriginal.position);
    updateItemRotation(item.instanceId, [0, demoOriginal.yaw, 0]);
    if (!activeRoom) return;
    const objectId = item.objectId || item.instanceId;
    sendDragUpdate(
      objectId,
      {
        x: demoOriginal.position[0],
        y: demoOriginal.position[1],
        z: demoOriginal.position[2],
      },
      { x: 0, y: demoOriginal.yaw, z: 0 },
    );
    sendDragEnd(objectId);
  }

  function changeProperties(patch: Partial<FurnitureProperties>) {
    if (!item || lockedByOther) return;
    const updated = {
      ...item,
      properties: { ...defaultProperties, ...item.properties, ...patch },
    };
    try {
      applyFurnitureConstraints(updated);
      setPropertyError('');
    } catch (error) {
      setPropertyError(String(error));
      return;
    }
    syncToServer();
  }

  if (!open || !selectedItemId || !item) return null;
  const properties = { ...defaultProperties, ...item.properties };

  const yawDeg = normalizeDeg(
    (item.rotation ? item.rotation[1] : 0) * RAD_TO_DEG,
  );
  const title = item.category?.category || item.model_id;
  const subtitle =
    item.category?.category && item.category.category !== item.model_id
      ? item.model_id
      : '';
  const isPreset = isDemoPrefab(item.model_id);

  return (
    <div
      onClick={(event) => event.stopPropagation()}
      className="absolute right-20 top-6 z-40 w-50 overflow-hidden rounded-2xl border border-gray-200/80 bg-white/95 shadow-2xl backdrop-blur-md transition-all duration-300"
    >
      {/* 标题栏 */}
      <div className="flex items-center gap-2 border-b border-gray-100 px-3 py-2.5">
        <div className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-[#157fe2]/10 text-[#157fe2]">
          <Box size={14} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[11px] font-black leading-4 text-gray-800">
            {title}
          </div>
          <div className="truncate text-[9px] leading-3 text-gray-400">
            {subtitle || '已选中家具'}
          </div>
        </div>
        {isPreset && (
          <span className="shrink-0 rounded bg-[#157fe2]/10 px-1.5 py-0.5 text-[8px] font-black text-[#157fe2]">
            预设
          </span>
        )}
        <button
          onClick={onClose}
          aria-label="关闭"
          className="grid h-6 w-6 shrink-0 place-items-center rounded-md text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
        >
          <X size={13} />
        </button>
      </div>

      <div className="space-y-3 px-3 py-2.5">
        {/* 位置 */}
        <section>
          <div className="grid grid-cols-3 gap-1.5">
            {(['X', 'Y', 'Z'] as const).map((axis, index) => (
              <NumberField
                key={axis}
                label={axis}
                value={item.position[index]}
                step={0.05}
                unit=""
                format={meters}
                onInput={(value) => applyPosition(index as 0 | 1 | 2, value)}
                onSettle={syncToServer}
                disabled={lockedByOther}
              />
            ))}
          </div>
        </section>

        {/* 朝向 */}
        <section>
          <div className="grid grid-cols-2 gap-1.5">
            <NumberField
              label="旋转"
              value={yawDeg}
              step={1}
              unit="°"
              format={degrees}
              onInput={applyYawDeg}
              onSettle={syncToServer}
              disabled={lockedByOther}
            />
            {!properties.upright &&
              ([0, 2] as const).map((axis) => (
                <NumberField
                  key={axis}
                  label={axis === 0 ? '倾斜 X' : '倾斜 Z'}
                  value={(item.rotation?.[axis] ?? 0) * RAD_TO_DEG}
                  step={5}
                  unit="°"
                  format={degrees}
                  onInput={(value) => {
                    const next: [number, number, number] = [
                      ...(item.rotation ?? [0, 0, 0]),
                    ];
                    next[axis] = value * DEG_TO_RAD;
                    updateItemRotation(item.instanceId, next);
                  }}
                  onSettle={syncToServer}
                  disabled={lockedByOther}
                />
              ))}
          </div>
        </section>

        {/* 属性 */}
        <fieldset disabled={lockedByOther} className="min-w-0">
          <SectionTitle icon={<SlidersHorizontal size={10} />}>
            属性
          </SectionTitle>
          <Toggle
            label="重力"
            checked={properties.gravity}
            disabled={lockedByOther}
            onChange={(checked) => changeProperties({ gravity: checked })}
          />
          <Toggle
            label="保持竖直"
            checked={properties.upright}
            disabled={lockedByOther}
            onChange={(checked) => changeProperties({ upright: checked })}
          />
          <Toggle
            label="灯具发光（共享）"
            checked={properties.lightEnabled ?? false}
            disabled={lockedByOther}
            onChange={(checked) => changeProperties({ lightEnabled: checked })}
          />

          <div className="mt-1.5">
            <div className="mb-1 text-[9px] font-bold text-gray-400">
              附着方式
            </div>
            <div
              role="group"
              aria-label="附着方式"
              className="grid grid-cols-4 gap-0.5 rounded-lg bg-gray-100 p-0.5"
            >
              {ATTACHMENTS.map((option) => {
                const active = properties.attachment === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    aria-pressed={active}
                    onClick={() =>
                      changeProperties({ attachment: option.value })
                    }
                    className={`rounded-md py-1 text-[9px] font-bold transition-colors ${
                      active
                        ? 'bg-white text-[#157fe2] shadow-sm'
                        : 'text-gray-500 hover:text-gray-700'
                    }`}
                  >
                    {option.label}
                  </button>
                );
              })}
            </div>
          </div>

          {properties.attachment === 'wall' && (
            <p className="mt-1 text-[9px] text-teal-600">
              自动贴合最近的实体墙面
            </p>
          )}
          <p className="mt-1.5 text-[9px] leading-3 text-gray-400">
            附着优先于重力 · 属性随布局保存
          </p>
          {propertyError && (
            <p role="alert" className="mt-1 text-[9px] text-red-500">
              {propertyError}
            </p>
          )}
        </fieldset>
      </div>

      {(isPreset || lockedByOther) && (
        <div className="space-y-1.5 border-t border-gray-100 px-3 py-2">
          {isPreset && (
            <button
              type="button"
              onClick={restoreDemoPose}
              disabled={lockedByOther || !demoOriginal}
              title={
                demoOriginal
                  ? '回到这套户型里家具原本摆放的位置'
                  : '房间外壳还没加载完，暂时无法归位'
              }
              className="flex w-full items-center justify-center gap-1 rounded-lg border border-gray-200 bg-gray-50 py-1.5 text-[10px] font-bold text-gray-600 transition-colors hover:border-[#157fe2]/40 hover:bg-[#157fe2]/5 hover:text-[#157fe2] disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:border-gray-200 disabled:hover:bg-gray-50 disabled:hover:text-gray-600"
            >
              <RotateCcw size={11} />
              归位到初始位置
            </button>
          )}
          {lockedByOther && (
            <div className="flex items-center gap-1.5 rounded-lg bg-amber-50 px-2 py-1.5 text-[9px] font-bold text-amber-700">
              <Lock size={10} />
              其他人正在编辑这件家具
            </div>
          )}
        </div>
      )}
    </div>
  );
}
