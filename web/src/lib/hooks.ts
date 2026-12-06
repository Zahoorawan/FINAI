import { useEffect, useState } from 'react';

const played = new Set<string>();

/** True on the first visit to a page in this session, for the one-time entrance animation. */
export function useIntro(page: string): boolean {
  const [intro] = useState(() => !played.has(page));
  useEffect(() => {
    played.add(page);
  }, [page]);
  return intro;
}

/** Today's date, read once when the component mounts, so renders stay pure. */
export function useToday(): Date {
  const [today] = useState(() => new Date());
  return today;
}
