import { Goal, MessageCircle, Repeat, Wallet, type LucideIcon } from 'lucide-react';

import { PageHeader } from '@/components/ui';

interface Plan {
  title: string;
  description: string;
  icon: LucideIcon;
  points: string[];
}

export const UPCOMING = {
  budgets: {
    title: 'Budgets',
    description: 'Monthly limits per category, with a warning before you run out, not after.',
    icon: Wallet,
    points: [
      'Set a limit for any category, or start from last month’s spending',
      'Pace tracking: are you ahead of where you should be on this day of the month?',
      'An early warning when the forecast says a budget will be overspent',
    ],
  },
  goals: {
    title: 'Goals',
    description: 'Save towards something specific and see what changes would get you there sooner.',
    icon: Goal,
    points: [
      'Target amount and date, with progress from your real surplus',
      'What-if: “if I spend 5,000 less on food, when do I reach it?”',
      'Monthly amount needed, recalculated as your income changes',
    ],
  },
  recurring: {
    title: 'Bills and subscriptions',
    description: 'Rent, utilities and subscriptions, found automatically from your history.',
    icon: Repeat,
    points: [
      'Detects repeating payments by merchant, amount and interval',
      'Shows what is due next and what changed in price',
      'Flags a subscription you stopped using',
    ],
  },
  assistant: {
    title: 'Assistant',
    description: 'Ask about your money in plain English or Urdu, by text or live voice.',
    icon: MessageCircle,
    points: [
      '“How much did I spend on food delivery this month?”',
      'Logs an expense when you say it: “500 on petrol, cash”',
      'Live voice conversation, and the same assistant on WhatsApp',
    ],
  },
} satisfies Record<string, Plan>;

export function Upcoming({ page }: { page: keyof typeof UPCOMING }) {
  const plan: Plan = UPCOMING[page];
  const Icon = plan.icon;
  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader title={plan.title} description={plan.description} />
      <section className="card ledger relative max-w-[880px] overflow-hidden p-8 pl-[120px]">
        <div className="absolute top-8 left-5 grid size-12 place-items-center rounded-xl bg-accent-soft text-accent">
          <Icon size={22} strokeWidth={1.75} />
        </div>
        <p className="text-[13px] text-ink-2">Coming in a later milestone</p>
        <h2 className="mt-2 text-[18px] font-medium">What this page will do</h2>
        <ul className="mt-5 flex max-w-[60ch] flex-col gap-3">
          {plan.points.map((point) => (
            <li key={point} className="flex gap-3 text-[14px] leading-6 text-ink-2">
              <span aria-hidden className="mt-[9px] size-1.5 shrink-0 rounded-full bg-accent" />
              {point}
            </li>
          ))}
        </ul>
        <p className="mt-6 text-[13px] text-ink-3">It works from the transactions you already have, so nothing to set up now.</p>
      </section>
    </div>
  );
}
