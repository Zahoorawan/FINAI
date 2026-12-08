import { Download, Search } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';
import { toast } from 'sonner';

import { useWorkspace } from '@/lib/workspace';
import { TxnTable } from '@/components/TxnTable';
import { Button, Checkbox, PageHeader, Select, Tabs } from '@/components/ui';
import { download } from '@/lib/api';
import { iso, money, monthRange, shiftMonth, thisMonth } from '@/lib/format';
import { useCategories, useTransactions } from '@/lib/queries';

type Period = 'month' | 'last' | 'quarter' | 'all';

function periodRange(p: Period): { start?: string; end?: string } {
  const now = thisMonth();
  if (p === 'month') return monthRange(now);
  if (p === 'last') return monthRange(shiftMonth(now, -1));
  if (p === 'quarter') {
    const d = new Date();
    d.setDate(d.getDate() - 90);
    return { start: iso(d) };
  }
  return {};
}

export default function Transactions() {
  const [params, setParams] = useSearchParams();
  const { openAdd } = useWorkspace();
  const categories = useCategories();
  const [search, setSearch] = useState(params.get('q') ?? '');
  const [query, setQuery] = useState(search);
  const [period, setPeriod] = useState<Period>((params.get('period') as Period) ?? 'quarter');
  const [category, setCategory] = useState<string | null>(params.get('category'));
  const [unsure, setUnsure] = useState(params.get('unsure') === '1');
  const [limit, setLimit] = useState(100);

  useEffect(() => {
    const id = setTimeout(() => setQuery(search.trim()), 200);
    return () => clearTimeout(id);
  }, [search]);

  useEffect(() => {
    const next = new URLSearchParams();
    if (query) next.set('q', query);
    if (period !== 'quarter') next.set('period', period);
    if (category) next.set('category', category);
    if (unsure) next.set('unsure', '1');
    setParams(next, { replace: true });
  }, [query, period, category, unsure, setParams]);

  const filter = useMemo(
    () => ({ q: query, category: category ?? undefined, limit, lowConfidence: unsure, ...periodRange(period) }),
    [query, category, limit, period, unsure],
  );
  const txns = useTransactions(filter);

  const totals = useMemo(() => {
    const rows = txns.data ?? [];
    const out = rows.filter((t) => t.direction === 'debit').reduce((s, t) => s + Number(t.amount), 0);
    const into = rows.filter((t) => t.direction === 'credit').reduce((s, t) => s + Number(t.amount), 0);
    return { count: rows.length, out, into };
  }, [txns.data]);

  const catOptions = [
    { value: '', label: 'All categories' },
    ...(categories.data ?? []).map((c) => ({
      value: c.slug,
      label: c.name,
      group: c.kind === 'expense' ? 'Spending' : c.kind === 'income' ? 'Income' : 'Transfers',
    })),
  ];

  return (
    <div className="flex flex-col gap-5 px-8 py-7">
      <PageHeader
        title="Transactions"
        description="Click a row, or the pencil and bin at its end, to edit or delete it. Change a category and FinAI remembers it for that merchant."
        actions={
          <>
            <Button
              icon={<Download size={15} />}
              onClick={() => download('/transactions/export.csv', 'finai-transactions.csv').catch(() => toast.error('Could not export'))}
            >
              Export CSV
            </Button>
            <Button kind="primary" onClick={() => openAdd('sms')}>
              Add transactions
            </Button>
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-[280px]">
          <Search size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
          <input
            className="input pl-9"
            placeholder="Merchant or note"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setLimit(100);
            }}
            aria-label="Search transactions"
          />
        </div>
        <Tabs<Period>
          value={period}
          onChange={(p) => {
            setPeriod(p);
            setLimit(100);
          }}
          options={[
            { value: 'month', label: 'This month' },
            { value: 'last', label: 'Last month' },
            { value: 'quarter', label: '90 days' },
            { value: 'all', label: 'All' },
          ]}
        />
        <Select label="Category" value={category ?? ''} onChange={(v) => setCategory(v || null)} options={catOptions} className="w-[220px]" />
        <label className="flex h-8 cursor-default items-center gap-2 px-1 text-[13px] text-ink-2">
          <Checkbox
            checked={unsure}
            onChange={(v) => {
              setUnsure(v);
              setLimit(100);
            }}
            label="Only categories FinAI is unsure of"
          />
          Only unsure categories
        </label>
        <div className="ml-auto flex items-center gap-5 text-[13px] text-ink-2">
          <span>
            <span className="num text-ink">{totals.count}</span> shown
          </span>
          <span>
            Out <span className="num text-ink">{money(totals.out)}</span>
          </span>
          <span>
            In <span className="num text-accent">{money(totals.into)}</span>
          </span>
        </div>
      </div>

      <div className="card overflow-hidden">
        <TxnTable rows={txns.data} loading={txns.isLoading} />
      </div>
      {txns.data && txns.data.length >= limit ? (
        <div className="flex justify-center">
          <Button busy={txns.isFetching} onClick={() => setLimit((l) => l + 100)}>
            Show more
          </Button>
        </div>
      ) : null}
    </div>
  );
}
