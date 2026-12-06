import { Upcoming } from '@/ui/Upcoming';

export default function Assistant() {
  return (
    <Upcoming
      title="Assistant"
      what={[
        'Ask about your own spending in English, Urdu or Roman Urdu, by text or live voice.',
        'Log an expense by saying it, with a confirmation before anything is saved.',
      ]}
    />
  );
}
