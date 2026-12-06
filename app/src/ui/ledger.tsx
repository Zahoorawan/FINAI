import type { ReactNode } from 'react';
import { Pressable, View } from 'react-native';

import { day, money } from '@/lib/format';
import type { Direction } from '@/lib/types';

import { Amount, Text } from './primitives';
import { color, radius, space } from './theme';

/**
 * The khata page: rows sit to the right of a thin red margin rule, like a
 * shopkeeper's ruled ledger. This is FinAI's one signature detail; use it for
 * lists of money movements only.
 */
export function LedgerPage({ children }: { children: ReactNode }) {
  return (
    <View
      style={{
        backgroundColor: color.card,
        borderRadius: radius.lg,
        borderWidth: 1,
        borderColor: color.hairline,
        overflow: 'hidden',
      }}
    >
      <View
        pointerEvents="none"
        style={{ position: 'absolute', left: 60, top: 0, bottom: 0, width: 1, backgroundColor: color.margin, opacity: 0.55 }}
      />
      {children}
    </View>
  );
}

export function LedgerRow({
  date,
  title,
  subtitle,
  amount,
  direction,
  flag,
  dim,
  onPress,
  last,
  right,
}: {
  date: string;
  title: string;
  subtitle?: string;
  amount: string;
  direction: Direction;
  flag?: string;
  dim?: boolean;
  onPress?: () => void;
  last?: boolean;
  right?: ReactNode;
}) {
  const [d, m] = day(date).split(' ');
  return (
    <Pressable
      disabled={!onPress}
      onPress={onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={`${title}, ${money(amount, direction)}, ${day(date)}`}
      style={({ pressed }) => ({
        flexDirection: 'row',
        alignItems: 'center',
        minHeight: 60,
        paddingRight: space[4],
        borderBottomWidth: last ? 0 : 1,
        borderBottomColor: color.hairline,
        backgroundColor: pressed ? color.raised : 'transparent',
        opacity: dim ? 0.5 : 1,
      })}
    >
      <View style={{ width: 60, alignItems: 'center' }}>
        <Amount size={15} style={{ lineHeight: 18 }}>
          {d}
        </Amount>
        <Text variant="meta" tone="muted">
          {m}
        </Text>
      </View>
      <View style={{ flex: 1, paddingLeft: space[4], paddingVertical: space[3], gap: 2 }}>
        <Text variant="body" numberOfLines={1}>
          {title}
        </Text>
        {subtitle ? (
          <Text variant="caption" tone="muted" numberOfLines={1}>
            {subtitle}
          </Text>
        ) : null}
        {flag ? (
          <Text variant="caption" tone="warning" numberOfLines={2}>
            {flag}
          </Text>
        ) : null}
      </View>
      <View style={{ alignItems: 'flex-end', gap: 2, paddingLeft: space[3] }}>
        <Amount tone={direction === 'credit' ? 'accent' : 'primary'}>{money(amount, direction)}</Amount>
        {right}
      </View>
    </Pressable>
  );
}
