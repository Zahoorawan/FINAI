import { CircleDot, Mic, MicOff, Minimize2, PhoneOff, RotateCcw, Volume2, X } from 'lucide-react';
import { useEffect, useRef, type RefObject } from 'react';

import { ActionCard } from '@/components/ActionCard';
import { Button, Notice } from '@/components/ui';
import type { AssistantAction } from '@/lib/assistant';
import { cx } from '@/lib/cx';
import { CALL_LABEL as LABEL, type CallState, type VoiceItem } from '@/lib/voice';

interface Props {
  state: CallState;
  items: VoiceItem[];
  muted: boolean;
  error: string | null;
  micLevel: RefObject<number>;
  botLevel: RefObject<number>;
  onMute: () => void;
  onEnd: () => void;
  onClose: () => void;
  /** Keep the call going and show it as a small bubble, so other pages can be used. */
  onMinimise?: () => void;
  onRetry: () => void;
  onTestSound: () => void;
  onResolve: (a: AssistantAction, accept: boolean) => Promise<void>;
}

/** The full-panel voice chat: an orb that follows whoever is talking, the live transcript, mute and end. */
export function VoiceMode({ state, items, muted, error, micLevel, botLevel, onMute, onEnd, onClose, onMinimise, onRetry, onTestSound, onResolve }: Props) {
  const live = state === 'connecting' || state === 'listening' || state === 'thinking' || state === 'speaking';
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [items]);

  // Escape hangs up, then closes the panel.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.preventDefault();
      if (live) onEnd();
      else onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [live, onEnd, onClose]);

  return (
    <div className="absolute inset-0 z-10 flex flex-col bg-page" role="region" aria-label="Voice chat">
      <div className="flex items-center justify-between px-6 pt-5">
        <p className="text-[13px] text-ink-3">Voice chat · English or Urdu · changes need your yes</p>
        <div className="flex items-center gap-1">
          <Button kind="ghost" icon={<Volume2 size={15} />} onClick={onTestSound} title="Plays a short tone to check your speakers">
            Test sound
          </Button>
          {live && onMinimise ? (
            <Button
              kind="ghost"
              icon={<Minimize2 size={15} />}
              onClick={onMinimise}
              title="Keep talking while you use other pages. The call shows as a small bubble you can drag to either side."
            >
              Minimise
            </Button>
          ) : null}
          {!live ? (
            <Button kind="ghost" className="size-9 px-0" aria-label="Back to the chat" onClick={onClose}>
              <X size={16} />
            </Button>
          ) : null}
        </div>
      </div>

      <div className="flex flex-col items-center gap-4 pt-[6vh] pb-6">
        <Orb state={state} muted={muted} micLevel={micLevel} botLevel={botLevel} />
        <p className="text-[15px] font-medium" aria-live="polite">
          {muted && live ? 'Muted' : LABEL[state]}
        </p>
      </div>

      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex w-full max-w-[640px] flex-col gap-3 px-8 pb-4" aria-live="polite">
          {error ? <Notice tone="warning">{error}</Notice> : null}
          {items.length === 0 && state === 'listening' ? (
            <p className="text-center text-[14px] text-ink-3">Say something like “How much did I spend on groceries last month?”</p>
          ) : null}
          {items.map((it, i) =>
            it.kind === 'user' ? (
              <p key={i} className="ml-auto max-w-[80%] rounded-2xl rounded-br-md bg-raised px-4 py-2 text-[14px] leading-6">
                {it.text}
              </p>
            ) : it.kind === 'assistant' ? (
              <p key={i} className="max-w-[90%] text-[15px] leading-6 text-ink">
                {it.text}
              </p>
            ) : it.kind === 'activity' ? (
              <span key={i} className="flex w-fit items-center gap-1.5 rounded-full bg-raised px-2.5 py-1 text-[12px] text-ink-2">
                <CircleDot size={11} aria-hidden />
                {it.label}
              </span>
            ) : (
              <ActionCard key={it.action.id + it.action.status} action={it.action} onResolve={onResolve} />
            ),
          )}
        </div>
      </div>

      <div className="flex items-center justify-center gap-3 pt-2 pb-7">
        {live ? (
          <>
            <Button
              kind="secondary"
              className="size-12 rounded-full px-0"
              aria-label={muted ? 'Unmute' : 'Mute'}
              aria-pressed={muted}
              disabled={state === 'connecting'}
              onClick={onMute}
            >
              {muted ? <MicOff size={18} /> : <Mic size={18} />}
            </Button>
            <button
              type="button"
              onClick={onEnd}
              aria-label="End the call"
              className="grid size-12 place-items-center rounded-full bg-ink text-page transition-transform duration-150 ease-[var(--ease-out)] active:scale-[0.98]"
            >
              <PhoneOff size={18} />
            </button>
          </>
        ) : (
          <>
            <Button kind="secondary" icon={<RotateCcw size={15} />} onClick={onRetry}>
              Talk again
            </Button>
            <Button kind="primary" onClick={onClose}>
              Back to the chat
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

/**
 * Ledger-green orb. It swells with the user's voice while listening and with FinAI's while
 * speaking, breathes while thinking, and stays still (only the label changes) when the
 * user prefers reduced motion. Levels are read from refs every frame, outside React.
 */
export function Orb({
  state,
  muted,
  micLevel,
  botLevel,
  size = 176,
}: {
  state: CallState;
  muted: boolean;
  micLevel: RefObject<number>;
  botLevel: RefObject<number>;
  /** Outer size in pixels; the core is three quarters of it. */
  size?: number;
}) {
  const core = useRef<HTMLDivElement>(null);
  const halo = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    let frame = 0;
    let smooth = 0;
    const tick = (t: number) => {
      const target =
        state === 'speaking' ? botLevel.current ?? 0 : state === 'listening' && !muted ? micLevel.current ?? 0 : 0;
      smooth += (Math.min(1, target * 2.2) - smooth) * 0.25; // ease towards the level; no jitter
      const breathe = state === 'thinking' || state === 'connecting' ? 0.04 * Math.sin(t / 380) : 0;
      if (core.current) core.current.style.transform = `scale(${1 + smooth * 0.28 + breathe})`;
      if (halo.current) {
        halo.current.style.transform = `scale(${1.05 + smooth * 0.55 + breathe * 1.5})`;
        halo.current.style.opacity = String(0.25 + smooth * 0.5);
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [state, muted, micLevel, botLevel]);

  const quiet = state === 'ended' || state === 'error' || muted;
  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }} aria-hidden>
      <div ref={halo} className={cx('absolute inset-0 rounded-full bg-accent-soft', quiet && 'opacity-0')} />
      <div
        ref={core}
        className={cx(
          'rounded-full transition-[filter,opacity] duration-300',
          quiet ? 'opacity-40 grayscale' : state === 'speaking' ? 'opacity-100' : 'opacity-90',
        )}
        style={{
          width: Math.round(size * 0.75),
          height: Math.round(size * 0.75),
          background:
            'radial-gradient(circle at 35% 30%, #5fbf8f 0%, var(--color-accent) 48%, var(--color-accent-hover) 100%)',
          boxShadow: '0 12px 40px rgb(26 127 82 / 0.25), inset 0 -8px 24px rgb(0 0 0 / 0.12)',
        }}
      />
    </div>
  );
}
