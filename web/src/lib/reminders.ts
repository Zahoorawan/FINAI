import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';

import { ApiError, del, post } from '@/lib/api';
import { money } from '@/lib/format';
import type { Reminder } from '@/lib/types';

export const REPEAT_OPTIONS = [
  { value: 'none', label: 'Once' },
  { value: 'daily', label: 'Every day' },
  { value: 'weekly', label: 'Every week' },
  { value: 'monthly', label: 'Every month' },
];

/** "Pay rent (Rs 45,000)" */
export function reminderLabel(r: Pick<Reminder, 'text' | 'amount'>) {
  return r.amount ? `${r.text} (${money(r.amount)})` : r.text;
}

/** Done, snooze and delete, each refreshing the reminder list and saying what happened. */
export function useReminderActions() {
  const queryClient = useQueryClient();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ['reminders'] });
  const fail = (e: unknown) => toast.error((e as ApiError).message || 'Could not change the reminder');

  const done = useMutation({
    mutationFn: (id: string) => post<Reminder>(`/reminders/${id}/done`),
    onSuccess: (r) => {
      refresh();
      toast.success(r.state === 'done' ? `Done: ${r.text}` : `Done for now. Next: ${r.when_text}`);
    },
    onError: fail,
  });
  const snooze = useMutation({
    mutationFn: ({ id, choice }: { id: string; choice: 'hour' | 'tomorrow' }) => post<Reminder>(`/reminders/${id}/snooze`, { choice }),
    onSuccess: (r) => {
      refresh();
      toast.success(`Snoozed until ${r.when_text}`);
    },
    onError: fail,
  });
  const remove = useMutation({
    mutationFn: (id: string) => del(`/reminders/${id}`),
    onSuccess: () => {
      refresh();
      toast.success('Reminder deleted');
    },
    onError: fail,
  });
  return { done, snooze, remove };
}
