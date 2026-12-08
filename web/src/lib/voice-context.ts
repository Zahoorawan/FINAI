import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext } from 'react';
import { toast } from 'sonner';

import type { AssistantAction } from './assistant';
import type { useVoiceCall } from './voice';

/** Queries a confirmed change can affect, refreshed after it is saved. */
export const AFFECTED = ['transactions', 'summary', 'forecast', 'budgets', 'goals', 'recurring', 'anomalies', 'accounts', 'coaching', 'reminders'];

/**
 * The one live voice call of the app. It lives in the Shell, not in the Assistant page, so moving to
 * another page keeps the call going; a floating bubble then shows it is still on.
 */
export interface VoiceSession {
  call: ReturnType<typeof useVoiceCall>;
  /** The call is connecting or connected. */
  live: boolean;
  /** The full voice panel should show on the Assistant page (false when minimised to the bubble). */
  panelOpen: boolean;
  /** Start a call (continuing a chat when an id is given) and show the full panel. */
  start: (conversationId: string | null) => void;
  /** Go to the Assistant page with the full panel. */
  expand: () => void;
  /** Keep the call on, show only the bubble. */
  minimise: () => void;
  /** Hang up and close the panel. */
  close: () => void;
}

export const VoiceContext = createContext<VoiceSession | null>(null);

export function useVoice() {
  const ctx = useContext(VoiceContext);
  if (!ctx) throw new Error('useVoice outside VoiceProvider');
  return ctx;
}

/** Toast and refresh after the assistant saved (or failed to save) a confirmed change. */
export function useActionSaved() {
  const queryClient = useQueryClient();
  return useCallback(
    (action: AssistantAction) => {
      if (action.status === 'done') {
        toast.success('Saved', { description: action.summary });
        for (const key of AFFECTED) void queryClient.invalidateQueries({ queryKey: [key] });
        void queryClient.invalidateQueries({ queryKey: ['assistant', 'suggestions'] });
      } else if (action.status === 'failed') toast.error(action.error ?? 'Could not save that');
    },
    [queryClient],
  );
}
