import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, View } from 'react-native';

import { ApiError, del, post } from '@/lib/api';
import { money } from '@/lib/format';
import type { Category, ImportBatch, ImportRow } from '@/lib/types';
import { useQuery } from '@/lib/useQuery';
import { LedgerPage, LedgerRow } from '@/ui/ledger';
import { Button, Card, Chip, ChipRow, Loading, Notice, Screen, SectionTitle, Text } from '@/ui/primitives';
import { color, space } from '@/ui/theme';

const SKIP_REASON: Record<string, string> = {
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

export default function ImportPreview() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const batch = useQuery<ImportBatch>(`/imports/${id}`);
  const categories = useQuery<Category[]>('/categories');
  const [rows, setRows] = useState<RowState[]>([]);
  const [editing, setEditing] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (batch.data && rows.length === 0) {
      setRows(batch.data.rows.map((r) => ({ include: !r.duplicate, category: r.category_slug })));
    }
  }, [batch.data, rows.length]);

  const b = batch.data;
  if (!b) return <Screen>{batch.error ? <Notice tone="negative">{batch.error}</Notice> : <Loading />}</Screen>;

  const names = Object.fromEntries((categories.data ?? []).map((c) => [c.slug, c.name]));
  const chosen = rows.filter((r) => r.include).length;
  const recon = b.summary.reconciliation;
  const skipped = b.summary.skipped ?? [];

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const edits = rows.map((r, index) => ({
        index,
        include: r.include,
        category_slug: r.category !== b!.rows[index].category_slug ? r.category : null,
      }));
      await post(`/imports/${b!.id}/commit`, { edits });
      router.replace('/transactions');
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not save');
      setBusy(false);
    }
  }

  async function discard() {
    await del(`/imports/${b!.id}`).catch(() => undefined);
    router.back();
  }

  const update = (index: number, change: Partial<RowState>) => setRows((prev) => prev.map((r, i) => (i === index ? { ...r, ...change } : r)));

  return (
    <Screen>
      <View style={{ gap: space[2] }}>
        <Text variant="title">
          {b.rows.length === 0 ? 'No transactions found' : `${b.rows.length} ${b.rows.length === 1 ? 'transaction' : 'transactions'} found`}
        </Text>
        <Text tone="secondary">
          {b.source === 'sms'
            ? `From ${b.summary.messages ?? 0} messages. Untick anything you do not want saved, and tap a category to change it.`
            : `From ${b.filename}. Untick anything you do not want saved, and tap a category to change it.`}
        </Text>
      </View>

      {recon ? <ReconciliationCard recon={recon} /> : null}

      {b.status !== 'preview' ? <Notice>This import was already handled.</Notice> : null}

      {b.rows.length > 0 ? (
        <LedgerPage>
          {b.rows.map((row, i) => (
            <View key={i}>
              <LedgerRow
                date={row.txn.txn_date}
                title={row.txn.merchant_raw ?? row.txn.institution ?? 'Unknown'}
                subtitle={subtitle(row, names[rows[i]?.category ?? row.category_slug])}
                flag={rowFlag(row)}
                amount={row.txn.amount}
                direction={row.txn.direction}
                dim={!rows[i]?.include}
                last={i === b.rows.length - 1 && editing !== i}
                onPress={() => setEditing(editing === i ? null : i)}
                right={<IncludeToggle on={!!rows[i]?.include} onToggle={() => update(i, { include: !rows[i]?.include })} />}
              />
              {editing === i ? (
                <View style={{ paddingLeft: 76, paddingRight: space[4], paddingBottom: space[4], gap: space[2] }}>
                  <Text variant="caption" tone="secondary">
                    Category
                  </Text>
                  <ChipRow>
                    {(categories.data ?? [])
                      .filter((c) => (row.txn.direction === 'credit' ? c.kind === 'income' : c.kind !== 'income'))
                      .map((c) => (
                        <Chip
                          key={c.slug}
                          label={c.name}
                          selected={rows[i]?.category === c.slug}
                          onPress={() => {
                            update(i, { category: c.slug });
                            setEditing(null);
                          }}
                        />
                      ))}
                  </ChipRow>
                </View>
              ) : null}
            </View>
          ))}
        </LedgerPage>
      ) : null}

      {skipped.length ? (
        <View style={{ gap: space[2] }}>
          <SectionTitle>{`Skipped ${skipped.length}`}</SectionTitle>
          {skipped.map((s, i) => (
            <Card key={i} style={{ gap: space[1], padding: space[4] }}>
              <Text variant="meta" tone="muted">
                {SKIP_REASON[s.kind] ?? s.kind}
              </Text>
              <Text variant="caption" tone="secondary" numberOfLines={3}>
                {s.text}
              </Text>
            </Card>
          ))}
        </View>
      ) : null}

      {error ? <Notice tone="negative">{error}</Notice> : null}
      {b.status === 'preview' ? (
        <View style={{ gap: space[2] }}>
          <Button label={chosen ? `Save ${chosen}` : 'Nothing to save'} onPress={save} busy={busy} disabled={!chosen} />
          <Button kind="secondary" label="Discard" onPress={discard} />
        </View>
      ) : null}
      <View style={{ height: space[8] }} />
    </Screen>
  );
}

function subtitle(row: ImportRow, categoryName: string | undefined): string {
  const parts = [categoryName ?? row.category_slug];
  if (row.txn.institution) parts.push(row.txn.institution + (row.txn.account_hint ? ` ··${row.txn.account_hint}` : ''));
  return parts.join(' · ');
}

function rowFlag(row: ImportRow): string | undefined {
  if (row.duplicate) return 'Already in your ledger';
  return row.txn.issues[0];
}

function IncludeToggle({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityState={{ checked: on }}
      accessibilityLabel="Include this row"
      onPress={onToggle}
      hitSlop={10}
      style={{
        width: 20,
        height: 20,
        borderRadius: 4,
        borderWidth: 1.5,
        borderColor: on ? color.accent : color.border,
        backgroundColor: on ? color.accent : 'transparent',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {on ? <Text style={{ color: color.onAccent, fontSize: 12, lineHeight: 14 }}>✓</Text> : null}
    </Pressable>
  );
}

function ReconciliationCard({ recon }: { recon: NonNullable<ImportBatch['summary']['reconciliation']> }) {
  if (!recon.checked) {
    return <Notice>This statement has no running balance, so rows could not be checked against it.</Notice>;
  }
  return (
    <Card style={{ gap: space[3] }}>
      <Text variant="label" tone={recon.ok ? 'accent' : 'warning'}>
        {recon.ok ? 'Every row matches the running balance' : `${recon.mismatched_rows.length} rows do not match the running balance`}
      </Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space[5] }}>
        <Figure label="Opening" value={recon.opening_balance} />
        <Figure label="Money out" value={recon.total_debits} />
        <Figure label="Money in" value={recon.total_credits} />
        <Figure label="Closing" value={recon.closing_balance} />
      </View>
    </Card>
  );
}

function Figure({ label, value }: { label: string; value: string | null }) {
  return (
    <View style={{ gap: 2 }}>
      <Text variant="meta" tone="muted">
        {label}
      </Text>
      <Text variant="caption" style={{ fontFamily: 'IBMPlexMono_400Regular' }}>
        {value === null ? '—' : money(value)}
      </Text>
    </View>
  );
}
