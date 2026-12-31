'use client';

import { BarChart3, Clapperboard, ExternalLink, Send } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { PostingToday } from '@/components/lab/posting';
import { ReelCard } from '@/app/(lab)/reels/reel-list';
import { PostedDialog, ResultsDialog } from '@/components/lab/pilot-dialogs';
import { ConnectReading } from '@/components/lab/connect-reading';
import { Button } from '@/components/ui/button';
import { Card, CardTitle, Notice, Skeleton } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import {
  formatWhen,
  inProgress,
  sendJson,
  useFactory,
  type PageDetail,
  type PilotStatus,
  type ReelSummary,
} from '@/lib/factory';

export function TodayTab({ page, onChange }: { page: PageDetail; onChange: () => void }) {
  const notify = useToast();
  const reminders = useFactory<{ credits: number }>(
    page.test_page ? null : `/reposts/${page.id}`,
    15000,
  );
  const pilot = useFactory<PilotStatus>(`/pages/${page.id}/pilot`, 5000);
  const reels = useFactory<{ reels: ReelSummary[] }>(`/reels?page_id=${page.id}`, 4000);
  const [posting, setPosting] = useState<string | null>(null);
  const [numbers, setNumbers] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reload = () => {
    pilot.reload();
    reels.reload();
    onChange();
  };

  const fill = async () => {
    setBusy(true);
    try {
      const { reel_ids } = await sendJson<{ reel_ids: string[] }>(
        `/pages/${page.id}/pilot/fill`,
        'POST',
        {},
      );
      notify(
        reel_ids.length
          ? `Making ${reel_ids.length} reel${reel_ids.length > 1 ? 's' : ''}`
          : 'Today is already full',
        'success',
      );
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };

  const p = pilot.data;
  if (pilot.error && !p) return <Notice tone="danger">{pilot.error}</Notice>;
  if (!p) return <Skeleton className="h-80" />;
  const todays = (reels.data?.reels ?? []).filter((r) => r.for_date === p.today);
  const approved = (reels.data?.reels ?? []).filter((r) => r.status === 'approved');
  const live = todays.filter((r) => r.status !== 'killed' && r.status !== 'failed');
  const making = todays.some((r) => inProgress(r.status));
  const canFill =
    page.dna_status === 'approved' && page.status === 'active' && live.length < page.daily_target;

  return (
    <div className="space-y-4">
      {!page.test_page && <ConnectReading place="today" />}
      {reminders.data?.credits ? (
        <Link
          className="block rounded-card border border-accent/40 bg-accent/10 p-4 text-sm font-semibold"
          href={`/reposts?page=${page.id}`}
        >
          Add credit · {reminders.data.credits} waiting →
        </Link>
      ) : null}
      {!page.test_page && <PostingToday key={page.id} page={page.id} />}
      <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <Card>
          <CardTitle
            hint={p.pilot_start ? `started ${p.pilot_start}` : 'starts with your first post'}
          >
            Pilot progress
          </CardTitle>
          <div className="flex items-end gap-6">
            <div>
              <div className="text-4xl font-bold tabular-nums">
                {p.posted}
                <span className="text-xl text-fg-subtle">/{p.goal}</span>
              </div>
              <div className="text-sm text-fg-muted">posted</div>
            </div>
            <div>
              <div className="text-4xl font-bold tabular-nums">
                {p.recorded}
                <span className="text-xl text-fg-subtle">/{p.goal}</span>
              </div>
              <div className="text-sm text-fg-muted">with numbers</div>
            </div>
          </div>
          {p.done ? (
            <div className="mt-4">
              <Notice tone="accent">The pilot is complete: 7 days posted and measured.</Notice>
            </div>
          ) : null}
          <div className="mt-5 grid grid-cols-7 gap-1.5">
            {(p.days.length
              ? p.days
              : Array.from({ length: 7 }, (_, i) => ({
                  date: `day ${i + 1}`,
                  posted: 0,
                  with_results: 0,
                  target: page.daily_target,
                  is_today: false,
                  future: true,
                }))
            ).map((d, i) => (
              <div
                key={d.date}
                title={`${d.date}: ${d.posted} posted, ${d.with_results} with numbers`}
                className={cn(
                  'rounded-xl border p-2 text-center',
                  d.is_today ? 'border-accent/60' : 'border-line',
                  d.posted >= d.target && d.with_results >= d.target && 'bg-signal/10',
                )}
              >
                <div className="text-[10px] uppercase tracking-wider text-fg-subtle">
                  Day {i + 1}
                </div>
                <div className="text-sm font-bold tabular-nums">
                  {d.posted}/{d.target}
                </div>
                <div className="text-[10px] text-fg-subtle">{d.with_results} measured</div>
              </div>
            ))}
          </div>
        </Card>
        <Card>
          <CardTitle hint="type the numbers in 48 hours after posting">Numbers to add</CardTitle>
          {p.results_due.length ? (
            <ul className="space-y-2">
              {p.results_due.map((r) => (
                <li
                  key={r.id}
                  className="flex items-center justify-between gap-3 rounded-xl bg-white/5 p-3"
                >
                  <div className="min-w-0">
                    <div className="truncate text-sm font-semibold">{r.hook ?? r.id}</div>
                    <div className="text-xs text-fg-subtle">
                      <span className="font-mono">{r.id}</span> · posted {formatWhen(r.posted_at)}
                      {r.post_url ? (
                        <>
                          {' '}
                          ·{' '}
                          <a
                            href={r.post_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-0.5 hover:text-fg"
                          >
                            open <ExternalLink className="h-3 w-3" />
                          </a>
                        </>
                      ) : null}
                    </div>
                  </div>
                  <Button size="sm" variant="accent" onClick={() => setNumbers(r.id)}>
                    <BarChart3 className="h-4 w-4" /> Add numbers
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-fg-muted">Nothing due right now.</p>
          )}
          {p.results_waiting.length ? (
            <ul className="mt-3 space-y-1 text-xs text-fg-subtle">
              {p.results_waiting.map((r) => (
                <li key={r.id}>
                  <span className="font-mono">{r.id}</span> · numbers from{' '}
                  {formatWhen(r.results_from)}
                </li>
              ))}
            </ul>
          ) : null}
        </Card>
      </div>

      {approved.length ? (
        <Card>
          <CardTitle hint="Open a reel to post it or check its time.">
            Approved, ready to post
          </CardTitle>
          <ul className="space-y-2">
            {approved.map((r) => (
              <li
                key={r.id}
                className="flex items-center justify-between gap-3 rounded-xl bg-white/5 p-3"
              >
                <Link href={`/reels/${r.id}`} className="min-w-0 hover:underline">
                  <div className="truncate text-sm font-semibold">{r.hook}</div>
                  <div className="font-mono text-xs text-fg-subtle">{r.id}</div>
                </Link>
                <Button size="sm" variant="ghost" onClick={() => setPosting(r.id)}>
                  <Send className="h-4 w-4" /> Mark posted
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card>
        <CardTitle hint={p.today}>Today&apos;s reels</CardTitle>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-fg-muted">
            {live.length} of {page.daily_target} for today. Watch each one, then approve or kill it.
            Killing one leaves a gap you can fill with a fresh reel.
          </p>
          <Button variant="accent" size="sm" onClick={fill} disabled={busy || making || !canFill}>
            <Clapperboard className="h-4 w-4" />
            {live.length >= page.daily_target
              ? 'Today is full'
              : live.length
                ? 'Fill the gaps'
                : "Make today's reels"}
          </Button>
        </div>
        {page.dna_status !== 'approved' ? (
          <Notice>Approve the Page DNA and the couple first.</Notice>
        ) : null}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {todays.map((r) => (
            <ReelCard key={r.id} reel={r} />
          ))}
        </div>
      </Card>
      <PostedDialog reelId={posting} onClose={() => setPosting(null)} onDone={reload} />
      <ResultsDialog reelId={numbers} onClose={() => setNumbers(null)} onDone={reload} />
    </div>
  );
}
