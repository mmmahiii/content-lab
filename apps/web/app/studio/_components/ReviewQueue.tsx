'use client';

import { Archive, Check, Film, Send } from 'lucide-react';
import { useMemo, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Chip } from '@/components/ui/chip';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';

import {
  actionsFor,
  countLanes,
  LANES,
  laneOf,
  newestFirst,
  timeAgo,
  viewOf,
  type Lane,
  type QaStatus,
} from '../_lib/reels';
import type { Page, ReelAction, StudioReel } from '../_lib/types';
import { Notice, Panel, Shimmer, WorkspaceHeader } from './Section';
import { useAllReels, useStudio } from './StudioData';

const ACTION_COPY: Record<ReelAction, { label: string; done: string; icon: typeof Check }> = {
  approve: { label: 'Approve', done: 'Approved: moved to Ready to post', icon: Check },
  'mark-posted': { label: 'Record manual post', done: 'Recorded as posted', icon: Send },
  archive: { label: 'Archive', done: 'Archived', icon: Archive },
};

const QA_COPY: Record<QaStatus, { label: string; className: string }> = {
  pass: { label: 'QA passed', className: 'border-signal/40 text-signal' },
  warn: { label: 'QA warnings', className: 'border-accent/40 text-accent' },
  fail: { label: 'QA failed', className: 'border-danger/40 text-danger' },
  not_run: { label: 'QA not run', className: 'border-line text-fg-subtle' },
  unknown: { label: 'No QA record', className: 'border-line text-fg-subtle' },
};

function ReelCard({ reel, page }: { reel: StudioReel; page: Page | undefined }) {
  const { api, replaceReel } = useStudio();
  const notify = useToast();
  const [busy, setBusy] = useState<ReelAction | null>(null);
  const view = viewOf(reel);
  const lane = laneOf(reel);
  const qa = QA_COPY[view.qa.status];

  const act = async (action: ReelAction) => {
    setBusy(action);
    try {
      replaceReel(await api.reelAction(reel.org_id, reel.page_id, reel.id, action));
      notify(ACTION_COPY[action].done, 'success');
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), 'danger');
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel className="grid gap-5 p-4 sm:grid-cols-[9.5rem_1fr] sm:p-5">
      <div
        className={cn(
          'relative mx-auto w-40 overflow-hidden rounded-2xl bg-ink-sunken sm:aspect-[9/16] sm:w-full',
          view.videoPath ? 'aspect-[9/16]' : 'h-24 w-full',
        )}
      >
        {view.videoPath ? (
          <video
            src={view.videoPath}
            controls
            playsInline
            preload="metadata"
            className="h-full w-full object-cover"
            aria-label={`Preview: ${view.title}`}
          />
        ) : (
          <div className="grid h-full place-items-center p-3 text-center text-xs text-fg-subtle">
            <span className="space-y-2">
              <Film className="mx-auto h-5 w-5" aria-hidden />
              <span className="block">No exported video</span>
            </span>
          </div>
        )}
      </div>

      <div className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs text-fg-subtle">
          <span className="font-semibold text-fg-muted">
            {page?.display_name ?? 'Unknown page'}
          </span>
          <span aria-hidden>·</span>
          <span>{view.source}</span>
          <span aria-hidden>·</span>
          <time dateTime={reel.created_at}>{timeAgo(reel.created_at)}</time>
          <span
            className={cn('ml-auto rounded-full border px-2.5 py-0.5 font-semibold', qa.className)}
          >
            {qa.label}
          </span>
        </div>

        <h3 className="font-display text-xl font-black leading-snug">{view.title}</h3>
        {view.topic ? <p className="text-sm text-fg-muted">Idea: {view.topic}</p> : null}
        {view.caption ? (
          <p className="line-clamp-4 whitespace-pre-line text-sm leading-relaxed text-fg-muted">
            {view.caption}
          </p>
        ) : null}

        {view.qa.blocking.length > 0 || view.qa.warnings.length > 0 || view.qa.note ? (
          <ul className="space-y-1 text-xs text-fg-subtle">
            {view.qa.blocking.map((gate) => (
              <li key={`b-${gate}`} className="text-danger">
                Blocked by {gate.replaceAll('_', ' ')}
              </li>
            ))}
            {view.qa.warnings.map((gate) => (
              <li key={`w-${gate}`}>Warning: {gate.replaceAll('_', ' ')}</li>
            ))}
            {view.qa.note ? <li>{view.qa.note}</li> : null}
          </ul>
        ) : null}

        <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
          {actionsFor(lane).map((action) => {
            const { label, icon: Icon } = ACTION_COPY[action];
            return (
              <Button
                key={action}
                size="sm"
                variant={action === 'archive' ? 'ghost' : 'accent'}
                disabled={busy !== null}
                onClick={() => void act(action)}
              >
                <Icon className="h-4 w-4" aria-hidden />
                {busy === action ? 'Saving…' : label}
              </Button>
            );
          })}
          {lane === 'posted' && reel.posted_at ? (
            <p className="text-xs text-fg-subtle">Posted {timeAgo(reel.posted_at)}</p>
          ) : null}
          {lane === 'approved' && reel.approved_at ? (
            <p className="text-xs text-fg-subtle">Approved {timeAgo(reel.approved_at)}</p>
          ) : null}
          <details className="ml-auto text-xs text-fg-subtle">
            <summary className="cursor-pointer select-none">Details</summary>
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 font-mono">
              <dt>reel</dt>
              <dd className="truncate">{reel.id}</dd>
              <dt>status</dt>
              <dd>{reel.status}</dd>
              {reel.variant_label ? (
                <>
                  <dt>variant</dt>
                  <dd className="truncate">{reel.variant_label}</dd>
                </>
              ) : null}
            </dl>
          </details>
        </div>
      </div>
    </Panel>
  );
}

