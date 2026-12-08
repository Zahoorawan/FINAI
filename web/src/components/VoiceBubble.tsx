import { Maximize2, Mic, MicOff, PhoneOff, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';

import { Orb } from '@/components/VoiceMode';
import { CALL_LABEL as LABEL } from '@/lib/voice';
import { cx } from '@/lib/cx';
import { useVoice } from '@/lib/voice-context';

const KEY = 'finai.voiceBubble';
const SIZE = 64; // the circle
const MARGIN = 16; // from the window edge
const DRAG_START = 5; // pixels moved before a press counts as a drag, not a click

type Side = 'left' | 'right';
interface Place {
  side: Side;
  y: number; // top of the circle, in pixels from the top of the window
}

function load(): Place {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) ?? '') as Place;
    if ((p.side === 'left' || p.side === 'right') && Number.isFinite(p.y)) return p;
  } catch {
    // first time, or something else in the key: use the default
  }
  return { side: 'right', y: window.innerHeight - SIZE - 96 };
}

const clampY = (y: number) => Math.min(Math.max(MARGIN, y), window.innerHeight - SIZE - MARGIN);

/**
 * The live voice call, shrunk to a circle that floats above every page. Drag it anywhere: it snaps to the
 * nearest side and keeps its place next time. Click it to go back to the full voice panel; mute and hang up
 * from the small controls beside it. Arrow keys move it when it has focus.
 */
export function VoiceBubble() {
  const { call, live, expand, close } = useVoice();
  const [place, setPlace] = useState<Place>(load);
  const [drag, setDrag] = useState<{ x: number; y: number } | null>(null);
  const press = useRef<{ x: number; y: number; dx: number; dy: number; moved: boolean } | null>(null);

  const save = useCallback((p: Place) => {
    const next = { side: p.side, y: clampY(p.y) };
    setPlace(next);
    localStorage.setItem(KEY, JSON.stringify(next));
  }, []);

  // Stay inside the window when it is resized.
  useEffect(() => {
    const onResize = () => setPlace((p) => ({ ...p, y: clampY(p.y) }));
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  const left = place.side === 'left' ? MARGIN : document.documentElement.clientWidth - SIZE - MARGIN;

  const onPointerDown = (e: PointerEvent<HTMLButtonElement>) => {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    press.current = { x: e.clientX, y: e.clientY, dx: e.clientX - left, dy: e.clientY - place.y, moved: false };
  };
  const onPointerMove = (e: PointerEvent<HTMLButtonElement>) => {
    const p = press.current;
    if (!p) return;
    if (!p.moved && Math.hypot(e.clientX - p.x, e.clientY - p.y) < DRAG_START) return;
    p.moved = true;
    setDrag({ x: e.clientX - p.dx, y: e.clientY - p.dy });
  };
  const onPointerUp = (e: PointerEvent<HTMLButtonElement>) => {
    const p = press.current;
    press.current = null;
    if (!p) return;
    if (!p.moved) {
      expand();
      return;
    }
    const x = e.clientX - p.dx;
    save({ side: x + SIZE / 2 < document.documentElement.clientWidth / 2 ? 'left' : 'right', y: e.clientY - p.dy });
    setDrag(null);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    const step = e.shiftKey ? 120 : 40;
    if (e.key === 'ArrowLeft') save({ ...place, side: 'left' });
    else if (e.key === 'ArrowRight') save({ ...place, side: 'right' });
    else if (e.key === 'ArrowUp') save({ ...place, y: place.y - step });
    else if (e.key === 'ArrowDown') save({ ...place, y: place.y + step });
    else return;
    e.preventDefault();
  };

  const failed = call.state === 'error';
  const pending = call.items.some((it) => it.kind === 'action' && it.action.status === 'pending');
  const label = failed ? 'Voice call stopped' : call.muted ? 'Muted' : LABEL[call.state];
  const x = drag?.x ?? left;
  const y = drag?.y ?? place.y;
  const controlsLeft = place.side === 'right'; // controls sit towards the middle of the screen

  return (
    <div
      className={cx(
        'group fixed z-50 flex items-center gap-2',
        controlsLeft && 'flex-row-reverse',
        !drag && 'transition-[left,right,top] duration-200 ease-[var(--ease-out)]',
      )}
      // On the right the circle is the right end of the row, so the row is placed by its right edge.
      style={controlsLeft ? { right: document.documentElement.clientWidth - x - SIZE, top: y } : { left: x, top: y }}
      role="region"
      aria-label="Voice call"
    >
      <button
        type="button"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => {
          press.current = null;
          setDrag(null);
        }}
        onKeyDown={onKeyDown}
        aria-label={`${label}. Open the voice chat. Drag, or use the arrow keys, to move it.`}
        title={`${label} · click to open, drag to move`}
        className={cx(
          'relative grid shrink-0 touch-none place-items-center rounded-full bg-page shadow-[0_8px_28px_rgb(0_0_0/0.18),0_0_0_1px_var(--color-line)]',
          drag ? 'cursor-grabbing' : 'cursor-grab',
          'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent',
        )}
        style={{ width: SIZE, height: SIZE }}
      >
        <Orb state={call.state} muted={call.muted} micLevel={call.micLevel} botLevel={call.botLevel} size={SIZE - 6} />
        {live ? (
          <span aria-hidden className="absolute top-1 right-1 size-2.5 rounded-full bg-negative shadow-[0_0_0_2px_var(--color-page)] motion-safe:animate-pulse" />
        ) : null}
        {pending ? (
          <span aria-hidden className="absolute -bottom-1 left-1/2 -translate-x-1/2 rounded-full bg-warning px-1.5 text-[10px] leading-4 font-medium text-page">
            Say yes?
          </span>
        ) : null}
      </button>

      <div
        className={cx(
          'flex items-center gap-1 rounded-full bg-page px-1.5 py-1 shadow-[0_8px_28px_rgb(0_0_0/0.14),0_0_0_1px_var(--color-line)]',
          'opacity-0 transition-opacity duration-150 group-focus-within:opacity-100 group-hover:opacity-100',
          drag && 'hidden',
        )}
      >
        <span className="px-1.5 text-[12px] whitespace-nowrap text-ink-2" aria-live="polite">
          {label}
        </span>
        {live ? (
          <>
            <IconButton label={call.muted ? 'Unmute' : 'Mute'} pressed={call.muted} disabled={call.state === 'connecting'} onClick={call.toggleMute}>
              {call.muted ? <MicOff size={14} /> : <Mic size={14} />}
            </IconButton>
            <IconButton label="Open the voice chat" onClick={expand}>
              <Maximize2 size={14} />
            </IconButton>
            <IconButton label="End the call" tone="end" onClick={close}>
              <PhoneOff size={14} />
            </IconButton>
          </>
        ) : (
          <IconButton
            label="Dismiss"
            onClick={() => {
              close();
              call.reset();
            }}
          >
            <X size={14} />
          </IconButton>
        )}
      </div>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  children,
  pressed,
  disabled,
  tone,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
  pressed?: boolean;
  disabled?: boolean;
  tone?: 'end';
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={pressed}
      disabled={disabled}
      onClick={onClick}
      className={cx(
        'grid size-8 place-items-center rounded-full transition-colors duration-150 disabled:opacity-40',
        tone === 'end' ? 'bg-ink text-page hover:bg-negative' : 'text-ink-2 hover:bg-raised hover:text-ink',
        'focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent',
      )}
    >
      {children}
    </button>
  );
}
