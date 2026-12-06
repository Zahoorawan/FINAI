import { Checkbox as BaseCheckbox } from '@base-ui/react/checkbox';
import { Dialog as BaseDialog } from '@base-ui/react/dialog';
import { Select as BaseSelect } from '@base-ui/react/select';
import { clsx } from 'clsx';
import { Check, ChevronDown, X } from 'lucide-react';
import type { ButtonHTMLAttributes, ReactNode } from 'react';

import { money } from '@/lib/format';

export { clsx as cx };

type Kind = 'primary' | 'secondary' | 'ghost';

export function Button({
  kind = 'secondary',
  busy,
  icon,
  children,
  className,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: Kind; busy?: boolean; icon?: ReactNode }) {
  return (
    <button type="button" {...rest} disabled={rest.disabled || busy} aria-busy={busy} className={clsx('btn', `btn-${kind}`, className)}>
      {busy ? <Spinner /> : icon}
      {children}
    </button>
  );
}

export function Spinner() {
  return <span aria-hidden className="size-3.5 animate-spin rounded-full border-[1.5px] border-current border-t-transparent" />;
}

export function Amount({ value, direction, exact, className }: { value: string | number; direction?: 'debit' | 'credit'; exact?: boolean; className?: string }) {
  return (
    <span className={clsx('num', direction === 'credit' && 'text-accent', className)}>
      {money(value, { sign: direction, exact })}
    </span>
  );
}

export function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string | null; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[13px] font-medium text-ink">{label}</span>
      {children}
      {error ? <span className="text-[13px] text-negative">{error}</span> : hint ? <span className="text-[13px] text-ink-3">{hint}</span> : null}
    </label>
  );
}

export function Notice({ tone = 'neutral', children }: { tone?: 'neutral' | 'negative' | 'warning' | 'positive'; children: ReactNode }) {
  return (
    <div
      role={tone === 'negative' ? 'alert' : 'status'}
      className={clsx(
        'rounded-lg px-3 py-2.5 text-[13px] leading-5',
        tone === 'neutral' && 'bg-raised text-ink-2',
        tone === 'negative' && 'bg-negative-soft text-negative',
        tone === 'warning' && 'bg-warning-soft text-warning',
        tone === 'positive' && 'bg-accent-soft text-accent',
      )}
    >
      {children}
    </div>
  );
}

export function Checkbox({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <BaseCheckbox.Root
      checked={checked}
      onCheckedChange={(v) => onChange(!!v)}
      aria-label={label}
      className="flex size-4 items-center justify-center rounded-[5px] bg-card shadow-[inset_0_0_0_1px_var(--color-line-strong)] transition-colors duration-150 data-[checked]:bg-accent data-[checked]:shadow-none"
    >
      <BaseCheckbox.Indicator className="text-white">
        <Check size={12} strokeWidth={3} />
      </BaseCheckbox.Indicator>
    </BaseCheckbox.Root>
  );
}

export interface Option {
  value: string;
  label: string;
  group?: string;
}