const isLane = (value: string | undefined): value is Lane =>
  LANES.some((lane) => lane.id === value);

export function ReviewQueue({ initialLane }: { initialLane?: string }) {
  const { pages, orgs, refresh } = useStudio();
  const { reels, failedPages, loading, error } = useAllReels();
  const [lane, setLane] = useState<Lane>(isLane(initialLane) ? initialLane : 'review');
  const [pageFilter, setPageFilter] = useState<string | null>(null);

  const pageList = useMemo(() => (pages.status === 'ready' ? pages.data : []), [pages]);
  const pageById = useMemo(() => new Map(pageList.map((page) => [page.id, page])), [pageList]);
  // A filter from another org (after switching) no longer matches any page: drop it.
  const activeFilter = pageFilter && pageById.has(pageFilter) ? pageFilter : null;
  const scoped = activeFilter ? reels.filter((reel) => reel.page_id === activeFilter) : reels;
  const counts = countLanes(scoped);
  const visible = newestFirst(scoped.filter((reel) => laneOf(reel) === lane));
  const laneMeta = LANES.find((item) => item.id === lane)!;
  // Rarely used lanes stay out of the way until they hold something.
  const tabs = LANES.filter(
    (item) =>
      ['review', 'approved', 'posted'].includes(item.id) || counts[item.id] > 0 || item.id === lane,
  );

  const setupError =
    orgs.status === 'error'
      ? orgs.message
      : orgs.status === 'ready' && orgs.data.length === 0
        ? 'No orgs found. Seed an org in the database first.'
        : null;

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-6 px-5 py-8 sm:px-8 sm:py-12">
      <WorkspaceHeader
        eyebrow="Review"
        title="Review queue"
        body="Watch each reel, then approve it or archive it. Approved reels wait in Ready to post until you record the post."
        actions={
          <Button size="sm" variant="ghost" onClick={refresh}>
            Refresh
          </Button>
        }
      />

      <div
        role="tablist"
        aria-label="Review lanes"
        className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1"
      >
        {tabs.map((item) => (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={item.id === lane}
            onClick={() => setLane(item.id)}
            className={cn(
              'inline-flex h-10 shrink-0 items-center gap-2 rounded-full px-4 text-sm font-semibold transition-colors',
              item.id === lane
                ? 'bg-fg text-ink'
                : 'bg-white/6 text-fg-muted hover:bg-white/12 hover:text-fg',
            )}
          >
            {item.label}
            <span
              className={cn('tabular-nums', item.id === lane ? 'text-ink/60' : 'text-fg-subtle')}
            >
              {loading ? '' : counts[item.id]}
            </span>
          </button>
        ))}
      </div>

      {pageList.length > 1 ? (
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1" aria-label="Filter by page">
          <Chip selected={activeFilter === null} onClick={() => setPageFilter(null)}>
            All pages
          </Chip>
          {pageList.map((page) => (
            <Chip
              key={page.id}
              selected={activeFilter === page.id}
              onClick={() => setPageFilter(page.id)}
            >
              {page.display_name}
            </Chip>
          ))}
        </div>
      ) : null}

      {setupError ? (
        <Notice
          tone="danger"
          action={
            <Button size="sm" onClick={refresh}>
              Try again
            </Button>
          }
        >
          {setupError}
        </Notice>
      ) : error ? (
        <Notice
          tone="danger"
          action={
            <Button size="sm" onClick={refresh}>
              Try again
            </Button>
          }
        >
          {error}
        </Notice>
      ) : null}

      {failedPages.length > 0 ? (
        <Notice tone="danger">
          Could not load reels for{' '}
          {failedPages.map((id) => pageById.get(id)?.display_name ?? id).join(', ')}.
        </Notice>
      ) : null}

      {loading && !setupError ? (
        <div className="space-y-4" aria-label="Loading reels">
          <Shimmer className="h-72" />
          <Shimmer className="h-72" />
        </div>
      ) : !error && !setupError ? (
        visible.length === 0 ? (
          <Notice>{laneMeta.empty}</Notice>
        ) : (
          <ul className="space-y-4">
            {visible.map((reel) => (
              <li key={reel.id}>
                <ReelCard reel={reel} page={pageById.get(reel.page_id)} />
              </li>
            ))}
          </ul>
        )
      ) : null}
    </main>
  );
}
