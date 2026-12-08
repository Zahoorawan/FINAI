import { useEffect } from 'react';
import { toast } from 'sonner';

import { useReminders } from '@/lib/queries';
import { reminderLabel, useReminderActions } from '@/lib/reminders';

const SEEN = 'finai.remindersShown';

/**
 * Pops up each reminder once when it falls due while FinAI is open: a toast with Done and Snooze, and a
 * Windows notification too when the user allowed them and FinAI is in a background tab.
 */
export function ReminderWatcher() {
  const reminders = useReminders();
  const { done, snooze } = useReminderActions();

  useEffect(() => {
    const due = (reminders.data ?? []).filter((r) => r.state === 'due');
    if (!due.length) return;
    const seen = new Set<string>(JSON.parse(sessionStorage.getItem(SEEN) ?? '[]'));
    for (const r of due) {
      const key = `${r.id}@${r.when}`;
      if (seen.has(key)) continue;
      seen.add(key);
      const label = reminderLabel(r);
      toast(`Reminder: ${label}`, {
        id: key,
        description: r.repeat === 'none' ? r.when_text : `${r.when_text}, ${r.repeat_text}`,
        duration: Infinity,
        action: { label: 'Done', onClick: () => done.mutate(r.id) },
        cancel: { label: 'Snooze 1 hour', onClick: () => snooze.mutate({ id: r.id, choice: 'hour' }) },
      });
      if (typeof Notification !== 'undefined' && Notification.permission === 'granted' && document.hidden) {
        new Notification('FinAI reminder', { body: label, tag: key });
      }
    }
    sessionStorage.setItem(SEEN, JSON.stringify([...seen].slice(-200)));
  }, [reminders.data, done, snooze]);

  return null;
}
