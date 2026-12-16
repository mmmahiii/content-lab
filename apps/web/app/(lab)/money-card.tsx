'use client';

import { BadgeCheck, ExternalLink, Plus, RefreshCw, Trash2 } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react';

import { Card, CardTitle, Pill, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import {
  factoryFetch,
  money,
  sendJson,
  type Currency,
  type MoneyAccount,
  type MoneySummary,
} from '@/lib/factory';

/* Series colours: validated (CVD + contrast, adjacent pairs in this stack order) against the
   card surface #111118. They mark identity only; every number stays in the text colours. */
const SERIES: Record<MoneyAccount['provider'], string> = {
  gemini: '#338ced',
  anthropic: '#e76624',
  openai: '#00a888',
};
const STACK: MoneyAccount['provider'][] = ['gemini', 'anthropic', 'openai'];
const NAME: Record<MoneyAccount['provider'], string> = {
  gemini: 'Gemini',
  anthropic: 'Claude',
  openai: 'ChatGPT',
};
/** ChatGPT shows only once it's in use (an OpenAI key, a balance or some spending). */
const shownSeries = (data: MoneySummary) =>
  STACK.filter(
    (p) =>
      p !== 'openai' ||
      data.accounts.some((a) => a.provider === 'openai') ||
      data.daily.some((d) => (d.openai ?? 0) > 0),
  );
const LEGEND: Record<MoneyAccount['provider'], string> = {
  gemini: 'Gemini (pictures)',
  anthropic: 'Claude (writing)',
  openai: 'ChatGPT (writing)',
};

const dayLabel = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

// ---- one account ------------------------------------------------------------------------

function AmountForm({
  account,
  kind,
  onDone,
  onCancel,
}: {
  account: MoneyAccount;
  kind: 'balance' | 'topup';
  onDone: () => void;
  onCancel?: () => void;
}) {
  const notify = useToast();
  const [amount, setAmount] = useState('');
  const [currency, setCurrency] = useState<Currency>(account.currency);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    const cleaned = amount.replace(/[£$,\s]/g, '');
    const value = cleaned ? Number(cleaned) : NaN;
    if (!Number.isFinite(value) || value < 0 || (kind === 'topup' && value === 0))
      return notify('Enter an amount, like 5 or 4.50', 'danger');
    setBusy(true);
    try {
      await sendJson('/credits', 'POST', {
        provider: account.provider,
        kind,
        amount: value,
        currency,
      });
      notify(kind === 'topup' ? 'Top-up added' : `${account.label} balance saved`, 'success');
      onDone();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-3 rounded-2xl border border-line bg-ink-sunken/60 p-3">
      <div className="mb-2 text-xs text-fg-muted">
        {kind === 'topup'
          ? `How much did you just add to ${account.label}?`
          : `What does your ${account.label} billing page show right now?`}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex overflow-hidden rounded-xl border border-line" role="group">
          {(['GBP', 'USD'] as const).map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCurrency(c)}
              aria-pressed={currency === c}
              className={cn(
                'px-3 py-2 text-sm font-semibold',
                currency === c ? 'bg-white/12 text-fg' : 'text-fg-subtle hover:text-fg',
              )}
            >
              {c === 'GBP' ? '£' : '$'}
            </button>
          ))}
        </div>
        <input
          aria-label={`${account.label} ${kind === 'topup' ? 'top-up' : 'balance'} amount`}
          className={cn(inputClass, 'w-28 py-2')}
          inputMode="decimal"
          placeholder={kind === 'topup' ? '5.00' : '4.00'}
          value={amount}
          autoFocus={Boolean(onCancel)}
          onChange={(e) => setAmount(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && save()}
        />
        <Button size="sm" variant="primary" onClick={save} disabled={busy}>
          Save
        </Button>
        {onCancel ? (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        ) : null}
      </div>
    </div>
  );
}

const shortDay = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

