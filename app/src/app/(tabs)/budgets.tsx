import { Upcoming } from '@/ui/Upcoming';

export default function Budgets() {
  return (
    <Upcoming
      title="Budgets"
      what={[
        'Set a weekly or monthly limit for any category.',
        'Get a warning when the forecast says you will pass it, with a daily amount that keeps you inside.',
      ]}
    />
  );
}
