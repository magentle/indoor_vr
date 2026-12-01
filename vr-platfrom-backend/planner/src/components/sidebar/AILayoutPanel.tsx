import { useState } from 'react';
import { AlertCircle, CheckCircle2, Loader2, Plus, Sparkles } from 'lucide-react';
import { generateAILayout } from '../../api/aiLayout';
import { fetchFurnitureList } from '../../api/furniture';
import { isBlankRoom } from '../../constants/rooms';
import useStore from '../../store/useStore';
import type { AILayoutResult } from '../../types';

export default function AILayoutPanel() {
  const activeRoom = useStore((state) => state.activeRoom);
  const furnitureList = useStore((state) => state.furnitureList);
  const roomWidth = useStore((state) => state.roomWidth);
  const roomDepth = useStore((state) => state.roomDepth);
  const roomHeight = useStore((state) => state.roomHeight);
  const setRoomSize = useStore((state) => state.setRoomSize);
  const conversationId = useStore((state) => state.aiConversationId);
  const setConversationId = useStore((state) => state.setAiConversationId);

  const [prompt, setPrompt] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [useLLM, setUseLLM] = useState(true);
  const [result, setResult] = useState<AILayoutResult | null>(null);
  const [error, setError] = useState('');

  const resetConversation = () => {
    setPrompt('');
    setResult(null);
    setError('');
    setConversationId(null);
  };

  const handleGenerate = async () => {
    if (!prompt.trim() || !activeRoom) return;
    setIsGenerating(true);
    setError('');
    try {
      const availableFurniture = furnitureList.length >= 100
        ? furnitureList
        : await fetchFurnitureList(1, 500);
      if (!availableFurniture.length) {
        throw new Error('家具目录为空，无法验证 AI 生成结果');
      }
      const next = await generateAILayout(activeRoom.id, {
        query: prompt.trim(),
        conversationId,
        useLLM,
        room: { width: roomWidth, depth: roomDepth, height: roomHeight },
        furniture: availableFurniture,
      });
      setResult(next);
      setConversationId(next.conversation_id);
      if (isBlankRoom(activeRoom.scene_id)) {
        // Apply immediately; the server also persists this and broadcasts it in
        // `sync_full`, which is what other clients and later reloads use.
        setRoomSize(next.room.width, next.room.depth, next.room.height);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'AI 布局生成失败');
    } finally {
      setIsGenerating(false);
    }
  };

  if (!activeRoom) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center text-gray-500">
        <Sparkles size={42} className="mb-4 text-blue-200" />
        <h3 className="font-bold text-gray-800">智能布局助手</h3>
        <p className="mt-2 text-sm">请先进入或创建一个公共房间，再生成可同步到 Web 和 VR 的布局。</p>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col overflow-y-auto p-5">
      <div className="mb-4 flex shrink-0 items-center justify-between">
        <h3 className="flex items-center gap-2 text-lg font-bold text-gray-800">
          <Sparkles className="text-[#157fe2]" size={18} />
          智能布局助手
        </h3>
        {(result || conversationId) && (
          <button
            onClick={resetConversation}
            className="flex items-center gap-1 rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-500 hover:bg-blue-50 hover:text-[#157fe2]"
            title="开始新对话（不会清空当前布局）"
          >
            <Plus size={14} /> 新对话
          </button>
        )}
      </div>

      {!result && (
        <div className="mb-4 rounded-xl border border-blue-100 bg-blue-50/60 p-3 text-sm text-gray-700">
          <p className="leading-relaxed">描述需要的家具、用途和风格。生成结果会先在服务器校验，然后一次性同步到网页和 VR。</p>
          <p className="mt-2 text-xs text-gray-500">家具统一贴地、仅绕 Y 轴旋转并保持原始缩放。</p>
        </div>
      )}

      {result && (
        <div className="mb-4 rounded-xl border border-green-200 bg-green-50/60 p-3">
          <h4 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-green-700">
            <CheckCircle2 size={16} /> 已同步 {result.furniture_count} 件家具
          </h4>
          {result.summary && <p className="mb-2 text-xs font-medium leading-relaxed text-gray-700">{result.summary}</p>}
          {!result.complete && (
            <p className="mb-2 flex items-start gap-1.5 rounded-lg bg-amber-50 p-2 text-xs text-amber-700">
              <AlertCircle size={14} className="mt-0.5 shrink-0" />
              <span>上游未在预算内完成全部生成（{result.status || 'partial'}），可以补充要求后继续调整。</span>
            </p>
          )}
          {!!result.design_decisions.length && (
            <ul className="list-disc space-y-1 border-t border-green-100 pt-2 pl-4 text-xs text-gray-600">
              {result.design_decisions.map((decision, index) => <li key={`${index}-${decision}`}>{decision}</li>)}
            </ul>
          )}
          {!!result.skipped.length && (
            <details className="mt-2 text-xs text-amber-700">
              <summary className="cursor-pointer font-bold">{result.skipped.length} 项未采用</summary>
              <ul className="mt-1 list-disc pl-4">{result.skipped.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul>
            </details>
          )}
        </div>
      )}

      {error && (
        <div className="mb-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <span>{error}。当前布局未被修改，可以稍后重试。</span>
        </div>
      )}

      <div className="mb-3 flex min-h-28 flex-1 flex-col">
        <textarea
          className="min-h-28 flex-1 resize-none rounded-xl border border-gray-200 bg-gray-50 p-3 text-sm leading-relaxed shadow-sm focus:border-transparent focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#9fc7ea]"
          placeholder={conversationId ? '继续补充要求，例如：把床换个方向……' : '例如：生成一个有双人床、两个床头柜和书桌的卧室……'}
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          disabled={isGenerating}
        />
      </div>

      <div className="mt-auto flex shrink-0 flex-col gap-2">
        <label className="flex w-fit cursor-pointer items-center text-xs text-gray-600">
          <input
            type="checkbox"
            checked={useLLM}
            onChange={(event) => setUseLLM(event.target.checked)}
            className="mr-2 h-3.5 w-3.5 rounded"
          />
          启用大模型优化器
        </label>
        <button
          onClick={handleGenerate}
          disabled={isGenerating || !prompt.trim()}
          className={`flex w-full items-center justify-center gap-2 rounded-xl py-3 text-sm font-bold transition-all ${
            isGenerating || !prompt.trim()
              ? 'cursor-not-allowed bg-gray-200 text-gray-400'
              : 'bg-[#157fe2] text-white shadow-md hover:bg-[#0058a3]'
          }`}
        >
          {isGenerating ? <><Loader2 size={16} className="animate-spin" /> 正在生成...</> : <><Sparkles size={16} /> {conversationId ? '继续调整' : '生成并同步布局'}</>}
        </button>
      </div>
    </div>
  );
}
