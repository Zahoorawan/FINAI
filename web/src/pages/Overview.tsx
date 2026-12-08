import NumberFlow from '@number-flow/react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowRight, BellRing, Check, ChevronDown, FileText, Lightbulb, MessageSquareText, PenLine, X } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';
import { toast } from 'sonner';

import { CategoryBars, MonthlyBars, PaceChart } from '@/components/Charts';
import { MonthSwitcher } from '@/components/Shell';
import { useWorkspace } from '@/lib/workspace';
import { TxnTable } from '@/components/TxnTable';
import { Button, PageHeader, Skeleton } from '@/components/ui';
import { cx } from '@/lib/cx';
import { reminderLabel, useReminderActions } from '@/lib/reminders';
import { useIntro, useToday } from '@/lib/hooks';
import { ApiError, post } from '@/lib/api';
import { daysUntil, dueLabel, money, monthLabel, monthRange, pctChange, shiftMonth, shortDate, thisMonth } from '@/lib/format';
import { useAnomalies, useBudgetStatus, useDaily, useForecast, useMonths, useMonthSummary, useNudges, usePatterns, usePersonality, useRecurring, useReminders, useTransactions, useWeekly } from '@/lib/queries';
import type { Anomaly, Habit, Insight } from '@/lib/types';

export default function Overview() {
  const { month, openAdd } = useWorkspace();
  const navigate = useNavigate();
  const summary = useMonthSummary(month);
  const daily = useDaily(month);
  const forecast = useForecast(month);
  const months = useMonths(6);
  const range = monthRange(month);
  const latest = useTransactions({ start: range.start, end: range.end, limit: 8 });

  const intro = useIntro('overview');

  const s = summary.data;
  const prevName = monthLabel(shiftMonth(month, -1), 'long').replace(/ \d+$/, '');
  const empty = months.data?.length === 0;

  const today = useToday();
  const now = thisMonth();
  const isCurrent = now.year === month.year && now.month === month.month;
  const daysElapsed = isCurrent ? today.getDate() : range.days;

  const spent = Number(s?.spent ?? 0);
  const income = Number(s?.income ?? 0);
  const kept = income - spent;
  // In the current month, compare with the same days of last month, not all of it.
  const prevStart = monthRange(shiftMonth(month, -1)).start.slice(0, 8);
  const prevToDate =
    isCurrent && daily.data
      ? Object.entries(daily.data)
          .filter(([d]) => d.startsWith(prevStart) && Number(d.slice(8)) <= daysElapsed)
          .reduce((sum, [, v]) => sum + Number(v), 0)
      : Number(s?.spent_previous ?? 0);
  const change = s && (!isCurrent || daily.data) ? pctChange(spent, prevToDate) : null;

  if (empty) return <Welcome onAdd={openAdd} />;

  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader
        title="Overview"
        description={isCurrent ? `${monthLabel(month)}, day ${daysElapsed} of ${range.days}` : monthLabel(month)}
        actions={<MonthSwitcher />}
      />

      {isCurrent ? <BudgetsAtRisk /> : null}
      {isCurrent ? <DueReminders /> : null}
      {isCurrent ? <Nudges /> : null}

      <section className="grid grid-cols-2 gap-3 xl:grid-cols-4" aria-label="This month in numbers">
        <Stat i={0} intro={intro} label="Spent" value={spent} loading={!s}>
          {change === null ? 'No earlier month to compare' : `${Math.abs(change)}% ${change > 0 ? 'more' : 'less'} than ${isCurrent ? `${prevName} by day ${daysElapsed}` : prevName}`}
        </Stat>
        <Stat i={1} intro={intro} label="Money in" value={income} loading={!s}>
          {income ? 'Salary and transfers received' : 'Nothing received yet'}
        </Stat>
        <Stat i={2} intro={intro} label="Kept" value={kept} loading={!s} tone={kept < 0 ? 'negative' : 'default'}>
          {income > 0 ? `${Math.round((kept / income) * 100)}% of what came in` : 'Add income to see this'}
        </Stat>
        {isCurrent ? (
          <Stat i={3} intro={intro} label="Projected month-end" value={forecast.data?.projected_total ?? 0} loading={!forecast.data}>
            {forecast.data ? `Likely ${money(forecast.data.low)} to ${money(forecast.data.high)}` : null}
          </Stat>
        ) : (
          <Stat i={3} intro={intro} label="Daily average" value={daysElapsed ? spent / daysElapsed : 0} loading={!s}>
            Over {daysElapsed} {daysElapsed === 1 ? 'day' : 'days'}
          </Stat>
        )}
      </section>

      <section className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        <Panel
          i={4}
          intro={intro}
          title="Spending pace"
          subtitle={isCurrent ? `Running total and where it is heading, compared with ${prevName}` : `Running total, compared with ${prevName}`}
          className="xl:col-span-2"
        >
          {daily.data ? (
            <PaceChart month={month} daily={daily.data} forecast={isCurrent ? forecast.data : undefined} />
          ) : (
            <Skeleton className="h-[300px]" />
          )}
        </Panel>
        <Panel
          i={5}
          intro={intro}
          title="Where it went"
          subtitle={isCurrent ? `Change against all of ${prevName}` : `Change against ${prevName}`}
          action={
            <Link to="/transactions" className="text-[13px] text-ink-2 hover:text-ink">
              All
            </Link>
          }
        >
          {s ? (
            s.categories.length ? (
              <CategoryBars rows={s.categories} previousName={prevName} />
            ) : (
              <p className="text-[13px] text-ink-3">No spending in {monthLabel(month)}.</p>
            )
          ) : (
            <Skeleton className="h-[260px]" />
          )}
        </Panel>
      </section>

      <MoneyPersonality i={6} intro={intro} />

      <section className="grid grid-cols-1 gap-3 xl:grid-cols-3" aria-label="Coaching">
        <YourWeek i={6} intro={intro} />
        <SpendingPatterns i={6} intro={intro} />
      </section>

      <section className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        <UnusualActivity i={6} intro={intro} />
        <ComingUp i={7} intro={intro} />
      </section>

      <section className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        <Panel
          i={8}
          intro={intro}
          title="Latest in the month"
          className="xl:col-span-2"
          flush
          action={
            <Button kind="ghost" className="h-8 px-2.5 text-[13px]" onClick={() => navigate('/transactions')}>
              View all <ArrowRight size={14} />
            </Button>
          }
        >
          <TxnTable rows={latest.data} loading={latest.isLoading} compact />
        </Panel>
        <Panel i={9} intro={intro} title="Last six months">
          {months.data ? <MonthlyBars months={months.data} /> : <Skeleton className="h-[260px]" />}
        </Panel>
      </section>
    </div>
  );
}

