import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2, Wand2 } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';

import { Button, Checkbox, cx, Dialog, Field, PageHeader, Select, Skeleton } from '@/components/ui';
import { ApiError, del, patch, post } from '@/lib/api';
import { money, monthLabel, thisMonth } from '@/lib/format';
import { useBudgetStatus, useCategories } from '@/lib/queries';
import type { Budget, BudgetState, BudgetStatus, BudgetSuggestion } from '@/lib/types';

export const STATE: Record<BudgetState, { label: string; className: string; bar: string }> = {
  on_track: { label: 'On track', className: 'bg-accent-soft text-accent', bar: 'var(--color-ink-2)' },
  watch: { label: 'Watch', className: 'bg-raised text-ink-2', bar: 'var(--color-ink-2)' },
  likely_over: { label: 'Likely over', className: 'bg-warning-soft text-warning', bar: 'var(--color-warning)' },
  over: { label: 'Over', className: 'bg-negative-soft text-negative', bar: 'var(--color-negative)' },
};

let introPlayed = false;

export default function Budgets() {
  const status = useBudgetStatus();
  const [suggesting, setSuggesting] = useState(false);
  const [adding, setAdding] = useState(false);
  const intro = !introPlayed;
  introPlayed = true;

  const rows = status.data ?? [];
  const risky = rows.filter((r) => r.state === 'likely_over' || r.state === 'over');
  const totalLimit = rows.filter((r) => r.category_slug).reduce((s, r) => s + Number(r.monthly_limit), 0);
  const totalSpent = rows.filter((r) => r.category_slug).reduce((s, r) => s + r.spent, 0);

  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader
        title="Budgets"
        description={`Monthly limits for ${monthLabel(thisMonth())}, with a warning while there is still time to change course.`}
        actions={
          rows.length ? (
            <div className="flex gap-2">
              <Button kind="ghost" icon={<Wand2 size={15} />} onClick={() => setSuggesting(true)}>
                Suggest budgets
              </Button>
              <Button kind="primary" icon={<Plus size={15} />} onClick={() => setAdding(true)}>
                Add budget
              </Button>
            </div>
          ) : null
        }
      />

      {!status.data ? (
        <div className="card flex flex-col gap-3 p-5">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-14" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <FirstBudgets onSuggest={() => setSuggesting(true)} onAdd={() => setAdding(true)} />
      ) : (
        <>
          <p className="text-[14px] text-ink-2">
            <span className="num text-ink">{money(totalSpent)}</span> spent of <span className="num text-ink">{money(totalLimit)}</span> across{' '}
            {rows.filter((r) => r.category_slug).length} categories.{' '}
            {risky.length ? `${risky.map((r) => r.category_name).join(', ')} ${risky.length === 1 ? 'needs' : 'need'} attention.` : 'Nothing is heading over.'}
          </p>
          <section className="card flex flex-col" aria-label="Budgets this month">
            {rows.map((b, i) => (
              <BudgetRow key={b.id} b={b} i={i} intro={intro} />
            ))}
          </section>
          <p className="max-w-[72ch] text-[13px] text-ink-3">
            The tick on each bar is where spending would be today to land on the limit, following how that category usually spreads over
            the month in your last three months, so a rent paid on the 3rd is not called early. The light bar is where the month is heading. “Likely over” means that in most of your recent months, what you spent after today would take
            this month over the limit.
          </p>
        </>
      )}

      <SuggestDialog open={suggesting} onOpenChange={setSuggesting} />
      <AddDialog open={adding} onOpenChange={setAdding} existing={rows} />
    </div>
  );
}

function FirstBudgets({ onSuggest, onAdd }: { onSuggest: () => void; onAdd: () => void }) {
  return (
    <section className="card ledger flex max-w-[720px] flex-col items-start gap-3 p-8 pl-[60px]">
      <h2 className="text-[18px] font-medium">Start from what you usually spend</h2>
      <p className="max-w-[56ch] text-[14px] text-ink-2">
        FinAI looks at your last three months and proposes a limit for each category, a little above a usual month. Keep the ones you
        want and change any amount.
      </p>
      <div className="mt-2 flex gap-2">
        <Button kind="primary" icon={<Wand2 size={15} />} onClick={onSuggest}>
          Suggest budgets
        </Button>
        <Button kind="ghost" onClick={onAdd}>
          Set one by hand
        </Button>
      </div>
    </section>
  );
}