/** Says plainly whether "left" comes from the provider's own bill or the app's own record. */
function Accuracy({ account }: { account: MoneyAccount }) {
  if (account.accuracy === 'exact') {
    const outside = account.outside_gbp ?? 0;
    return (
      <div className="mt-2 text-xs text-fg-muted">
        <span className="mr-1.5 inline-flex align-middle">
          <Pill tone="approved">
            <BadgeCheck className="mr-1 h-3 w-3" /> Exact
          </Pill>
        </span>
        From {account.label}&apos;s own bill up to the end of{' '}
        {account.exact_through ? shortDay(account.exact_through) : 'yesterday'} (UTC), so other
        tools using this account are counted
        {outside >= 0.005 ? ` (${money(outside)} of it was spent outside Content Lab)` : ''}.
        Anything after that counts Content Lab&apos;s own spending until the bill catches up.
      </div>
    );
  }
  if (account.accuracy === 'waiting') {
    return (
      <div className="mt-2 text-xs text-fg-muted">
        <span className="mr-1.5 inline-flex align-middle">
          <Pill tone="draft">Estimate for now</Pill>
        </span>
        {account.label}&apos;s bill only shows a day once it&apos;s over (midnight UTC), and can
        take a little longer. Until then this counts Content Lab&apos;s own spending; it turns exact
        when the bill catches up.
      </div>
    );
  }
  return (
    <div className="mt-2 text-xs text-fg-muted">
      <span className="mr-1.5 inline-flex align-middle">
        <Pill tone="draft">Estimate</Pill>
      </span>
      {account.billing_error ? (
        <>
          Couldn&apos;t read {account.label}&apos;s bill: {account.billing_error}.{' '}
        </>
      ) : null}
      Counts only what Content Lab spends.{' '}
      {account.admin_key_possible ? (
        account.admin_key ? null : (
          <>
            Spending by other tools isn&apos;t seen.{' '}
            <Link href="/settings#exact-money" className="text-fg underline">
              Make it exact (optional)
            </Link>
          </>
        )
      ) : (
        <>
          Google doesn&apos;t let apps read Gemini spending simply, so correct it from the billing
          page if other tools use this key.
        </>
      )}
    </div>
  );
}

