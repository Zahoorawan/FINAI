import type { BudgetState } from './types';

/** How each budget state looks: badge colours and the bar colour. */
export const STATE: Record<BudgetState, { label: string; className: string; bar: string }> = {
  on_track: { label: 'On track', className: 'bg-accent-soft text-accent', bar: 'var(--color-ink-2)' },
  watch: { label: 'Watch', className: 'bg-raised text-ink-2', bar: 'var(--color-ink-2)' },
  likely_over: { label: 'Likely over', className: 'bg-warning-soft text-warning', bar: 'var(--color-warning)' },
  over: { label: 'Over', className: 'bg-negative-soft text-negative', bar: 'var(--color-negative)' },
};

export function monthYear(value: string) {
  return new Date(`${value}T00:00:00`).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' });
}

/** "3 months sooner", "2 weeks later", "the same time". */
export function sooner(days: number | null): string {
  if (days === null) return '';
  const months = Math.round(Math.abs(days) / 30.44);
  const weeks = Math.round(Math.abs(days) / 7);
  const amount = months >= 1 ? `${months} ${months === 1 ? 'month' : 'months'}` : weeks >= 1 ? `${weeks} ${weeks === 1 ? 'week' : 'weeks'}` : '';
  if (!amount) return 'about the same time';
  return `${amount} ${days > 0 ? 'sooner' : 'later'}`;
}