function BudgetsAtRisk() {
  const status = useBudgetStatus();
  const risky = (status.data ?? []).filter((b) => b.state === 'likely_over' || b.state === 'over');
  if (!risky.length) return null;
  const first = risky[0];
  return (
    <Link
      to="/budgets"
      className="group flex items-center gap-3 rounded-xl bg-warning-soft px-4 py-3 text-[14px] text-ink transition-colors duration-150 hover:bg-[rgb(154_103_0/0.14)]"
    >
      <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-warning" />
      <span className="flex-1">
        {risky.length === 1 ? (
          <>
            {first.category_name} is {first.state === 'over' ? 'over' : 'likely to go over'} its <span className="num">{money(first.monthly_limit)}</span>{' '}
            budget{first.state === 'over' ? '' : <>, heading for <span className="num">{money(first.projected)}</span></>}.
          </>
        ) : (
          <>
            {risky.length} budgets at risk: {risky.map((b) => b.category_name).join(', ')}.
          </>
        )}
      </span>
      <span className="flex items-center gap-1 text-[13px] text-ink-2 group-hover:text-ink">
        Budgets <ArrowRight size={14} />
      </span>
    </Link>
  );
}

/** Nudges for right now: salary just arrived, a costly weekend ahead, bills bunching up. Budget nudges are on the banner above. */
function DueReminders() {
  const reminders = useReminders();
  const { done, snooze } = useReminderActions();
  const due = (reminders.data ?? []).filter((r) => r.state === 'due');
  if (!due.length) return null;
  return (
    <ul className="flex flex-col gap-2" aria-label="Reminders due">
      {due.slice(0, 4).map((r) => (
        <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-warning/12 px-4 py-2.5 text-[14px] text-ink">
          <BellRing size={15} className="shrink-0 text-warning" aria-hidden />
          <span className="min-w-0 flex-1">
            <span className="font-medium">Reminder:</span> {reminderLabel(r)}
            <span className="text-ink-3"> · {r.when_text}</span>
          </span>
          <span className="flex gap-1.5">
            <Button kind="primary" icon={<Check size={14} />} onClick={() => done.mutate(r.id)}>
              Done
            </Button>
            <Button onClick={() => snooze.mutate({ id: r.id, choice: 'hour' })}>1 hour</Button>
          </span>
        </li>
      ))}
      {due.length > 4 ? (
        <li className="px-1 text-[13px]">
          <Link to="/reminders" className="text-accent hover:underline">
            {due.length - 4} more due
          </Link>
        </li>
      ) : null}
    </ul>
  );
}

