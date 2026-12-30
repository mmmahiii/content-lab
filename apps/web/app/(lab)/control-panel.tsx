'use client';

import { Pause, Pencil, Play } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import {
  Card,
  CardTitle,
  Notice,
  PageHeader,
  Pill,
  Skeleton,
  inputClass,
} from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';

import { MoneyCard } from './money-card';
import { cn } from '@/lib/cn';
import {
  gbp,
  money,
  pence,
  sendJson,
  timeAgo,
  useFactory,
  type ActivityEvent,
  type MoneySummary,
  type Overview,
  type SpendStatus,
} from '@/lib/factory';

const PURPOSES: Record<string, string> = {
  make_asset: 'Making assets',
  plan_reel: 'Planning reels',
  page_dna: 'Reading your page',
  template: 'Writing templates',
  eyes_read: 'Reading spotted reels',
};

export function describeEvent(event: ActivityEvent): string {
  const d = event.detail as Record<string, unknown>;
  switch (event.kind) {
    case 'created':
      return `${event.subject} added${d.made_by && d.made_by !== 'upload' ? ` (made by ${d.made_by})` : ''}`;
    case 'updated':
      if (d.status)
        return `${event.subject} marked ${String(d.status) === 'draft' ? 'for review' : d.status}`;
      return `${event.subject} edited`;
    case 'new_version':
      return `${event.subject} got version ${d.version}`;
    case 'compatibility':
      return `${event.subject} paired with ${d.with}`;
    case 'paused':
      return event.subject.startsWith('PAGE_') ? `${event.subject} paused` : 'Everything paused';
    case 'resumed':
      return event.subject.startsWith('PAGE_') ? `${event.subject} resumed` : 'Everything resumed';
    case 'queued':
      return `${event.subject} queued`;
    case 'made':
      if (d.status === 'needs_look') return `${event.subject} needs a look after one redo`;
      return `${event.subject} ${d.status === 'failed' ? 'made but failed a check' : 'ready for review'}`;
    case 'plan_rejected':
      return `${event.subject} plan broke a template rule`;
    case 'failed':
      return `${event.subject} failed`;
    case 'approved':
      return `${event.subject} approved`;
    case 'killed':
      return `${event.subject} killed`;
    case 'posted':
      return `${event.subject} posted`;
    case 'results':
      return `${event.subject} numbers added`;
    case 'dna_drafted':
      return `${event.subject} Page DNA drafted`;
    case 'dna_approved':
      return `${event.subject} Page DNA approved`;
    case 'reference_added':
      return `${event.subject} got a look reference`;
    case 'model_changed':
      return `Model switched to ${String(d.model)}`;
    case 'keys_changed':
      return 'API keys updated';
    case 'reel_cap_changed':
      return `Per-reel limit set to ${pence(Number(d.reel_cap_gbp))}`;
    case 'informative_cap_changed':
      return `Limit for Informative reels set to ${pence(Number(d.informative_cap_gbp))}`;
    case 'strong_scenes_changed':
      return `Stronger scene planning turned ${d.on ? 'on' : 'off'}`;
    case 'not_understood':
      return `${event.subject} stopped: its pictures didn't make sense`;
    case 'balance_set':
      return `${d.provider === 'anthropic' ? 'Claude' : 'Gemini'} balance set to ${money(Number(d.amount), d.currency === 'USD' ? 'USD' : 'GBP')}`;
    case 'topped_up':
      return `${d.provider === 'anthropic' ? 'Claude' : 'Gemini'} topped up ${money(Number(d.amount), d.currency === 'USD' ? 'USD' : 'GBP')}`;
    case 'cap_changed':
      return `Monthly cap set to ${gbp(Number(d.cap_gbp))}`;
    default:
      return `${event.subject}: ${event.kind.replaceAll('_', ' ')}`;
  }
}

