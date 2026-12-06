import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, RotateCcw, X } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';

import { Button, PageHeader, Skeleton } from '@/components/ui';
import { cx } from '@/lib/cx';
import { useIntro } from '@/lib/hooks';
import { ApiError, patch } from '@/lib/api';
import { daysUntil, dueLabel, money, shortDate } from '@/lib/format';
import { useRecurring } from '@/lib/queries';
import type { RecurringBill } from '@/lib/types';

const EVERY: Record<RecurringBill['interval'], string> = { weekly: 'Every week', monthly: 'Every month', yearly: 'Every year' };

export default function Bills() {
  const recurring = useRecurring();
  const [showDismissed, setShowDismissed] = useState(false);
  const intro = useIntro('bills');

  const all = recurring.data ?? [];
  const active = all.filter((b) => b.status !== 'dismissed');
  const bills = active.filter((b) => b.direction === 'debit').sort((a, b) => a.next_due.localeCompare(b.next_due));
  const income = active.filter((b) => b.direction === 'credit');
  const dismissed = all.filter((b) => b.status === 'dismissed');

  const monthly = bills.reduce((s, b) => s + Number(b.monthly_amount), 0);
  const nextWeek = bills.filter((b) => daysUntil(b.next_due) <= 7);
  const nextWeekTotal = nextWeek.reduce((s, b) => s + Number(b.expected_amount), 0);
  const changed = bills.filter((b) => b.price_changed_on);

  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader
        title="Bills and subscriptions"
        description="Payments that repeat, found from your history. Confirm the ones that are right and dismiss the rest."
      />

      <section className="grid grid-cols-1 gap-3 md:grid-cols-3" aria-label="Bills in numbers">
        <Figure label="Every month" loading={!recurring.data} value={money(monthly)}>
          Across {bills.length} {bills.length === 1 ? 'payment' : 'payments'}, weekly and yearly ones spread over the month
        </Figure>
        <Figure label="Due in the next 7 days" loading={!recurring.data} value={money(nextWeekTotal)}>
          {nextWeek.length ? nextWeek.map((b) => b.label).slice(0, 3).join(', ') + (nextWeek.length > 3 ? ` and ${nextWeek.length - 3} more` : '') : 'Nothing due this week'}
        </Figure>
        <Figure label="Price changes" loading={!recurring.data} value={String(changed.length)}>
          {changed.length ? changed.map((b) => b.label).join(', ') : 'Every bill is charging what it did before'}
        </Figure>
      </section>

      <section className="card flex flex-col" aria-label="Upcoming payments">
        <div className="flex items-baseline justify-between px-5 pt-4 pb-3">
          <h2 className="text-[15px] font-medium">Upcoming</h2>
          <span className="text-[13px] text-ink-3">Soonest first</span>
        </div>
        {!recurring.data ? (
          <div className="flex flex-col gap-2 px-5 pb-5">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : bills.length ? (
          <BillTable rows={bills} intro={intro} />
        ) : (
          <p className="px-5 pt-2 pb-8 text-[13px] text-ink-3">
            No repeating payments yet. FinAI needs about three payments to the same place to spot a monthly bill.
          </p>
        )}
      </section>

      {income.length ? (
        <section className="card flex flex-col" aria-label="Regular income">
          <div className="px-5 pt-4 pb-3">
            <h2 className="text-[15px] font-medium">Money that comes in regularly</h2>
          </div>
          <BillTable rows={income} intro={false} />
        </section>
      ) : null}

      {dismissed.length ? (
        <section className="flex flex-col gap-2">
          <button
            type="button"
            className="self-start text-[13px] text-ink-2 transition-colors duration-150 hover:text-ink"
            onClick={() => setShowDismissed((s) => !s)}
            aria-expanded={showDismissed}
          >
            {showDismissed ? 'Hide' : 'Show'} {dismissed.length} dismissed
          </button>
          {showDismissed ? (
            <div className="card">
              <BillTable rows={dismissed} intro={false} />
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

function Figure({ label, value, loading, children }: { label: string; value: string; loading: boolean; children: React.ReactNode }) {
  return (
    <div className="card flex flex-col gap-2 p-5">
      <span className="text-[13px] text-ink-2">{label}</span>
      {loading ? <Skeleton className="h-8 w-32" /> : <span className="num text-[26px] leading-8 font-medium">{value}</span>}
      <span className="truncate text-[13px] text-ink-3">{children}</span>
    </div>
  );
}

function BillTable({ rows, intro }: { rows: RecurringBill[]; intro: boolean }) {
  return (
    <table className="ledger w-full table-fixed border-collapse text-[14px]">
      <thead>
        <tr className="text-left text-[12px] text-ink-3">
          <th className="w-[150px] py-2 pl-5 font-normal">Next</th>
          <th className="py-2 pl-4 font-normal">Payment</th>
          <th className="w-[170px] py-2 font-normal">Last paid</th>
          <th className="w-[150px] py-2 text-right font-normal">Amount</th>
          <th className="w-[150px] py-2 pr-5 text-right font-normal">
            <span className="sr-only">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((b, i) => (
          <BillRow key={b.id} bill={b} i={i} intro={intro} />
        ))}
      </tbody>
    </table>
  );
}

function BillRow({ bill: b, i, intro }: { bill: RecurringBill; i: number; intro: boolean }) {
  const queryClient = useQueryClient();
  const late = daysUntil(b.next_due) < 0;
  const soon = !late && daysUntil(b.next_due) <= 3;
  const setStatus = useMutation({
    mutationFn: (status: RecurringBill['status']) => patch<RecurringBill>(`/recurring/${b.id}`, { status }),
    onSuccess: (r) => {
      queryClient.setQueryData<RecurringBill[]>(['recurring'], (old) => old?.map((x) => (x.id === r.id ? r : x)));
      toast.success(
        r.status === 'confirmed' ? `${r.label} confirmed` : r.status === 'dismissed' ? `${r.label} dismissed` : `${r.label} restored`,
        r.status === 'dismissed' ? { description: 'It stays out of your bills until you restore it.' } : undefined,
      );
    },
    onError: (e) => toast.error((e as ApiError).message),
  });

  return (
    <tr
      className={cx('border-t border-line', intro && 'animate-[rise_420ms_var(--ease-out)_both]')}
      style={intro ? { animationDelay: `${Math.min(i, 8) * 35}ms` } : undefined}
    >
      <td className="py-3 pl-5">
        <div className="flex flex-col">
          <span className="num text-[13px]">{shortDate(b.next_due)}</span>
          <span className={cx('text-[12px]', late ? 'text-warning' : soon ? 'text-ink-2' : 'text-ink-3')}>
            {b.status === 'dismissed' ? 'Dismissed' : dueLabel(b.next_due)}
          </span>
        </div>
      </td>
      <td className="py-3 pl-4">
        <div className="flex min-w-0 flex-col">
          <span className="flex items-center gap-2">
            <span className="truncate">{b.label}</span>
            {b.status === 'suggested' ? (
              <span className="shrink-0 rounded-md bg-raised px-1.5 py-0.5 text-[11px] text-ink-2">Suggested</span>
            ) : null}
            {b.price_changed_on && b.previous_amount ? (
              <span
                className="shrink-0 rounded-md bg-warning-soft px-1.5 py-0.5 text-[11px] text-warning"
                title={`Changed on ${shortDate(b.price_changed_on)}`}
              >
                {Number(b.expected_amount) > Number(b.previous_amount) ? 'Price up' : 'Price down'} from {money(b.previous_amount)}
              </span>
            ) : null}
          </span>
          <span className="truncate text-[12px] text-ink-3">
            {EVERY[b.interval]}
            {b.category_name ? `, ${b.category_name}` : ''}
            {` · ${b.occurrences} payments`}
          </span>
        </div>
      </td>
      <td className="num py-3 text-[13px] text-ink-2">
        {shortDate(b.last_date)}, {money(b.last_amount)}
      </td>
      <td className="num py-3 text-right">
        {b.amount_varies ? <span className="text-[12px] text-ink-3">about </span> : null}
        {money(b.expected_amount)}
      </td>
      <td className="py-3 pr-5">
        <div className="flex justify-end gap-1">
          {b.status === 'dismissed' ? (
            <Button kind="ghost" className="h-8 px-2.5 text-[13px]" busy={setStatus.isPending} onClick={() => setStatus.mutate('suggested')}>
              <RotateCcw size={14} /> Restore
            </Button>
          ) : (
            <>
              {b.status === 'suggested' ? (
                <Button
                  kind="ghost"
                  className="h-8 px-2.5 text-[13px]"
                  busy={setStatus.isPending && setStatus.variables === 'confirmed'}
                  onClick={() => setStatus.mutate('confirmed')}
                  aria-label={`Confirm ${b.label}`}
                >
                  <Check size={14} /> Confirm
                </Button>
              ) : (
                <span className="flex h-8 items-center gap-1 px-2.5 text-[13px] text-accent">
                  <Check size={14} /> Confirmed
                </span>
              )}
              <Button
                kind="ghost"
                className="h-8 w-8 px-0 text-ink-3 hover:text-ink"
                busy={setStatus.isPending && setStatus.variables === 'dismissed'}
                onClick={() => setStatus.mutate('dismissed')}
                aria-label={`Dismiss ${b.label}`}
                title="Not a bill"
              >
                <X size={14} />
              </Button>
            </>
          )}
        </div>
      </td>
    </tr>
  );
}
