import { router } from 'expo-router';
import { Plus } from 'lucide-react-native';
import { View } from 'react-native';

import { useAuth } from '@/lib/auth';
import { change, money, monthName } from '@/lib/format';
import type { MonthSummary, Transaction } from '@/lib/types';
import { useQuery } from '@/lib/useQuery';
import { CategoryBars } from '@/ui/CategoryBars';
import { LedgerPage, LedgerRow } from '@/ui/ledger';
import { Amount, Button, Card, Loading, Notice, Screen, SectionTitle, Text } from '@/ui/primitives';
import { color, space } from '@/ui/theme';

export default function Home() {
  const { user, signOut } = useAuth();
  const now = new Date();
  const year = now.getFullYear();
  const month = now.getMonth() + 1;
  const summary = useQuery<MonthSummary>(`/summary/month?year=${year}&month=${month}`);
  const recent = useQuery<Transaction[]>('/transactions?limit=5');

  const s = summary.data;
  const previousLabel = monthName(month === 1 ? year - 1 : year, month === 1 ? 12 : month - 1).split(' ')[0];
  const empty = recent.data?.length === 0;

  return (
    <Screen>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text variant="page">{monthName(year, month)}</Text>
        <Button kind="quiet" label="Sign out" onPress={signOut} accessibilityHint={`Signed in as ${user?.email ?? ''}`} />
      </View>

      {summary.error ? <Notice tone="negative">{summary.error}</Notice> : null}
      {!s && summary.loading ? <Loading /> : null}

      {s && !empty ? (
        <Card style={{ gap: space[5] }}>
          <View style={{ gap: space[1] }}>
            <Text variant="caption" tone="secondary">
              Spent so far
            </Text>
            <Amount size={36} style={{ fontFamily: 'IBMPlexMono_500Medium', lineHeight: 42 }}>
              {money(s.spent)}
            </Amount>
            <Text variant="caption" tone="muted">
              {change(s.spent, s.spent_previous, previousLabel) ?? 'Nothing to compare with last month yet'}
              {Number(s.income) > 0 ? `  ·  ${money(s.income)} came in` : ''}
            </Text>
          </View>
          {s.categories.length ? (
            <View style={{ gap: space[3], borderTopWidth: 1, borderTopColor: color.hairline, paddingTop: space[4] }}>
              <Text variant="label" tone="secondary">
                By category
              </Text>
              <CategoryBars rows={s.categories} previousLabel={previousLabel} />
            </View>
          ) : null}
        </Card>
      ) : null}

      {empty ? (
        <Card style={{ gap: space[4] }}>
          <Text variant="title">Start your ledger</Text>
          <Text tone="secondary">
            Paste a few bank or JazzCash and Easypaisa SMS, upload a statement, or add an expense by hand. You check every row before it is
            saved.
          </Text>
          <Button label="Add transactions" icon={<Plus size={18} color={color.onAccent} />} onPress={() => router.push('/add')} />
        </Card>
      ) : (
        <View style={{ gap: space[3] }}>
          <SectionTitle
            action={<Button kind="quiet" label="Add" icon={<Plus size={16} color={color.accent} />} onPress={() => router.push('/add')} />}
          >
            Latest
          </SectionTitle>
          {recent.data ? (
            <LedgerPage>
              {recent.data.map((t, i) => (
                <LedgerRow
                  key={t.id}
                  date={t.txn_date}
                  title={t.merchant ?? t.note ?? t.category_name}
                  subtitle={t.category_name}
                  amount={t.amount}
                  direction={t.direction}
                  last={i === recent.data!.length - 1}
                  onPress={() => router.push(`/transaction/${t.id}`)}
                />
              ))}
            </LedgerPage>
          ) : (
            <Loading />
          )}
        </View>
      )}
    </Screen>
  );
}