function SpendCard({ spend, onChange }: { spend: SpendStatus; onChange: () => void }) {
  const notify = useToast();
  const [editing, setEditing] = useState(false);
  const [cap, setCap] = useState(String(spend.cap_gbp));
  const pct = Math.min(100, spend.used_pct);
  const save = async () => {
    const value = Number(cap);
    if (!Number.isFinite(value) || value < 0) return notify('Enter an amount in pounds', 'danger');
    try {
      await sendJson('/settings', 'PUT', { monthly_cap_gbp: value });
      setEditing(false);
      onChange();
      notify('Cap updated', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const month = new Date(`${spend.month}-01T12:00:00`).toLocaleDateString('en-GB', {
    month: 'long',
    year: 'numeric',
  });
  return (
    <Card>
      <CardTitle hint={month}>Spend this month</CardTitle>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-4xl font-bold tabular-nums tracking-tight">
            {gbp(spend.spent_gbp)}
          </div>
          <div className="mt-1 text-sm text-fg-muted">
            of your {gbp(spend.cap_gbp, 0)} cap · {gbp(spend.remaining_gbp)} left
          </div>
        </div>
        {editing ? (
          <div className="flex items-center gap-2">
            <span className="text-sm text-fg-muted">£</span>
            <input
              aria-label="Monthly cap in pounds"
              className={cn(inputClass, 'w-24')}
              inputMode="decimal"
              value={cap}
              onChange={(e) => setCap(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && save()}
            />
            <Button size="sm" variant="primary" onClick={save}>
              Save
            </Button>
          </div>
        ) : (
          <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
            <Pencil className="h-3.5 w-3.5" /> Change cap
          </Button>
        )}
      </div>
      <div
        className="mt-4 h-2.5 overflow-hidden rounded-full bg-white/8"
        role="meter"
        aria-label="Share of monthly cap used"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={cn(
            'h-full rounded-full',
            pct >= 90 ? 'bg-danger' : pct >= 70 ? 'bg-accent' : 'bg-signal',
          )}
          style={{ width: `${Math.max(pct, 1)}%` }}
        />
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-fg-subtle">
        <span>{spend.calls} paid calls</span>
        {spend.blocked_calls ? (
          <span className="text-accent">{spend.blocked_calls} stopped by the cap or pause</span>
        ) : null}
        <span>Paid calls stop automatically at the cap.</span>
      </div>
      <ReelLimit spend={spend} onChange={onChange} />
      <InformativeLimit spend={spend} onChange={onChange} />
    </Card>
  );
}

function ReelLimit({ spend, onChange }: { spend: SpendStatus; onChange: () => void }) {
  const notify = useToast();
  const [editing, setEditing] = useState(false);
  const [limit, setLimit] = useState(String(Math.round(spend.reel_cap_gbp * 1000) / 10));
  const save = async () => {
    const value = Number(limit);
    if (!Number.isFinite(value) || value < 0) return notify('Enter an amount in pence', 'danger');
    try {
      await sendJson('/settings', 'PUT', { reel_cap_gbp: value / 100 });
      setEditing(false);
      onChange();
      notify('Per-reel limit updated', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  return (
    <div className="mt-5 border-t border-white/8 pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-sm font-medium">
            Each reel costs at most{' '}
            <span className="tabular-nums">{pence(spend.reel_cap_gbp)}</span>
          </div>
          <div className="mt-1 text-xs text-fg-muted">
            {spend.reels_made
              ? `${spend.reels_made} reels this month · ${pence(spend.avg_reel_gbp)} on average · dearest ${pence(spend.top_reel_gbp)}`
              : 'No reels made this month yet.'}
            {spend.setup_gbp ? ` · ${pence(spend.setup_gbp)} one-time starter pictures` : ''}
          </div>
        </div>
        {editing ? (
          <div className="flex items-center gap-2">
            <input
              aria-label="Per-reel limit in pence"
              className={cn(inputClass, 'w-20')}
              inputMode="decimal"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && save()}
            />
            <span className="text-sm text-fg-muted">p</span>
            <Button size="sm" variant="primary" onClick={save}>
              Save
            </Button>
          </div>
        ) : (
          <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
            <Pencil className="h-3.5 w-3.5" /> Change limit
          </Button>
        )}
      </div>
      <p className="mt-2 text-xs text-fg-subtle">
        A reel that would go over reuses pictures from the bank instead, or stops. It never
        overspends.
      </p>
      <StrongScenes spend={spend} onChange={onChange} />
    </div>
  );
}

function InformativeLimit({ spend, onChange }: { spend: SpendStatus; onChange: () => void }) {
  const notify = useToast();
  const now = spend.informative_cap_gbp;
  const [limit, setLimit] = useState<string | null>(null);
  if (now === undefined) return null;
  const save = async () => {
    const value = Number(limit);
    if (!limit?.trim() || !Number.isFinite(value) || value < 0)
      return notify('Enter an amount in pence', 'danger');
    try {
      await sendJson('/settings', 'PUT', { informative_cap_gbp: value / 100 });
      setLimit(null);
      onChange();
      notify('Limit for Informative reels updated', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/8 pt-4">
      <div className="text-sm font-medium">
        Informative animation reels cost at most <span className="tabular-nums">{pence(now)}</span>
      </div>
      {limit === null ? (
        <Button
          size="sm"
          variant="ghost"
          aria-label="Change the limit for Informative reels"
          onClick={() => setLimit(String(Math.round(now * 1000) / 10))}
        >
          <Pencil className="h-3.5 w-3.5" /> Change
        </Button>
      ) : (
        <div className="flex items-center gap-2">
          <input
            aria-label="Limit for Informative reels in pence"
            className={cn(inputClass, 'w-20')}
            inputMode="decimal"
            value={limit}
            onChange={(e) => setLimit(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && save()}
          />
          <span className="text-sm text-fg-muted">p</span>
          <Button size="sm" variant="primary" onClick={save}>
            Save
          </Button>
        </div>
      )}
    </div>
  );
}

function StrongScenes({ spend, onChange }: { spend: SpendStatus; onChange: () => void }) {
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  const on = spend.strong_scenes;
  const flip = async () => {
    setBusy(true);
    try {
      await sendJson('/settings', 'PUT', { strong_scenes: !on });
      onChange();
      notify(`Stronger scene planning is ${on ? 'off' : 'on'}`, 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/8 pt-4">
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium">
          Stronger scene planning for animation: {on ? 'on' : 'off'}
        </div>
        <p className="mt-1 text-xs text-fg-muted">
          A better AI plans what is drawn. It adds about 5p to each animation reel, and never more
          than {pence(spend.strong_scenes_gbp)}, on top of the limit above.
        </p>
      </div>
      <Button size="sm" variant="ghost" onClick={flip} disabled={busy}>
        {on ? 'Turn off' : 'Turn on'}
      </Button>
    </div>
  );
}

export function ControlPanel() {
  const notify = useToast();
  const {
    data,
    error,
    loading,
    reload: reloadOverview,
  } = useFactory<Overview>('/overview', 20_000);
  const { data: moneyData, reload: reloadMoney } = useFactory<MoneySummary>('/money', 20_000);
  const reload = () => {
    reloadOverview();
    reloadMoney();
  };
  const [busy, setBusy] = useState(false);

  const togglePause = async () => {
    if (!data) return;
    setBusy(true);
    try {
      await sendJson('/settings', 'PUT', { paused: !data.spend.paused });
      reload();
      notify(data.spend.paused ? 'Everything is running again' : 'Everything is paused', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Control panel"
        subtitle="Spend, what's connected, and the state of the asset bank. Pause stops every paid call at once."
        actions={
          data ? (
            <Button
              variant={data.spend.paused ? 'accent' : 'glass'}
              onClick={togglePause}
              disabled={busy}
            >
              {data.spend.paused ? <Play className="h-4 w-4" /> : <Pause className="h-4 w-4" />}
              {data.spend.paused ? 'Resume everything' : 'Pause everything'}
            </Button>
          ) : null
        }
      />
      {error && !data ? <Notice tone="danger">{error}</Notice> : null}
      {loading && !data ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-44" />
          <Skeleton className="h-44" />
        </div>
      ) : null}
      {data ? (
        <div className="space-y-4">
          {data.spend.paused ? (
            <Notice tone="accent">
              Everything is paused. Nothing that costs money will run until you resume.
            </Notice>
          ) : null}
          {data.pages.length ? (
            <div className="flex flex-wrap gap-2">
              {data.pages.map((p) => (
                <Link
                  key={p.id}
                  href={`/pages/${p.id}`}
                  className="inline-flex items-center gap-2 rounded-full border border-line px-3 py-1.5 text-sm hover:border-line-strong"
                >
                  <span
                    className={cn(
                      'h-2 w-2 rounded-full',
                      p.status === 'paused' ? 'bg-danger' : 'bg-signal',
                    )}
                    aria-hidden
                  />
                  {p.handle}
                  <span className="text-xs text-fg-subtle">
                    {p.status === 'paused' ? 'paused' : 'running'}
                  </span>
                </Link>
              ))}
            </div>
          ) : null}
          {moneyData ? <MoneyCard data={moneyData} onChange={reload} /> : null}
          <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
            <SpendCard spend={data.spend} onChange={reload} />
            <Card>
              <CardTitle>What&apos;s connected</CardTitle>
              <ul className="space-y-3">
                {(
                  [
                    ['Image maker', data.capabilities.image_maker],
                    ['Writer', data.capabilities.writer],
                  ] as const
                ).map(([label, cap]) => (
                  <li key={label} className="flex items-start gap-3">
                    <span
                      className={cn(
                        'mt-1.5 h-2 w-2 shrink-0 rounded-full',
                        cap.real ? 'bg-signal' : 'bg-accent',
                      )}
                      aria-hidden
                    />
                    <div>
                      <div className="text-sm font-semibold">
                        {label}{' '}
                        <Pill tone={cap.real ? 'approved' : 'draft'}>
                          {cap.real ? 'On' : 'Stand-in'}
                        </Pill>
                      </div>
                      <p className="text-xs text-fg-muted">{cap.note}</p>
                      {!cap.real ? (
                        <Link
                          href="/settings"
                          className="text-xs font-semibold text-accent hover:underline"
                        >
                          Add the key →
                        </Link>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <Card>
              <CardTitle>Reels</CardTitle>
              <div className="text-3xl font-bold tabular-nums">{data.reels.ready ?? 0}</div>
              <div className="text-sm text-fg-muted">waiting for you to approve or kill</div>
              <div className="mt-2 text-xs text-fg-subtle">
                {data.reels.approved ?? 0} approved · {data.reels.posted ?? 0} posted ·{' '}
                {data.reels.killed ?? 0} killed
              </div>
              <Link
                href="/reels"
                className="mt-4 inline-flex text-sm font-semibold text-accent hover:underline"
              >
                Open reels →
              </Link>
            </Card>
            <Card>
              <CardTitle>Asset bank</CardTitle>
              <div className="text-3xl font-bold tabular-nums">{data.assets.approved}</div>
              <div className="text-sm text-fg-muted">approved parts ready to reuse</div>
              {data.assets.waiting_for_review ? (
                <Link
                  href="/assets?status=draft"
                  className="mt-4 inline-flex text-sm font-semibold text-accent hover:underline"
                >
                  {data.assets.waiting_for_review} waiting for your review →
                </Link>
              ) : (
                <Link
                  href="/assets"
                  className="mt-4 inline-flex text-sm font-semibold text-fg-muted hover:text-fg"
                >
                  Open the asset bank →
                </Link>
              )}
            </Card>
            <Card>
              <CardTitle>Where the money went</CardTitle>
              {data.spend_by_purpose.length ? (
                <ul className="space-y-1.5 text-sm">
                  {data.spend_by_purpose.map((row) => (
                    <li key={row.purpose} className="flex justify-between gap-3">
                      <span className="text-fg-muted">
                        {PURPOSES[row.purpose] ?? row.purpose.replaceAll('_', ' ')}{' '}
                        <span className="text-fg-subtle">· {row.calls}</span>
                      </span>
                      <span className="tabular-nums">{gbp(row.cost_gbp)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-fg-muted">Nothing spent yet this month.</p>
              )}
            </Card>
            <Card>
              <CardTitle>Recent activity</CardTitle>
              {data.recent_activity.length ? (
                <ul className="space-y-1.5 text-sm">
                  {data.recent_activity.slice(0, 7).map((event, i) => (
                    <li key={`${event.at}-${i}`} className="flex justify-between gap-3">
                      <span className="truncate text-fg-muted">{describeEvent(event)}</span>
                      <span className="shrink-0 text-xs text-fg-subtle">{timeAgo(event.at)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-fg-muted">
                  Nothing yet. Add your first parts in the asset bank.
                </p>
              )}
            </Card>
          </div>
        </div>
      ) : null}
    </>
  );
}
