import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowUp, AudioLines, CircleDot, MessageSquarePlus, Square, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useSearchParams } from 'react-router';
import { toast } from 'sonner';

import { ActionCard } from '@/components/ActionCard';
import { Button, Notice, Skeleton } from '@/components/ui';
import { VoiceMode } from '@/components/VoiceMode';
import { ApiError, api, del, post } from '@/lib/api';
import { streamChat, type AssistantAction, type ChatEvent, type ChatItem, type Conversation } from '@/lib/assistant';
import { cx } from '@/lib/cx';
import { Markdown } from '@/lib/markdown';
import { useVoiceCall } from '@/lib/voice';

/** Queries a confirmed change can affect, refreshed after it is saved. */
const AFFECTED = ['transactions', 'summary', 'forecast', 'budgets', 'goals', 'recurring', 'anomalies', 'accounts'];

export default function Assistant() {
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const status = useQuery({ queryKey: ['assistant', 'status'], queryFn: () => api<{ enabled: boolean; model: string | null }>('/assistant/status') });
  const conversations = useQuery({ queryKey: ['assistant', 'conversations'], queryFn: () => api<Conversation[]>('/assistant/conversations') });
  const suggestions = useQuery({ queryKey: ['assistant', 'suggestions'], queryFn: () => api<string[]>('/assistant/suggestions'), staleTime: 60_000 });

  const [active, setActive] = useState<string | null>(null);
  const [items, setItems] = useState<ChatItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState('');
  const abort = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const voiceStatus = useQuery({
    queryKey: ['voice', 'status'],
    queryFn: () => api<{ enabled: boolean; model: string; reason: string | null }>('/voice/status'),
    retry: false,
  });
  const [voiceOpen, setVoiceOpen] = useState(false);

  // Keep the newest message in view while it streams in.
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [items]);

  const open = async (id: string | null) => {
    abort.current?.abort();
    setActive(id);
    setItems([]);
    if (!id) return;
    setLoading(true);
    try {
      setItems(await api<ChatItem[]>(`/assistant/conversations/${id}`));
    } catch (e) {
      toast.error((e as ApiError).message);
    } finally {
      setLoading(false);
    }
  };

  const send = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!message || busy) return;
      setDraft('');
      setBusy(true);
      setItems((prev) => [...prev, { role: 'user', text: message }]);
      const controller = new AbortController();
      abort.current = controller;
      const apply = (e: ChatEvent) => {
        if (e.type === 'conversation') {
          setActive(e.id);
          return;
        }
        setItems((prev) => {
          const next = [...prev];
          const last = next[next.length - 1];
          if (e.type === 'text') {
            if (last?.role === 'assistant') next[next.length - 1] = { role: 'assistant', text: last.text + e.delta };
            else next.push({ role: 'assistant', text: e.delta });
          } else if (e.type === 'activity') {
            // An activity after some text starts a new step; the model's in-between words stay above it.
            next.push({ role: 'activity', label: e.label });
          } else if (e.type === 'confirm') {
            next.push({ role: 'action', action: e.action });
          } else if (e.type === 'error') {
            next.push({ role: 'error', text: e.message });
          }
          return next;
        });
      };
      try {
        await streamChat(message, active, apply, controller.signal);
      } catch (e) {
        apply({ type: 'error', message: (e as ApiError).message, kind: 'error' });
      } finally {
        setBusy(false);
        abort.current = null;
        void queryClient.invalidateQueries({ queryKey: ['assistant', 'conversations'] });
        input.current?.focus();
      }
    },
    [active, busy, queryClient],
  );

  // "Ask FinAI" from the Ctrl+K palette arrives as ?q=...
  const asked = params.get('q');
  useEffect(() => {
    if (!asked || !status.data?.enabled) return;
    setParams({}, { replace: true });
    // The question comes from the URL (an outside source), so it is sent once, after this render.
    queueMicrotask(() => void send(asked));
  }, [asked, status.data?.enabled, send, setParams]);

  const saved = useCallback(
    (action: AssistantAction) => {
      if (action.status === 'done') {
        toast.success('Saved', { description: action.summary });
        for (const key of AFFECTED) void queryClient.invalidateQueries({ queryKey: [key] });
        void queryClient.invalidateQueries({ queryKey: ['assistant', 'suggestions'] });
      } else if (action.status === 'failed') toast.error(action.error ?? 'Could not save that');
    },
    [queryClient],
  );
  const call = useVoiceCall(saved);

  const talk = () => {
    abort.current?.abort();
    setVoiceOpen(true);
    void call.start(active);
  };

  const closeVoice = () => {
    void call.end();
    setVoiceOpen(false);
    void queryClient.invalidateQueries({ queryKey: ['assistant', 'conversations'] });
    // The call's transcript is in the same history; show it as a chat.
    void open(call.conversationId ?? active);
  };

  const resolve = async (action: AssistantAction, accept: boolean) => {
    try {
      const result = await post<AssistantAction>(`/assistant/actions/${action.id}`, { accept });
      setItems((prev) => prev.map((it) => (it.role === 'action' && it.action.id === action.id ? { role: 'action', action: result } : it)));
      saved(result);
    } catch (e) {
      toast.error((e as ApiError).message);
    }
  };

  const remove = async (id: string) => {
    try {
      await del(`/assistant/conversations/${id}`);
      if (id === active) void open(null);
      void queryClient.invalidateQueries({ queryKey: ['assistant', 'conversations'] });
    } catch (e) {
      toast.error((e as ApiError).message);
    }
  };

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(draft);
    }
  };

  const enabled = status.data?.enabled ?? true;
  const empty = !loading && items.length === 0;

  return (
    <div className="flex h-[calc(100vh-16px)] min-h-0">
      <aside className="flex w-[232px] shrink-0 flex-col gap-1 border-r border-line p-3" aria-label="Conversations">
        <Button kind="ghost" className="mb-2 w-full justify-start font-normal" icon={<MessageSquarePlus size={16} />} onClick={() => void open(null)}>
          New chat
        </Button>
        <p className="px-2.5 pb-1 text-[12px] text-ink-3">Earlier chats</p>
        <div className="flex min-h-0 flex-col gap-0.5 overflow-y-auto">
          {conversations.data?.length === 0 ? <p className="px-2.5 text-[13px] text-ink-3">None yet</p> : null}
          {conversations.data?.map((c) => (
            <div
              key={c.id}
              className={cx(
                'group flex h-9 items-center rounded-lg pr-1 transition-colors duration-150',
                c.id === active ? 'bg-raised text-ink' : 'text-ink-2 hover:bg-raised hover:text-ink',
              )}
            >
              <button type="button" onClick={() => void open(c.id)} className="h-full min-w-0 flex-1 truncate px-2.5 text-left text-[13px]" title={c.title}>
                {c.title}
              </button>
              <button
                type="button"
                onClick={() => void remove(c.id)}
                aria-label={`Delete “${c.title}”`}
                className="grid size-7 shrink-0 place-items-center rounded-md text-ink-3 opacity-0 transition-opacity duration-150 group-hover:opacity-100 hover:text-ink focus-visible:opacity-100"
              >
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
      </aside>

      <section className="relative flex min-w-0 flex-1 flex-col" aria-label="Chat">
        {voiceOpen ? (
          <VoiceMode
            state={call.state}
            items={call.items}
            muted={call.muted}
            error={call.error}
            micLevel={call.micLevel}
            botLevel={call.botLevel}
            onMute={call.toggleMute}
            onEnd={() => void call.end()}
            onClose={closeVoice}
            onRetry={() => void call.start(call.conversationId ?? active)}
            onTestSound={call.testSound}
            onResolve={call.resolve}
          />
        ) : null}
        <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto" aria-live="polite">
          <div className="mx-auto flex w-full max-w-[760px] flex-col gap-4 px-8 pt-7 pb-6">
            {empty ? (
              <Welcome enabled={enabled} suggestions={suggestions.data} onPick={(q) => void send(q)} />
            ) : loading ? (
              <div className="flex flex-col gap-3">
                <Skeleton className="ml-auto h-10 w-1/2" />
                <Skeleton className="h-20 w-3/4" />
              </div>
            ) : (
              items.map((item, i) => <Item key={i} item={item} onResolve={resolve} />)
            )}
            {busy && items[items.length - 1]?.role !== 'assistant' ? (
              <p className="flex items-center gap-2 text-[13px] text-ink-3">
                <span className="thinking" aria-hidden />
                Thinking
              </p>
            ) : null}
          </div>
        </div>

        <div className="mx-auto w-full max-w-[760px] px-8 pb-5">
          {!enabled ? (
            <Notice tone="warning">The assistant is off. Add FINAI_GEMINI_API_KEY to backend/.env and restart the API.</Notice>
          ) : null}
          <div className="card mt-2 flex items-end gap-2 p-2 focus-within:shadow-[var(--shadow-card),0_0_0_2px_var(--color-accent-soft)]">
            <label htmlFor="ask" className="sr-only">
              Ask FinAI
            </label>
            <textarea
              id="ask"
              ref={input}
              value={draft}
              rows={1}
              autoFocus
              disabled={!enabled}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKey}
              placeholder="Ask about your money, in English or Urdu"
              className="field-sizing-content max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-2 text-[14px] leading-5 outline-none placeholder:text-ink-3"
            />
            {busy ? (
              <Button kind="secondary" className="size-9 px-0" aria-label="Stop" onClick={() => abort.current?.abort()}>
                <Square size={13} fill="currentColor" />
              </Button>
            ) : draft.trim() ? (
              <Button kind="primary" className="size-9 px-0" aria-label="Send" disabled={!enabled} onClick={() => void send(draft)}>
                <ArrowUp size={16} />
              </Button>
            ) : (
              <Button
                kind="primary"
                className="h-9 px-3"
                icon={<AudioLines size={16} />}
                disabled={!voiceStatus.data?.enabled}
                title={voiceStatus.data?.enabled ? 'Talk to FinAI out loud' : voiceStatus.data?.reason ?? 'Voice is not available'}
                onClick={talk}
              >
                Talk
              </Button>
            )}
          </div>
          <p className="mt-2 px-1 text-[12px] text-ink-3">
            Enter sends, Shift+Enter starts a new line. Talk starts a voice chat. Changes are saved only after you confirm them. No investment advice.
          </p>
        </div>
      </section>
    </div>
  );
}

function Welcome({ enabled, suggestions, onPick }: { enabled: boolean; suggestions?: string[]; onPick: (q: string) => void }) {
  return (
    <div className="flex flex-col gap-5 pt-[12vh]">
      <div className="flex flex-col gap-1.5">
        <h1 className="text-[22px] leading-7 font-medium tracking-[-0.01em]">Ask about your money</h1>
        <p className="max-w-[60ch] text-[14px] text-ink-2">
          FinAI answers from your own transactions, budgets and goals, and can log an expense or change a budget once you confirm it.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {(suggestions ?? []).map((q) => (
          <button
            key={q}
            type="button"
            disabled={!enabled}
            onClick={() => onPick(q)}
            className="card px-4 py-3 text-left text-[14px] text-ink-2 transition-colors duration-150 hover:bg-raised hover:text-ink disabled:opacity-50"
          >
            {q}
          </button>
        ))}
        {!suggestions
          ? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-12" />)
          : null}
      </div>
    </div>
  );
}

function Item({ item, onResolve }: { item: ChatItem; onResolve: (a: AssistantAction, accept: boolean) => Promise<void> }) {
  if (item.role === 'user') {
    return <div className="ml-auto max-w-[80%] rounded-2xl rounded-br-md bg-raised px-4 py-2.5 text-[14px] leading-6 whitespace-pre-wrap">{item.text}</div>;
  }
  if (item.role === 'activity') {
    return (
      <p className="-mb-2 flex items-center gap-2 text-[12px] text-ink-3">
        <CircleDot size={12} aria-hidden />
        {item.label}
      </p>
    );
  }
  if (item.role === 'error') return <Notice tone="warning">{item.text}</Notice>;
  if (item.role === 'action') return <ActionCard action={item.action} onResolve={onResolve} />;
  return (
    <div className="max-w-full text-ink">
      <Markdown text={item.text} />
    </div>
  );
}