export function Select({
  value,
  onChange,
  options,
  placeholder = 'Choose',
  label,
  className,
  size = 'md',
}: {
  value: string | null;
  onChange: (v: string | null) => void;
  options: Option[];
  placeholder?: string;
  label: string;
  className?: string;
  size?: 'sm' | 'md';
}) {
  const groups = [...new Set(options.map((o) => o.group ?? ''))];
  const selected = options.find((o) => o.value === value);
  return (
    <BaseSelect.Root value={value} onValueChange={(v) => onChange((v as string | null) ?? null)} items={options}>
      <BaseSelect.Trigger
        aria-label={label}
        className={clsx(
          'input flex items-center justify-between gap-2 text-left',
          size === 'sm' && 'h-8 rounded-md px-2.5 text-[13px]',
          className,
        )}
      >
        <span className={clsx('truncate', !selected && 'text-ink-3')}>{selected?.label ?? placeholder}</span>
        <ChevronDown size={14} className="shrink-0 text-ink-3" />
      </BaseSelect.Trigger>
      <BaseSelect.Portal>
        <BaseSelect.Positioner sideOffset={6} className="z-50 outline-none" alignItemWithTrigger={false}>
          <BaseSelect.Popup className="pop max-h-[min(360px,var(--available-height))] min-w-[var(--anchor-width)] overflow-y-auto rounded-xl bg-card p-1 shadow-[var(--shadow-float)] outline-none">
            {groups.map((g) => (
              <BaseSelect.Group key={g}>
                {g ? <BaseSelect.GroupLabel className="px-2.5 pt-2 pb-1 text-[12px] text-ink-3">{g}</BaseSelect.GroupLabel> : null}
                {options
                  .filter((o) => (o.group ?? '') === g)
                  .map((o) => (
                    <BaseSelect.Item
                      key={o.value}
                      value={o.value}
                      className="flex h-8 cursor-default items-center justify-between gap-6 rounded-md px-2.5 text-[13px] outline-none select-none data-[highlighted]:bg-raised"
                    >
                      <BaseSelect.ItemText>{o.label}</BaseSelect.ItemText>
                      <BaseSelect.ItemIndicator>
                        <Check size={14} className="text-accent" />
                      </BaseSelect.ItemIndicator>
                    </BaseSelect.Item>
                  ))}
              </BaseSelect.Group>
            ))}
          </BaseSelect.Popup>
        </BaseSelect.Positioner>
      </BaseSelect.Portal>
    </BaseSelect.Root>
  );
}

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  width = 560,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  width?: number;
}) {
  return (
    <BaseDialog.Root open={open} onOpenChange={onOpenChange}>
      <BaseDialog.Portal>
        <BaseDialog.Backdrop className="scrim z-40" />
        <BaseDialog.Popup
          style={{ width: `min(${width}px, calc(100vw - 32px))` }}
          className="dialog fixed top-1/2 left-1/2 z-50 max-h-[calc(100vh-64px)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl bg-card shadow-[var(--shadow-float)] outline-none"
        >
          <div className="flex items-start justify-between gap-4 px-6 pt-5 pb-1">
            <div className="flex flex-col gap-1">
              <BaseDialog.Title className="text-[17px] font-medium">{title}</BaseDialog.Title>
              {description ? <BaseDialog.Description className="text-[13px] text-ink-2">{description}</BaseDialog.Description> : null}
            </div>
            <BaseDialog.Close className="btn btn-ghost -mr-2 size-8 px-0" aria-label="Close">
              <X size={16} />
            </BaseDialog.Close>
          </div>
          <div className="px-6 pt-3 pb-6">{children}</div>
        </BaseDialog.Popup>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}

export function Sheet({ open, onOpenChange, title, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; children: ReactNode }) {
  return (
    <BaseDialog.Root open={open} onOpenChange={onOpenChange}>
      <BaseDialog.Portal>
        <BaseDialog.Backdrop className="scrim z-40" />
        <BaseDialog.Popup className="sheet fixed inset-y-2 right-2 z-50 flex w-[min(440px,calc(100vw-16px))] flex-col overflow-hidden rounded-2xl bg-card shadow-[var(--shadow-float)] outline-none">
          <div className="flex h-14 shrink-0 items-center justify-between border-b border-line px-5">
            <BaseDialog.Title className="text-[15px] font-medium">{title}</BaseDialog.Title>
            <BaseDialog.Close className="btn btn-ghost -mr-2 size-8 px-0" aria-label="Close">
              <X size={16} />
            </BaseDialog.Close>
          </div>
          <div className="flex-1 overflow-y-auto overscroll-contain">{children}</div>
        </BaseDialog.Popup>
      </BaseDialog.Portal>
    </BaseDialog.Root>
  );
}

export function Tabs<T extends string>({ value, onChange, options }: { value: T; onChange: (v: T) => void; options: { value: T; label: string; icon?: ReactNode }[] }) {
  return (
    <div role="tablist" className="inline-flex rounded-lg bg-raised p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="tab"
          aria-selected={value === o.value}
          onClick={() => onChange(o.value)}
          className={clsx(
            'inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-[13px] font-medium transition-[background-color,color,box-shadow] duration-150',
            value === o.value ? 'bg-card text-ink shadow-[var(--shadow-card)]' : 'text-ink-2 hover:text-ink',
          )}
        >
          {o.icon}
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={clsx('skeleton', className)} />;
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex flex-col gap-1">
        <h1 className="text-[24px] leading-8 font-medium tracking-[-0.01em]">{title}</h1>
        {description ? <p className="text-[14px] text-ink-2">{description}</p> : null}
      </div>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </div>
  );
}
