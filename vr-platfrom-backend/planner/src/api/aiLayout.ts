import request from './request';
import type { AILayoutResult, AIRoomDimensions, FurnitureData } from '../types';

export interface GenerateAILayoutInput {
  query: string;
  conversationId: string | null;
  useLLM: boolean;
  room: AIRoomDimensions;
  furniture: FurnitureData[];
}

// The upstream layout service routinely takes ~2 minutes per generation, so this
// request needs a longer timeout than the global axios default. It must also stay
// above AI_LAYOUT_RESPONSE_TIMEOUT_SECONDS so the backend reports the real error.
const AI_LAYOUT_TIMEOUT_MS = 260_000;

export function generateAILayout(roomId: string, input: GenerateAILayoutInput) {
  return request.post<unknown, AILayoutResult>(`/api/rooms/${roomId}/ai-layout`, {
    query: input.query,
    conversation_id: input.conversationId,
    use_llm: input.useLLM,
    room: input.room,
    available_furniture: input.furniture.slice(0, 1000).map((item) => ({
      model_id: item.model_id,
      name: item.category?.category || item.model_id,
    })),
  }, { timeout: AI_LAYOUT_TIMEOUT_MS });
}
