import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, SlidersHorizontal, Trash2 } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { toast } from 'sonner';

import { Button, cx, Dialog, Field, PageHeader, Skeleton } from '@/components/ui';
import { ApiError, del, post } from '@/lib/api';
import { money, todayIso } from '@/lib/format';
import { useGoals, useSavings } from '@/lib/queries';
import type { Goal, Savings, WhatIf } from '@/lib/types';

let introPlayed = false;

export function monthYear(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
}

/** "3 months sooner", "2 weeks later", "the same time". */
export function sooner(days: number | null): string {
  if (days === null) return '';
  const months = Math.round(Math.abs(days) / 30.44);
  const weeks = Math.round(Math.abs(days) / 7);
  const amount = months >= 1 ? `${months} ${months === 1 ? 'month' : 'months'}` : weeks >= 1 ? `${weeks} ${weeks === 1 ? 'week' : 'weeks'}` : '';
  if (!amount) return 'about the same time';
  return `${amount} ${days > 0 ? 'sooner' : 'later'}`;
}

export default function Goals() {
  const goals = useGoals();
  const savings = useSavings();
  const [creating, setCreating] = useState(false);
  const intro = !introPlayed;
  introPlayed = true;
  const open = (goals.data ?? []).filter((g) => g.remaining > 0).length;
  const s = savings.data;

  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader
        title="Goals"
        description="Save towards something specific, paced on what you really keep each month."
        actions={
          <Button kind="primary" icon={<Plus size={15} />} onClick={() => setCreating(true)}>
            New goal
          </Button>
        }
      />

      {s ? (
        <p className="max-w-[80ch] text-[14px] text-ink-2">
          {s.months_used ? (
            <>
              You keep about <span className="num text-ink">{money(s.monthly_surplus)}</span> a month, the average of your last{' '}
              {s.months_used === 1 ? 'month' : `${s.months_used} months`} after spending
              {open > 1 ? `, shared equally between your ${open} goals` : ''}. Moving money to your own savings account does not count as
              spending.
            </>
          ) : (
            'Goals are paced on what you keep each month. FinAI needs one complete month of income and spending to work that out.'
          )}
        </p>
      ) : (
        <Skeleton className="h-5 w-[480px]" />
      )}

      {!goals.data ? (
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          <Skeleton className="h-[260px]" />
          <Skeleton className="h-[260px]" />
        </div>
      ) : goals.data.length === 0 ? (
        <section className="card ledger flex max-w-[720px] flex-col items-start gap-3 p-8 pl-[60px]">
          <h2 className="text-[18px] font-medium">What are you saving for?</h2>
          <p className="max-w-[56ch] text-[14px] text-ink-2">
            Umrah, a wedding, a motorbike, an emergency fund. Give it an amount and a date, and FinAI tells you when you will get there and
            what would get you there sooner.
          </p>
          <Button kind="primary" className="mt-2" icon={<Plus size={15} />} onClick={() => setCreating(true)}>
            New goal
          </Button>
        </section>
      ) : (
        <section className="grid grid-cols-1 items-start gap-3 xl:grid-cols-2">
          {goals.data.map((g, i) => (
            <GoalCard key={g.id} goal={g} savings={s} i={i} intro={intro} />
          ))}
        </section>
      )}

      <NewGoalDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function GoalCard({ goal: g, savings, i, intro }: { goal: Goal; savings: Savings | undefined; i: number; intro: boolean }) {
  const queryClient = useQueryClient();
  const [whatIf, setWhatIf] = useState(false);
  const [adding, setAdding] = useState('');
  const target = Number(g.target_amount);
  const share = Math.min(1, g.saved / target);
  const done = g.remaining <= 0;

  const contribute = useMutation({
    mutationFn: () => post<Goal>(`/goals/${g.id}/contributions`, { amount: adding, contributed_on: todayIso() }),
    onSuccess: () => {
      setAdding('');
      void queryClient.invalidateQueries({ queryKey: ['goals'] });
      toast.success(`${money(adding)} added to ${g.name}`);
    },
    onError: (e) => toast.error((e as ApiError).message),
  });
  const remove = useMutation({
    mutationFn: () => del(`/goals/${g.id}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['goals'] });
      toast.success(`${g.name} removed`);
    },
  });

  return (
    <article
      className={cx('card group flex flex-col', intro && 'rise')}
      style={intro ? { animationDelay: `${Math.min(i, 6) * 60}ms` } : undefined}
      aria-label={g.name}
    >
      <div className="flex flex-col gap-4 p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-0.5">
            <h2 className="text-[16px] font-medium">{g.name}</h2>
            <span className="text-[13px] text-ink-3">
              <span className="num">{money(target)}</span> by <span className="num">{monthYear(g.target_date)}</span>
            </span>
          </div>
          <div className="flex items-center gap-1">
            <span
              className={cx(
                'rounded-md px-1.5 py-0.5 text-[12px]',
                done || g.on_track ? 'bg-accent-soft text-accent' : 'bg-warning-soft text-warning',
              )}
            >
              {done ? 'Reached' : g.on_track ? 'On track' : 'Behind'}
            </span>
            <button
              type="button"
              className="grid size-7 place-items-center rounded-md text-ink-3 opacity-0 transition-opacity duration-150 group-hover:opacity-100 hover:bg-raised hover:text-ink focus-visible:opacity-100"
              aria-label={`Remove ${g.name}`}
              onClick={() => remove.mutate()}
            >
              <Trash2 size={14} />
            </button>
          </div>
        </div>

        <div className="flex flex-col gap-2">
          <div className="flex items-baseline justify-between">
            <span className="num text-[24px] leading-8 font-medium">{money(g.saved)}</span>
            <span className="num text-[13px] text-ink-3">{Math.round(share * 100)}% saved</span>
          </div>
          <div className="h-2 rounded-full bg-raised" role="img" aria-label={`${money(g.saved)} of ${money(target)} saved`}>
            <div
              className="h-full origin-left rounded-full bg-accent animate-[grow_700ms_var(--ease-out)_both]"
              style={{ width: `${Math.max(share * 100, 1)}%` }}
            />
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-3 text-[13px]">
          <div className="flex flex-col gap-0.5">
            <dt className="text-ink-3">At your current pace</dt>
            <dd className="num text-[15px]">{done ? 'Done' : g.projected_date ? monthYear(g.projected_date) : 'Not reached'}</dd>
            <dd className="text-[12px] text-ink-3">
              {done ? '' : g.monthly_saving > 0 ? `${money(g.monthly_saving)} a month` : 'You are not keeping anything right now'}
            </dd>
          </div>
          <div className="flex flex-col gap-0.5">
            <dt className="text-ink-3">Needed to be on time</dt>
            <dd className="num text-[15px]">{done ? '—' : `${money(g.needed_per_month)} a month`}</dd>
            <dd className="text-[12px] text-ink-3">{done ? '' : `${money(g.remaining)} to go`}</dd>
          </div>
        </dl>

        <div className="flex items-center gap-2">
          <form
            className="flex flex-1 gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (Number(adding) > 0) contribute.mutate();
            }}
          >
            <input
              aria-label={`Amount to add to ${g.name}`}
              placeholder="Add money"
              inputMode="numeric"
              className="input num h-8 max-w-[150px] text-[13px]"
              value={adding}
              onChange={(e) => setAdding(e.target.value.replace(/[^\d]/g, ''))}
            />
            <Button type="submit" className="h-8 text-[13px]" busy={contribute.isPending} disabled={!(Number(adding) > 0)}>
              Add
            </Button>
          </form>
          {done ? null : (
            <Button
              kind="ghost"
              className="h-8 text-[13px]"
              icon={<SlidersHorizontal size={14} />}
              aria-expanded={whatIf}
              onClick={() => setWhatIf((w) => !w)}
            >
              What if
            </Button>
          )}
        </div>
      </div>
      {whatIf && savings ? <WhatIfPanel goal={g} savings={savings} /> : null}
    </article>
  );
}

const EXTRA_MAX = 50_000;
const CUT_CATEGORIES = 4;

function WhatIfPanel({ goal, savings }: { goal: Goal; savings: Savings }) {
  const cuttable = useMemo(
    () => savings.categories.filter((c) => !['rent', 'utilities', 'education', 'family', 'charity'].includes(c.slug)).slice(0, CUT_CATEGORIES),
    [savings.categories],
  );
  const [extra, setExtra] = useState(0);
  const [cuts, setCuts] = useState<Record<string, number>>({});
  const [result, setResult] = useState<WhatIf | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const scenarios = [
      { label: 'Together', extra, cuts: Object.entries(cuts).filter(([, v]) => v > 0).map(([category_slug, amount]) => ({ category_slug, amount })) },
      ...(extra > 0 ? [{ extra }] : []),
      ...Object.entries(cuts)
        .filter(([, v]) => v > 0)
        .map(([category_slug, amount]) => ({ cuts: [{ category_slug, amount }] })),
    ];
    let live = true;
    setBusy(true);
    const t = setTimeout(() => {
      post<WhatIf>(`/goals/${goal.id}/what-if`, { scenarios })
        .then((r) => live && setResult(r))
        .catch((e) => live && toast.error((e as ApiError).message))
        .finally(() => live && setBusy(false));
    }, 250);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [extra, cuts, goal.id]);

  const together = result?.scenarios[0];
  const parts = result?.scenarios.slice(1) ?? [];
  const changed = extra > 0 || Object.values(cuts).some((v) => v > 0);

  return (
    <div className="flex flex-col gap-4 border-t border-line bg-page/60 px-5 py-4">
      <div className="flex flex-col gap-3">
        <Lever label="Save more each month" value={extra} max={EXTRA_MAX} step={500} onChange={setExtra} />
        {cuttable.map((c) => (
          <Lever
            key={c.slug}
            label={`Spend less on ${c.name.toLowerCase()}`}
            hint={`now ${money(c.monthly)} a month`}
            value={cuts[c.slug] ?? 0}
            max={Math.max(500, Math.floor(c.monthly / 500) * 500)}
            step={500}
            onChange={(v) => setCuts((old) => ({ ...old, [c.slug]: v }))}
          />
        ))}
      </div>

      <div className="flex flex-col gap-2 rounded-lg bg-card p-3.5 shadow-[var(--shadow-card)]" aria-live="polite">
        {!together ? (
          <Skeleton className="h-6 w-48" />
        ) : (
          <>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-[14px]">
                {changed ? 'Done by ' : 'At your current pace, done by '}
                <span className="num font-medium">{together.completion ? monthYear(together.completion) : 'never'}</span>
              </span>
              {changed && together.days_sooner !== null ? (
                <span className={cx('text-[14px] font-medium', together.days_sooner > 0 ? 'text-accent' : 'text-ink-2')}>
                  {sooner(together.days_sooner)}
                </span>
              ) : null}
            </div>
            <span className={cx('text-[12px] transition-opacity duration-150', busy ? 'text-ink-3 opacity-60' : 'text-ink-3')}>
              Saving {money(together.monthly_saving)} a month{together.on_track ? ', in time for your date' : `, after your date of ${monthYear(goal.target_date)}`}
            </span>
            {parts.length > 1 ? (
              <ul className="mt-1 flex flex-col gap-1 border-t border-line pt-2">
                {parts.map((p) => (
                  <li key={p.label} className="flex items-baseline justify-between gap-3 text-[13px]">
                    <span className="text-ink-2">{p.label}</span>
                    <span className="num text-ink-2">
                      {p.completion ? monthYear(p.completion) : 'never'}
                      {p.days_sooner !== null ? <span className="ml-2 text-ink-3">{sooner(p.days_sooner)}</span> : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}

function Lever({ label, hint, value, max, step, onChange }: { label: string; hint?: string; value: number; max: number; step: number; onChange: (v: number) => void }) {
  return (
    <label className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1">
      <span className="text-[13px] text-ink-2">
        {label}
        {hint ? <span className="ml-1.5 text-[12px] text-ink-3">{hint}</span> : null}
      </span>
      <span className="num text-right text-[13px]">{value ? money(value) : 'Rs 0'}</span>
      <input
        type="range"
        min={0}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="col-span-2 h-1.5 w-full cursor-pointer accent-[var(--color-accent)]"
        aria-label={label}
      />
    </label>
  );
}

function NewGoalDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const queryClient = useQueryClient();
  const nextYear = new Date();
  nextYear.setFullYear(nextYear.getFullYear() + 1);
  const [form, setForm] = useState({ name: '', target_amount: '', target_date: nextYear.toISOString().slice(0, 10), starting_amount: '' });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: k.endsWith('amount') ? e.target.value.replace(/[^\d]/g, '') : e.target.value });

  const create = useMutation({
    mutationFn: () => post<Goal>('/goals', { ...form, starting_amount: form.starting_amount || '0' }),
    onSuccess: (g) => {
      void queryClient.invalidateQueries({ queryKey: ['goals'] });
      toast.success(`${g.name} added`);
      setForm({ ...form, name: '', target_amount: '', starting_amount: '' });
      onOpenChange(false);
    },
    onError: (e) => toast.error((e as ApiError).message),
  });
  const ready = form.name.trim() && Number(form.target_amount) > 0 && form.target_date > todayIso();

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New goal" width={460}>
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) create.mutate();
        }}
      >
        <Field label="What for">
          <input className="input" value={form.name} onChange={set('name')} placeholder="Umrah, wedding, motorbike" maxLength={80} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Amount">
            <input className="input num" inputMode="numeric" value={form.target_amount} onChange={set('target_amount')} />
          </Field>
          <Field label="By">
            <input className="input num" type="date" value={form.target_date} min={todayIso()} onChange={set('target_date')} />
          </Field>
        </div>
        <Field label="Already saved" hint="Optional">
          <input className="input num" inputMode="numeric" value={form.starting_amount} onChange={set('starting_amount')} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button kind="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button kind="primary" type="submit" busy={create.isPending} disabled={!ready}>
            Add goal
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
