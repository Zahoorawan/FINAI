import { MessageCircle, type LucideIcon } from 'lucide-react';

export interface Plan {
  title: string;
  description: string;
  icon: LucideIcon;
  points: string[];
}

export const UPCOMING = {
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
