import { Command } from 'cmdk';
import {
  ArrowLeftRight,
  ChevronLeft,
  ChevronRight,
  AlarmClock,
  Goal,
  LayoutGrid,
  LogOut,
  MessageCircle,
  Plus,
  Repeat,
  Search,
  Wallet,
  Settings,
} from 'lucide-react';
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router';

import { useAuth } from '@/lib/auth-context';
import { monthLabel, shiftMonth, thisMonth, type Month } from '@/lib/format';
import { useAccounts, useReminders } from '@/lib/queries';
import { useWorkspace, WorkspaceContext, type Workspace } from '@/lib/workspace';

import { cx } from '@/lib/cx';

import { AddDialog, type AddMode } from './AddDialog';
import { ReminderWatcher } from './ReminderWatcher';
import { VoiceProvider } from './VoiceProvider';


const NAV = [
  { to: '/', label: 'Overview', icon: LayoutGrid, key: '1' },
  { to: '/transactions', label: 'Transactions', icon: ArrowLeftRight, key: '2' },
  { to: '/budgets', label: 'Budgets', icon: Wallet, key: '3' },
  { to: '/goals', label: 'Goals', icon: Goal, key: '4' },
  { to: '/recurring', label: 'Bills and subscriptions', icon: Repeat, key: '5' },
  { to: '/reminders', label: 'Reminders', icon: AlarmClock, key: '6' },
  { to: '/assistant', label: 'Assistant', icon: MessageCircle, key: '7' },
  { to: '/settings', label: 'Settings', icon: Settings, key: '8' },
];

export function Shell() {
  const [month, setMonth] = useState<Month>(thisMonth);
  const [addMode, setAddMode] = useState<AddMode | null>(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const workspace = useMemo<Workspace>(() => ({ month, setMonth, openAdd: (mode = 'sms') => setAddMode(mode) }), [month]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <WorkspaceContext.Provider value={workspace}>
      <VoiceProvider>
      <ReminderWatcher />
      <div className="flex min-h-screen">
        <Sidebar onSearch={() => setPaletteOpen(true)} onAdd={() => setAddMode('sms')} />
        <main className="m-2 ml-0 flex min-w-0 flex-1 flex-col rounded-2xl bg-page shadow-[0_0_0_1px_var(--color-line)]">
          <PageFade>
            <Outlet />
          </PageFade>
        </main>
      </div>
      <AddDialog mode={addMode} onClose={() => setAddMode(null)} onModeChange={setAddMode} />
      <Palette open={paletteOpen} onOpenChange={setPaletteOpen} onAdd={(m) => setAddMode(m)} />
      </VoiceProvider>
    </WorkspaceContext.Provider>
  );
}

/** Pages change tens of times a day, so only a short opacity fade: it bridges the swap without moving content. */
function PageFade({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <div key={pathname} className="flex flex-1 flex-col animate-[page-in_160ms_ease-out]">
      <style>{'@keyframes page-in{from{opacity:0}}'}</style>
      {children}
    </div>
  );
}

function Sidebar({ onSearch, onAdd }: { onSearch: () => void; onAdd: () => void }) {
  const { user, signOut } = useAuth();
  const accounts = useAccounts();
  const reminders = useReminders();
  const dueCount = (reminders.data ?? []).filter((r) => r.state === 'due').length;
  return (
    <aside className="sticky top-0 flex h-screen w-[248px] shrink-0 flex-col gap-6 px-3 py-4">
      <div className="flex items-center gap-2.5 px-2">
        <Mark />
        <span className="text-[16px] font-semibold tracking-[-0.01em]">FinAI</span>
      </div>

      <div className="flex flex-col gap-2">
        <button type="button" onClick={onAdd} className="btn btn-primary w-full justify-start">
          <Plus size={16} />
          Add transactions
        </button>
        <button type="button" onClick={onSearch} className="btn btn-ghost w-full justify-between font-normal">
          <span className="flex items-center gap-2">
            <Search size={16} />
            Search
          </span>
          <span className="flex gap-1">
            <kbd className="kbd">Ctrl</kbd>
            <kbd className="kbd">K</kbd>
          </span>
        </button>
      </div>

      <nav className="flex flex-col gap-0.5" aria-label="Main">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              cx(
                'flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[14px] transition-colors duration-150',
                isActive ? 'bg-card font-medium text-ink shadow-[var(--shadow-card)]' : 'text-ink-2 hover:bg-raised hover:text-ink',
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon size={16} strokeWidth={1.75} className={isActive ? 'text-accent' : 'text-ink-3'} />
                {label}
                {to === '/reminders' && dueCount ? (
                  <span className="num ml-auto rounded-full bg-warning px-1.5 text-[11px] leading-[18px] font-medium text-white" aria-label={`${dueCount} due`}>
                    {dueCount}
                  </span>
                ) : null}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="flex flex-col gap-1">
        <span className="px-2.5 pb-1 text-[12px] text-ink-3">Accounts</span>
        {(accounts.data ?? []).map((a) => (
          <div key={a.id} className="flex h-8 items-center justify-between rounded-lg px-2.5 text-[13px] text-ink-2">
            <span className="truncate">{a.nickname ?? a.institution}</span>
            {a.last4 ? <span className="num text-[12px] text-ink-3">··{a.last4}</span> : null}
          </div>
        ))}
        {accounts.data?.length === 0 ? <span className="px-2.5 text-[13px] text-ink-3">Added when you import</span> : null}
      </div>

      <div className="mt-auto flex items-center justify-between gap-2 rounded-lg px-2.5 py-2">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[12px] font-medium text-accent">
            {initials(user?.full_name ?? '')}
          </span>
          <div className="flex min-w-0 flex-col">
            <span className="truncate text-[13px] font-medium">{user?.full_name}</span>
            <span className="truncate text-[12px] text-ink-3">{user?.email}</span>
          </div>
        </div>
        <button type="button" onClick={signOut} className="btn btn-ghost size-8 shrink-0 px-0" aria-label="Sign out" title="Sign out">
          <LogOut size={15} />
        </button>
      </div>
    </aside>
  );
}

export function Mark({ size = 24 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="8" fill="var(--color-accent)" />
      <path d="M11 7v18" stroke="#E9A497" strokeWidth="2" />
      <path d="M14 11h10M14 16h10M14 21h7" stroke="#FDFBF7" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join('');
}

/** Topbar used by pages that follow the selected month. */
export function MonthSwitcher() {
  const { month, setMonth } = useWorkspace();
  const current = thisMonth();
  const atCurrent = month.year === current.year && month.month === current.month;
  return (
    <div className="flex items-center gap-1 rounded-lg bg-card p-0.5 shadow-[var(--shadow-card)]">
      <button type="button" className="btn btn-ghost size-8 px-0" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))}>
        <ChevronLeft size={16} />
      </button>
      <span className="num w-[136px] text-center text-[13px] font-medium" aria-live="polite">
        {monthLabel(month)}
      </span>
      <button
        type="button"
        className="btn btn-ghost size-8 px-0"
        aria-label="Next month"
        disabled={atCurrent}
        onClick={() => setMonth(shiftMonth(month, 1))}
      >
        <ChevronRight size={16} />
      </button>
    </div>
  );
}

