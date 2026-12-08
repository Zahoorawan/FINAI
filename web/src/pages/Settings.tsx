import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, Copy, Link2Off, MessageCircle } from 'lucide-react';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';

import { Button, Checkbox, Notice, PageHeader, Skeleton } from '@/components/ui';
import { ApiError, api, del, post } from '@/lib/api';

interface WhatsAppStatus {
  configured: boolean;
  linked: boolean;
  number: string | null;
  business_number: string | null;
  linked_at: string | null;
  alerts: boolean;
  window_open: boolean;
  template: boolean;
  unsigned: boolean;
  send_error: string | null;
}

interface LinkCode {
  code: string;
  expires_at: string;
  message: string;
  business_number: string | null;
}

export default function Settings() {
  return (
    <div className="flex flex-col gap-6 px-8 py-7">
      <PageHeader title="Settings" description="Connect FinAI to WhatsApp and choose what it may send you." />
      <WhatsAppCard />
    </div>
  );
}

/** Minutes and seconds until `iso`, ticking every second; null once it has passed. */
function useCountdown(iso: string | null): string | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!iso) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [iso]);
  if (!iso) return null;
  const left = Math.max(0, Math.round((new Date(iso).getTime() - now) / 1000));
  return left > 0 ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : null;
}

function WhatsAppCard() {
  const queryClient = useQueryClient();
  const status = useQuery({
    queryKey: ['whatsapp', 'status'],
    queryFn: () => api<WhatsAppStatus>('/whatsapp/status'),
    // While a code is showing, watch for the link to land.
    refetchInterval: (q) => (q.state.data && !q.state.data.linked ? 4000 : false),
  });
  const [code, setCode] = useState<LinkCode | null>(null);
  const [busy, setBusy] = useState<'code' | 'unlink' | 'alerts' | null>(null);
  const left = useCountdown(code?.expires_at ?? null);
  const s = status.data;
  const showCode = code && left && !s?.linked;

  const refresh = () => queryClient.invalidateQueries({ queryKey: ['whatsapp', 'status'] });

  const getCode = async () => {
    setBusy('code');
    try {
      setCode(await post<LinkCode>('/whatsapp/link-code'));
    } catch (e) {
      toast.error((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const unlink = async () => {
    setBusy('unlink');
    try {
      await del('/whatsapp/link');
      setCode(null);
      toast.success('WhatsApp disconnected');
      await refresh();
    } catch (e) {
      toast.error((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const setAlerts = async (enabled: boolean) => {
    setBusy('alerts');
    try {
      queryClient.setQueryData(['whatsapp', 'status'], await api<WhatsAppStatus>('/whatsapp/alerts', { method: 'PUT', body: JSON.stringify({ enabled }) }));
    } catch (e) {
      toast.error((e as ApiError).message);
    } finally {
      setBusy(null);
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.success('Copied');
    } catch {
      toast.error('Could not copy; type it instead');
    }
  };

  return (
    <section className="card flex max-w-[720px] flex-col gap-5 p-6" aria-labelledby="wa-title">
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-accent-soft text-accent" aria-hidden>
          <MessageCircle size={18} />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h2 id="wa-title" className="text-[16px] font-medium">
            Connect WhatsApp
          </h2>
          <p className="max-w-[60ch] text-[14px] text-ink-2">
            Ask FinAI questions, forward bank and wallet SMS to save them, send PDF statements or voice notes, all from WhatsApp. Changes
            are saved only after you press Confirm there.
          </p>
        </div>
      </div>

      {s?.unsigned ? (
        <Notice tone="warning">
          Signature check off: add the App secret. Until FINAI_WA_APP_SECRET is in backend/.env, FinAI cannot tell real WhatsApp
          messages from fake ones sent to its webhook address.
        </Notice>
      ) : null}

      {!s ? (
        <Skeleton className="h-16" />
      ) : !s.configured ? (
        <Notice tone="warning">
          WhatsApp is not set up on this FinAI server yet. Add the FINAI_WA_ values from your Meta developer app to backend/.env and
          restart the API (see the README, WhatsApp setup).
        </Notice>
      ) : s.linked ? (
        <div className="flex items-center justify-between gap-4 rounded-lg bg-raised px-4 py-3">
          <div className="flex flex-col gap-0.5">
            <span className="text-[14px]">
              Linked to <span className="num">{s.number}</span>
            </span>
            <span className="text-[12px] text-ink-3">
              {s.linked_at ? `Since ${new Date(s.linked_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}` : null}
              {s.business_number ? <> · FinAI&rsquo;s number <span className="num">{s.business_number}</span></> : null}
            </span>
          </div>
          <Button kind="ghost" icon={<Link2Off size={15} />} busy={busy === 'unlink'} onClick={() => void unlink()}>
            Disconnect
          </Button>
        </div>
      ) : showCode ? (
        <div className="flex flex-col gap-3 rounded-lg bg-raised px-4 py-4">
          <p className="text-[14px] text-ink-2">
            From the phone you want to link, send this message to FinAI&rsquo;s WhatsApp number
            {code.business_number ? (
              <>
                {' '}
                <span className="num text-ink">{code.business_number}</span>
              </>
            ) : null}
            :
          </p>
          <div className="flex items-center gap-3">
            <span className="num rounded-md bg-card px-3 py-2 text-[22px] tracking-[0.08em] shadow-[inset_0_0_0_1px_var(--color-line-strong)]">
              {code.message}
            </span>
            <Button kind="ghost" icon={<Copy size={15} />} onClick={() => void copy(code.message)}>
              Copy
            </Button>
          </div>
          <p className="text-[12px] text-ink-3" aria-live="polite">
            The code works once and expires in <span className="num">{left}</span>. This page updates when the link is made.
          </p>
        </div>
      ) : (
        <div className="flex items-center gap-3">
          <Button kind="primary" busy={busy === 'code'} onClick={() => void getCode()}>
            {code ? 'Get a new code' : 'Get a link code'}
          </Button>
          {code ? <span className="text-[13px] text-ink-3">The last code expired.</span> : null}
        </div>
      )}

      {s?.linked && s.send_error ? <Notice tone="warning">{s.send_error}</Notice> : null}

      {s?.configured ? (
        <div className="flex flex-col gap-2 border-t border-line pt-4">
          <label className="flex items-center gap-3 text-[14px]">
            <Checkbox checked={s.alerts} onChange={(v) => void setAlerts(v)} label="Send me alerts on WhatsApp" />
            <span className="flex items-center gap-1.5">
              <Bell size={14} className="text-ink-3" aria-hidden />
              Send me alerts on WhatsApp
            </span>
          </label>
          <p className="pl-7 text-[12px] text-ink-3">
            A budget likely to go over, a bill due tomorrow, unusual activity, nudges when your salary comes in or before a costly weekend, and a three-line summary of your week every Monday. At most once each, checked every hour.{' '}
            {s.template
              ? 'Sent any time.'
              : 'WhatsApp lets FinAI write first only within 24 hours of your last message to it, so alerts wait for that window.'}
          </p>
        </div>
      ) : null}
    </section>
  );
}
