import { useMutation, useQueryClient } from '@tanstack/react-query';
import { FileText, MessageSquareText, PenLine, Upload } from 'lucide-react';
import { useRef, useState, type DragEvent } from 'react';
import { useNavigate } from 'react-router';
import { toast } from 'sonner';

import { ApiError, post } from '@/lib/api';
import { todayIso } from '@/lib/format';
import { useAccounts, useCategories } from '@/lib/queries';
import type { Account, Direction, ImportBatch, Transaction } from '@/lib/types';

import { Button, Dialog, Field, Notice, Select, Tabs } from './ui';
import { cx } from '@/lib/cx';

export type AddMode = 'sms' | 'statement' | 'manual';

const SAMPLE = `HBL: PKR 2,450.00 has been debited from your A/C **4821 for POS purchase at IMTIAZ SUPER MARKET on 05-Dec-26 14:32. Avl Bal PKR 45,210.55

Your OTP for online transaction of PKR 4,500 at DARAZ is 482910. Do not share it with anyone.

JazzCash: You have sent Rs 1,500.00 to Ahmed Khan 0300****567 on 06-Dec-2026 at 11:45 AM. TID: 012345678901.`;

export function AddDialog({ mode, onClose, onModeChange }: { mode: AddMode | null; onClose: () => void; onModeChange: (m: AddMode) => void }) {
  return (
    <Dialog
      open={mode !== null}
      onOpenChange={(o) => !o && onClose()}
      title="Add transactions"
      description="Nothing is saved until you check it."
      width={600}
    >
      <div className="flex flex-col gap-5">
        <Tabs<AddMode>
          value={mode ?? 'sms'}
          onChange={onModeChange}
          options={[
            { value: 'sms', label: 'Paste SMS', icon: <MessageSquareText size={14} /> },
            { value: 'statement', label: 'Statement', icon: <FileText size={14} /> },
            { value: 'manual', label: 'By hand', icon: <PenLine size={14} /> },
          ]}
        />
        {mode === 'statement' ? <StatementForm onDone={onClose} /> : mode === 'manual' ? <ManualForm onDone={onClose} /> : <SmsForm onDone={onClose} />}
      </div>
    </Dialog>
  );
}

function accountOptions(accounts: Account[] | undefined) {
  return [
    { value: '', label: 'Work it out from the messages' },
    ...(accounts ?? []).map((a) => ({ value: a.id, label: `${a.nickname ?? a.institution}${a.last4 ? ` ··${a.last4}` : ''}` })),
  ];
}

function SmsForm({ onDone }: { onDone: () => void }) {
  const navigate = useNavigate();
  const accounts = useAccounts();
  const [text, setText] = useState('');
  const [account, setAccount] = useState('');
  const read = useMutation({
    mutationFn: () => post<ImportBatch>('/imports/sms', { text, account_id: account || null, received_on: todayIso() }),
    onSuccess: (batch) => {
      onDone();
      navigate(`/imports/${batch.id}`);
    },
  });
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        read.mutate();
      }}
    >
      <Field label="Messages" hint="Leave an empty line between messages. OTPs, offers and failed payments are skipped.">
        <textarea
          className="input min-h-[200px] resize-y font-mono text-[13px]"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Paste SMS from your bank, JazzCash or Easypaisa"
          autoFocus
        />
      </Field>
      <Field label="Account">
        <Select label="Account" value={account} onChange={(v) => setAccount(v ?? '')} options={accountOptions(accounts.data)} />
      </Field>
      {read.error ? <Notice tone="negative">{(read.error as ApiError).message}</Notice> : null}
      <div className="flex items-center justify-between gap-3">
        <button type="button" className="text-[13px] text-ink-3 underline-offset-4 hover:text-ink hover:underline" onClick={() => setText(SAMPLE)}>
          Use example messages
        </button>
        <Button kind="primary" type="submit" busy={read.isPending} disabled={!text.trim()}>
          Read messages
        </Button>
      </div>
    </form>
  );
}

