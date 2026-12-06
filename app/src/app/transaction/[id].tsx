import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { ApiError, del, patch } from '@/lib/api';
import { day, money } from '@/lib/format';
import type { Category, Transaction } from '@/lib/types';
import { useQuery } from '@/lib/useQuery';
import { Amount, Button, Card, Chip, ChipRow, Loading, Notice, Screen, Text } from '@/ui/primitives';
import { space } from '@/ui/theme';

const SOURCE: Record<string, string> = {
  sms: 'SMS',
  pdf: 'PDF statement',
  csv: 'CSV statement',
  manual: 'Added by hand',
  whatsapp: 'WhatsApp',
  voice: 'Voice',
};

export default function TransactionDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const row = useQuery<Transaction>(`/transactions/${id}`);
  const categories = useQuery<Category[]>('/categories');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [override, setOverride] = useState<Transaction | null>(null);

  const t = override ?? row.data;
  if (!t) return <Screen>{row.loading ? <Loading /> : <Notice>This transaction is no longer in your ledger.</Notice>}</Screen>;

  async function setCategory(slug: string) {
    setBusy(slug);
    setError(null);
    try {
      setOverride(await patch<Transaction>(`/transactions/${t!.id}`, { category_slug: slug }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not change the category');
    } finally {
      setBusy(null);
    }
  }

  async function remove() {
    setBusy('delete');
    try {
      await del(`/transactions/${t!.id}`);
      router.back();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not delete');
      setBusy(null);
    }
  }

  const options = (categories.data ?? []).filter((c) => (t.direction === 'credit' ? c.kind === 'income' : c.kind !== 'income'));

  return (
    <Screen>
      <View style={{ gap: space[2] }}>
        <Text variant="title">{t.merchant ?? t.note ?? t.category_name}</Text>
        <Amount size={28} tone={t.direction === 'credit' ? 'accent' : 'primary'}>
          {money(t.amount, t.direction)}
        </Amount>
        <Text tone="secondary">
          {day(t.txn_date)}
          {t.txn_time ? `, ${t.txn_time.slice(0, 5)}` : ''} · {t.account_name} · {SOURCE[t.created_via] ?? t.created_via}
        </Text>
        {t.note && t.merchant ? <Text tone="secondary">{t.note}</Text> : null}
        {t.merchant_raw && t.merchant_raw !== t.merchant ? (
          <Text variant="caption" tone="muted">
            As written: {t.merchant_raw}
          </Text>
        ) : null}
      </View>

      <Card style={{ gap: space[3] }}>
        <Text variant="label">Category</Text>
        <Text variant="caption" tone="muted">
          FinAI remembers your choice for this merchant.
        </Text>
        <ChipRow>
          {options.map((c) => (
            <Chip key={c.slug} label={c.name} selected={t.category_slug === c.slug} onPress={() => void setCategory(c.slug)} />
          ))}
        </ChipRow>
      </Card>

      {error ? <Notice tone="negative">{error}</Notice> : null}
      {confirmDelete ? (
        <Card style={{ gap: space[3] }}>
          <Text>Delete this transaction? This cannot be undone.</Text>
          <View style={{ flexDirection: 'row', gap: space[2] }}>
            <Button kind="secondary" label="Keep it" onPress={() => setConfirmDelete(false)} style={{ flex: 1 }} />
            <Button label="Delete" onPress={remove} busy={busy === 'delete'} style={{ flex: 1 }} />
          </View>
        </Card>
      ) : (
        <Button kind="secondary" label="Delete transaction" onPress={() => setConfirmDelete(true)} />
      )}
    </Screen>
  );
}
