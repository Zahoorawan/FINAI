import { Popover } from '@base-ui/react/popover';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, ChevronDown, Trash2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { toast } from 'sonner';

import { ApiError, del, patch } from '@/lib/api';
import { decidedBy, LOW_CONFIDENCE, longDate, money, shortDate } from '@/lib/format';
import { useCategories } from '@/lib/queries';
import type { Direction, Transaction } from '@/lib/types';

import { Amount, Button, Notice, Sheet, Skeleton } from './ui';
import { cx } from '@/lib/cx';

const SOURCE: Record<string, string> = {
  sms: 'SMS',
  pdf: 'PDF statement',
  csv: 'CSV statement',
  manual: 'Entered by hand',
  whatsapp: 'WhatsApp',
  voice: 'Voice',
};

export function TxnTable({ rows, loading, compact }: { rows: Transaction[] | undefined; loading?: boolean; compact?: boolean }) {
  const [open, setOpen] = useState<Transaction | null>(null);
  if (loading && !rows) {
    return (
      <div className="flex flex-col gap-2 px-5 py-3">
        {Array.from({ length: compact ? 6 : 10 }, (_, i) => (
          <Skeleton key={i} className="h-9" />
        ))}
      </div>
    );
  }
  if (!rows?.length) return <p className="px-5 py-8 text-center text-[13px] text-ink-3">No transactions here.</p>;

  return (
    <>
      <table className="ledger w-full table-fixed border-collapse text-[14px]">
        <thead>
          <tr className="text-left text-[12px] text-ink-3">
            <th className="w-[88px] py-2 pl-5 font-normal">Date</th>
            <th className="py-2 pl-4 font-normal">Description</th>
            <th className="w-[200px] py-2 font-normal">Category</th>
            {compact ? null : <th className="w-[170px] py-2 font-normal">Account</th>}
            <th className="w-[140px] py-2 pr-5 text-right font-normal">Amount</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr
              key={t.id}
              tabIndex={0}
              onClick={() => setOpen(t)}
              onKeyDown={(e) => e.key === 'Enter' && setOpen(t)}
              className="row-hover cursor-default border-t border-line outline-none focus-visible:bg-raised"
            >
              <td className="num py-2.5 pl-5 text-[13px] text-ink-2">{shortDate(t.txn_date)}</td>
              <td className="py-2.5 pl-4">
                <div className="flex min-w-0 flex-col">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="truncate">{t.merchant ?? t.note ?? t.category_name}</span>
                    {t.anomaly ? (
                      <span className="size-1.5 shrink-0 rounded-full bg-warning" title={t.anomaly} aria-label={`Unusual: ${t.anomaly}`} role="img" />
                    ) : null}
                  </span>
                  {t.note && t.merchant ? <span className="truncate text-[12px] text-ink-3">{t.note}</span> : null}
                </div>
              </td>
              <td className="py-2" onClick={(e) => e.stopPropagation()}>
                <CategoryPicker txn={t} />
              </td>
              {compact ? null : <td className="truncate py-2.5 text-[13px] text-ink-2">{t.account_name}</td>}
              <td className="py-2.5 pr-5 text-right">
                <Amount value={t.amount} direction={t.direction} exact />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <TxnSheet txn={open} onClose={() => setOpen(null)} />
    </>
  );
}

function kindsFor(direction: Direction) {
  return direction === 'credit' ? ['income', 'transfer'] : ['expense', 'transfer'];
}

export function CategoryPicker({ txn, wide, onChanged }: { txn: Transaction; wide?: boolean; onChanged?: (t: Transaction) => void }) {
  const queryClient = useQueryClient();
  const categories = useCategories();
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState('');
  const options = useMemo(
    () =>
      (categories.data ?? [])
        .filter((c) => kindsFor(txn.direction).includes(c.kind))
        .filter((c) => c.name.toLowerCase().includes(filter.toLowerCase())),
    [categories.data, txn.direction, filter],
  );

  const change = useMutation({
    mutationFn: (slug: string) => patch<Transaction>(`/transactions/${txn.id}`, { category_slug: slug }),
    onSuccess: (t) => {
      onChanged?.(t);
      void queryClient.invalidateQueries();
      toast.success(`Filed under ${t.category_name}`, {
        description: t.merchant ? `FinAI will use this for ${t.merchant} from now on.` : undefined,
      });
    },
    onError: (e) => toast.error((e as ApiError).message),
  });

  return (
    <Popover.Root
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (!o) setFilter('');
      }}
    >
      <Popover.Trigger
        className={cx(
          'group inline-flex h-7 max-w-full items-center gap-1 rounded-md px-2 text-[13px] text-ink-2 transition-colors duration-150 hover:bg-raised hover:text-ink data-[popup-open]:bg-raised',
          wide && 'h-9 w-full justify-between px-3 shadow-[inset_0_0_0_1px_var(--color-line-strong)]',
        )}
        aria-label={`Category: ${txn.category_name}. Change`}
      >
        <span className="truncate">{txn.category_name}</span>
        <ChevronDown size={13} className="shrink-0 opacity-0 transition-opacity duration-150 group-hover:opacity-60 group-data-[popup-open]:opacity-60" />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={6} align="start" className="z-50">
          <Popover.Popup className="pop w-[240px] rounded-xl bg-card p-1 shadow-[var(--shadow-float)] outline-none">
            <input
              autoFocus
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && options[0]) {
                  change.mutate(options[0].slug);
                  setOpen(false);
                }
              }}
              placeholder="Category"
              className="mb-1 h-8 w-full rounded-md bg-raised px-2.5 text-[13px] outline-none placeholder:text-ink-3"
            />
            <div className="max-h-[260px] overflow-y-auto">
              {options.map((c) => (
                <button
                  key={c.slug}
                  type="button"
                  onClick={() => {
                    change.mutate(c.slug);
                    setOpen(false);
                  }}
                  className="flex h-8 w-full items-center justify-between rounded-md px-2.5 text-left text-[13px] hover:bg-raised focus-visible:bg-raised focus-visible:outline-none"
                >
                  {c.name}
                  {c.slug === txn.category_slug ? <Check size={14} className="text-accent" /> : null}
                </button>
              ))}
              {options.length === 0 ? <p className="px-2.5 py-2 text-[13px] text-ink-3">No category matches</p> : null}
            </div>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}

