import { useState, type FormEvent } from 'react';

import { Mark } from '@/components/Shell';
import { Button, Field, Notice, Tabs } from '@/components/ui';
import { ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

type Mode = 'signin' | 'register';

const SAMPLE = [
  { date: '02 Dec', what: 'Salary, NETSOL Technologies', cat: 'Salary', amount: '+185,000', credit: true },
  { date: '03 Dec', what: 'Rent, Malik Riaz', cat: 'Rent', amount: '38,000' },
  { date: '04 Dec', what: 'Imtiaz Supermarket', cat: 'Groceries', amount: '9,460' },
  { date: '05 Dec', what: 'IESCO electricity bill', cat: 'Utilities', amount: '7,215' },
  { date: '05 Dec', what: 'foodpanda', cat: 'Eating out', amount: '1,890' },
];

export default function SignIn() {
  const { signIn, register } = useAuth();
  const [mode, setMode] = useState<Mode>('signin');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === 'signin') await signIn(email.trim(), password);
      else await register(name.trim(), email.trim(), password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the FinAI server. Is the API running on port 8000?');
    } finally {
      setBusy(false);
    }
  }

  function useDemo() {
    setMode('signin');
    setEmail('test@gmail.com');
    setPassword('12345678');
  }

  return (
    <div className="grid min-h-dvh bg-desk lg:grid-cols-[minmax(440px,1fr)_1.15fr]">
      <main className="flex flex-col px-8 py-8 sm:px-14">
        <div className="flex items-center gap-2.5">
          <Mark size={28} />
          <span className="text-[16px] font-medium tracking-[-0.01em]">FinAI</span>
        </div>

        <div className="mx-auto flex w-full max-w-[380px] flex-1 flex-col justify-center gap-7 py-12">
          <div className="flex flex-col gap-2">
            <h1 className="text-[28px] leading-9 font-medium tracking-[-0.02em]">
              {mode === 'signin' ? 'Sign in to your ledger' : 'Start your ledger'}
            </h1>
            <p className="text-[14px] leading-6 text-ink-2">
              {mode === 'signin'
                ? 'Your accounts, statements and SMS alerts in one ledger.'
                : 'Bring in a statement or paste your bank SMS. FinAI files each line for you.'}
            </p>
          </div>

          <Tabs<Mode>
            value={mode}
            onChange={(m) => {
              setMode(m);
              setError(null);
            }}
            options={[
              { value: 'signin', label: 'Sign in' },
              { value: 'register', label: 'Create account' },
            ]}
          />

          <form onSubmit={submit} className="flex flex-col gap-4">
            {mode === 'register' ? (
              <Field label="Full name">
                <input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required />
              </Field>
            ) : null}
            <Field label="Email">
              <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required autoFocus />
            </Field>
            <Field label="Password" hint={mode === 'register' ? 'At least 8 characters' : undefined}>
              <input
                className="input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
                minLength={8}
                required
              />
            </Field>
            {error ? <Notice tone="negative">{error}</Notice> : null}
            <Button kind="primary" type="submit" busy={busy} className="mt-1 h-10 justify-center">
              {mode === 'signin' ? 'Sign in' : 'Create account'}
            </Button>
          </form>

          <button
            type="button"
            onClick={useDemo}
            className="row-hover flex items-center justify-between rounded-lg border border-dashed border-line-strong px-4 py-3 text-left"
          >
            <span className="flex flex-col">
              <span className="text-[13px] font-medium">Try the demo account</span>
              <span className="num text-[12px] text-ink-3">test@gmail.com · 12345678</span>
            </span>
            <span className="text-[12px] text-accent">Fill in</span>
          </button>
        </div>

        <p className="text-[12px] text-ink-3">Final year project, Abasyn University Islamabad</p>
      </main>

      <aside className="relative hidden overflow-hidden border-l border-line bg-page lg:flex lg:items-center lg:justify-center">
        <div aria-hidden className="absolute inset-0 opacity-60 [background-image:repeating-linear-gradient(to_bottom,transparent_0,transparent_39px,var(--color-line)_39px,var(--color-line)_40px)]" />
        <div className="relative flex w-[min(560px,85%)] flex-col gap-5">
          <div className="card rise p-6" style={{ ['--i' as string]: 0 }}>
            <p className="text-[13px] text-ink-2">December so far</p>
            <div className="mt-3 flex items-end justify-between">
              <div>
                <p className="num text-[32px] leading-none font-medium tracking-[-0.02em]">Rs 56,565</p>
                <p className="mt-2 text-[13px] text-ink-2">spent, 12% less than this point in November</p>
              </div>
              <svg width="160" height="48" viewBox="0 0 160 48" aria-hidden>
                <path d="M0 44 L20 40 L40 22 L60 20 L80 16 L100 14 L120 10 L140 8 L160 6" fill="none" stroke="var(--color-accent)" strokeWidth="2" strokeLinecap="round" />
                <path d="M0 44 L20 38 L40 18 L60 15 L80 11 L100 8 L120 5 L140 3 L160 2" fill="none" stroke="#A39E94" strokeWidth="1.5" strokeDasharray="3 3" />
              </svg>
            </div>
          </div>
          <div className="card ledger rise overflow-hidden" style={{ ['--i' as string]: 1 }}>
            {SAMPLE.map((row) => (
              <div key={row.what} className="grid grid-cols-[72px_1fr_auto] items-center gap-4 border-b border-line py-3 pr-5 pl-4 last:border-0">
                <span className="num text-[12px] text-ink-3">{row.date}</span>
                <span className="flex min-w-0 flex-col">
                  <span className="truncate text-[13px]">{row.what}</span>
                  <span className="text-[12px] text-ink-3">{row.cat}</span>
                </span>
                <span className={`num text-[13px] ${row.credit ? 'text-accent' : ''}`}>{row.amount}</span>
              </div>
            ))}
          </div>
          <p className="rise text-center text-[13px] text-ink-3" style={{ ['--i' as string]: 2 }}>
            Every line filed automatically from statements and bank SMS.
          </p>
        </div>
      </aside>
    </div>
  );
}