function BudgetRow({ b, i, intro }: { b: BudgetStatus; i: number; intro: boolean }) {
  const queryClient = useQueryClient();
  const limit = Number(b.monthly_limit);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(String(Math.round(limit)));
  const s = STATE[b.state];
  const scale = Math.max(limit, b.projected, b.spent) || 1;
  const pct = (v: number) => `${Math.min(100, (v / scale) * 100)}%`;

  const save = useMutation({
    mutationFn: (value: number) => patch<Budget>(`/budgets/${b.id}`, { monthly_limit: String(value) }),
    onSuccess: (r) => {
      setEditing(false);
      void queryClient.invalidateQueries({ queryKey: ['budgets'] });
      toast.success(`${r.category_name}: ${money(r.monthly_limit)} a month`);
    },
    onError: (e) => toast.error((e as ApiError).message),
  });
  const remove = useMutation({
    mutationFn: () => del(`/budgets/${b.id}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['budgets'] });
      toast.success(`${b.category_name} budget removed`);
    },
  });

  const commit = () => {
    const value = Number(draft.replace(/[,\s]/g, ''));
    if (!value || value <= 0) return toast.error('Enter an amount above zero');
    if (value === limit) return setEditing(false);
    save.mutate(value);
  };

  return (
    <div
      className={cx('group flex flex-col gap-2.5 border-line px-5 py-4 [&:not(:first-child)]:border-t', intro && 'rise')}
      style={intro ? { animationDelay: `${Math.min(i, 8) * 40}ms` } : undefined}
    >
      <div className="flex items-baseline justify-between gap-4">
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="truncate text-[15px] font-medium">{b.category_name}</span>
          <span className={cx('shrink-0 rounded-md px-1.5 py-0.5 text-[12px]', s.className)}>{s.label}</span>
        </span>
        <span className="flex shrink-0 items-baseline gap-1.5 text-[14px]">
          <span className="num">{money(b.spent)}</span>
          <span className="text-ink-3">of</span>
          {editing ? (
            <input
              autoFocus
              aria-label={`Monthly limit for ${b.category_name}`}
              inputMode="numeric"
              className="input num h-8 w-[120px] text-right"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onBlur={commit}
              onKeyDown={(e) => {
                if (e.key === 'Enter') commit();
                if (e.key === 'Escape') {
                  setDraft(String(Math.round(limit)));
                  setEditing(false);
                }
              }}
            />
          ) : (
            <button
              type="button"
              className="num rounded-md px-1 text-ink underline decoration-line-strong decoration-dotted underline-offset-4 transition-colors duration-150 hover:bg-raised"
              onClick={() => {
                setDraft(String(Math.round(limit)));
                setEditing(true);
              }}
              aria-label={`Change the ${b.category_name} limit, now ${money(limit)}`}
            >
              {money(limit)}
            </button>
          )}
        </span>
      </div>

      <div className="relative h-2 rounded-full bg-raised" role="img" aria-label={`${money(b.spent)} spent of ${money(limit)}; on pace for the limit at ${money(b.expected_by_today)} by today; heading for ${money(b.projected)}`}>
        {/* where the month is heading */}
        <div
          className="absolute inset-y-0 left-0 rounded-full opacity-[0.14]"
          style={{ width: pct(b.projected), background: s.bar }}
        />
        <div
          className="absolute inset-y-0 left-0 origin-left rounded-full animate-[grow_600ms_var(--ease-out)_both]"
          style={{ width: pct(b.spent), background: s.bar, animationDelay: `${Math.min(i, 8) * 40}ms` }}
        />
        {/* the limit, when the projection runs past it */}
        {scale > limit ? <div className="absolute -inset-y-1 w-0.5 rounded-full bg-ink" style={{ left: pct(limit) }} title={`Limit ${money(limit)}`} /> : null}
        {/* where spending usually is by today */}
        <div
          className="absolute -inset-y-1.5 w-[3px] -translate-x-1/2 rounded-full bg-card shadow-[0_0_0_1px_var(--color-ink-3)]"
          style={{ left: pct(b.expected_by_today) }}
          title={`On pace for the limit: ${money(b.expected_by_today)} by today`}
        />
      </div>

      <div className="flex items-baseline justify-between gap-4 text-[13px] text-ink-3">
        <span>
          On pace for the limit: <span className="num text-ink-2">{money(b.expected_by_today)}</span> by today · heading for{' '}
          <span className={cx('num', b.projected > limit ? 'text-ink' : 'text-ink-2')}>{money(b.projected)}</span>
        </span>
        <span className="flex items-center gap-3">
          {b.state === 'over' ? (
            <span className="num text-negative">{money(b.spent - limit)} over</span>
          ) : (
            <span>
              <span className="num text-ink-2">{money(b.left_per_day)}</span> a day left for {b.days_left} {b.days_left === 1 ? 'day' : 'days'}
            </span>
          )}
          <button
            type="button"
            className="grid size-7 place-items-center rounded-md text-ink-3 opacity-0 transition-opacity duration-150 group-hover:opacity-100 hover:bg-raised hover:text-ink focus-visible:opacity-100"
            aria-label={`Remove the ${b.category_name} budget`}
            onClick={() => remove.mutate()}
          >
            <Trash2 size={14} />
          </button>
        </span>
      </div>
    </div>
  );
}

function SuggestDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const queryClient = useQueryClient();
  const [rows, setRows] = useState<(BudgetSuggestion & { keep: boolean; amount: string })[] | null>(null);
  const load = useMutation({
    mutationFn: () => post<BudgetSuggestion[]>('/budgets/suggest'),
    onSuccess: (s) => setRows(s.map((r) => ({ ...r, keep: !r.already_set, amount: String(r.monthly_limit) }))),
    onError: (e) => toast.error((e as ApiError).message),
  });
  const apply = useMutation({
    mutationFn: async () => {
      const keep = (rows ?? []).filter((r) => r.keep && Number(r.amount) > 0);
      for (const r of keep) await post<Budget>('/budgets', { category_slug: r.category_slug, monthly_limit: r.amount });
      return keep.length;
    },
    onSuccess: (n) => {
      void queryClient.invalidateQueries({ queryKey: ['budgets'] });
      toast.success(`${n} ${n === 1 ? 'budget' : 'budgets'} set`);
      onOpenChange(false);
    },
    onError: (e) => toast.error((e as ApiError).message),
  });

  if (open && !rows && !load.isPending && !load.isError) load.mutate();
  const kept = rows?.filter((r) => r.keep).length ?? 0;

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        onOpenChange(o);
        if (!o) {
          setRows(null);
          load.reset();
        }
      }}
      title="Suggested budgets"
      description="From your last three months: the usual month plus 5%, rounded up."
      width={620}
    >
      {!rows ? (
        <div className="flex flex-col gap-2">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-10" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <p className="text-[14px] text-ink-2">Not enough history yet. Add a month of transactions and try again.</p>
      ) : (
        <div className="flex flex-col gap-5">
          <table className="w-full border-collapse text-[14px]">
            <thead>
              <tr className="text-left text-[12px] text-ink-3">
                <th className="w-8 py-1.5 font-normal">
                  <span className="sr-only">Keep</span>
                </th>
                <th className="py-1.5 font-normal">Category</th>
                <th className="py-1.5 text-right font-normal">Last 3 months</th>
                <th className="w-[140px] py-1.5 text-right font-normal">Limit</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.category_slug} className="border-t border-line">
                  <td className="py-2">
                    <Checkbox
                      checked={r.keep}
                      onChange={(v) => setRows(rows.map((x, j) => (j === i ? { ...x, keep: v } : x)))}
                      label={`Keep ${r.category_name}`}
                    />
                  </td>
                  <td className="py-2">
                    {r.category_name}
                    {r.already_set ? <span className="ml-2 text-[12px] text-ink-3">already set</span> : null}
                  </td>
                  <td className="num py-2 text-right text-[12px] text-ink-3">{r.last_months.map((v) => Math.round(v / 1000) + 'k').join(' · ')}</td>
                  <td className="py-2 pl-3">
                    <input
                      aria-label={`Limit for ${r.category_name}`}
                      inputMode="numeric"
                      className="input num h-8 text-right"
                      value={r.amount}
                      onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, amount: e.target.value.replace(/[^\d]/g, '') } : x)))}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex justify-end gap-2">
            <Button kind="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button kind="primary" busy={apply.isPending} disabled={!kept} onClick={() => apply.mutate()}>
              Set {kept} {kept === 1 ? 'budget' : 'budgets'}
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  );
}

function AddDialog({ open, onOpenChange, existing }: { open: boolean; onOpenChange: (o: boolean) => void; existing: Budget[] }) {
  const queryClient = useQueryClient();
  const categories = useCategories();
  const [slug, setSlug] = useState<string | null>(null);
  const [amount, setAmount] = useState('');
  const taken = new Set(existing.map((b) => b.category_slug ?? '_all'));
  const options = [
    { value: '_all', label: 'All spending' },
    ...(categories.data ?? []).filter((c) => c.kind === 'expense').map((c) => ({ value: c.slug, label: c.name })),
  ].filter((o) => !taken.has(o.value));

  const add = useMutation({
    mutationFn: () => post<Budget>('/budgets', { category_slug: slug === '_all' ? null : slug, monthly_limit: amount }),
    onSuccess: (r) => {
      void queryClient.invalidateQueries({ queryKey: ['budgets'] });
      toast.success(`${r.category_name}: ${money(r.monthly_limit)} a month`);
      setSlug(null);
      setAmount('');
      onOpenChange(false);
    },
    onError: (e) => toast.error((e as ApiError).message),
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Add a budget" width={440}>
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (slug && Number(amount) > 0) add.mutate();
        }}
      >
        <Field label="Category">
          <Select label="Category" value={slug} onChange={setSlug} options={options} placeholder="Choose a category" />
        </Field>
        <Field label="Monthly limit" hint="In rupees">
          <input className="input num" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d]/g, ''))} />
        </Field>
        <div className="flex justify-end gap-2">
          <Button kind="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button kind="primary" type="submit" busy={add.isPending} disabled={!slug || !(Number(amount) > 0)}>
            Add budget
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
