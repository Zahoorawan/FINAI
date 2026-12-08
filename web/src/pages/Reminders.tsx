import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlarmClock, BellRing, Check, MessageCircle, Pencil, Plus, Repeat as RepeatIcon, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { toast } from 'sonner';

import { Button, Dialog, Field, Notice, PageHeader, Select, Skeleton } from '@/components/ui';
import { api, ApiError, patch, post } from '@/lib/api';
import { cx } from '@/lib/cx';
import { todayIso } from '@/lib/format';
import { REPEAT_OPTIONS, reminderLabel, useReminderActions } from '@/lib/reminders';
import { useReminders } from '@/lib/queries';
import type { Reminder, Repeat } from '@/lib/types';

interface WhatsAppStatus {
  configured: boolean;
  linked: boolean;
  number: string | null;
  window_open: boolean;
  template: boolean;
}

export default function Reminders() {
  const reminders = useReminders();
  const [editing, setEditing] = useState<Reminder | 'new' | null>(null);
  const rows = reminders.data ?? [];
  const due = rows.filter((r) => r.state === 'due');
  const upcoming = rows.filter((r) => r.state === 'upcoming');
  const done = rows.filter((r) => r.state === 'done');

  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader
        title="Reminders"
        description="Notes to yourself: pay a bill, move money to savings, check a refund. Once, or every day, week or month."
        actions={
          <Button kind="primary" icon={<Plus size={15} />} onClick={() => setEditing('new')}>
            New reminder
          </Button>
        }
      />

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex flex-col gap-5">
          {!reminders.data ? (
            <div className="flex flex-col gap-2">
              <Skeleton className="h-16" />
              <Skeleton className="h-16" />
            </div>
          ) : rows.length === 0 ? (
            <section className="card flex flex-col items-start gap-3 p-8">
              <h2 className="text-[18px] font-medium">Nothing to remember yet</h2>
              <p className="max-w-[56ch] text-[14px] text-ink-2">
                Add one here, or just tell the assistant: "remind me to pay the electricity bill on the 10th" or "har mahine 1 tareekh ko savings
                mein 10,000 daalna yaad dilana".
              </p>
              <Button kind="primary" className="mt-1" icon={<Plus size={15} />} onClick={() => setEditing('new')}>
                New reminder
              </Button>
            </section>
          ) : (
            <>
              {due.length ? <Group title="Due now" rows={due} onEdit={setEditing} /> : null}
              <Group title="Coming up" rows={upcoming} onEdit={setEditing} empty="Nothing coming up." />
              {done.length ? <Group title="Done" rows={done} onEdit={setEditing} /> : null}
            </>
          )}
        </div>
        <DeliveryCard />
      </div>

      <ReminderDialog reminder={editing} onClose={() => setEditing(null)} />
    </div>
  );
}

function Group({ title, rows, onEdit, empty }: { title: string; rows: Reminder[]; onEdit: (r: Reminder) => void; empty?: string }) {
  return (
    <section className="card overflow-hidden" aria-label={title}>
      <h2 className="px-5 pt-4 pb-2 text-[15px] font-medium">{title}</h2>
      {rows.length ? (
        <ul>
          {rows.map((r) => (
            <ReminderRow key={r.id} r={r} onEdit={() => onEdit(r)} />
          ))}
        </ul>
      ) : (
        <p className="px-5 pb-4 text-[13px] text-ink-3">{empty}</p>
      )}
    </section>
  );
}

