import { Check, X } from 'lucide-react';
import { useState } from 'react';

import { Button } from '@/components/ui';
import type { AssistantAction } from '@/lib/assistant';
import { cx } from '@/lib/cx';
import { Markdown } from '@/lib/markdown';

/** A change the assistant proposed: nothing is saved until the user confirms it (in chat or in a voice call). */
export function ActionCard({ action, onResolve }: { action: AssistantAction; onResolve: (a: AssistantAction, accept: boolean) => Promise<void> }) {
  const [working, setWorking] = useState<'yes' | 'no' | null>(null);
  const act = async (accept: boolean) => {
    setWorking(accept ? 'yes' : 'no');
    await onResolve(action, accept);
    setWorking(null);
  };
  return (
    <div className="card flex items-center gap-4 border-l-2 border-margin px-4 py-3">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-[12px] text-ink-3">
          {action.status === 'pending' ? 'Waiting for you' : action.status === 'done' ? 'Saved' : action.status === 'cancelled' ? 'Cancelled' : 'Not saved'}
        </span>
        <span className={cx('text-[14px]', action.status === 'cancelled' && 'text-ink-3 line-through')}>
          <Markdown text={action.summary} />
        </span>
        {action.status === 'failed' && action.error ? <span className="text-[13px] text-negative">{action.error}</span> : null}
      </div>
      {action.status === 'pending' ? (
        <div className="flex shrink-0 gap-1.5">
          <Button kind="ghost" busy={working === 'no'} disabled={working !== null} onClick={() => void act(false)}>
            Cancel
          </Button>
          <Button kind="primary" icon={<Check size={15} />} busy={working === 'yes'} disabled={working !== null} onClick={() => void act(true)}>
            Confirm
          </Button>
        </div>
      ) : action.status === 'done' ? (
        <Check size={18} className="shrink-0 text-accent" aria-label="Saved" />
      ) : (
        <X size={18} className="shrink-0 text-ink-3" aria-hidden />
      )}
    </div>
  );
}
