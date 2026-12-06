import { router } from 'expo-router';
import { Download, Plus } from 'lucide-react-native';
import { useMemo, useState } from 'react';
import { Platform, View } from 'react-native';

import { API_URL } from '@/lib/api';
import { readToken } from '@/lib/storage';
import type { Transaction } from '@/lib/types';
import { useQuery } from '@/lib/useQuery';
import { LedgerPage, LedgerRow } from '@/ui/ledger';
import { Button, Field, Loading, Notice, Screen, Text } from '@/ui/primitives';
import { color, space } from '@/ui/theme';

/** Web only for now: the browser saves the file. On Android this will use the share sheet. */
async function exportCsv() {
  const token = await readToken();
  const response = await fetch(`${API_URL}/transactions/export.csv`, { headers: { Authorization: `Bearer ${token}` } });
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = 'finai-transactions.csv';
  a.click();
  URL.revokeObjectURL(url);
}

export default function Transactions() {
  const [search, setSearch] = useState('');
  const path = useMemo(() => `/transactions?limit=200${search.trim() ? `&q=${encodeURIComponent(search.trim())}` : ''}`, [search]);
  const { data, error, loading } = useQuery<Transaction[]>(path);

  return (
    <Screen>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text variant="page">Transactions</Text>
        <View style={{ flexDirection: 'row' }}>
          {Platform.OS === 'web' ? (
            <Button kind="quiet" label="Export" icon={<Download size={16} color={color.accent} />} onPress={exportCsv} />
          ) : null}
          <Button kind="quiet" label="Add" icon={<Plus size={16} color={color.accent} />} onPress={() => router.push('/add')} />
        </View>
      </View>
      <Field label="Search" value={search} onChangeText={setSearch} placeholder="Merchant or note" autoCapitalize="none" />
      {error ? <Notice tone="negative">{error}</Notice> : null}
      {!data && loading ? <Loading /> : null}
      {data && data.length === 0 ? <Text tone="secondary">{search ? 'Nothing matches that search.' : 'No transactions yet.'}</Text> : null}
      {data && data.length > 0 ? (
        <LedgerPage>
          {data.map((t, i) => (
            <LedgerRow
              key={t.id}
              date={t.txn_date}
              title={t.merchant ?? t.note ?? t.category_name}
              subtitle={`${t.category_name} · ${t.account_name}`}
              amount={t.amount}
              direction={t.direction}
              last={i === data.length - 1}
              onPress={() => router.push(`/transaction/${t.id}`)}
            />
          ))}
        </LedgerPage>
      ) : null}
      <View style={{ height: space[8] }} />
    </Screen>
  );
}
