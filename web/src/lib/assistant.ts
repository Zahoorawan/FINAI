import { API_BASE, ApiError, token } from './api';

export type ActionStatus = 'pending' | 'done' | 'cancelled' | 'failed';

export interface AssistantAction {
  id: string;
  tool: string;
  summary: string;
  status: ActionStatus;
  error: string | null;
}

export type ChatEvent =
  | { type: 'conversation'; id: string; title: string }
  | { type: 'text'; delta: string }
  | { type: 'activity'; label: string }
  | { type: 'confirm'; action: AssistantAction }
  | { type: 'error'; message: string; kind: string }
  | { type: 'done'; message_id: string | null };

export type ChatItem =
  | { role: 'user'; text: string }
  | { role: 'assistant'; text: string }
  | { role: 'activity'; label: string }
  | { role: 'action'; action: AssistantAction }
  | { role: 'error'; text: string };

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

/** POST a message and read the server-sent events as they arrive. */
export async function streamChat(
  message: string,
  conversationId: string | null,
  onEvent: (e: ChatEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/assistant/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token.get() ?? ''}` },
      body: JSON.stringify({ message, conversation_id: conversationId }),
      signal,
    });
  } catch (e) {
    if ((e as Error).name === 'AbortError') return;
    throw new ApiError('Cannot reach the FinAI server. Is the backend running on port 8000?', 0);
  }
  if (!response.ok || !response.body) {
    throw new ApiError(response.status === 401 ? 'Sign in again' : 'The assistant could not answer. Try again.', response.status);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      let cut: number;
      while ((cut = buffer.indexOf('\n\n')) >= 0) {
        const chunk = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        for (const line of chunk.split('\n')) {
          if (line.startsWith('data: ')) onEvent(JSON.parse(line.slice(6)) as ChatEvent);
        }
      }
    }
  } catch (e) {
    if ((e as Error).name !== 'AbortError') throw e;
  }
}
