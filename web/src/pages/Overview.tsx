import NumberFlow from '@number-flow/react';
import { ArrowRight, FileText, MessageSquareText, PenLine } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link, useNavigate } from 'react-router';

import { CategoryBars, MonthlyBars, PaceChart } from '@/components/Charts';
import { MonthSwitcher, useWorkspace } from '@/components/Shell';
import { TxnTable } from '@/components/TxnTable';
import { Button, cx, PageHeader, Skeleton } from '@/components/ui';
import { monthLabel, monthRange, pctChange, shiftMonth, thisMonth } from '@/lib/format';
import { useDaily, useMonths, useMonthSummary, useTransactions } from '@/lib/queries';

let introPlayed = false;

export default function Overview() {
  const { month, openAdd } = useWorkspace();
  const navigate = useNavigate();
  const summary = useMonthSummary(month);
  const daily = useDaily(month);
  const months = useMonths(6);
  const range = monthRange(month);
  const latest = useTransactions({ start: range.start, end: range.end, limit: 8 });

  const intro = !introPlayed;
  introPlayed = true;

  const s = summary.data;
  const prevName = monthLabel(shiftMonth(month, -1), 'long').replace(/ \d+$/, '');
  const empty = months.data?.length === 0;

  const now = thisMonth();
  const isCurrent = now.year === month.year && now.month === month.month;
  const daysElapsed = isCurrent ? new Date().getDate() : range.days;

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
        <Stat i={3} intro={intro} label="Daily average" value={daysElapsed ? spent / daysElapsed : 0} loading={!s}>
          Over {daysElapsed} {daysElapsed === 1 ? 'day' : 'days'}
        </Stat>
      </section>

      <section className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        <Panel i={4} intro={intro} title="Spending pace" subtitle={`Running total, compared with ${prevName}`} className="xl:col-span-2">
          {daily.data ? <PaceChart month={month} daily={daily.data} /> : <Skeleton className="h-[300px]" />}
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

      <section className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        <Panel
          i={6}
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
        <Panel i={7} intro={intro} title="Last six months">
          {months.data ? <MonthlyBars months={months.data} /> : <Skeleton className="h-[260px]" />}
        </Panel>
      </section>
    </div>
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
