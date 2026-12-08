import type { PipecatClient } from '@pipecat-ai/client-js';
import { useCallback, useEffect, useRef, useState } from 'react';

import { API_BASE, token } from './api';
import type { AssistantAction } from './assistant';

/** Where the call is: what the orb and its label show. */
export type CallState = 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking' | 'ended' | 'error';

/** What the call's status says, in the panel and on the bubble. */
export const CALL_LABEL: Record<CallState, string> = {
  idle: 'Starting',
  connecting: 'Connecting',
  listening: 'Listening',
  thinking: 'Thinking',
  speaking: 'Speaking',
  ended: 'Call ended',
  error: 'Not connected',
};

export type VoiceItem =
  | { kind: 'user'; text: string }
  | { kind: 'assistant'; text: string }
  | { kind: 'activity'; label: string }
  | { kind: 'action'; action: AssistantAction };

/** What the server pushes besides audio (see backend finai/voice/session.py). */
type ServerMessage =
  | { finai: true; type: 'conversation'; id: string; title: string }
  | { finai: true; type: 'ready' }
  | { finai: true; type: 'activity'; label: string }
  | { finai: true; type: 'action'; action: AssistantAction };

const MIC_BLOCKED =
  'FinAI needs your microphone for a voice chat. Allow it from the mic icon in the address bar, then press Talk again.';

function joinText(a: string, b: string): string {
  if (!a) return b.trimStart();
  return /\s$/.test(a) || /^[\s.,!?;:]/.test(b) ? a + b : `${a} ${b}`;
}

/**
 * One live voice call over Pipecat's SmallWebRTC transport. Audio levels live in refs (read by
 * the orb every frame); everything the page shows as text lives in state.
 */