export function ReminderRow({ r, onEdit, compact }: { r: Reminder; onEdit?: () => void; compact?: boolean }) {
  const { done, snooze, remove } = useReminderActions();
  const [confirming, setConfirming] = useState(false);
  const isDue = r.state === 'due';
  return (
    <li className={cx('flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-5 py-3', r.state === 'done' && 'text-ink-3')}>
      <span
        aria-hidden
        className={cx('flex size-8 shrink-0 items-center justify-center rounded-full', isDue ? 'bg-warning/15 text-warning' : 'bg-raised text-ink-3')}
      >
        {r.state === 'done' ? <Check size={15} /> : isDue ? <BellRing size={15} /> : <AlarmClock size={15} />}
      </span>
      <div className="flex min-w-0 flex-1 flex-col">
        <span className={cx('text-[14px]', r.state === 'done' && 'line-through')}>{reminderLabel(r)}</span>
        <span className="flex flex-wrap items-center gap-x-2 text-[12px] text-ink-3">
          <span>
            {r.state === 'done' ? 'Done' : isDue ? `Due since ${r.when_text}` : r.when_text}
            {r.snoozed && r.state !== 'done' ? ' (snoozed)' : ''}
          </span>
          {r.repeat !== 'none' ? (
            <span className="inline-flex items-center gap-1">
              <RepeatIcon size={11} aria-hidden />
              {r.repeat_text}
            </span>
          ) : null}
        </span>
      </div>
      <div className="flex shrink-0 items-center gap-1.5">
        {r.state !== 'done' ? (
          <>
            {isDue ? (
              <>
                <Button kind="primary" icon={<Check size={14} />} busy={done.isPending} onClick={() => done.mutate(r.id)}>
                  Done
                </Button>
                <Button busy={snooze.isPending} onClick={() => snooze.mutate({ id: r.id, choice: 'hour' })}>
                  1 hour
                </Button>
                <Button onClick={() => snooze.mutate({ id: r.id, choice: 'tomorrow' })}>Tomorrow</Button>
              </>
            ) : null}
            {!compact && onEdit ? (
              <button type="button" className="row-action" onClick={onEdit} aria-label={`Edit ${r.text}`} title="Edit">
                <Pencil size={14} />
              </button>
            ) : null}
          </>
        ) : null}
        {!compact ? (
          confirming ? (
            <span className="flex items-center gap-1.5">
              <Button onClick={() => setConfirming(false)}>Keep</Button>
              <Button kind="primary" className="bg-negative" busy={remove.isPending} onClick={() => remove.mutate(r.id)}>
                Delete
              </Button>
            </span>
          ) : (
            <button type="button" className="row-action hover:text-negative" onClick={() => setConfirming(true)} aria-label={`Delete ${r.text}`} title="Delete">
              <Trash2 size={14} />
            </button>
          )
        ) : null}
      </div>
    </li>
  );
}

function DeliveryCard() {
  const wa = useQuery({ queryKey: ['whatsapp', 'status'], queryFn: () => api<WhatsAppStatus>('/whatsapp/status') });
  const [permission, setPermission] = useState(typeof Notification === 'undefined' ? 'unsupported' : Notification.permission);
  const w = wa.data;
  return (
    <aside className="card flex flex-col gap-4 p-5 text-[13px]">
      <h2 className="text-[15px] font-medium">Where reminders reach you</h2>
      <div className="flex gap-2.5">
        <BellRing size={15} className="mt-0.5 shrink-0 text-accent" aria-hidden />
        <div className="flex flex-col gap-1.5">
          <span>In FinAI: a pop-up and a banner on the Overview while FinAI is open.</span>
          {permission === 'default' ? (
            <Button
              className="self-start"
              onClick={async () => {
                const p = await Notification.requestPermission();
                setPermission(p);
                if (p === 'granted') toast.success('Pop-ups are on. They show even when FinAI is in another tab.');
              }}
            >
              Also show in Windows notifications
            </Button>
          ) : permission === 'granted' ? (
            <span className="text-ink-3">Windows notifications are on, so you see them from another tab too.</span>
          ) : permission === 'denied' ? (
            <span className="text-ink-3">Windows notifications are blocked for this site in the browser settings.</span>
          ) : null}
        </div>
      </div>
      <div className="flex gap-2.5">
        <MessageCircle size={15} className="mt-0.5 shrink-0 text-accent" aria-hidden />
        <div className="flex flex-col gap-1.5">
          {!w ? (
            <Skeleton className="h-10" />
          ) : !w.configured ? (
            <span className="text-ink-3">WhatsApp is not set up on this server.</span>
          ) : !w.linked ? (
            <span>
              On WhatsApp, once you link your number in{' '}
              <Link to="/settings" className="text-accent underline-offset-2 hover:underline">
                Settings
              </Link>
              .
            </span>
          ) : (
            <>
              <span>On WhatsApp to {w.number}, with Done and Snooze buttons.</span>
              {!w.template ? (
                <span className="text-ink-3">
                  WhatsApp only lets FinAI message you within 24 hours of your last message to it.
                  {w.window_open ? ' That window is open now.' : ' Send FinAI any message on WhatsApp to open it again.'} Reminders always show here.
                </span>
              ) : null}
            </>
          )}
        </div>
      </div>
      <p className="text-ink-3">FinAI sends reminders while it is running on this computer. If it was off, they show as soon as it starts.</p>
    </aside>
  );
}

