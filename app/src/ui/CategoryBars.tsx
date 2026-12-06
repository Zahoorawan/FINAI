import { useState } from 'react';
import { Pressable, View } from 'react-native';

import { money } from '@/lib/format';

import { Amount, Text } from './primitives';
import { color, space } from './theme';

interface Row {
  slug: string;
  name: string;
  spent: string;
  previous: string;
}

/**
 * Spending by category for one month: a single series, so one hue, no legend.
 * Bars run from a shared baseline; values are text, never the bar colour.
 * Pressing a row shows last month's figure in place of a hover tooltip.
 */
export function CategoryBars({ rows, previousLabel, limit = 6 }: { rows: Row[]; previousLabel: string; limit?: number }) {
  const [open, setOpen] = useState<string | null>(null);
  const shown = rows.slice(0, limit);
  const rest = rows.slice(limit);
  const otherTotal = rest.reduce((sum, r) => sum + Number(r.spent), 0);
  const max = Math.max(...shown.map((r) => Number(r.spent)), otherTotal, 1);

  const items = otherTotal
    ? [...shown, { slug: '_rest', name: `${rest.length} more categories`, spent: String(otherTotal), previous: '' }]
    : shown;

  return (
    <View accessibilityRole="list" style={{ gap: space[3] }}>
      {items.map((r) => {
        const width = `${Math.max((Number(r.spent) / max) * 100, 1.5)}%` as const;
        const expanded = open === r.slug && r.previous !== '';
        return (
          <Pressable
            key={r.slug}
            onPress={() => setOpen(expanded ? null : r.slug)}
            accessibilityLabel={`${r.name}, ${money(r.spent)}`}
            style={{ gap: 6 }}
          >
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', gap: space[3] }}>
              <Text variant="caption" numberOfLines={1} style={{ flex: 1 }}>
                {r.name}
              </Text>
              <Amount size={13}>{money(r.spent)}</Amount>
            </View>
            <View style={{ height: 8, justifyContent: 'center' }}>
              <View style={{ position: 'absolute', left: 0, right: 0, height: 1, backgroundColor: color.hairline }} />
              <View
                style={{
                  width,
                  height: 8,
                  backgroundColor: r.slug === '_rest' ? color.textMuted : color.accent,
                  opacity: r.slug === '_rest' ? 0.4 : 1,
                  borderTopRightRadius: 4,
                  borderBottomRightRadius: 4,
                }}
              />
            </View>
            {expanded ? (
              <Text variant="meta" tone="muted">
                {previousLabel}: {money(r.previous)}
              </Text>
            ) : null}
          </Pressable>
        );
      })}
    </View>
  );
}
