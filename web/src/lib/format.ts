const whole = new Intl.NumberFormat('en-PK', { maximumFractionDigits: 0 });
const exact = new Intl.NumberFormat('en-PK', { minimumFractionDigits: 0, maximumFractionDigits: 2 });

/** "Rs 12,450". Pass exact to keep paisa. */
export function money(value: string | number, opts: { sign?: 'debit' | 'credit'; exact?: boolean } = {}): string {
  const n = Math.abs(Number(value));
  const prefix = opts.sign === 'credit' ? '+' : opts.sign === 'debit' ? '−' : '';
  return `${prefix}Rs ${(opts.exact ? exact : whole).format(n)}`;
}

/** "Rs 12.4k" for chart axes. */
export function compact(value: number): string {
  if (value >= 100_000) return `${Math.round(value / 1000)}k`;
  if (value >= 1000) return `${(value / 1000).toFixed(value >= 10_000 ? 0 : 1)}k`;
  return String(Math.round(value));
}

export interface Month {
  year: number;
  month: number; // 1-12
}

export const thisMonth = (): Month => {
  const d = new Date();
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
};

export const shiftMonth = ({ year, month }: Month, by: number): Month => {
  const d = new Date(year, month - 1 + by, 1);
  return { year: d.getFullYear(), month: d.getMonth() + 1 };
};

export const monthLabel = ({ year, month }: Month, style: 'long' | 'short' = 'long') =>
  new Date(year, month - 1, 1).toLocaleDateString('en-GB', { month: style, year: style === 'long' ? 'numeric' : undefined });

export const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

export const monthRange = ({ year, month }: Month) => ({
  start: iso(new Date(year, month - 1, 1)),
  end: iso(new Date(year, month, 0)),
  days: new Date(year, month, 0).getDate(),
});

export const todayIso = () => iso(new Date());

export function shortDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}

export function longDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' });
}

export function pctChange(current: number, previous: number): number | null {
  if (!previous) return null;
  return Math.round(((current - previous) / previous) * 100);
}