function localParts(iso: string | null) {
  if (!iso) return { date: todayIso(), time: '09:00' };
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return { date: `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`, time: `${pad(d.getHours())}:${pad(d.getMinutes())}` };
}

function ReminderDialog({ reminder, onClose }: { reminder: Reminder | 'new' | null; onClose: () => void }) {
  const existing = reminder && reminder !== 'new' ? reminder : null;
  return (
    <Dialog open={reminder !== null} onOpenChange={(o) => !o && onClose()} title={existing ? 'Edit reminder' : 'New reminder'} width={480}>
      {reminder !== null ? <ReminderForm key={existing?.id ?? 'new'} existing={existing} onDone={onClose} /> : null}
    </Dialog>
  );
}

function ReminderForm({ existing, onDone }: { existing: Reminder | null; onDone: () => void }) {
  const queryClient = useQueryClient();
  const start = localParts(existing?.due_at ?? null);
  const [text, setText] = useState(existing?.text ?? '');
  const [date, setDate] = useState(start.date);
  const [time, setTime] = useState(start.time);
  const [repeat, setRepeat] = useState<Repeat>(existing?.repeat ?? 'none');
  const [amount, setAmount] = useState(existing?.amount ? String(Number(existing.amount)) : '');

  const clean = amount.replace(/,/g, '').trim();
  const validAmount = !clean || (/^\d+(\.\d{1,2})?$/.test(clean) && Number(clean) > 0);
  const dueAt = date && time ? new Date(`${date}T${time}`) : null;
  const [openedAt] = useState(() => Date.now()); // when the form opened: good enough to catch a time already gone
  const past = repeat === 'none' && dueAt != null && dueAt.getTime() < openedAt - 60_000;

  const save = useMutation({
    mutationFn: () => {
      const body = { text: text.trim(), due_at: dueAt!.toISOString(), repeat, amount: clean || null };
      return existing ? patch<Reminder>(`/reminders/${existing.id}`, body) : post<Reminder>('/reminders', body);
    },
    onSuccess: (r) => {
      void queryClient.invalidateQueries({ queryKey: ['reminders'] });
      toast.success(existing ? 'Reminder updated' : `I will remind you ${r.when_text}`);
      onDone();
    },
  });

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <Field label="Remind me to">
        <input className="input" value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Pay the K-Electric bill" maxLength={200} autoFocus />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Date" error={past ? 'That time has passed' : null}>
          <input className="input num" type="date" value={date} min={repeat === 'none' ? todayIso() : undefined} onChange={(e) => setDate(e.target.value)} />
        </Field>
        <Field label="Time">
          <input className="input num" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Repeat">
          <Select label="Repeat" value={repeat} onChange={(v) => v && setRepeat(v as Repeat)} options={REPEAT_OPTIONS} />
        </Field>
        <Field label="Amount (Rs, optional)" error={validAmount ? null : 'Enter an amount like 1250'}>
          <input className="input num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="0" />
        </Field>
      </div>
      {save.error ? <Notice tone="negative">{(save.error as ApiError).message}</Notice> : null}
      <div className="flex justify-end gap-2 pt-1">
        <Button onClick={onDone}>Cancel</Button>
        <Button kind="primary" type="submit" busy={save.isPending} disabled={!text.trim() || !dueAt || past || !validAmount}>
          {existing ? 'Save changes' : 'Set reminder'}
        </Button>
      </div>
    </form>
  );
}
