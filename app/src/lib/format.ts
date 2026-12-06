const rupees = new Intl.NumberFormat('en-PK', { minimumFractionDigits: 0, maximumFractionDigits: 2 });

/** "Rs 12,450" — whole rupees unless there are paisa. */
export function money(value: string | number, sign?: 'debit' | 'credit'): string {
  const n = typeof value === 'string' ? Number(value) : value;
  const prefix = sign === 'credit' ? '+ ' : sign === 'debit' ? '− ' : '';
  return `${prefix}Rs ${rupees.format(Math.abs(n))}`;
}

const dayFmt = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' });
const monthFmt = new Intl.DateTimeFormat('en-GB', { month: 'long', year: 'numeric' });

export function day(iso: string): string {
  return dayFmt.format(new Date(`${iso}T00:00:00`));
}

export function monthName(year: number, month: number): string {
  return monthFmt.format(new Date(year, month - 1, 1));
}

export function todayIso(): string {
  const d = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** "12% more than November" style change, or null when there is nothing to compare. */
export function change(current: string, previous: string, previousLabel: string): string | null {
  const c = Number(current);
  const p = Number(previous);
  if (!p) return null;
  const pct = Math.round(((c - p) / p) * 100);
  if (pct === 0) return `Same as ${previousLabel}`;
  return `${Math.abs(pct)}% ${pct > 0 ? 'more' : 'less'} than ${previousLabel}`;
}