/** Ctrl+K palette. Opened by keyboard many times a day, so it has no open or close animation. */
function Palette({ open, onOpenChange, onAdd }: { open: boolean; onOpenChange: (o: boolean) => void; onAdd: (m: AddMode) => void }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const close = () => {
    setQuery('');
    onOpenChange(false);
  };

  const run = (fn: () => void) => {
    close();
    fn();
  };

  return (
    <Command.Dialog
      open={open}
      onOpenChange={(o) => (o ? onOpenChange(true) : close())}
      label="Search FinAI"
      overlayClassName="fixed inset-0 z-40 bg-ink/20"
      contentClassName="fixed top-[18vh] left-1/2 z-50 w-[min(560px,calc(100vw-32px))] -translate-x-1/2 overflow-hidden rounded-2xl bg-card shadow-[var(--shadow-float)]"
    >
      <div className="flex items-center gap-2.5 border-b border-line px-4">
        <Search size={16} className="text-ink-3" />
        <Command.Input
          value={query}
          onValueChange={setQuery}
          placeholder="Search pages and actions, or type a merchant"
          className="h-12 flex-1 bg-transparent text-[15px] outline-none placeholder:text-ink-3"
        />
        <kbd className="kbd">Esc</kbd>
      </div>
      <Command.List className="max-h-[360px] overflow-y-auto p-1.5">
        <Command.Empty className="px-3 py-6 text-center text-[13px] text-ink-3">No match</Command.Empty>
        {query.trim() ? (
          <Command.Group heading="Assistant" className="palette-group">
            <PaletteItem onSelect={() => run(() => navigate(`/assistant?q=${encodeURIComponent(query.trim())}`))} value={`ask ${query}`}>
              <MessageCircle size={15} className="text-ink-3" />
              Ask FinAI “{query.trim()}”
            </PaletteItem>
          </Command.Group>
        ) : null}
        {query.trim() ? (
          <Command.Group heading="Transactions" className="palette-group">
            <PaletteItem onSelect={() => run(() => navigate(`/transactions?q=${encodeURIComponent(query.trim())}`))} value={`search ${query}`}>
              <Search size={15} className="text-ink-3" />
              Find transactions matching “{query.trim()}”
            </PaletteItem>
          </Command.Group>
        ) : null}
        <Command.Group heading="Add" className="palette-group">
          <PaletteItem onSelect={() => run(() => onAdd('sms'))}>
            <Plus size={15} className="text-ink-3" /> Paste bank or wallet SMS
          </PaletteItem>
          <PaletteItem onSelect={() => run(() => onAdd('statement'))}>
            <Plus size={15} className="text-ink-3" /> Upload a statement
          </PaletteItem>
          <PaletteItem onSelect={() => run(() => onAdd('manual'))}>
            <Plus size={15} className="text-ink-3" /> Enter a transaction by hand
          </PaletteItem>
        </Command.Group>
        <Command.Group heading="Go to" className="palette-group">
          {NAV.map(({ to, label, icon: Icon }) => (
            <PaletteItem key={to} onSelect={() => run(() => navigate(to))}>
              <Icon size={15} className="text-ink-3" /> {label}
            </PaletteItem>
          ))}
        </Command.Group>
      </Command.List>
      <style>{`.palette-group [cmdk-group-heading]{padding:8px 10px 4px;font-size:12px;color:var(--color-ink-3)}`}</style>
    </Command.Dialog>
  );
}

function PaletteItem({ children, onSelect, value }: { children: ReactNode; onSelect: () => void; value?: string }) {
  return (
    <Command.Item
      value={value}
      onSelect={onSelect}
      className="flex h-9 cursor-default items-center gap-2.5 rounded-lg px-2.5 text-[14px] data-[selected=true]:bg-raised"
    >
      {children}
    </Command.Item>
  );
}