function TxnSheet({ txn, onClose }: { txn: Transaction | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const [last, setLast] = useState<Transaction | null>(null);
  const [edited, setEdited] = useState<Transaction | null>(null);
  if (txn && txn !== last) setLast(txn);
  const shown = txn ?? last;
  const t = edited && shown && edited.id === shown.id ? edited : shown;
  const decided = t ? decidedBy(t.category_source, t.category_confidence, t.merchant) : null;
  const unsure = t?.category_confidence != null && t.category_confidence < LOW_CONFIDENCE;

  const remove = useMutation({
    mutationFn: () => del(`/transactions/${t!.id}`),
    onSuccess: () => {
      void queryClient.invalidateQueries();
      toast.success('Transaction deleted');
      setConfirming(false);
      onClose();
    },
  });

  return (
    <Sheet
      open={!!txn}
      onOpenChange={(o) => {
        if (!o) {
          setConfirming(false);
          onClose();
        }
      }}
      title="Transaction"
    >
      {t ? (
        <div className="flex flex-col gap-6 p-5">
          <div className="flex flex-col gap-1">
            <span className="text-[15px] text-ink-2">{t.merchant ?? t.note ?? t.category_name}</span>
            <span className={cx('num text-[30px] leading-9 font-medium', t.direction === 'credit' && 'text-accent')}>
              {money(t.amount, { sign: t.direction, exact: true })}
            </span>
            <span className="text-[13px] text-ink-3">
              {longDate(t.txn_date)}
              {t.txn_time ? `, ${t.txn_time.slice(0, 5)}` : ''}
            </span>
          </div>

          {t.anomaly ? <Notice tone="warning">{t.anomaly}. Dismiss it on the Overview if you recognise it.</Notice> : null}

          <dl className="grid grid-cols-[120px_1fr] gap-x-4 gap-y-3 text-[13px]">
            <dt className="text-ink-3">Category</dt>
            <dd>
              <CategoryPicker txn={t} wide onChanged={setEdited} />
            </dd>
            {decided ? (
              <>
                <dt className="text-ink-3">Decided by</dt>
                <dd className="flex flex-col gap-1">
                  <span>{decided}</span>
                  {unsure ? (
                    <span className="text-[12px] text-ink-3">
                      Not sure it is right? Pick the category above and FinAI uses it for this merchant from now on.
                    </span>
                  ) : null}
                </dd>
              </>
            ) : null}
            <dt className="text-ink-3">Account</dt>
            <dd>{t.account_name}</dd>
            <dt className="text-ink-3">Channel</dt>
            <dd className="capitalize">{t.channel === 'ibft' ? 'Bank transfer (IBFT)' : t.channel === 'raast' ? 'Raast' : t.channel}</dd>
            <dt className="text-ink-3">Came from</dt>
            <dd>{SOURCE[t.created_via] ?? t.created_via}</dd>
            {t.note ? (
              <>
                <dt className="text-ink-3">Note</dt>
                <dd>{t.note}</dd>
              </>
            ) : null}
            {t.merchant_raw && t.merchant_raw !== t.merchant ? (
              <>
                <dt className="text-ink-3">As written</dt>
                <dd className="font-mono text-[12px] text-ink-2">{t.merchant_raw}</dd>
              </>
            ) : null}
          </dl>

          <div className="border-t border-line pt-5">
            {confirming ? (
              <div className="flex flex-col gap-3">
                <Notice tone="negative">Delete this transaction? This cannot be undone.</Notice>
                <div className="flex gap-2">
                  <Button onClick={() => setConfirming(false)}>Keep it</Button>
                  <Button kind="primary" className="bg-negative" busy={remove.isPending} onClick={() => remove.mutate()}>
                    Delete
                  </Button>
                </div>
              </div>
            ) : (
              <Button kind="ghost" icon={<Trash2 size={15} />} onClick={() => setConfirming(true)}>
                Delete transaction
              </Button>
            )}
          </div>
        </div>
      ) : null}
    </Sheet>
  );
}
