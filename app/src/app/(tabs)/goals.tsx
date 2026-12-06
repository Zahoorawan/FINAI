import { Upcoming } from '@/ui/Upcoming';

export default function Goals() {
  return (
    <Upcoming
      title="Goals"
      what={[
        'Save towards a target amount by a date and see if you are on track.',
        'Ask what happens if you spend 20% less on dining, and see the new finish date.',
      ]}
    />
  );
}
