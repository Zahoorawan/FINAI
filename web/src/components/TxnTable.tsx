import { Popover } from '@base-ui/react/popover';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, ChevronDown, Pencil, Trash2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { toast } from 'sonner';

import { ApiError, del, patch } from '@/lib/api';
import { decidedBy, LOW_CONFIDENCE, longDate, money, shortDate, todayIso } from '@/lib/format';
import { useAccounts, useCategories } from '@/lib/queries';
import type { Channel, Direction, Transaction } from '@/lib/types';

import { Amount, Button, Field, Notice, Select, Sheet, Skeleton, Tabs } from './ui';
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
  const [mode, setMode] = useState<SheetMode>('view');
  const show = (t: Transaction, m: SheetMode = 'view') => {
    setMode(m);
    setOpen(t);
  };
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
            <th className="w-[140px] py-2 pr-2 text-right font-normal">Amount</th>
            <th className="w-[76px] py-2 pr-4 font-normal">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr
              key={t.id}
              tabIndex={0}
              onClick={() => show(t)}
              onKeyDown={(e) => e.key === 'Enter' && e.target === e.currentTarget && show(t)}
              className="group/row row-hover cursor-default border-t border-line outline-none focus-visible:bg-raised"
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
              <td className="py-2.5 pr-2 text-right">
                <Amount value={t.amount} direction={t.direction} exact />
              </td>
              <td className="py-2 pr-4" onClick={(e) => e.stopPropagation()}>
                <div className="flex justify-end gap-0.5 opacity-0 transition-opacity duration-150 group-hover/row:opacity-100 group-focus-within/row:opacity-100 focus-within:opacity-100">
                  <button type="button" className="row-action" onClick={() => show(t, 'edit')} aria-label={`Edit ${t.merchant ?? t.note ?? 'transaction'}`} title="Edit">
                    <Pencil size={14} />
                  </button>
                  <button type="button" className="row-action hover:text-negative" onClick={() => show(t, 'delete')} aria-label={`Delete ${t.merchant ?? t.note ?? 'transaction'}`} title="Delete">
                    <Trash2 size={14} />
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <TxnSheet txn={open} mode={mode} onMode={setMode} onClose={() => setOpen(null)} />
    </>
  );
}

type SheetMode = 'view' | 'edit' | 'delete';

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

function TxnSheet({ txn, mode, onMode, onClose }: { txn: Transaction | null; mode: SheetMode; onMode: (m: SheetMode) => void; onClose: () => void }) {
  const queryClient = useQueryClient();
  const confirming = mode === 'delete';
  const setConfirming = (on: boolean) => onMode(on ? 'delete' : 'view');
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
    onError: (e) => toast.error((e as ApiError).message || 'Could not delete this transaction'),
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
      title={mode === 'edit' ? 'Edit transaction' : 'Transaction'}
    >
      {t && mode === 'edit' ? (
        <EditForm
          key={t.id}
          txn={t}
          onCancel={() => onMode('view')}
          onSaved={(saved) => {
            setEdited(saved);
            onMode('view');
          }}
        />
      ) : t ? (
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

          <div className="flex flex-col gap-3 border-t border-line pt-5">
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
              <div className="flex gap-2">
                <Button icon={<Pencil size={15} />} onClick={() => onMode('edit')}>
                  Edit
                </Button>
                <Button kind="ghost" icon={<Trash2 size={15} />} onClick={() => setConfirming(true)}>
                  Delete
                </Button>
              </div>
            )}
          </div>
        </div>
      ) : null}
    </Sheet>
  );
}

const CHANNELS: { value: Channel; label: string }[] = [
  { value: 'cash', label: 'Cash' },
  { value: 'card', label: 'Card' },
  { value: 'ibft', label: 'Bank transfer (IBFT)' },
  { value: 'raast', label: 'Raast' },
  { value: 'wallet', label: 'Mobile wallet' },
  { value: 'atm', label: 'ATM' },
  { value: 'bill', label: 'Bill payment' },
  { value: 'other', label: 'Other' },
];

