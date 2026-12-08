import { keepPreviousData, useQuery } from '@tanstack/react-query';

import { api } from './api';
import { monthRange, shiftMonth, type Month } from './format';
import type {
  Account,
  Anomaly,
  BudgetStatus,
  Category,
  Goal,
  MonthForecast,
  MonthSummary,
  MonthTotal,
  Nudge,
  Patterns,
  Personality,
  Reminder,
  RecurringBill,
  Savings,
  Transaction,
  WeeklySummary,
} from './types';

export const useCategories = () => useQuery({ queryKey: ['categories'], queryFn: () => api<Category[]>('/categories'), staleTime: Infinity });

export const useAccounts = () => useQuery({ queryKey: ['accounts'], queryFn: () => api<Account[]>('/accounts') });

export const useMonthSummary = (m: Month) =>
  useQuery({
    queryKey: ['summary', 'month', m.year, m.month],
    queryFn: () => api<MonthSummary>(`/summary/month?year=${m.year}&month=${m.month}`),
    placeholderData: keepPreviousData,
  });

/** Daily expense totals for a month and the month before, for the pace chart. */
export const useDaily = (m: Month) =>
  useQuery({
    queryKey: ['summary', 'daily', m.year, m.month],
    queryFn: () => {
      const start = monthRange(shiftMonth(m, -1)).start;
      return api<Record<string, string>>(`/summary/daily?start=${start}&end=${monthRange(m).end}`);
    },
    placeholderData: keepPreviousData,
  });

export const useMonths = (count = 6) =>
  useQuery({ queryKey: ['summary', 'months', count], queryFn: () => api<MonthTotal[]>(`/summary/months?count=${count}`) });

export interface TxnFilter {
  q?: string;
  category?: string;
  start?: string;
  end?: string;
  limit?: number;
  lowConfidence?: boolean;
}

export function txnPath(f: TxnFilter) {
  const p = new URLSearchParams();
  if (f.q) p.set('q', f.q);
  if (f.category) p.set('category', f.category);
  if (f.start) p.set('start', f.start);
  if (f.end) p.set('end', f.end);
  if (f.lowConfidence) p.set('low_confidence', 'true');
  p.set('limit', String(f.limit ?? 100));
  return `/transactions?${p}`;
}

export const useTransactions = (f: TxnFilter) =>
  useQuery({ queryKey: ['transactions', f], queryFn: () => api<Transaction[]>(txnPath(f)), placeholderData: keepPreviousData });

/** Where the month's spending is heading: actual days, forecast days and an 80% interval. */
export const useForecast = (m: Month) =>
  useQuery({
    queryKey: ['forecast', 'month', m.year, m.month],
    queryFn: () => api<MonthForecast>(`/forecast/month?year=${m.year}&month=${m.month}`),
    placeholderData: keepPreviousData,
  });

export const useRecurring = () => useQuery({ queryKey: ['recurring'], queryFn: () => api<RecurringBill[]>('/recurring') });

export const useAnomalies = () => useQuery({ queryKey: ['anomalies'], queryFn: () => api<Anomaly[]>('/anomalies') });

export const useBudgetStatus = () => useQuery({ queryKey: ['budgets', 'status'], queryFn: () => api<BudgetStatus[]>('/budgets/status') });

export const useGoals = () => useQuery({ queryKey: ['goals'], queryFn: () => api<Goal[]>('/goals') });

export const useSavings = () => useQuery({ queryKey: ['goals', 'savings'], queryFn: () => api<Savings>('/goals/savings') });

/** Behaviour insights: payday week, weekends, categories rising or falling. */
export const usePatterns = () => useQuery({ queryKey: ['coaching', 'patterns'], queryFn: () => api<Patterns>('/insights/patterns') });

/** Last week in three lines; null when there is nothing to sum up yet. */
/** Checked every half minute, so a reminder shows up close to its time while the app is open. */
export const useReminders = () =>
  useQuery({ queryKey: ['reminders'], queryFn: () => api<Reminder[]>('/reminders'), refetchInterval: 30_000, refetchIntervalInBackground: true });
export const usePersonality = () => useQuery({ queryKey: ['coaching', 'personality'], queryFn: () => api<Personality>('/insights/personality') });
export const useWeekly = () => useQuery({ queryKey: ['coaching', 'weekly'], queryFn: () => api<WeeklySummary | null>('/coaching/weekly') });

export const useNudges = () => useQuery({ queryKey: ['coaching', 'nudges'], queryFn: () => api<Nudge[]>('/coaching/nudges') });
