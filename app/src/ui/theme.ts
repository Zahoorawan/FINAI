/**
 * FinAI design tokens.
 *
 * Direction: calm, exact, a little warm. The world is the khata, the ruled
 * ledger notebook of a Pakistani shop: warm paper, dark ink, one ledger-green
 * accent and a thin red margin rule as the signature detail. Chrome stays
 * quiet; colour is spent on figures that matter.
 */
export const color = {
  page: '#F7F4EE',
  card: '#FDFBF7',
  raised: '#EFE9DF',
  hairline: 'rgba(31, 27, 22, 0.08)',
  border: 'rgba(31, 27, 22, 0.16)',
  text: '#1F1B16',
  textSecondary: '#5E554A',
  textMuted: '#7B7266',
  accent: '#1F6B4A',
  accentPressed: '#18573C',
  onAccent: '#FFFFFF',
  accentSoft: 'rgba(31, 107, 74, 0.10)',
  margin: '#C9786B',
  negative: '#B42318',
  warning: '#9A6700',
} as const;

export const space = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 20, 6: 24, 8: 32, 10: 40, 12: 48, 16: 64 } as const;

export const radius = { sm: 6, md: 10, lg: 14, xl: 18 } as const;

export const font = {
  regular: 'DMSans_400Regular',
  medium: 'DMSans_500Medium',
  mono: 'IBMPlexMono_400Regular',
  monoMedium: 'IBMPlexMono_500Medium',
} as const;

export const type = {
  meta: { fontFamily: font.regular, fontSize: 12, lineHeight: 16 },
  caption: { fontFamily: font.regular, fontSize: 13, lineHeight: 20 },
  body: { fontFamily: font.regular, fontSize: 15, lineHeight: 22 },
  label: { fontFamily: font.medium, fontSize: 15, lineHeight: 20 },
  title: { fontFamily: font.medium, fontSize: 22, lineHeight: 28 },
  page: { fontFamily: font.medium, fontSize: 28, lineHeight: 34 },
  figure: { fontFamily: font.monoMedium, fontSize: 32, lineHeight: 36 },
} as const;

export const motion = {
  press: 120,
  easeOut: [0.23, 1, 0.32, 1] as const,
} as const;

export const layout = { maxWidth: 720, touch: 44 } as const;