function EditForm({ txn, onCancel, onSaved }: { txn: Transaction; onCancel: () => void; onSaved: (t: Transaction) => void }) {
  const queryClient = useQueryClient();
  const accounts = useAccounts();
  const categories = useCategories();
  const [direction, setDirection] = useState<Direction>(txn.direction);
  const [amount, setAmount] = useState(String(Number(txn.amount)));
  const [date, setDate] = useState(txn.txn_date);
  const [merchant, setMerchant] = useState(txn.merchant_raw ?? '');
  const [note, setNote] = useState(txn.note ?? '');
  const [account, setAccount] = useState(txn.account_id);
  const [channel, setChannel] = useState<Channel>(txn.channel);
  const [category, setCategory] = useState(txn.category_slug);

  const clean = amount.replace(/,/g, '').trim();
  const validAmount = /^\d+(\.\d{1,2})?$/.test(clean) && Number(clean) > 0;
  const catOptions = (categories.data ?? [])
    .filter((c) => kindsFor(direction).includes(c.kind))
    .map((c) => ({ value: c.slug, label: c.name }));
  const categoryOk = catOptions.some((o) => o.value === category);

  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {};
      if (direction !== txn.direction) body.direction = direction;
      if (Number(clean) !== Number(txn.amount)) body.amount = clean;
      if (date !== txn.txn_date) body.txn_date = date;
      if (merchant.trim() !== (txn.merchant_raw ?? '')) body.merchant_raw = merchant.trim() || null;
      if (note.trim() !== (txn.note ?? '')) body.note = note.trim() || null;
      if (account !== txn.account_id) body.account_id = account;
      if (channel !== txn.channel) body.channel = channel;
      if (category !== txn.category_slug) body.category_slug = category;
      return patch<Transaction>(`/transactions/${txn.id}`, body);
    },
    onSuccess: (t) => {
      void queryClient.invalidateQueries();
      toast.success('Transaction updated');
      onSaved(t);
    },
  });

  return (
    <form
      className="flex flex-col gap-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <Tabs<Direction>
        value={direction}
        onChange={setDirection}
        options={[
          { value: 'debit', label: 'Money out' },
          { value: 'credit', label: 'Money in' },
        ]}
      />
      <div className="grid grid-cols-2 gap-4">
        <Field label="Amount (Rs)" error={amount && !validAmount ? 'Enter an amount like 1250 or 1250.50' : null}>
          <input className="input num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} autoFocus />
        </Field>
        <Field label="Date">
          <input className="input num" type="date" value={date} max={todayIso()} onChange={(e) => setDate(e.target.value)} />
        </Field>
      </div>
      <Field label={direction === 'debit' ? 'Paid to' : 'Received from'}>
        <input className="input" value={merchant} onChange={(e) => setMerchant(e.target.value)} placeholder="Optional" />
      </Field>
      <Field label="Note">
        <input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Optional" />
      </Field>
      <Field label="Category" error={categoryOk ? null : 'Pick a category that fits money ' + (direction === 'debit' ? 'out' : 'in')}>
        <Select label="Category" value={categoryOk ? category : null} onChange={(v) => v && setCategory(v)} options={catOptions} placeholder="Choose a category" />
      </Field>
      <div className="grid grid-cols-2 gap-4">
        <Field label="Account">
          <Select
            label="Account"
            value={account}
            onChange={(v) => v && setAccount(v)}
            options={(accounts.data ?? []).map((a) => ({ value: a.id, label: `${a.nickname ?? a.institution}${a.last4 ? ` ··${a.last4}` : ''}` }))}
          />
        </Field>
        <Field label="Paid by">
          <Select label="Paid by" value={channel} onChange={(v) => v && setChannel(v as Channel)} options={CHANNELS} />
        </Field>
      </div>
      {save.error ? <Notice tone="negative">{(save.error as ApiError).message}</Notice> : null}
      <div className="flex justify-end gap-2 border-t border-line pt-4">
        <Button onClick={onCancel}>Cancel</Button>
        <Button kind="primary" type="submit" busy={save.isPending} disabled={!validAmount || !date || !categoryOk}>
          Save changes
        </Button>
      </div>
    </form>
  );
}
