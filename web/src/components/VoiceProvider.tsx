import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useMemo, useState, type ReactNode } from 'react';
import { useLocation, useNavigate } from 'react-router';

import { VoiceBubble } from '@/components/VoiceBubble';
import { useVoiceCall } from '@/lib/voice';
import { useActionSaved, VoiceContext, type VoiceSession } from '@/lib/voice-context';

const LIVE = new Set(['connecting', 'listening', 'thinking', 'speaking']);

/** Holds the voice call for the whole app and shows the floating bubble while the full panel is not on screen. */
export function VoiceProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const saved = useActionSaved();
  const call = useVoiceCall(saved);
  const [panelOpen, setPanelOpen] = useState(false);
  const live = LIVE.has(call.state);
  const { start: startCall, end } = call;

  const start = useCallback(
    (conversationId: string | null) => {
      setPanelOpen(true);
      void startCall(conversationId);
    },
    [startCall],
  );
  const expand = useCallback(() => {
    setPanelOpen(true);
    if (!pathname.startsWith('/assistant')) navigate('/assistant');
  }, [navigate, pathname]);
  const minimise = useCallback(() => setPanelOpen(false), []);
  const close = useCallback(() => {
    void end();
    setPanelOpen(false);
    void queryClient.invalidateQueries({ queryKey: ['assistant', 'conversations'] });
  }, [end, queryClient]);

  const session = useMemo<VoiceSession>(
    () => ({ call, live, panelOpen, start, expand, minimise, close }),
    [call, live, panelOpen, start, expand, minimise, close],
  );

  // The panel is on screen only on the Assistant page; anywhere else a live call shows as the bubble.
  const panelVisible = panelOpen && pathname.startsWith('/assistant');
  const bubble = !panelVisible && (live || call.state === 'error');

  return (
    <VoiceContext.Provider value={session}>
      {children}
      {bubble ? <VoiceBubble /> : null}
    </VoiceContext.Provider>
  );
}
