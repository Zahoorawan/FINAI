import type { ReactNode } from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  Text as RNText,
  TextInput,
  View,
  type PressableProps,
  type StyleProp,
  type TextInputProps,
  type TextProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { color, layout, radius, space, type } from './theme';

type Variant = keyof typeof type;
type Tone = 'primary' | 'secondary' | 'muted' | 'accent' | 'negative' | 'warning' | 'onAccent';

const tones: Record<Tone, string> = {
  primary: color.text,
  secondary: color.textSecondary,
  muted: color.textMuted,
  accent: color.accent,
  negative: color.negative,
  warning: color.warning,
  onAccent: color.onAccent,
};

export function Text({
  variant = 'body',
  tone = 'primary',
  style,
  ...rest
}: TextProps & { variant?: Variant; tone?: Tone }) {
  const tabular: TextStyle | undefined = variant === 'figure' ? { fontVariant: ['tabular-nums'] } : undefined;
  return <RNText {...rest} style={[type[variant], { color: tones[tone] }, tabular, style]} />;
}

/** Money in mono tabular figures, so columns of amounts line up. */
export function Amount({ children, tone = 'primary', size = 15, style }: { children: ReactNode; tone?: Tone; size?: number; style?: StyleProp<TextStyle> }) {
  return (
    <RNText
      style={[
        { fontFamily: 'IBMPlexMono_400Regular', fontSize: size, lineHeight: size + 6, color: tones[tone], fontVariant: ['tabular-nums'] },
        style,
      ]}
    >
      {children}
    </RNText>
  );
}

export function Screen({ children, scroll = true }: { children: ReactNode; scroll?: boolean }) {
  const inner = <View style={{ width: '100%', maxWidth: layout.maxWidth, alignSelf: 'center', padding: space[5], gap: space[6] }}>{children}</View>;
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.page }} edges={['top', 'left', 'right']}>
      {scroll ? <ScrollView keyboardShouldPersistTaps="handled">{inner}</ScrollView> : inner}
    </SafeAreaView>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <View
      style={[
        { backgroundColor: color.card, borderRadius: radius.lg, borderWidth: 1, borderColor: color.hairline, padding: space[5] },
        style,
      ]}
    >
      {children}
    </View>
  );
}

type ButtonKind = 'primary' | 'secondary' | 'quiet';

export function Button({
  label,
  kind = 'primary',
  busy,
  disabled,
  icon,
  style,
  ...rest
}: Omit<PressableProps, 'style' | 'children'> & { label: string; kind?: ButtonKind; busy?: boolean; icon?: ReactNode; style?: StyleProp<ViewStyle> }) {
  const off = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!off, busy: !!busy }}
      disabled={off}
      {...rest}
      style={({ pressed }) => [
        {
          minHeight: layout.touch,
          paddingHorizontal: space[5],
          borderRadius: radius.md,
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'center',
          gap: space[2],
          opacity: off ? 0.5 : 1,
          transform: [{ scale: pressed && !off ? 0.98 : 1 }],
        },
        kind === 'primary' && { backgroundColor: pressed ? color.accentPressed : color.accent },
        kind === 'secondary' && { backgroundColor: pressed ? color.raised : color.card, borderWidth: 1, borderColor: color.border },
        kind === 'quiet' && { backgroundColor: pressed ? color.raised : 'transparent', paddingHorizontal: space[3] },
        style,
      ]}
    >
      {busy ? <ActivityIndicator color={kind === 'primary' ? color.onAccent : color.text} /> : icon}
      <Text variant="label" tone={kind === 'primary' ? 'onAccent' : kind === 'quiet' ? 'accent' : 'primary'}>
        {label}
      </Text>
    </Pressable>
  );
}

export function Field({ label, hint, error, style, ...rest }: TextInputProps & { label: string; hint?: string; error?: string | null }) {
  return (
    <View style={{ gap: space[2] }}>
      <Text variant="label">{label}</Text>
      <TextInput
        placeholderTextColor={color.textMuted}
        accessibilityLabel={label}
        {...rest}
        style={[
          type.body,
          {
            color: color.text,
            backgroundColor: color.card,
            borderWidth: 1,
            borderColor: error ? color.negative : color.border,
            borderRadius: radius.md,
            paddingHorizontal: space[3],
            paddingVertical: space[3],
            minHeight: layout.touch,
          },
          rest.multiline && { minHeight: 160, textAlignVertical: 'top' },
          style,
        ]}
      />
      {error ? (
        <Text variant="caption" tone="negative">
          {error}
        </Text>
      ) : hint ? (
        <Text variant="caption" tone="muted">
          {hint}
        </Text>
      ) : null}
    </View>
  );
}

export function Segmented<T extends string>({ options, value, onChange }: { options: { value: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <View accessibilityRole="tablist" style={{ flexDirection: 'row', backgroundColor: color.raised, borderRadius: radius.md, padding: 4, gap: 4 }}>
      {options.map((o) => {
        const active = o.value === value;
        return (
          <Pressable
            key={o.value}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            onPress={() => onChange(o.value)}
            style={{
              flex: 1,
              minHeight: 36,
              alignItems: 'center',
              justifyContent: 'center',
              borderRadius: radius.md - 4,
              backgroundColor: active ? color.card : 'transparent',
              borderWidth: active ? 1 : 0,
              borderColor: color.hairline,
            }}
          >
            <Text variant="label" tone={active ? 'primary' : 'secondary'}>
              {o.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Notice({ tone = 'secondary', children }: { tone?: 'secondary' | 'negative' | 'warning'; children: ReactNode }) {
  const bar = tone === 'negative' ? color.negative : tone === 'warning' ? color.warning : color.border;
  return (
    <View style={{ borderLeftWidth: 2, borderLeftColor: bar, paddingLeft: space[3], paddingVertical: space[1] }}>
      <Text variant="caption" tone={tone === 'secondary' ? 'secondary' : tone}>
        {children}
      </Text>
    </View>
  );
}

export function Loading() {
  return (
    <View style={{ paddingVertical: space[10], alignItems: 'center' }}>
      <ActivityIndicator color={color.textMuted} />
    </View>
  );
}

export function SectionTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 32 }}>
      <Text variant="label" tone="secondary">
        {children}
      </Text>
      {action}
    </View>
  );
}

export function Chip({ label, selected, onPress }: { label: string; selected?: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="radio"
      accessibilityState={{ checked: !!selected }}
      onPress={onPress}
      style={({ pressed }) => ({
        minHeight: 36,
        paddingHorizontal: space[3],
        borderRadius: radius.sm,
        justifyContent: 'center',
        borderWidth: 1,
        borderColor: selected ? color.accent : color.border,
        backgroundColor: selected ? color.accentSoft : pressed ? color.raised : color.card,
      })}
    >
      <Text variant="caption" tone={selected ? 'accent' : 'primary'}>
        {label}
      </Text>
    </Pressable>
  );
}

export function ChipRow({ children }: { children: ReactNode }) {
  return <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space[2] }}>{children}</View>;
}
