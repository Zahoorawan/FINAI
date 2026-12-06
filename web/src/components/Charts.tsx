import { useMemo } from 'react';
import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

import { useToday } from '@/lib/hooks';
import { compact, money, monthLabel, monthRange, pctChange, shiftMonth, type Month } from '@/lib/format';
import type { MonthForecast, MonthTotal } from '@/lib/types';

const AXIS = { fontSize: 12, fill: 'var(--color-ink-3)', fontFamily: 'var(--font-mono)' };
const SERIES_1 = 'var(--color-accent)';
const SERIES_2 = 'var(--color-series-2)';
const CONTEXT = '#A39E94';

function TooltipBox({ title, rows }: { title: string; rows: { label: string; value: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex min-w-[180px] flex-col gap-1.5 rounded-lg bg-card px-3 py-2.5 shadow-[var(--shadow-float)]">
      <span className="text-[12px] text-ink-3">{title}</span>
      {rows.map((r) => (
        <div key={r.label} className="flex items-center justify-between gap-4 text-[13px]">
          <span className="flex items-center gap-2 text-ink-2">
            <span className="h-0.5 w-3 rounded-full" style={{ background: r.color, opacity: r.dashed ? 0.7 : 1 }} />
            {r.label}
          </span>
          <span className="num text-ink">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex items-center gap-4">
      {items.map((i) => (
        <span key={i.label} className="flex items-center gap-1.5 text-[12px] text-ink-2">
          <svg width="14" height="4" aria-hidden>
            <line x1="1" y1="2" x2="13" y2="2" stroke={i.color} strokeWidth="2" strokeLinecap="round" strokeDasharray={i.dashed ? '3 3' : undefined} />
          </svg>
          {i.label}
        </span>
      ))}
    </div>
  );
}

/**
 * Cumulative spending through the month against the month before. The
 * selected month is the series; last month is quiet context (dashed grey).
 * With a forecast, the rest of the month continues as a dashed accent line
 * inside a light band: the 80% interval, widening with the days still to come.
 */
export function PaceChart({
  month,
  daily,
  forecast,
  height = 280,
}: {
  month: Month;
  daily: Record<string, string>;
  forecast?: MonthForecast;
  height?: number;
}) {
  const prev = shiftMonth(month, -1);
  const prevName = monthLabel(prev, 'short').replace(/ \d+$/, '');
  const curName = monthLabel(month, 'short').replace(/ \d+$/, '');
  const today = useToday();
  const data = useMemo(() => {
    const cur = monthRange(month);
    const before = monthRange(prev);
    const isCurrent = today.getFullYear() === month.year && today.getMonth() + 1 === month.month;
    const lastDay = isCurrent ? today.getDate() : cur.days;
    const key = (m: Month, d: number) => `${m.year}-${String(m.month).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
    const ahead = forecast && forecast.year === month.year && forecast.month === month.month && lastDay < cur.days;
    const path = new Map((forecast?.days ?? []).filter((f) => f.forecast != null).map((f) => [Number(f.date.slice(8)), f.forecast!]));
    const futureDays = cur.days - lastDay;
    let a = 0;
    let b = 0;
    let p = 0;
    const rows = [];
    for (let d = 1; d <= Math.max(cur.days, before.days); d++) {
      if (d <= before.days) b += Number(daily[key(prev, d)] ?? 0);
      if (d <= lastDay) a += Number(daily[key(month, d)] ?? 0);
      let projection: number | null = null;
      let band: [number, number] | null = null;
      if (ahead && d >= lastDay && d <= cur.days) {
        if (d === lastDay) p = a;
        else p += path.get(d) ?? 0;
        // The month-end interval, opened up gradually: uncertainty grows with the square root of days ahead.
        const share = Math.sqrt((d - lastDay) / futureDays);
        projection = p;
        band = [Math.max(a, p - (forecast!.projected_total - forecast!.low) * share), p + (forecast!.high - forecast!.projected_total) * share];
      }
      rows.push({ day: d, current: d <= lastDay ? a : null, previous: d <= before.days ? b : null, projection, band });
    }
    return rows;
  }, [daily, month, prev, forecast, today]);
  const hasProjection = data.some((r) => r.projection != null);

  return (
    <div className="flex flex-col gap-3">
      <Legend
        items={[
          { label: `${curName} so far`, color: SERIES_1 },
          ...(hasProjection ? [{ label: 'Projected, with likely range', color: SERIES_1, dashed: true }] : []),
          { label: prevName, color: CONTEXT, dashed: true },
        ]}
      />
      <div style={{ height }} role="img" aria-label={`Cumulative spending in ${curName} compared with ${prevName}`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="pace-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#1a7f52" stopOpacity={0.16} />
                <stop offset="100%" stopColor="#1a7f52" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis dataKey="day" tick={AXIS} tickLine={false} axisLine={false} ticks={[1, 5, 10, 15, 20, 25, 30]} />
            <YAxis tick={AXIS} tickLine={false} axisLine={false} tickFormatter={compact} width={44} />
            <Tooltip
              cursor={{ stroke: 'var(--color-line-strong)' }}
              content={({ active, payload, label }) =>
                active && payload?.length ? (
                  <TooltipBox
                    title={`Day ${label}`}
                    rows={payload
                      .filter((p) => p.value != null && p.dataKey !== 'band')
                      .filter((p) => !(p.dataKey === 'projection' && p.payload.current != null))
                      .map((p) => ({
                        label: p.dataKey === 'current' ? curName : p.dataKey === 'projection' ? 'Projected' : prevName,
                        value: money(Number(p.value)),
                        color: p.dataKey === 'previous' ? CONTEXT : SERIES_1,
                        dashed: p.dataKey !== 'current',
                      }))
                      .concat(
                        payload[0]?.payload.band && payload[0]?.payload.current == null
                          ? [{
                              label: 'Likely range',
                              value: `${compact(payload[0].payload.band[0])} to ${compact(payload[0].payload.band[1])}`,
                              color: 'transparent',
                              dashed: false,
                            }]
                          : [],
                      )}
                  />
                ) : null
              }
            />
            {hasProjection ? (
              <Area dataKey="band" stroke="none" fill={SERIES_1} fillOpacity={0.08} isAnimationActive={false} activeDot={false} connectNulls={false} />
            ) : null}
            <Line dataKey="previous" stroke={CONTEXT} strokeWidth={2} strokeDasharray="4 4" dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--color-card)' }} isAnimationActive={false} />
            <Area
              dataKey="current"
              stroke={SERIES_1}
              strokeWidth={2}
              fill={hasProjection ? "none" : "url(#pace-fill)"}
              dot={false}
              activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--color-card)' }}
              animationDuration={700}
              animationEasing="ease-out"
              connectNulls={false}
            />
            {hasProjection ? (
              <Line
                dataKey="projection"
                stroke={SERIES_1}
                strokeWidth={2}
                strokeDasharray="4 4"
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--color-card)' }}
                isAnimationActive={false}
                connectNulls={false}
              />
            ) : null}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function MonthlyBars({ months, height = 240 }: { months: MonthTotal[]; height?: number }) {
  const data = months.map((m) => {
    const [y, mo] = m.month.split('-').map(Number);
    return { label: monthLabel({ year: y, month: mo }, 'short').replace(/ \d+$/, ''), spent: Number(m.spent), income: Number(m.income) };
  });
  return (
    <div className="flex flex-col gap-3">
      <Legend
        items={[
          { label: 'Spent', color: SERIES_1 },
          { label: 'Income', color: SERIES_2 },
        ]}
      />
      <div style={{ height }} role="img" aria-label="Spending and income for the last six months">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2} barCategoryGap="28%">
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={false} />
            <YAxis tick={AXIS} tickLine={false} axisLine={false} tickFormatter={compact} width={44} />
            <Tooltip
              cursor={{ fill: 'var(--color-raised)', opacity: 0.6 }}
              content={({ active, payload, label }) =>
                active && payload?.length ? (
                  <TooltipBox
                    title={String(label)}
                    rows={[
                      { label: 'Spent', value: money(Number(payload[0]?.payload.spent)), color: SERIES_1 },
                      { label: 'Income', value: money(Number(payload[0]?.payload.income)), color: SERIES_2 },
                      {
                        label: 'Kept',
                        value: money(Number(payload[0]?.payload.income) - Number(payload[0]?.payload.spent)),
                        color: 'transparent',
                      },
                    ]}
                  />
                ) : null
              }
            />
            <Bar dataKey="spent" fill={SERIES_1} radius={[4, 4, 0, 0]} maxBarSize={22} animationDuration={600} animationEasing="ease-out" />
            <Bar dataKey="income" fill={SERIES_2} radius={[4, 4, 0, 0]} maxBarSize={22} animationDuration={600} animationEasing="ease-out" />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

interface CategoryRow {
  slug: string;
  name: string;
  spent: string;
  previous: string;
}

/** Ranked spending by category: one series, one hue, values as text. */
export function CategoryBars({ rows, limit = 7, previousName }: { rows: CategoryRow[]; limit?: number; previousName: string }) {
  const shown = rows.slice(0, limit);
  const rest = rows.slice(limit);
  const restTotal = rest.reduce((s, r) => s + Number(r.spent), 0);
  const items = restTotal ? [...shown, { slug: '_rest', name: `${rest.length} more`, spent: String(restTotal), previous: '' }] : shown;
  const max = Math.max(...items.map((r) => Number(r.spent)), 1);
  return (
    <ul className="flex flex-col gap-3.5">
      {items.map((r, i) => {
        const change = r.previous !== '' ? pctChange(Number(r.spent), Number(r.previous)) : null;
        return (
          <li key={r.slug} className="group flex flex-col gap-1.5" title={r.previous !== '' ? `${previousName}: ${money(r.previous)}` : undefined}>
            <div className="flex items-baseline justify-between gap-3 text-[13px]">
              <span className="truncate text-ink">{r.name}</span>
              <span className="flex items-baseline gap-2">
                {change !== null ? (
                  <span className={`num text-[12px] ${change > 0 ? 'text-ink-2' : 'text-ink-3'}`}>
                    {change > 0 ? '+' : ''}
                    {change}%
                  </span>
                ) : null}
                <span className="num text-ink">{money(r.spent)}</span>
              </span>
            </div>
            <div className="h-1.5 rounded-full bg-raised">
              <div
                className="h-full origin-left rounded-full animate-[grow_600ms_var(--ease-out)_both]"
                style={{
                  width: `${Math.max((Number(r.spent) / max) * 100, 1.5)}%`,
                  background: r.slug === '_rest' ? CONTEXT : SERIES_1,
                  animationDelay: `${Math.min(i, 6) * 40}ms`,
                }}
              />
            </div>
          </li>
        );
      })}
      <style>{'@keyframes grow{from{transform:scaleX(0.04)}}'}</style>
    </ul>
  );
}