function AccountTile({ account, onChange }: { account: MoneyAccount; onChange: () => void }) {
  const notify = useToast();
  const [form, setForm] = useState<'balance' | 'topup' | null>(null);
  const [history, setHistory] = useState(false);
  const color = SERIES[account.provider];
  const loaded = account.loaded_gbp;
  const left = account.left_gbp ?? 0;
  const leftShare = loaded > 0 ? Math.max(0, Math.min(1, left / loaded)) : 0;
  const low = account.known && loaded > 0 && leftShare < 0.2;

  const remove = async (id: number) => {
    try {
      await factoryFetch(`/credits/${id}`, { method: 'DELETE' });
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };

  return (
    <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} aria-hidden />
          <span className="font-semibold">{account.label}</span>
          <span className="text-xs text-fg-subtle">{account.role}</span>
        </div>
        <a
          href={account.console}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs text-fg-subtle hover:text-fg"
        >
          Billing page <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      {account.known && account.left !== null ? (
        <>
          <div className="mt-3 flex items-baseline gap-2">
            <span
              className={cn(
                'text-3xl font-bold tabular-nums tracking-tight',
                left < 0 && 'text-danger',
              )}
            >
              {money(account.left, account.currency)}
            </span>
            <span className="text-sm text-fg-muted">left</span>
            {account.currency === 'USD' ? (
              <span className="text-sm text-fg-subtle">≈ {money(left)}</span>
            ) : null}
            {low ? <Pill tone="rejected">Running low</Pill> : null}
          </div>
          <div
            className="mt-3 flex h-2.5 gap-[2px] overflow-hidden rounded-full"
            role="meter"
            aria-label={`${account.label}: share of credit left`}
            aria-valuenow={Math.round(leftShare * 100)}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            {leftShare > 0 ? (
              <div
                className="h-full rounded-full"
                style={{ width: `${leftShare * 100}%`, background: color }}
              />
            ) : null}
            <div className="h-full flex-1 rounded-full bg-white/10" />
          </div>
          <div className="mt-2 text-xs text-fg-subtle">
            {money(account.spent, account.currency)} used of{' '}
            {money(account.loaded, account.currency)} since{' '}
            {account.as_of ? dayLabel(account.as_of.slice(0, 10)) : 'you set it'}
          </div>
          <Accuracy account={account} />
          {form ? (
            <AmountForm
              account={account}
              kind={form}
              onCancel={() => setForm(null)}
              onDone={() => {
                setForm(null);
                onChange();
              }}
            />
          ) : (
            <div className="mt-3 flex flex-wrap gap-1">
              <Button size="sm" variant="glass" onClick={() => setForm('topup')}>
                <Plus className="h-3.5 w-3.5" /> Add a top-up
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setForm('balance')}>
                <RefreshCw className="h-3.5 w-3.5" /> Correct the balance
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setHistory((h) => !h)}>
                {history ? 'Hide history' : 'History'}
              </Button>
            </div>
          )}
          {history ? (
            <ul className="mt-2 space-y-1 text-xs">
              {[...account.entries].reverse().map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-2 text-fg-muted">
                  <span>
                    {dayLabel(e.at.slice(0, 10))} ·{' '}
                    {e.kind === 'topup' ? 'Topped up' : 'Balance set to'}{' '}
                    <span className="tabular-nums text-fg">{money(e.amount, e.currency)}</span>
                  </span>
                  <button
                    type="button"
                    onClick={() => remove(e.id)}
                    aria-label="Remove this entry"
                    className="rounded-full p-1 text-fg-subtle hover:bg-white/8 hover:text-danger"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </>
      ) : (
        <>
          <div className="mt-3 text-sm text-fg-muted">
            Not set yet. Open the billing page, then type the balance it shows. You only do this
            once; after that, add each top-up.
          </div>
          <AmountForm account={account} kind="balance" onDone={onChange} />
        </>
      )}
    </div>
  );
}

// ---- the month chart --------------------------------------------------------------------

function niceStep(max: number): number {
  const raw = max / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const norm = raw / mag;
  return (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(720);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

function MonthChart({ data }: { data: MoneySummary }) {
  const [wrapRef, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const height = 250;
  const pad = { top: 18, right: 92, bottom: 26, left: 44 };
  const innerW = Math.max(width - pad.left - pad.right, 120);
  const innerH = height - pad.top - pad.bottom;
  const days = data.days_in_month;
  const today = data.today;

  // Running totals per account, up to today.
  const running = useMemo(() => {
    const acc = { gemini: 0, anthropic: 0, openai: 0 };
    return data.daily.map((d) => {
      acc.gemini += d.gemini;
      acc.anthropic += d.anthropic + d.other;
      acc.openai += d.openai ?? 0;
      return {
        ...d,
        gemini_total: acc.gemini,
        anthropic_total: acc.anthropic,
        openai_total: acc.openai,
        all_total: acc.gemini + acc.anthropic + acc.openai,
      };
    });
  }, [data.daily]);

  const available =
    data.total_left_gbp !== null && data.all_accounts_known
      ? data.spent_gbp + Math.max(data.total_left_gbp, 0)
      : null;
  const base = Math.max(data.forecast_gbp, data.spent_gbp, available ?? 0, 0.05);
  const capOnChart = data.cap_gbp <= base * 2.5;
  const yMax = (capOnChart ? Math.max(base, data.cap_gbp) : base) * 1.12;
  const step = niceStep(yMax);
  const ticks = Array.from({ length: Math.floor(yMax / step) + 1 }, (_, i) => i * step);

  const x = (day: number) => pad.left + ((day - 1) / Math.max(days - 1, 1)) * innerW;
  const y = (v: number) => pad.top + innerH - (v / yMax) * innerH;

  const shown = running.slice(0, today);
  const area = (lower: (r: (typeof running)[number]) => number, upper: typeof lower) => {
    if (!shown.length) return '';
    const top = shown.map((r) => `${x(r.day)},${y(upper(r))}`).join(' L');
    const bottom = [...shown]
      .reverse()
      .map((r) => `${x(r.day)},${y(lower(r))}`)
      .join(' L');
    return `M${top} L${bottom} Z`;
  };
  const geminiArea = area(
    () => 0,
    (r) => r.gemini_total,
  );
  const claudeArea = area(
    (r) => r.gemini_total,
    (r) => r.gemini_total + r.anthropic_total,
  );
  const openaiArea = area(
    (r) => r.gemini_total + r.anthropic_total,
    (r) => r.all_total,
  );
  const totalLine = shown.map((r, i) => `${i ? 'L' : 'M'}${x(r.day)},${y(r.all_total)}`).join(' ');
  const showForecast = data.is_current_month && today < days && data.pace_gbp_per_day > 0;

  const onMove = (e: PointerEvent<SVGRectElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const day = Math.round(((e.clientX - box.left) / box.width) * (days - 1)) + 1;
    setHover(Math.min(Math.max(day, 1), days));
  };
  const hovered = hover ? running[hover - 1] : null;
  const future = hover !== null && data.is_current_month && hover > today;
  const forecastAt = (day: number) =>
    data.spent_gbp + data.pace_gbp_per_day * Math.max(day - today, 0);

  // Labels at the right edge; nudge apart when they'd collide.
  const endLabels: { key: string; y: number; text: string; sub: string }[] = [];
  if (showForecast)
    endLabels.push({
      key: 'forecast',
      y: y(data.forecast_gbp),
      text: money(data.forecast_gbp),
      sub: 'forecast',
    });
  else if (shown.length && data.spent_gbp > 0)
    endLabels.push({
      key: 'spent',
      y: y(data.spent_gbp),
      text: money(data.spent_gbp),
      sub: 'spent',
    });
  if (available !== null)
    endLabels.push({
      key: 'available',
      y: y(available),
      text: money(available),
      sub: 'credits run out',
    });
  if (capOnChart)
    endLabels.push({
      key: 'cap',
      y: y(data.cap_gbp),
      text: money(data.cap_gbp),
      sub: 'monthly cap',
    });
  endLabels.sort((a, b) => a.y - b.y);
  for (let i = 1; i < endLabels.length; i++)
    if (endLabels[i].y - endLabels[i - 1].y < 26) endLabels[i].y = endLabels[i - 1].y + 26;

  const xTicks = [1, 8, 15, 22, days].filter((d, i, a) => a.indexOf(d) === i && d <= days);

  return (
    <div ref={wrapRef} className="relative">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`Spend so far this month ${money(data.spent_gbp)}, forecast ${money(data.forecast_gbp)} by month end, monthly cap ${money(data.cap_gbp)}.`}
        className="block overflow-visible"
      >
        {ticks.map((t) => (
          <g key={t}>
            <line
              x1={pad.left}
              x2={pad.left + innerW}
              y1={y(t)}
              y2={y(t)}
              stroke="rgb(255 255 255 / 0.07)"
            />
            <text
              x={pad.left - 8}
              y={y(t)}
              dy="0.32em"
              textAnchor="end"
              className="fill-fg-subtle text-[11px] tabular-nums"
            >
              {money(t)}
            </text>
          </g>
        ))}
        {xTicks.map((d) => (
          <text
            key={d}
            x={x(d)}
            y={height - 6}
            textAnchor="middle"
            className="fill-fg-subtle text-[11px]"
          >
            {dayLabel(data.daily[d - 1].date)}
          </text>
        ))}

        {capOnChart ? (
          <line
            x1={pad.left}
            x2={pad.left + innerW}
            y1={y(data.cap_gbp)}
            y2={y(data.cap_gbp)}
            stroke="var(--color-danger)"
            strokeOpacity={0.7}
            strokeDasharray="6 5"
            strokeWidth={1.5}
          />
        ) : null}
        {available !== null ? (
          <line
            x1={pad.left}
            x2={pad.left + innerW}
            y1={y(available)}
            y2={y(available)}
            stroke="var(--color-signal)"
            strokeOpacity={0.75}
            strokeDasharray="2 4"
            strokeWidth={1.5}
          />
        ) : null}

        <path d={geminiArea} fill={SERIES.gemini} fillOpacity={0.55} />
        <path d={claudeArea} fill={SERIES.anthropic} fillOpacity={0.55} />
        <path d={openaiArea} fill={SERIES.openai} fillOpacity={0.55} />
        {shown.length ? (
          <path d={totalLine} fill="none" stroke="var(--color-fg)" strokeWidth={2} />
        ) : null}
        {showForecast ? (
          <line
            x1={x(today)}
            y1={y(data.spent_gbp)}
            x2={x(days)}
            y2={y(data.forecast_gbp)}
            stroke="var(--color-fg)"
            strokeOpacity={0.55}
            strokeWidth={2}
            strokeDasharray="5 5"
          />
        ) : null}
        {data.is_current_month && shown.length ? (
          <circle
            cx={x(today)}
            cy={y(data.spent_gbp)}
            r={4.5}
            fill="var(--color-fg)"
            stroke="#111118"
            strokeWidth={2}
          />
        ) : null}

        {endLabels.map((l) => (
          <g key={l.key} transform={`translate(${pad.left + innerW + 8}, ${l.y})`}>
            <text dy="0.1em" className="fill-fg text-[12px] font-semibold tabular-nums">
              {l.text}
            </text>
            <text dy="1.25em" className="fill-fg-subtle text-[10.5px]">
              {l.sub}
            </text>
          </g>
        ))}

        {hover !== null ? (
          <line
            x1={x(hover)}
            x2={x(hover)}
            y1={pad.top}
            y2={pad.top + innerH}
            stroke="rgb(255 255 255 / 0.35)"
          />
        ) : null}
        <rect
          x={pad.left}
          y={pad.top}
          width={innerW}
          height={innerH}
          fill="transparent"
          onPointerMove={onMove}
          onPointerLeave={() => setHover(null)}
        />
      </svg>

      {hovered ? (
        <div
          className="pointer-events-none absolute top-2 z-10 min-w-44 rounded-xl border border-line-strong bg-ink/95 px-3 py-2 text-xs shadow-xl backdrop-blur"
          style={
            x(hovered.day) > width / 2
              ? { right: width - x(hovered.day) + 12 }
              : { left: x(hovered.day) + 12 }
          }
        >
          <div className="mb-1 text-fg-subtle">{dayLabel(hovered.date)}</div>
          {future ? (
            <div className="flex justify-between gap-4">
              <span className="text-fg-muted">Forecast by then</span>
              <span className="font-semibold tabular-nums">{money(forecastAt(hovered.day))}</span>
            </div>
          ) : (
            <>
              <div className="flex justify-between gap-4">
                <span className="text-fg-muted">Spent so far</span>
                <span className="font-semibold tabular-nums">{money(hovered.all_total)}</span>
              </div>
              {shownSeries(data).map((p) => (
                <div key={p} className="flex items-center justify-between gap-4">
                  <span className="flex items-center gap-1.5 text-fg-muted">
                    <span className="h-0.5 w-3" style={{ background: SERIES[p] }} />
                    {NAME[p]}
                  </span>
                  <span className="tabular-nums">{money(hovered[`${p}_total` as const])}</span>
                </div>
              ))}
              <div className="mt-1 flex justify-between gap-4 border-t border-line pt-1">
                <span className="text-fg-muted">That day</span>
                <span className="tabular-nums">
                  {money(
                    hovered.gemini + hovered.anthropic + (hovered.openai ?? 0) + hovered.other,
                  )}
                </span>
              </div>
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}

function Legend({ data }: { data: MoneySummary }) {
  const capOff = data.cap_gbp > Math.max(data.forecast_gbp, data.spent_gbp, 0.05) * 2.5;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-fg-muted">
      {shownSeries(data).map((p) => (
        <span key={p} className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-sm" style={{ background: SERIES[p] }} />
          {LEGEND[p]}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <svg width="18" height="6" aria-hidden>
          <line
            x1="0"
            x2="18"
            y1="3"
            y2="3"
            stroke="currentColor"
            strokeWidth="2"
            strokeDasharray="4 3"
          />
        </svg>
        Forecast
      </span>
      {data.all_accounts_known ? (
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="6" aria-hidden>
            <line
              x1="0"
              x2="18"
              y1="3"
              y2="3"
              stroke="var(--color-signal)"
              strokeWidth="2"
              strokeDasharray="2 3"
            />
          </svg>
          Where your credits run out
        </span>
      ) : null}
      {capOff ? (
        <span className="text-fg-subtle">
          Monthly cap {money(data.cap_gbp)} is far above this, so it&apos;s not drawn.
        </span>
      ) : (
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="6" aria-hidden>
            <line
              x1="0"
              x2="18"
              y1="3"
              y2="3"
              stroke="var(--color-danger)"
              strokeWidth="2"
              strokeDasharray="6 4"
            />
          </svg>
          Monthly cap
        </span>
      )}
    </div>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-white/[0.03] px-4 py-3">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-fg-subtle">
        {label}
      </div>
      <div className="mt-1 text-xl font-bold tabular-nums tracking-tight">{value}</div>
      {note ? <div className="mt-0.5 text-xs text-fg-muted">{note}</div> : null}
    </div>
  );
}

// ---- the card ---------------------------------------------------------------------------

export function MoneyCard({ data, onChange }: { data: MoneySummary; onChange: () => void }) {
  const [table, setTable] = useState(false);
  const chatgpt = shownSeries(data).includes('openai');
  const capShare = data.cap_gbp ? (100 * data.forecast_gbp) / data.cap_gbp : 0;
  const runsOut = data.runs_out_on
    ? new Date(`${data.runs_out_on}T12:00:00`).toLocaleDateString('en-GB', {
        day: 'numeric',
        month: 'long',
      })
    : null;
  return (
    <Card>
      <CardTitle
        hint={
          data.all_exact
            ? 'Exact · from your accounts’ own bills'
            : 'Each account says if it’s exact or an estimate'
        }
      >
        Money in your AI accounts
      </CardTitle>
      <div
        className={cn(
          'grid gap-4 md:grid-cols-2',
          data.accounts.length > 2
            ? 'xl:grid-cols-[0.8fr_1fr_1fr_1fr]'
            : 'lg:grid-cols-[0.8fr_1fr_1fr]',
        )}
      >
        <div className="flex flex-col justify-center rounded-2xl border border-line bg-gradient-to-br from-white/[0.06] to-transparent p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-fg-subtle">
            Total left
          </div>
          <div className="mt-1 text-5xl font-bold tabular-nums tracking-tight">
            {data.total_left_gbp !== null ? money(data.total_left_gbp) : '—'}
          </div>
          <div className="mt-2 text-sm text-fg-muted">
            {data.total_left_gbp === null
              ? 'Type in each balance to see your total.'
              : !data.all_accounts_known
                ? 'Only counts the accounts you’ve set so far.'
                : runsOut
                  ? `At this pace it lasts until about ${runsOut}.`
                  : 'Nothing is being spent right now.'}
          </div>
        </div>
        {data.accounts.map((a) => (
          <AccountTile key={a.provider} account={a} onChange={onChange} />
        ))}
      </div>

      <div className="mt-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-sm font-semibold">Spend this month, day by day</div>
          <div className="text-xs text-fg-subtle">Running total. Hover for any day.</div>
        </div>
        <Legend data={data} />
      </div>
      <div className="mt-3">
        <MonthChart data={data} />
      </div>
      <button
        type="button"
        onClick={() => setTable((t) => !t)}
        className="mt-1 text-xs text-fg-subtle hover:text-fg"
      >
        {table ? 'Hide the numbers' : 'Show as a table'}
      </button>
      {table ? (
        <div className="mt-2 max-h-56 overflow-y-auto rounded-xl border border-line">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-ink-raised text-fg-subtle">
              <tr>
                <th className="px-3 py-1.5 text-left font-semibold">Day</th>
                <th className="px-3 py-1.5 text-right font-semibold">Gemini</th>
                <th className="px-3 py-1.5 text-right font-semibold">Claude</th>
                {chatgpt ? <th className="px-3 py-1.5 text-right font-semibold">ChatGPT</th> : null}
                <th className="px-3 py-1.5 text-right font-semibold">Total</th>
              </tr>
            </thead>
            <tbody>
              {data.daily
                .filter((d) => d.gemini + d.anthropic + (d.openai ?? 0) + d.other > 0)
                .map((d) => (
                  <tr key={d.day} className="border-t border-line text-fg-muted">
                    <td className="px-3 py-1.5">{dayLabel(d.date)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">{money(d.gemini)}</td>
                    <td className="px-3 py-1.5 text-right tabular-nums">
                      {money(d.anthropic + d.other)}
                    </td>
                    {chatgpt ? (
                      <td className="px-3 py-1.5 text-right tabular-nums">
                        {money(d.openai ?? 0)}
                      </td>
                    ) : null}
                    <td className="px-3 py-1.5 text-right tabular-nums text-fg">
                      {money(d.gemini + d.anthropic + (d.openai ?? 0) + d.other)}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat
          label="Spent this month"
          value={money(data.spent_gbp)}
          note={`of your ${money(data.cap_gbp)} cap`}
        />
        <Stat
          label="Forecast for the month"
          value={money(data.forecast_gbp)}
          note={
            data.pace_gbp_per_day
              ? `${money(data.pace_gbp_per_day)} a day · ${capShare < 1 ? 'under 1' : Math.round(capShare)}% of the cap`
              : 'Not enough spending yet to tell'
          }
        />
        <Stat
          label="Average per reel"
          value={data.reels_made ? money(data.avg_reel_gbp) : '—'}
          note={`limit ${money(data.reel_cap_gbp)} · ${data.reels_made} reels this month`}
        />
        <Stat
          label="Reels vs setup"
          value={money(data.reels_gbp)}
          note={`on reels · ${money(data.setup_gbp)} one-time setup`}
        />
        <Stat
          label="Credits last until"
          value={runsOut ?? '—'}
          note={
            data.all_accounts_known
              ? runsOut
                ? 'at this month’s pace'
                : 'no spending pace yet'
              : 'set every balance to see this'
          }
        />
      </div>
      <p className="mt-3 text-xs text-fg-subtle">
        Money left = the balance you typed in + top-ups − what was spent since. No provider lets an
        app read your real balance. Accounts marked <b className="text-fg-muted">Exact</b> read the
        spending from the provider&apos;s own bill (an optional admin key in Settings), so Codex and
        other tools using the same account are counted. Accounts marked{' '}
        <b className="text-fg-muted">Estimate</b> only see what Content Lab spends, so check their
        billing pages now and then and correct the balance. Dollars are converted at $1 = £
        {data.usd_to_gbp.toFixed(2)}.
      </p>
    </Card>
  );
}
