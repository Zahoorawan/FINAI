export type Direction = 'debit' | 'credit';
export type Channel = 'card' | 'ibft' | 'raast' | 'wallet' | 'atm' | 'bill' | 'cash' | 'other';

export interface User {
  id: string;
  email: string;
  full_name: string;
  language_pref: 'en' | 'ur' | 'roman_ur';
  monthly_income: string | null;
}

export interface Account {
  id: string;
  kind: 'bank' | 'wallet' | 'card' | 'cash';
  institution: string;
  last4: string | null;
  nickname: string | null;
}

export interface Category {
  slug: string;
  name: string;
  kind: 'expense' | 'income' | 'transfer';
}

export interface Transaction {
  id: string;
  account_id: string;
  account_name: string;
  txn_date: string;
  txn_time: string | null;
  amount: string;
  direction: Direction;
  channel: Channel;
  merchant: string | null;
  merchant_raw: string | null;
  note: string | null;
  category_slug: string;
  category_name: string;
  /** Which step chose the category: override, manual, merchant, model, keyword, rule. Null on older rows. */
  category_source: string | null;
  category_confidence: number | null;
  created_via: string;
  /** Why the payment looks unusual, while the alert is open. */
  anomaly: string | null;
}

export interface ParsedTxn {
  txn_date: string;
  txn_time: string | null;
  amount: string;
  direction: Direction;
  channel: Channel;
  merchant_raw: string | null;
  note: string | null;
  account_hint: string | null;
  institution: string | null;
  reference: string | null;
  balance_after: string | null;
  parser: string;
  issues: string[];
}

export interface ImportRow {
  txn: ParsedTxn;
  account_id: string | null;
  category_slug: string;
  category_source: string;
  duplicate: boolean;
}

export interface Reconciliation {
  checked: boolean;
  ok: boolean;
  opening_balance: string | null;
  closing_balance: string | null;
  total_debits: string;
  total_credits: string;
  mismatched_rows: number[];
}

export interface ImportBatch {
  id: string;
  source: 'sms' | 'pdf' | 'csv' | 'whatsapp';
  status: 'preview' | 'committed' | 'discarded';
  filename: string | null;
  summary: {
    messages?: number;
    skipped?: { text: string; kind: string }[];
    reconciliation?: Reconciliation;
    warnings?: string[];
    created?: number;
    duplicates?: number;
  };
  rows: ImportRow[];
}

export interface MonthSummary {
  year: number;
  month: number;
  spent: string;
  spent_previous: string;
  income: string;
  cash_withdrawn: string;
  categories: { slug: string; name: string; spent: string; previous: string }[];
}

export interface MonthTotal {
  month: string;
  spent: string;
  income: string;
}

export interface ForecastDay {
  date: string;
  actual: number | null;
  forecast: number | null;
}

export interface MonthForecast {
  year: number;
  month: number;
  spent_so_far: number;
  projected_total: number;
  /** 80% interval for the month-end total */
  low: number;
  high: number;
  model: string;
  days: ForecastDay[];
}

export interface RecurringBill {
  id: string;
  label: string;
  direction: Direction;
  interval: 'weekly' | 'monthly' | 'yearly';
  category_slug: string | null;
  category_name: string | null;
  expected_amount: string;
  monthly_amount: string;
  amount_varies: boolean;
  last_date: string;
  last_amount: string;
  next_due: string;
  previous_amount: string | null;
  price_changed_on: string | null;
  occurrences: number;
  status: 'suggested' | 'confirmed' | 'dismissed';
}

export interface Anomaly {
  id: string;
  reason: string;
  detail: string;
  score: number;
  transaction: Transaction;
}

export type BudgetState = 'on_track' | 'watch' | 'likely_over' | 'over';

export interface Budget {
  id: string;
  /** null: a limit for all spending */
  category_slug: string | null;
  category_name: string;
  monthly_limit: string;
}

export interface BudgetStatus extends Budget {
  state: BudgetState;
  spent: number;
  /** where spending usually is by today, as a share of the limit, in rupees */
  expected_by_today: number;
  projected: number;
  low: number;
  high: number;
  /** share of recent months whose rest-of-month spending would take this one over */
  chance_over: number;
  left_per_day: number;
  days_left: number;
}

export interface BudgetSuggestion {
  category_slug: string;
  category_name: string;
  monthly_limit: number;
  last_months: number[];
  already_set: boolean;
}

export interface GoalContribution {
  id: string;
  amount: string;
  contributed_on: string;
  note: string | null;
  transaction_id: string | null;
}

export interface Goal {
  id: string;
  name: string;
  target_amount: string;
  target_date: string;
  starting_amount: string;
  saved: number;
  remaining: number;
  /** this goal's share of the monthly surplus */
  monthly_saving: number;
  projected_date: string | null;
  needed_per_month: number;
  on_track: boolean;
  contributions: GoalContribution[];
}

export interface Savings {
  monthly_surplus: number;
  months_used: number;
  categories: { slug: string; name: string; monthly: number }[];
}

export interface ScenarioResult {
  label: string;
  added_per_month: number;
  monthly_saving: number;
  completion: string | null;
  days_sooner: number | null;
  on_track: boolean;
}

export interface WhatIf {
  goal: Goal;
  scenarios: ScenarioResult[];
}

/** A habit in the user's spending, compared with their own normal. */
export interface Insight {
  kind: 'payday_week' | 'weekend' | 'weekend_trend' | 'category_rising' | 'category_falling' | 'busiest_day';
  /** watch: costs money; good: a win; info: worth knowing */
  tone: 'watch' | 'good' | 'info';
  title: string;
  detail: string;
  change_pct: number;
  /** rupees a month the pattern adds (+) or saves (-) */
  monthly_effect: number;
  category: string | null;
  figures: Record<string, number | string>;
}

export interface Patterns {
  days_of_history: number;
  enough_history: boolean;
  note: string | null;
  patterns: Insight[];
}

export interface PersonalityType {
  key: string;
  name: string;
  summary: string;
  tip: string;
}

export interface Habit {
  feature: string;
  label: string;
  /** One sentence with the user's number and the typical one. */
  text: string;
  you: number;
  typical: number;
}

/** The spending type a user is closest to, from k-means clusters, worked out on the FinAI server. */
export interface Personality {
  available: boolean;
  note: string | null;
  type: PersonalityType | null;
  clear: boolean;
  also_close: PersonalityType | null;
  reasons: Habit[];
  habits: Habit[];
  types: PersonalityType[];
  model: { users?: number; k?: number; silhouette?: number; held_out_silhouette?: number; stability_ari?: number; trained_on?: string };
}

/** Last Monday-to-Sunday week in three lines: what changed, one win, one thing to watch. */
export interface WeeklySummary {
  start: string;
  end: string;
  spent: number;
  everyday: number;
  usual: number | null;
  top_category: string | null;
  lines: string[];
}

export interface Nudge {
  key: string;
  kind: 'budget' | 'payday' | 'weekend' | 'bills';
  level: 'warning' | 'heads_up';
  text: string;
}

export type Repeat = 'none' | 'daily' | 'weekly' | 'monthly';

/** Something the user asked to be reminded of. `when` is the snoozed time when snoozed. */
export interface Reminder {
  id: string;
  text: string;
  amount: string | null;
  due_at: string;
  when: string;
  /** "today at 9:00 am", in the server's time zone. */
  when_text: string;
  repeat: Repeat;
  repeat_text: string;
  state: 'due' | 'upcoming' | 'done';
  snoozed: boolean;
  done_at: string | null;
  created_via: string;
}
