import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CircleAlert, CircleCheck } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { toast } from 'sonner';

import { Amount, Button, Checkbox, Notice, PageHeader, Select, Skeleton } from '@/components/ui';
import { cx } from '@/lib/cx';
import { api, ApiError, del, post } from '@/lib/api';
import { money, shortDate } from '@/lib/format';
import { useCategories } from '@/lib/queries';
import type { ImportBatch, Reconciliation } from '@/lib/types';

const SKIPPED: Record<string, string> = {
  otp: 'One-time code',
  promo: 'Offer or advert',
  failed: 'Failed or reversed',
  balance: 'Balance notice',
  unknown: 'Not a transaction',
};

interface RowState {
  include: boolean;
  category: string;
}

export default function ImportReview() {
  const { id } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const categories = useCategories();
  const batch = useQuery({ queryKey: ['import', id], queryFn: () => api<ImportBatch>(`/imports/${id}`) });
  const [rows, setRows] = useState<RowState[] | null>(null);

  // First load: start every row from what the import found (adjusting state during render, no effect).
  if (batch.data && !rows) setRows(batch.data.rows.map((r) => ({ include: !r.duplicate, category: r.category_slug })));

  const b = batch.data;
  const chosen = rows?.filter((r) => r.include) ?? [];

  const totals = useMemo(() => {
    if (!b || !rows) return { out: 0, into: 0 };
    let out = 0;
    let into = 0;
    b.rows.forEach((r, i) => {
      if (!rows[i]?.include) return;
      if (r.txn.direction === 'debit') out += Number(r.txn.amount);
      else into += Number(r.txn.amount);
    });
    return { out, into };
  }, [b, rows]);

  const save = useMutation({
    mutationFn: () =>
      post<{ created: number; duplicates: number }>(`/imports/${id}/commit`, {
        edits: rows!.map((r, index) => ({
          index,
          include: r.include,
          category_slug: r.category !== b!.rows[index].category_slug ? r.category : null,
        })),
      }),
    onSuccess: (res) => {
      void queryClient.invalidateQueries();
      toast.success(`Saved ${res.created} ${res.created === 1 ? 'transaction' : 'transactions'}`, {
        description: res.duplicates ? `${res.duplicates} already in your ledger were skipped` : undefined,
      });
      navigate('/transactions');
    },
  });

  const discard = async () => {
    await del(`/imports/${id}`).catch(() => undefined);
    toast('Import discarded');
    navigate(-1);
  };

  if (!b || !rows) {
    return (
      <div className="flex flex-col gap-4 px-8 py-7">
        {batch.error ? <Notice tone="negative">{(batch.error as ApiError).message}</Notice> : <Skeleton className="h-[400px]" />}
      </div>
    );
  }

  const set = (i: number, change: Partial<RowState>) => setRows((prev) => prev!.map((r, j) => (j === i ? { ...r, ...change } : r)));
  const allOn = rows.every((r) => r.include);
  const skipped = b.summary.skipped ?? [];
  const recon = b.summary.reconciliation;
  const catOptions = (direction: string) =>
    (categories.data ?? [])
      .filter((c) => (direction === 'credit' ? c.kind !== 'expense' : c.kind !== 'income'))
      .map((c) => ({ value: c.slug, label: c.name }));

  return (
    <div className="flex flex-col gap-5 px-8 pt-7 pb-28">
      <PageHeader
        title="Check before saving"
        description={
          b.source === 'sms'
            ? `${b.rows.length} transactions read from ${b.summary.messages ?? 0} messages. Untick rows you do not want, and fix any category.`
            : `${b.rows.length} rows read from ${b.filename}. Untick rows you do not want, and fix any category.`
        }
      />

      {recon ? <ReconciliationBar recon={recon} /> : null}
      {b.status !== 'preview' ? <Notice>This import was already handled.</Notice> : null}

      {b.rows.length ? (
        <div className="card overflow-hidden">
          <table className="ledger w-full table-fixed border-collapse text-[14px]" style={{ backgroundPosition: '128px 0' }}>
            <thead>
              <tr className="text-left text-[12px] text-ink-3">
                <th className="w-[40px] py-2 pl-5">
                  <Checkbox checked={allOn} onChange={(v) => setRows(rows.map((r) => ({ ...r, include: v })))} label="Include all rows" />
                </th>
                <th className="w-[88px] py-2 pl-2 font-normal">Date</th>
                <th className="py-2 pl-4 font-normal">Description</th>
                <th className="w-[160px] py-2 font-normal">From</th>
                <th className="w-[220px] py-2 font-normal">Category</th>
                <th className="w-[140px] py-2 pr-5 text-right font-normal">Amount</th>
              </tr>
            </thead>
            <tbody>
              {b.rows.map((r, i) => {
                const flag = r.duplicate ? 'Already in your ledger' : r.txn.issues[0];
                return (
                  <tr key={i} className={cx('border-t border-line transition-opacity duration-150', !rows[i].include && 'opacity-45')}>
                    <td className="py-2.5 pl-5">
                      <Checkbox checked={rows[i].include} onChange={(v) => set(i, { include: v })} label={`Include ${r.txn.merchant_raw ?? 'row'}`} />
                    </td>
                    <td className="num py-2.5 pl-2 text-[13px] text-ink-2">{shortDate(r.txn.txn_date)}</td>
                    <td className="py-2.5 pl-4">
                      <div className="flex min-w-0 flex-col">
                        <span className="truncate">{r.txn.merchant_raw ?? r.txn.institution ?? 'Unknown'}</span>
                        {flag ? (
                          <span className={cx('truncate text-[12px]', r.duplicate ? 'text-ink-3' : 'text-warning')}>{flag}</span>
                        ) : null}
                      </div>
                    </td>
                    <td className="truncate py-2.5 text-[13px] text-ink-2">
                      {r.txn.institution ?? '—'}
                      {r.txn.account_hint ? <span className="num text-ink-3"> ··{r.txn.account_hint}</span> : null}
                    </td>
                    <td className="py-1.5 pr-3">
                      <Select size="sm" label="Category" value={rows[i].category} onChange={(v) => v && set(i, { category: v })} options={catOptions(r.txn.direction)} />
                    </td>
                    <td className="py-2.5 pr-5 text-right">
                      <Amount value={r.txn.amount} direction={r.txn.direction} exact />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <Notice>No transactions were found{skipped.length ? '; everything pasted was skipped (see below)' : ''}.</Notice>
      )}

      {skipped.length ? (
        <div className="flex flex-col gap-2">
          <h2 className="text-[13px] text-ink-2">Skipped {skipped.length}</h2>
          <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
            {skipped.map((s, i) => (
              <div key={i} className="card flex flex-col gap-1 p-4">
                <span className="text-[12px] text-ink-3">{SKIPPED[s.kind] ?? s.kind}</span>
                <span className="line-clamp-2 font-mono text-[12px] text-ink-2">{s.text}</span>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {save.error ? <Notice tone="negative">{(save.error as ApiError).message}</Notice> : null}

      {b.status === 'preview' ? (
        <div className="fixed right-4 bottom-4 left-[264px] z-30 flex justify-center">
          <div className="flex w-full max-w-[880px] items-center justify-between gap-4 rounded-xl bg-ink px-4 py-3 text-[13px] text-white shadow-[var(--shadow-float)] animate-[bar-in_300ms_var(--ease-out)_both]">
            <span className="text-white/80">
              <span className="num text-white">{chosen.length}</span> selected · out <span className="num text-white">{money(totals.out)}</span> · in{' '}
              <span className="num text-white">{money(totals.into)}</span>
            </span>
            <div className="flex gap-2">
              <button type="button" className="btn h-8 text-white/80 hover:bg-white/10 hover:text-white" onClick={discard}>
                Discard
              </button>
              <Button kind="primary" className="h-8" busy={save.isPending} disabled={!chosen.length} onClick={() => save.mutate()}>
                Save {chosen.length}
              </Button>
            </div>
          </div>
          <style>{'@keyframes bar-in{from{opacity:0;transform:translateY(12px)}}'}</style>
        </div>
      ) : null}
    </div>
  );
}

function ReconciliationBar({ recon }: { recon: Reconciliation }) {
  if (!recon.checked) return <Notice>This statement has no running balance, so the rows could not be checked against it.</Notice>;
  const cells = [
    ['Opening balance', recon.opening_balance],
    ['Money out', recon.total_debits],
    ['Money in', recon.total_credits],
    ['Closing balance', recon.closing_balance],
  ] as const;
  return (
    <div className="card flex flex-wrap items-center gap-x-10 gap-y-3 px-5 py-4">
      <span className={cx('flex items-center gap-2 text-[14px] font-medium', recon.ok ? 'text-accent' : 'text-warning')}>
        {recon.ok ? <CircleCheck size={16} /> : <CircleAlert size={16} />}
        {recon.ok ? 'Every row matches the running balance' : `${recon.mismatched_rows.length} rows do not match the running balance`}
      </span>
      {cells.map(([label, value]) => (
        <div key={label} className="flex flex-col">
          <span className="text-[12px] text-ink-3">{label}</span>
          <span className="num text-[14px]">{value === null ? '—' : money(value, { exact: true })}</span>
        </div>
      ))}
    </div>
  );
}