function Nudges() {
  const nudges = useNudges();
  const rows = (nudges.data ?? []).filter((n) => n.kind !== 'budget');
  if (!rows.length) return null;
  return (
    <ul className="flex flex-col gap-2" aria-label="Nudges">
      {rows.map((n) => (
        <li key={n.key} className="flex items-center gap-3 rounded-xl bg-accent-soft px-4 py-3 text-[14px] text-ink">
          <Lightbulb size={15} className="shrink-0 text-accent" aria-hidden />
          <span className="flex-1">{n.text}</span>
        </li>
      ))}
    </ul>
  );
}

const TONE: Record<Insight['tone'], { dot: string; label: string }> = {
  watch: { dot: 'bg-warning', label: 'extra a month' },
  good: { dot: 'bg-accent', label: 'less a month' },
  info: { dot: 'bg-ink-3', label: '' },
};

function YourWeek({ i, intro }: { i: number; intro: boolean }) {
  const weekly = useWeekly();
  const w = weekly.data;
  return (
    <Panel i={i} intro={intro} title="Your week" subtitle={w ? `${shortDate(w.start)} to ${shortDate(w.end)}` : 'Last Monday to Sunday'}>
      {weekly.isLoading ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-10" />
          <Skeleton className="h-8" />
          <Skeleton className="h-8" />
        </div>
      ) : w ? (
        <ul className="flex flex-col gap-3 text-[14px]">
          {w.lines.map((line) => {
            const [, label, rest] = /^(Win|Watch):\s*(.*)$/.exec(line) ?? [null, null, line];
            return (
              <li key={line} className="flex gap-2.5">
                <span aria-hidden className={cx('mt-[7px] size-1.5 shrink-0 rounded-full', label === 'Win' ? 'bg-accent' : label === 'Watch' ? 'bg-warning' : 'bg-ink-2')} />
                <span>
                  {label ? <span className="font-medium">{label}: </span> : null}
                  {rest ? rest.charAt(0).toUpperCase() + rest.slice(1) : null}
                </span>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="text-[13px] text-ink-3">Your first weekly summary appears after a week of transactions.</p>
      )}
    </Panel>
  );
}

/** A habit number in the unit people read it in: a share as a percent, a comparison as "2.1x". */
function habitValue(h: Pick<Habit, 'feature'>, v: number) {
  if (h.feature === 'weekend_lift' || h.feature === 'payday_lift') return `${Math.exp(v).toFixed(1)}x`;
  return `${Math.round(v * 100)}%`;
}

function MoneyPersonality({ i, intro }: { i: number; intro: boolean }) {
  const personality = usePersonality();
  const [details, setDetails] = useState(false);
  const p = personality.data;
  const m = p?.model;
  return (
    <Panel
      i={i}
      intro={intro}
      title="Your money personality"
      subtitle="The spending type your last six months are closest to, worked out on the FinAI server"
      action={
        p?.available ? (
          <button
            type="button"
            onClick={() => setDetails((d) => !d)}
            aria-expanded={details}
            className="inline-flex h-7 shrink-0 items-center gap-1 rounded-md px-2 text-[13px] text-ink-2 hover:bg-raised hover:text-ink"
          >
            {details ? 'Hide details' : 'How it works'}
            <ChevronDown size={14} className={cx('transition-transform duration-150', details && 'rotate-180')} />
          </button>
        ) : null
      }
    >
      {!p ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
      ) : !p.available || !p.type ? (
        <p className="text-[13px] text-ink-3">{p.note}</p>
      ) : (
        <div className="flex flex-col gap-5">
          <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
            <div className="flex flex-col gap-3">
              <div className="flex flex-col gap-1">
                <span className="text-[24px] leading-8 font-medium">{p.type.name}</span>
                <span className="text-[14px] text-ink-2">{p.type.summary}</span>
                {p.also_close ? (
                  <span className="text-[13px] text-ink-3">
                    Also close to <span className="text-ink-2">{p.also_close.name}</span>: your habits sit between the two.
                  </span>
                ) : null}
              </div>
              <div className="flex gap-2.5 rounded-lg bg-raised px-3.5 py-3 text-[13px]">
                <Lightbulb size={15} className="mt-0.5 shrink-0 text-accent" aria-hidden />
                <span>{p.type.tip}</span>
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-[12px] text-ink-3">Why this type</span>
              {p.reasons.length ? (
                <ul className="flex flex-col gap-2.5 text-[14px]">
                  {p.reasons.map((r) => (
                    <li key={r.feature} className="flex gap-2.5">
                      <span aria-hidden className="mt-[7px] size-1.5 shrink-0 rounded-full bg-accent" />
                      <span>{r.text}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[13px] text-ink-2">Your habits are close to the centre of this type without one standing out.</p>
              )}
            </div>
          </div>
          {details ? (
            <div className="flex flex-col gap-3 border-t border-line pt-4">
              <table className="w-full text-[13px]">
                <thead>
                  <tr className="text-left text-[12px] text-ink-3">
                    <th className="py-1 font-normal">Habit</th>
                    <th className="w-[90px] py-1 text-right font-normal">You</th>
                    <th className="w-[90px] py-1 text-right font-normal">Typical</th>
                  </tr>
                </thead>
                <tbody>
                  {p.habits.map((h) => (
                    <tr key={h.feature} className="border-t border-line">
                      <td className="py-1.5">{h.label}</td>
                      <td className="num py-1.5 text-right">{habitValue(h, h.you)}</td>
                      <td className="num py-1.5 text-right text-ink-3">{habitValue(h, h.typical)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-[12px] leading-5 text-ink-3">
                FinAI groups spending habits with k-means clustering, learned from {m?.users?.toLocaleString() ?? 'many'} synthetic
                Pakistani ledgers, into {p.types.length} types: {p.types.map((t) => t.name).join(', ')}. Your habit numbers are matched to
                the nearest type on the FinAI server, without any outside AI service.
                {m?.stability_ari != null ? ` Retrained on other data, the types come back with an agreement of ${m.stability_ari.toFixed(2)} (adjusted Rand index).` : ''}
              </p>
            </div>
          ) : null}
        </div>
      )}
    </Panel>
  );
}

function SpendingPatterns({ i, intro }: { i: number; intro: boolean }) {
  const patterns = usePatterns();
  const p = patterns.data;
  return (
    <Panel
      i={i}
      intro={intro}
      title="Your spending patterns"
      subtitle="Habits FinAI found in your everyday spending, compared with your own normal"
      className="xl:col-span-2"
      flush
    >
      {!p ? (
        <div className="flex flex-col gap-2 px-5 pb-4">
          <Skeleton className="h-11" />
          <Skeleton className="h-11" />
        </div>
      ) : p.patterns.length ? (
        <ul className="flex flex-col">
          {p.patterns.slice(0, 6).map((x) => (
            <li key={`${x.kind}:${x.category ?? ''}`} className="flex items-center gap-4 border-t border-line px-5 py-2.5">
              <span aria-hidden className={cx('size-1.5 shrink-0 rounded-full', TONE[x.tone].dot)} />
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="text-[14px]">{x.title}</span>
                <span className="text-[12px] text-ink-3">{x.detail}</span>
              </div>
              {x.tone !== 'info' ? (
                <span className="flex shrink-0 flex-col items-end">
                  <span className={cx('num text-[14px]', x.tone === 'watch' ? 'text-warning' : 'text-accent')}>{money(Math.abs(x.monthly_effect))}</span>
                  <span className="text-[11px] text-ink-3">{TONE[x.tone].label}</span>
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-5 pb-5 text-[13px] text-ink-3">
          {p.note ?? 'No strong habits stand out: your spending is steady across paydays, weekends and categories.'}
        </p>
      )}
    </Panel>
  );
}

function UnusualActivity({ i, intro }: { i: number; intro: boolean }) {
  const anomalies = useAnomalies();
  const rows = anomalies.data ?? [];
  return (
    <Panel
      i={i}
      intro={intro}
      title="Unusual activity"
      subtitle={rows.length ? 'Payments that do not fit your usual pattern. Dismiss the ones you recognise.' : undefined}
      className="xl:col-span-2"
      flush
    >
      {!anomalies.data ? (
        <div className="flex flex-col gap-2 px-5 pb-4">
          <Skeleton className="h-11" />
          <Skeleton className="h-11" />
        </div>
      ) : rows.length ? (
        <ul className="flex flex-col">
          {rows.slice(0, 5).map((a) => (
            <AnomalyRow key={a.id} anomaly={a} />
          ))}
          {rows.length > 5 ? <li className="border-t border-line px-5 py-2.5 text-[13px] text-ink-3">{rows.length - 5} more older ones</li> : null}
        </ul>
      ) : (
        <p className="px-5 pb-5 text-[13px] text-ink-3">Nothing unusual. FinAI checks for double charges, new places at odd hours and amounts far above your normal.</p>
      )}
    </Panel>
  );
}

function AnomalyRow({ anomaly: a }: { anomaly: Anomaly }) {
  const queryClient = useQueryClient();
  const t = a.transaction;
  const dismiss = useMutation({
    mutationFn: () => post<Anomaly>(`/anomalies/${a.id}/dismiss`),
    onSuccess: () => {
      queryClient.setQueryData<Anomaly[]>(['anomalies'], (old) => old?.filter((x) => x.id !== a.id));
      void queryClient.invalidateQueries({ queryKey: ['transactions'] });
      toast.success('Dismissed', { description: `${t.merchant ?? t.merchant_raw ?? 'This payment'} will not be flagged again.` });
    },
    onError: (e) => toast.error((e as ApiError).message),
  });
  return (
    <li className="flex items-center gap-4 border-t border-line px-5 py-2.5">
      <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-warning" />
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-[14px]">{t.merchant ?? t.merchant_raw ?? t.note ?? t.category_name}</span>
        <span className="truncate text-[12px] text-ink-3">
          {shortDate(t.txn_date)}
          {t.txn_time ? `, ${t.txn_time.slice(0, 5)}` : ''} · {a.detail}
        </span>
      </div>
      <span className="num shrink-0 text-[14px]">{money(t.amount, { exact: true })}</span>
      <Button
        kind="ghost"
        className="h-8 w-8 shrink-0 px-0 text-ink-3 hover:text-ink"
        busy={dismiss.isPending}
        onClick={() => dismiss.mutate()}
        aria-label={`Dismiss alert for ${t.merchant ?? 'this payment'}`}
        title="I recognise this"
      >
        {dismiss.isPending ? null : <X size={14} />}
      </Button>
    </li>
  );
}

function ComingUp({ i, intro }: { i: number; intro: boolean }) {
  const recurring = useRecurring();
  const due = (recurring.data ?? [])
    .filter((b) => b.status !== 'dismissed' && b.direction === 'debit' && daysUntil(b.next_due) <= 14)
    .sort((a, b) => a.next_due.localeCompare(b.next_due));
  return (
    <Panel
      i={i}
      intro={intro}
      title="Bills in the next two weeks"
      flush
      action={
        <Link to="/recurring" className="text-[13px] text-ink-2 hover:text-ink">
          All
        </Link>
      }
    >
      {!recurring.data ? (
        <div className="flex flex-col gap-2 px-5 pb-4">
          <Skeleton className="h-9" />
          <Skeleton className="h-9" />
        </div>
      ) : due.length ? (
        <ul className="flex flex-col">
          {due.slice(0, 6).map((b) => (
            <li key={b.id} className="flex items-baseline justify-between gap-3 border-t border-line px-5 py-2.5">
              <span className="flex min-w-0 flex-col">
                <span className="truncate text-[14px]">{b.label}</span>
                <span className={cx('text-[12px]', daysUntil(b.next_due) < 0 ? 'text-warning' : 'text-ink-3')}>{dueLabel(b.next_due)}</span>
              </span>
              <span className="num shrink-0 text-[14px]">
                {b.amount_varies ? <span className="text-[12px] text-ink-3">about </span> : null}
                {money(b.expected_amount)}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="px-5 pb-5 text-[13px] text-ink-3">Nothing due in the next two weeks.</p>
      )}
    </Panel>
  );
}

function rise(intro: boolean, i: number) {
  return intro ? { className: 'animate-[rise_420ms_var(--ease-out)_both]', style: { animationDelay: `${Math.min(i, 7) * 45}ms` } } : { className: '', style: {} };
}

function Stat({ label, value, children, loading, tone = 'default', i, intro }: { label: string; value: number; children: ReactNode; loading: boolean; tone?: 'default' | 'negative'; i: number; intro: boolean }) {
  const r = rise(intro, i);
  return (
    <div className={cx('card flex flex-col gap-2 p-5', r.className)} style={r.style}>
      <span className="text-[13px] text-ink-2">{label}</span>
      {loading ? (
        <Skeleton className="h-8 w-32" />
      ) : (
        <span className={cx('num text-[26px] leading-8 font-medium', tone === 'negative' && 'text-negative')}>
          <span className="text-[18px] text-ink-3">Rs </span>
          <NumberFlow value={Math.round(value)} format={{ maximumFractionDigits: 0 }} locales="en-PK" />
        </span>
      )}
      <span className="text-[13px] text-ink-3">{children}</span>
    </div>
  );
}

function Panel({
  title,
  subtitle,
  action,
  children,
  className,
  flush,
  i,
  intro,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  flush?: boolean;
  i: number;
  intro: boolean;
}) {
  const r = rise(intro, i);
  return (
    <div className={cx('card flex flex-col', className, r.className)} style={r.style}>
      <div className="flex items-start justify-between gap-3 px-5 pt-4 pb-3">
        <div className="flex flex-col gap-0.5">
          <h2 className="text-[15px] font-medium">{title}</h2>
          {subtitle ? <p className="text-[13px] text-ink-3">{subtitle}</p> : null}
        </div>
        {action}
      </div>
      <div className={flush ? 'pb-1' : 'px-5 pb-5'}>{children}</div>
    </div>
  );
}

function Welcome({ onAdd }: { onAdd: (m: 'sms' | 'statement' | 'manual') => void }) {
  const ways = [
    { mode: 'sms' as const, icon: MessageSquareText, title: 'Paste SMS', body: 'Bank, JazzCash and Easypaisa alerts. OTPs and offers are skipped for you.' },
    { mode: 'statement' as const, icon: FileText, title: 'Upload a statement', body: 'PDF or CSV. Every row is checked against the running balance.' },
    { mode: 'manual' as const, icon: PenLine, title: 'Enter by hand', body: 'For cash and anything else. Notes like “ammi ko” are understood.' },
  ];
  return (
    <div className="mx-auto flex w-full max-w-[880px] flex-col gap-8 px-8 py-16">
      <div className="flex flex-col gap-2">
        <h1 className="text-[28px] leading-9 font-medium tracking-[-0.01em]">Start your ledger</h1>
        <p className="max-w-[560px] text-[15px] text-ink-2">
          Bring in a few weeks of transactions and FinAI sorts them into categories, shows where the month is heading and flags anything unusual.
        </p>
      </div>
      <div className="grid grid-cols-3 gap-3">
        {ways.map(({ mode, icon: Icon, title, body }) => (
          <button key={mode} type="button" onClick={() => onAdd(mode)} className="card row-hover flex flex-col items-start gap-3 p-5 text-left">
            <span className="flex size-9 items-center justify-center rounded-lg bg-accent-soft text-accent">
              <Icon size={18} />
            </span>
            <span className="text-[15px] font-medium">{title}</span>
            <span className="text-[13px] text-ink-2">{body}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