export function useVoiceCall(onAction?: (a: AssistantAction) => void) {
  const [state, setState] = useState<CallState>('idle');
  const [items, setItems] = useState<VoiceItem[]>([]);
  const [muted, setMuted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const client = useRef<PipecatClient | null>(null);
  const speaker = useRef<HTMLAudioElement | null>(null);
  const micLevel = useRef(0);
  const botLevel = useRef(0);
  const onActionRef = useRef(onAction);
  useEffect(() => {
    onActionRef.current = onAction;
  }, [onAction]);

  // Text arrives in pieces; a turn's pieces join one bubble until the other side speaks.
  const add = useCallback((kind: 'user' | 'assistant', piece: string) => {
    if (!piece) return;
    setItems((prev) => {
      const last = prev[prev.length - 1];
      if (last?.kind === kind) return [...prev.slice(0, -1), { kind, text: joinText(last.text, piece) }];
      return [...prev, { kind, text: piece.trim() }];
    });
  }, []);

  const start = useCallback(
    async (continueId: string | null) => {
      if (client.current) return;
      // Pipecat's client does not play the bot's voice itself: it hands over the remote track, and
      // this element plays it. Made inside the Talk click, so the browser's autoplay rules allow it.
      if (!speaker.current) {
        speaker.current = new Audio();
        speaker.current.autoplay = true;
      }
      void speaker.current.play().catch(() => undefined);
      setError(null);
      setItems([]);
      setMuted(false);
      setConversationId(continueId);
      setState('connecting');
      if (!navigator.mediaDevices?.getUserMedia) {
        setError('This browser cannot use a microphone here. Open FinAI at http://localhost:5173 in Chrome, Edge or Firefox.');
        setState('error');
        return;
      }
      // Ask for the mic first, so a refusal gets a clear message instead of a failed call.
      try {
        const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
        probe.getTracks().forEach((t) => t.stop());
      } catch {
        setError(MIC_BLOCKED);
        setState('error');
        return;
      }
      // The call libraries load on the first Talk, not with the app.
      const [{ PipecatClient: Client }, { SmallWebRTCTransport }] = await Promise.all([
        import('@pipecat-ai/client-js'),
        import('@pipecat-ai/small-webrtc-transport'),
      ]);
      const pc = new Client({
        transport: new SmallWebRTCTransport(),
        enableMic: true,
        enableCam: false,
        callbacks: {
          onUserStartedSpeaking: () => setState('listening'),
          onUserStoppedSpeaking: () => setState((s) => (s === 'speaking' ? s : 'thinking')),
          onTrackStarted: (track, participant) => {
            if (track.kind !== 'audio' || participant?.local || !speaker.current) return;
            speaker.current.srcObject = new MediaStream([track]);
            speaker.current.play().catch(() =>
              setError('Your browser blocked the voice of FinAI. Click anywhere on the page, or press Test sound, to allow it.'),
            );
          },
          onBotStartedSpeaking: () => setState('speaking'),
          onBotStoppedSpeaking: () => setState('listening'),
          onUserTranscript: (d) => {
            // Gemini Live decides turns on its side and sends no "user stopped" event; its transcript of
            // what the user said is the sign that it is now working on a reply.
            if (!d.final) return;
            add('user', d.text);
            setState((s) => (s === 'speaking' ? s : 'thinking'));
          },
          onBotOutput: (d) => {
            // A segment's later messages repeat its text as it is spoken; take each segment once.
            if (d.spoken_status && d.spoken_status !== 'new') return;
            add('assistant', d.text);
          },
          onClientUserAudioLevel: (level) => {
            micLevel.current = level;
          },
          onRemoteAudioLevel: (level) => {
            botLevel.current = level;
          },
          onServerMessage: (data: ServerMessage) => {
            if (!data?.finai) return;
            if (data.type === 'conversation') setConversationId(data.id);
            else if (data.type === 'ready') setState('listening'); // Gemini is listening; speech before this is lost
            else if (data.type === 'activity') {
              // Keep the chip above the reply that is still coming in, not in the middle of its sentence.
              setItems((prev) => {
                const last = prev[prev.length - 1];
                const chip: VoiceItem = { kind: 'activity', label: data.label };
                return last?.kind === 'assistant' ? [...prev.slice(0, -1), chip, last] : [...prev, chip];
              });
              setState('thinking');
            } else if (data.type === 'action') {
              setItems((prev) => {
                const at = prev.findIndex((it) => it.kind === 'action' && it.action.id === data.action.id);
                if (at < 0) return [...prev, { kind: 'action', action: data.action }];
                const next = [...prev];
                next[at] = { kind: 'action', action: data.action };
                return next;
              });
              if (data.action.status !== 'pending') onActionRef.current?.(data.action);
            }
          },
          onDeviceError: () => setError(MIC_BLOCKED),
          onError: (m) => {
            const text = (m?.data as { message?: string } | undefined)?.message;
            setError(text ? `The voice call hit a problem: ${text}` : 'The voice call hit a problem. End it and try again.');
          },
          onDisconnected: () => {
            client.current = null;
            setState((s) => (s === 'error' ? s : 'ended'));
          },
        },
      });
      client.current = pc;
      try {
        await pc.connect({
          webrtcRequestParams: {
            endpoint: `${API_BASE}/voice/offer`,
            headers: new Headers({ Authorization: `Bearer ${token.get() ?? ''}` }),
            requestData: { conversation_id: continueId },
          },
        });
      } catch (e) {
        client.current = null;
        const status = (e as { status?: number })?.status;
        setError(
          status === 503
            ? 'Voice is not set up on the server yet. Install the voice extras (backend/requirements-voice.txt) and restart the API.'
            : 'Could not start the voice call. Is the backend running on port 8000?',
        );
        setState('error');
        void pc.disconnect().catch(() => undefined);
      }
    },
    [add],
  );

  const end = useCallback(async () => {
    const pc = client.current;
    client.current = null;
    micLevel.current = 0;
    botLevel.current = 0;
    if (pc) await pc.disconnect().catch(() => undefined);
    if (speaker.current) speaker.current.srcObject = null;
    setState((s) => (s === 'error' ? s : 'ended'));
  }, []);

  const toggleMute = useCallback(() => {
    const pc = client.current;
    if (!pc) return;
    const next = !pc.isMicEnabled;
    pc.enableMic(next);
    setMuted(!next);
    if (!next) micLevel.current = 0;
  }, []);

  /** Back to no call at all, for example after the user dismissed a failed one. */
  const reset = useCallback(() => {
    if (client.current) return;
    setState('idle');
    setError(null);
  }, []);

  /** Confirm or cancel a proposed change from its card while the call is on. */
  const resolve = useCallback(async (action: AssistantAction, accept: boolean) => {
    client.current?.sendClientMessage('resolve-action', { id: action.id, accept });
  }, []);

  // Hang up when the app goes away (signing out, closing the tab); moving between pages keeps the call.
  useEffect(() => () => void client.current?.disconnect().catch(() => undefined), []);

  /** A short tone through the same output, to check the speakers (and unblock autoplay). */
  const testSound = useCallback(() => {
    void speaker.current?.play().catch(() => undefined);
    const ctx = new AudioContext();
    const tone = ctx.createOscillator();
    const gain = ctx.createGain();
    tone.frequency.value = 660;
    gain.gain.setValueAtTime(0.0001, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.2, ctx.currentTime + 0.03);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.4);
    tone.connect(gain).connect(ctx.destination);
    tone.start();
    tone.stop(ctx.currentTime + 0.42);
    tone.onended = () => void ctx.close();
    setError(null);
  }, []);

  return { state, items, muted, error, conversationId, micLevel, botLevel, start, end, reset, toggleMute, resolve, testSound };
}
