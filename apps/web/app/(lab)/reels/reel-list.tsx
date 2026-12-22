'use client';

import { AlertTriangle, Clapperboard, Loader2 } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { cn } from '@/lib/cn';
import {
  FACTORY_BASE,
  REEL_KIND_LABELS,
  REEL_STATUS_LABELS,
  REEL_STATUS_TONES,
  gbp,
  pence,
  inProgress,
  timeAgo,
  useFactory,
  type ReelSummary,
} from '@/lib/factory';

import { MakeReelsDialog } from './make-dialog';

const FILTERS: { value: string; label: string }[] = [
  { value: '', label: 'All' },
  { value: 'ready', label: 'To review' },
  { value: 'approved', label: 'Approved' },
  { value: 'posted', label: 'Posted' },
  { value: 'needs_look', label: 'Needs a look' },
  { value: 'failed', label: 'Failed checks' },
  { value: 'killed', label: 'Killed' },
];

export function ReelCard({ reel }: { reel: ReelSummary }) {
  const busy = inProgress(reel.status);
  return (
    <Link href={`/reels/${reel.id}`} className="group">
      <Card className="h-full overflow-hidden p-0 transition-colors group-hover:border-line-strong">
        <div className="relative aspect-[9/16] bg-white/5">
          {reel.has_video ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={`${FACTORY_BASE}/reels/${reel.id}/cover?t=${encodeURIComponent(reel.updated_at)}`}
              alt={reel.hook ?? reel.id}
              loading="lazy"
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full flex-col items-center justify-center gap-2 p-4 text-center text-sm text-fg-subtle">
              {busy ? (
                <Loader2 className="h-6 w-6 animate-spin" />
              ) : (
                <AlertTriangle className="h-6 w-6" />
              )}
              {reel.error ?? (busy ? REEL_STATUS_LABELS[reel.status] : 'No video')}
            </div>
          )}
          <div className="absolute left-2 top-2 rounded-full bg-ink/80 backdrop-blur">
            <Pill tone={REEL_STATUS_TONES[reel.status]}>{REEL_STATUS_LABELS[reel.status]}</Pill>
          </div>
        </div>
        <div className="space-y-1 p-3">
          <div className="flex items-center justify-between text-[11px] text-fg-subtle">
            <span className="font-mono">{reel.id}</span>
            <span>{timeAgo(reel.created_at)}</span>
          </div>
          {reel.status === 'needs_look' && <p className="text-xs text-amber-600">{reel.error}</p>}
          <p className="line-clamp-2 text-sm font-semibold leading-snug">{reel.hook ?? '…'}</p>
          <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-fg-muted">
            {reel.kind && REEL_KIND_LABELS[reel.kind] ? (
              <Pill tone="neutral">{REEL_KIND_LABELS[reel.kind]}</Pill>
            ) : null}
            <span className="tabular-nums">{pence(reel.cost_gbp)}</span>
            {reel.warnings ? (
              <Pill tone="draft">
                {reel.warnings} warning{reel.warnings > 1 ? 's' : ''}
              </Pill>
            ) : null}
            {reel.blockers ? (
              <Pill tone="rejected">
                {reel.blockers} blocker{reel.blockers > 1 ? 's' : ''}
              </Pill>
            ) : null}
          </div>
        </div>
      </Card>
    </Link>
  );
}

export function ReelList() {
  const [status, setStatus] = useState('');
  const [making, setMaking] = useState(false);
  const all = useFactory<{ reels: ReelSummary[] }>('/reels', 4000);
  const reels = (all.data?.reels ?? []).filter((r) => !status || r.status === status);
  const working = (all.data?.reels ?? []).filter((r) => inProgress(r.status)).length;

  return (
    <>
      <PageHeader
        title="Reels"
        subtitle="Every reel the factory has made. Open one to watch it, see exactly how it was built, and approve or kill it. Approved reels come with a ready-to-post package."
        actions={
          <Button size="sm" variant="accent" onClick={() => setMaking(true)}>
            <Clapperboard className="h-4 w-4" /> Make reels
          </Button>
        }
      />
      <div className="mb-5 flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            type="button"
            onClick={() => setStatus(f.value)}
            className={cn(
              'rounded-full border px-3 py-1.5 text-xs font-semibold',
              status === f.value
                ? 'border-fg bg-fg text-ink'
                : 'border-line text-fg-muted hover:border-line-strong hover:text-fg',
            )}
          >
            {f.label}
          </button>
        ))}
        {working ? (
          <span className="ml-auto inline-flex items-center gap-1.5 text-xs text-fg-muted">
            <Loader2 className="h-3.5 w-3.5 animate-spin" /> {working} being made
          </span>
        ) : null}
      </div>
      {all.error && !all.data ? <Notice tone="danger">{all.error}</Notice> : null}
      {!all.data && !all.error ? <Skeleton className="h-72" /> : null}
      {all.data && !reels.length ? (
        <Notice>
          {status
            ? 'No reels here yet.'
            : 'No reels yet. Press “Make reels” and pick a template to start.'}
        </Notice>
      ) : null}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        {reels.map((reel) => (
          <ReelCard key={reel.id} reel={reel} />
        ))}
      </div>
      <MakeReelsDialog open={making} onClose={() => setMaking(false)} onQueued={all.reload} />
    </>
  );
}