function StatementForm({ onDone }: { onDone: () => void }) {
  const navigate = useNavigate();
  const accounts = useAccounts();
  const input = useRef<HTMLInputElement>(null);
  const [account, setAccount] = useState('');
  const [dragging, setDragging] = useState(false);
  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append('file', file);
      if (account) form.append('account_id', account);
      return post<ImportBatch>('/imports/statement', form);
    },
    onSuccess: (batch) => {
      onDone();
      navigate(`/imports/${batch.id}`);
    },
  });

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files[0];
    if (file) upload.mutate(file);
  };

  return (
    <div className="flex flex-col gap-4">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cx(
          'flex h-44 flex-col items-center justify-center gap-2 rounded-xl border border-dashed text-center transition-colors duration-150',
          dragging ? 'border-accent bg-accent-soft' : 'border-line-strong bg-raised/50 hover:bg-raised',
        )}
      >
        {upload.isPending ? (
          <span className="text-[14px] text-ink-2">Reading the statement…</span>
        ) : (
          <>
            <Upload size={20} className="text-ink-3" />
            <span className="text-[14px] font-medium">Drop a PDF or CSV statement, or choose a file</span>
            <span className="text-[13px] text-ink-3">Every row is checked against the running balance</span>
          </>
        )}
      </button>
      <input
        ref={input}
        type="file"
        accept=".pdf,.csv,application/pdf,text/csv"
        className="hidden"
        onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])}
      />
      <Field label="Account">
        <Select label="Account" value={account} onChange={(v) => setAccount(v ?? '')} options={accountOptions(accounts.data).map((o, i) => (i === 0 ? { ...o, label: 'Decide after reading' } : o))} />
      </Field>
      {upload.error ? <Notice tone="negative">{(upload.error as ApiError).message}</Notice> : null}
    </div>
  );
}

function ManualForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const accounts = useAccounts();
  const categories = useCategories();
  const [direction, setDirection] = useState<Direction>('debit');
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState(todayIso());
  const [merchant, setMerchant] = useState('');
  const [note, setNote] = useState('');
  const [account, setAccount] = useState<string | null>(null);
  const [category, setCategory] = useState<string | null>(null);

  const clean = amount.replace(/,/g, '');
  const validAmount = /^\d+(\.\d{1,2})?$/.test(clean) && Number(clean) > 0;

  const save = useMutation({
    mutationFn: async () => {
      let accountId = account ?? accounts.data?.find((a) => a.kind === 'cash')?.id ?? accounts.data?.[0]?.id;
      if (!accountId) accountId = (await post<Account>('/accounts', { kind: 'cash', institution: 'Cash', nickname: 'Cash in hand' })).id;
      return post<Transaction>('/transactions', {
        account_id: accountId,
        txn_date: date,
        amount: clean,
        direction,
        channel: 'cash',
        merchant_raw: merchant.trim() || null,
        note: note.trim() || null,
        category_slug: category,
      });
    },
    onSuccess: (t) => {
      void queryClient.invalidateQueries();
      toast.success(`Saved ${t.merchant ?? t.category_name}`, { description: `Filed under ${t.category_name}` });
      onDone();
    },
  });

  const catOptions = [
    { value: '', label: 'Decide for me' },
    ...(categories.data ?? [])
      .filter((c) => (direction === 'credit' ? c.kind === 'income' : c.kind !== 'income'))
      .map((c) => ({ value: c.slug, label: c.name })),
  ];

  return (
    <form
      className="grid grid-cols-2 gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <div className="col-span-2">
        <Tabs<Direction>
          value={direction}
          onChange={(d) => {
            setDirection(d);
            setCategory(null);
          }}
          options={[
            { value: 'debit', label: 'Money out' },
            { value: 'credit', label: 'Money in' },
          ]}
        />
      </div>
      <Field label="Amount (Rs)" error={amount && !validAmount ? 'Enter an amount like 1250 or 1250.50' : null}>
        <input className="input num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="0" autoFocus />
      </Field>
      <Field label="Date">
        <input className="input num" type="date" value={date} max={todayIso()} onChange={(e) => setDate(e.target.value)} />
      </Field>
      <Field label={direction === 'debit' ? 'Paid to' : 'Received from'}>
        <input className="input" value={merchant} onChange={(e) => setMerchant(e.target.value)} placeholder="Optional" />
      </Field>
      <Field label="Note">
        <input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. ammi ko, kiraya" />
      </Field>
      <Field label="Account">
        <Select
          label="Account"
          value={account ?? accounts.data?.find((a) => a.kind === 'cash')?.id ?? accounts.data?.[0]?.id ?? null}
          onChange={setAccount}
          options={(accounts.data ?? []).map((a) => ({ value: a.id, label: `${a.nickname ?? a.institution}${a.last4 ? ` ··${a.last4}` : ''}` }))}
          placeholder="Cash in hand"
        />
      </Field>
      <Field label="Category">
        <Select label="Category" value={category ?? ''} onChange={(v) => setCategory(v || null)} options={catOptions} />
      </Field>
      {save.error ? (
        <div className="col-span-2">
          <Notice tone="negative">{(save.error as ApiError).message}</Notice>
        </div>
      ) : null}
      <div className="col-span-2 flex justify-end">
        <Button kind="primary" type="submit" busy={save.isPending} disabled={!validAmount || !date}>
          Save transaction
        </Button>
      </div>
    </form>
  );
}
