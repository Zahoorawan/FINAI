import * as DocumentPicker from 'expo-document-picker';
import { router } from 'expo-router';
import { FileUp } from 'lucide-react-native';
import { useState } from 'react';
import { Platform, View } from 'react-native';

import { ApiError, post } from '@/lib/api';
import { todayIso } from '@/lib/format';
import type { Account, Category, Direction, ImportBatch, Transaction } from '@/lib/types';
import { useQuery } from '@/lib/useQuery';
import { Button, Card, Chip, ChipRow, Field, Notice, Screen, Segmented, Text } from '@/ui/primitives';
import { color, space } from '@/ui/theme';

type Mode = 'sms' | 'statement' | 'manual';

export default function Add() {
  const [mode, setMode] = useState<Mode>('sms');
  return (
    <Screen>
      <Segmented<Mode>
        value={mode}
        onChange={setMode}
        options={[
          { value: 'sms', label: 'Paste SMS' },
          { value: 'statement', label: 'Statement' },
          { value: 'manual', label: 'By hand' },
        ]}
      />
      {mode === 'sms' ? <SmsForm /> : mode === 'statement' ? <StatementForm /> : <ManualForm />}
    </Screen>
  );
}

function AccountPicker({ value, onChange, optional }: { value: string | null; onChange: (id: string | null) => void; optional?: boolean }) {
  const { data } = useQuery<Account[]>('/accounts');
  if (!data || data.length === 0) return null;
  return (
    <View style={{ gap: space[2] }}>
      <Text variant="label">Account</Text>
      <ChipRow>
        {optional ? <Chip label="Work it out" selected={value === null} onPress={() => onChange(null)} /> : null}
        {data.map((a) => (
          <Chip
            key={a.id}
            label={a.nickname ?? `${a.institution}${a.last4 ? ` ··${a.last4}` : ''}`}
            selected={value === a.id}
            onPress={() => onChange(a.id)}
          />
        ))}
      </ChipRow>
      {optional ? (
        <Text variant="caption" tone="muted">
          FinAI matches the last four digits in each message. New accounts are added for you.
        </Text>
      ) : null}
    </View>
  );
}

function SmsForm() {
  const [text, setText] = useState('');
  const [accountId, setAccountId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function read() {
    setBusy(true);
    setError(null);
    try {
      const batch = await post<ImportBatch>('/imports/sms', { text, account_id: accountId, received_on: todayIso() });
      router.replace(`/import/${batch.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not read these messages');
      setBusy(false);
    }
  }

  return (
    <View style={{ gap: space[5] }}>
      <Field
        label="Messages"
        multiline
        value={text}
        onChangeText={setText}
        placeholder={'PKR 2,450.00 has been debited from your A/C **1234 at IMTIAZ…\n\nYou have sent Rs 1,500 to…'}
        hint="Paste one or more SMS. Leave an empty line between messages. OTPs and offers are skipped."
      />
      <AccountPicker value={accountId} onChange={setAccountId} optional />
      {error ? <Notice tone="negative">{error}</Notice> : null}
      <Button label="Read messages" onPress={read} busy={busy} disabled={!text.trim()} />
    </View>
  );
}

function StatementForm() {
  const [accountId, setAccountId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pick() {
    setError(null);
    const result = await DocumentPicker.getDocumentAsync({
      type: ['application/pdf', 'text/csv', 'text/comma-separated-values', 'application/vnd.ms-excel'],
      copyToCacheDirectory: true,
    });
    if (result.canceled) return;
    const asset = result.assets[0];
    const form = new FormData();
    if (Platform.OS === 'web' && asset.file) {
      form.append('file', asset.file, asset.name);
    } else {
      form.append('file', { uri: asset.uri, name: asset.name, type: asset.mimeType ?? 'application/octet-stream' } as unknown as Blob);
    }
    if (accountId) form.append('account_id', accountId);
    setBusy(true);
    try {
      const batch = await post<ImportBatch>('/imports/statement', form);
      router.replace(`/import/${batch.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not read this statement');
      setBusy(false);
    }
  }

  return (
    <View style={{ gap: space[5] }}>
      <Card style={{ gap: space[2] }}>
        <Text variant="label">PDF or CSV from your bank</Text>
        <Text variant="caption" tone="secondary">
          FinAI reads each row and checks the running balance, so a missed or misread row shows up before anything is saved.
        </Text>
      </Card>
      <AccountPicker value={accountId} onChange={setAccountId} optional />
      {error ? <Notice tone="negative">{error}</Notice> : null}
      <Button label="Choose file" icon={<FileUp size={18} color={color.onAccent} />} onPress={pick} busy={busy} />
    </View>
  );
}

function ManualForm() {
  const accounts = useQuery<Account[]>('/accounts');
  const categories = useQuery<Category[]>('/categories');
  const [direction, setDirection] = useState<Direction>('debit');
  const [amount, setAmount] = useState('');
  const [date, setDate] = useState(todayIso());
  const [merchant, setMerchant] = useState('');
  const [note, setNote] = useState('');
  const [accountId, setAccountId] = useState<string | null>(null);
  const [category, setCategory] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const validAmount = /^\d+(\.\d{1,2})?$/.test(amount.replace(/,/g, '')) && Number(amount.replace(/,/g, '')) > 0;
  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(date);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      let account = accountId ?? accounts.data?.[0]?.id ?? null;
      if (!account) account = (await post<Account>('/accounts', { kind: 'cash', institution: 'Cash' })).id;
      await post<Transaction>('/transactions', {
        account_id: account,
        txn_date: date,
        amount: amount.replace(/,/g, ''),
        direction,
        channel: 'cash',
        merchant_raw: merchant.trim() || null,
        note: note.trim() || null,
        category_slug: category,
      });
      router.back();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not save');
      setBusy(false);
    }
  }

  const shown = (categories.data ?? []).filter((c) => (direction === 'credit' ? c.kind === 'income' : c.kind !== 'income'));

  return (
    <View style={{ gap: space[5] }}>
      <Segmented<Direction>
        value={direction}
        onChange={(d) => {
          setDirection(d);
          setCategory(null);
        }}
        options={[
          { value: 'debit', label: 'Spent' },
          { value: 'credit', label: 'Received' },
        ]}
      />
      <Field
        label="Amount in rupees"
        value={amount}
        onChangeText={setAmount}
        keyboardType="decimal-pad"
        inputMode="decimal"
        placeholder="0"
        error={amount && !validAmount ? 'Enter an amount like 1250 or 1250.50' : null}
      />
      <Field label="Date" value={date} onChangeText={setDate} placeholder="YYYY-MM-DD" error={date && !validDate ? 'Use YYYY-MM-DD' : null} />
      <Field label={direction === 'debit' ? 'Paid to' : 'Received from'} value={merchant} onChangeText={setMerchant} placeholder="Optional" />
      <Field label="Note" value={note} onChangeText={setNote} placeholder="Optional, e.g. ammi ko, kiraya" />
      <AccountPicker value={accountId ?? accounts.data?.[0]?.id ?? null} onChange={setAccountId} />
      <View style={{ gap: space[2] }}>
        <Text variant="label">Category</Text>
        <ChipRow>
          <Chip label="Decide for me" selected={category === null} onPress={() => setCategory(null)} />
          {shown.map((c) => (
            <Chip key={c.slug} label={c.name} selected={category === c.slug} onPress={() => setCategory(c.slug)} />
          ))}
        </ChipRow>
      </View>
      {error ? <Notice tone="negative">{error}</Notice> : null}
      <Button label="Save" onPress={save} busy={busy} disabled={!validAmount || !validDate} />
    </View>
  );
}
