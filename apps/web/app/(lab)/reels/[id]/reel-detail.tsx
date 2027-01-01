'use client';

import { ReelPosting } from '@/components/lab/posting';
import {
  ArrowLeft,
  BarChart3,
  Check,
  Copy,
  Download,
  ExternalLink,
  Loader2,
  RefreshCw,
  RotateCcw,
  Send,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Fragment, useState } from 'react';

import { updatedLabel } from '@/components/lab/nav';
import { ReelPatterns } from '@/components/lab/patterns';
import { PostedDialog, ResultsDialog } from '@/components/lab/pilot-dialogs';
import { Button } from '@/components/ui/button';
import { ReelChecks } from '@/components/lab/reel-checks';
import { Card, CardTitle, Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { NpcAvatar } from '@/components/npc/avatar';
import type { NpcLook } from '@/lib/studio';
import { useRedoPreview } from '../redo-bar';
import {
  FACTORY_BASE,
  REEL_KIND_LABELS,
  REEL_STATUS_LABELS,
  REEL_STATUS_TONES,
  gbp,
  pence,
  inProgress,
  redoReels,
  sendJson,
  timeAgo,
  formatNumber,
  formatWhen,
  type ActivityEvent,
  type MadeWith,
  type ReelResult,
  type ReelDetail,
  useFactory,
} from '@/lib/factory';

const DECISION_LABELS: Record<string, { label: string; tone: string }> = {
  reuse: { label: 'Reused', tone: 'approved' },
  reuse_with_transform: { label: 'Reused + changed', tone: 'approved' },
  create: { label: 'Made new', tone: 'draft' },
  none: { label: 'Nothing used', tone: 'neutral' },
};

const ROUTE_LABELS: Record<string, string> = {
  scene_still: 'Full scene picture',
  composite: 'Background + cut-outs',
  background_only: 'Background only',
};

function describeTransform(t: Record<string, unknown> | undefined): string {
  if (!t || !Object.keys(t).length) return '';
  return Object.entries(t)
    .filter(([, v]) => v !== false && v !== null && v !== undefined)
    .map(([k, v]) =>
      v === true ? k.replaceAll('_', ' ') : `${k.replaceAll('_', ' ')} ${String(v)}`,
    )
    .join(', ');
}

function describeReelEvent(event: ActivityEvent): string {
  const d = event.detail as Record<string, unknown>;
  switch (event.kind) {
    case 'queued':
      return 'Queued';
    case 'made':
      if (d.status === 'needs_look') return 'Needs a look after one automatic redo';
      return d.status === 'failed'
        ? 'Made, but failed a check'
        : `Made for ${pence(Number(d.cost_gbp ?? 0))}`;
    case 'plan_rejected':
      return 'Script checks stopped the reel before rendering';
    case 'failed':
      return `Failed: ${String(d.error ?? 'unknown error')}`;
    case 'approved':
      return 'Approved';
    case 'killed':
      return 'Killed';
    case 'redone':
      return `Redone as ${String(d.as)}`;
    case 'drawn_again':
      return `Using the script and voices of ${String(d.from)}`;
    case 'ready':
      return 'Put back for review';
    case 'posted':
      return 'Marked as posted';
    case 'results':
      return `Numbers added (${formatNumber(Number(d.views))} views at ${d.hours}h)`;
    default:
      return event.kind.replaceAll('_', ' ');
  }
}

function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      }}
      className="inline-flex shrink-0 items-center gap-1 rounded-full border border-line px-2.5 py-1 text-xs font-semibold text-fg-muted hover:border-line-strong hover:text-fg"
    >
      {done ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
      {done ? 'Copied' : label}
    </button>
  );
}

export function ReelDetailView({ id }: { id: string }) {
  const notify = useToast();
  const router = useRouter();
  const [redoing, setRedoing] = useState(false);
  const [polling, setPolling] = useState(true);
  const [posting, setPosting] = useState<string | null>(null);
  const [numbers, setNumbers] = useState<string | null>(null);
  const { data, error, reload } = useFactory<ReelDetail>(
    `/reels/${id}`,
    polling ? 3000 : undefined,
  );
  // The price is worked out before the button shows: an AI-filmed reel costs about £1 again.
  const { preview: again } = useRedoPreview(data && !inProgress(data.status) ? [id] : []);
  if (data && polling && !inProgress(data.status)) setPolling(false);

  if (error && !data) return <Notice tone="danger">{error}</Notice>;
  if (!data) return <Skeleton className="h-[70vh]" />;

  const setStatus = async (status: string) => {
    try {
      await sendJson(`/reels/${id}`, 'PATCH', { status });
      notify(
        status === 'approved' ? 'Approved' : status === 'killed' ? 'Killed' : 'Back for review',
        'success',
      );
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };

  const redo = async () => {
    setRedoing(true);
    try {
      const { made } = await redoReels([id]);
      notify('Making it again with the same choices', 'success');
      router.push(`/reels/${made[0].id}`);
    } catch (err) {
      notify((err as Error).message, 'danger');
      setRedoing(false);
    }
  };

  const busy = inProgress(data.status);
  const plan = data.plan;
  const findings = data.qa?.findings ?? [];
  const hashtags = plan?.hashtags?.join(' ') ?? '';
  // The art director draws these scenes itself, so the template's picture layout doesn't apply.
  const drawn = Boolean(data.recipe?.design?.rendered);

  return (
    <>
      <Link
        href="/reels"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" /> Reels
      </Link>
      <PageHeader
        title={plan?.hook || data.topic?.slice(0, 120) || data.id}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <Pill tone={REEL_STATUS_TONES[data.status]}>{REEL_STATUS_LABELS[data.status]}</Pill>
            {data.kind && REEL_KIND_LABELS[data.kind] ? (
              <Pill tone="neutral">{REEL_KIND_LABELS[data.kind]}</Pill>
            ) : null}
            <span className="font-mono">{data.id}</span>
            {data.template_name && data.template_id ? (
              <>
                ·
                <Link
                  href={`/templates/${data.template_id}`}
                  className="hover:text-fg hover:underline"
                >
                  {data.template_name}
                </Link>
              </>
            ) : null}
            · {pence(data.cost_gbp)} · {timeAgo(data.created_at)}
            {data.redo_of ? (
              <Link href={`/reels/${data.redo_of}`} className="hover:text-fg hover:underline">
                · Redo of {data.redo_of}
              </Link>
            ) : null}
            {data.redone_as ? (
              <Link href={`/reels/${data.redone_as}`} className="hover:text-fg hover:underline">
                · Redone as {data.redone_as}
              </Link>
            ) : null}
          </span>
        }
        actions={
          busy ? null : (
            <>
              {again?.ready.length ? (
                <Button size="sm" variant="ghost" onClick={redo} disabled={redoing}>
                  <RefreshCw className="h-4 w-4" />{' '}
                  {redoing ? 'Starting…' : `Redo, about ${pence(again.estimate_gbp.typical_gbp)}`}
                </Button>
              ) : null}
              {data.status === 'ready' ? (
                <>
                  <Button size="sm" variant="ghost" onClick={() => setStatus('killed')}>
                    <X className="h-4 w-4" /> Kill
                  </Button>
                  <Button size="sm" variant="accent" onClick={() => setStatus('approved')}>
                    <Check className="h-4 w-4" /> Approve
                  </Button>
                </>
              ) : null}
              {data.status === 'failed' || data.status === 'needs_look' ? (
                <Button size="sm" variant="ghost" onClick={() => setStatus('killed')}>
                  <X className="h-4 w-4" /> Kill
                </Button>
              ) : null}
              {data.status === 'needs_look' && !findings.some((f) => f.severity === 'blocker') ? (
                <Button size="sm" variant="ghost" onClick={() => setStatus('approved')}>
                  <Check className="h-4 w-4" /> Use it anyway
                </Button>
              ) : null}
              {data.status === 'approved' ? (
                <Button size="sm" variant="ghost" onClick={() => setPosting(id)}>
                  <Send className="h-4 w-4" /> Mark posted
                </Button>
              ) : null}
              {data.status === 'posted' ? (
                <Button size="sm" variant="accent" onClick={() => setNumbers(id)}>
                  <BarChart3 className="h-4 w-4" /> How it did · Add numbers
                </Button>
              ) : null}
              {data.status === 'approved' || data.status === 'killed' ? (
                <Button size="sm" variant="ghost" onClick={() => setStatus('ready')}>
                  <RotateCcw className="h-4 w-4" /> Undo
                </Button>
              ) : null}
              {data.has_video ? (
                <Button
                  asChild
                  size="sm"
                  variant={data.status === 'approved' ? 'primary' : 'glass'}
                >
                  <a href={`${FACTORY_BASE}/reels/${id}/package`}>
                    <Download className="h-4 w-4" /> Package
                  </a>
                </Button>
              ) : null}
            </>
          )
        }
      />

      {busy ? (
        <Notice tone="accent">
          <span className="inline-flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" />{' '}
            {data.error ?? REEL_STATUS_LABELS[data.status]}… this page updates by itself.
          </span>
        </Notice>
      ) : null}
      {data.error && !busy ? (
        <div className="mb-4">
          <Notice tone="danger">{data.error}</Notice>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,360px)_1fr]">
        <div className="space-y-4">
          {data.has_video ? (
            <video
              key={data.updated_at}
              src={`${FACTORY_BASE}/reels/${id}/video?t=${encodeURIComponent(data.updated_at)}`}
              poster={`${FACTORY_BASE}/reels/${id}/cover?t=${encodeURIComponent(data.updated_at)}`}
              controls
              playsInline
              loop
              className="aspect-[9/16] w-full rounded-card border border-line bg-black object-contain"
            />
          ) : busy ? (
            <Skeleton className="aspect-[9/16] w-full" />
          ) : null}
          {data.has_video && ['ready', 'approved', 'posted'].includes(data.status) ? (
            <PlatformDownloads id={id} />
          ) : null}
          <Card>
            <CardTitle hint={data.qa?.postable ? 'ready to post' : undefined}>Checks</CardTitle>
            <ReelChecks report={data.report} />
            {findings.length ? (
              <ul className="space-y-2 text-sm">
                {findings.map((f, i) => (
                  <li key={`${f.check}-${i}`} className="flex items-start gap-2">
                    <span className="shrink-0 pt-0.5">
                      <Pill tone={f.severity === 'blocker' ? 'rejected' : 'draft'}>
                        {f.severity === 'blocker' ? 'Blocker' : 'Warning'}
                      </Pill>
                    </span>
                    <span className="text-fg-muted">{f.message}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </Card>
        </div>

        <div className="space-y-4">
          {data.status === 'approved' && <ReelPosting key={id} reel={data} reload={reload} />}
          {data.status === 'posted' ? <PostedCard reel={data} /> : null}
          {plan ? (
            <Card>
              <CardTitle>Ready to post</CardTitle>
              <div className="space-y-3">
                {plan.captions?.map((caption, i) => (
                  <div
                    key={i}
                    className="flex items-start justify-between gap-3 rounded-xl bg-white/5 p-3"
                  >
                    <p className="whitespace-pre-line text-sm">
                      <span className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-fg-subtle">
                        Caption {i + 1}
                      </span>
                      {caption}
                      {hashtags ? (
                        <span className="mt-1 block text-fg-muted">{hashtags}</span>
                      ) : null}
                    </p>
                    <CopyButton text={hashtags ? `${caption}\n\n${hashtags}` : caption} />
                  </div>
                ))}
                {plan.pinned_comment ? (
                  <div className="flex items-start justify-between gap-3 rounded-xl bg-white/5 p-3">
                    <p className="text-sm">
                      <span className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-fg-subtle">
                        Pinned comment
                      </span>
                      {plan.pinned_comment}
                    </p>
                    <CopyButton text={plan.pinned_comment} />
                  </div>
                ) : null}
                {plan.alt_text ? (
                  <div className="flex items-start justify-between gap-3 rounded-xl bg-white/5 p-3">
                    <p className="text-sm text-fg-muted">
                      <span className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-fg-subtle">
                        Alt text
                      </span>
                      {plan.alt_text}
                    </p>
                    <CopyButton text={plan.alt_text} />
                  </div>
                ) : null}
                {plan.posting_note ? (
                  <p className="text-xs text-fg-subtle">Note: {plan.posting_note}</p>
                ) : null}
              </div>
            </Card>
          ) : null}

          <ReelPatterns patterns={data.recipe?.patterns} />

          {data.recipe?.beats?.length ? (
            <Card>
              <CardTitle>How it was made</CardTitle>
              {data.made_with ? <MadeWithList made={data.made_with} /> : null}
              {plan?.concept ? <p className="mb-4 text-sm text-fg-muted">{plan.concept}</p> : null}
              <ol className="space-y-3">
                {data.recipe.beats.map((beat, i) => (
                  <li key={i} className="rounded-xl border border-line p-3">
                    <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-fg-subtle">
                      <span className="font-semibold uppercase tracking-wider text-fg">
                        {beat.role}
                      </span>
                      <span>{beat.seconds}s</span>
                      {drawn ? null : (
                        <>
                          ·<span>{ROUTE_LABELS[beat.route] ?? beat.route}</span>·
                          <span>camera {beat.camera.replaceAll('_', ' ')}</span>
                        </>
                      )}
                    </div>
                    {beat.text ? <p className="mb-2 text-sm font-semibold">“{beat.text}”</p> : null}
                    {drawn && plan?.beats[i]?.shot.action ? (
                      <p className="mb-2 text-sm text-fg-muted">
                        Meant to show: {String(plan.beats[i].shot.action)}
                      </p>
                    ) : null}
                    <ul className="space-y-1.5">
                      {beat.parts.map((part, j) => {
                        const d = DECISION_LABELS[part.decision] ?? DECISION_LABELS.none;
                        const why = beat.decisions.find(
                          (dec) =>
                            dec.asset_id === part.asset_id ||
                            (dec.decision === 'create' && dec.role === part.role),
                        );
                        const change = describeTransform(part.transform);
                        return (
                          <li key={j} className="flex flex-wrap items-baseline gap-2 text-sm">
                            <Pill tone={d.tone}>{d.label}</Pill>
                            <Link
                              href={`/assets/${part.asset_id}`}
                              className="font-mono text-xs hover:underline"
                            >
                              {part.asset_id}
                            </Link>
                            <span className="text-fg-muted">as {part.role}</span>
                            {change ? (
                              <span className="text-xs text-fg-subtle">({change})</span>
                            ) : null}
                            {why?.reason ? (
                              <span className="w-full text-xs text-fg-subtle">{why.reason}</span>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  </li>
                ))}
              </ol>
              {data.recipe.hook_asset ? (
                <p className="mt-3 text-xs text-fg-subtle">
                  Hook saved as{' '}
                  <Link
                    href={`/assets/${data.recipe.hook_asset.asset_id}`}
                    className="font-mono hover:underline"
                  >
                    {data.recipe.hook_asset.asset_id}
                  </Link>{' '}
                  so the factory can spot repeats.
                </p>
              ) : null}
            </Card>
          ) : null}

          {data.recipe?.sound?.why ? <SoundCard sound={data.recipe.sound as ReelSound} /> : null}

          <BatchCard id={data.id} />

          <Card>
            <CardTitle>History</CardTitle>
            <ul className="space-y-1.5 text-sm">
              {data.events.map((event, i) => (
                <li key={`${event.at}-${i}`} className="flex justify-between gap-3">
                  <span className="text-fg-muted">{describeReelEvent(event)}</span>
                  <span className="shrink-0 text-xs text-fg-subtle">{timeAgo(event.at)}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      <PostedDialog reelId={posting} onClose={() => setPosting(null)} onDone={reload} />
      <ResultsDialog reelId={numbers} onClose={() => setNumbers(null)} onDone={reload} />
    </>
  );
}

/** The version and the parts that really made this reel. */
function MadeWithList({ made }: { made: MadeWith }) {
  const version = updatedLabel(made.app_updated ?? undefined);
  const newer = version && made.app_updated !== process.env.NEXT_PUBLIC_APP_UPDATED;
  return (
    <dl className="mb-4 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
      <dt className="text-fg-subtle">App version</dt>
      <dd>
        {version ?? 'Not recorded for this reel'}
        {version ? (newer ? ' (the app has changed since)' : ' (the one running now)') : ''}
      </dd>
      {made.lines.map(({ label, value }) => (
        <Fragment key={label}>
          <dt className="text-fg-subtle">{label}</dt>
          <dd>{value}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

function PostedCard({ reel }: { reel: ReelDetail }) {
  const latest = reel.results[0] as unknown as ReelResult | undefined;
  return (
    <Card>
      <CardTitle hint={reel.posted_at ? `posted ${formatWhen(reel.posted_at)}` : undefined}>
        How it did
      </CardTitle>
      {reel.post_url ? (
        <a
          href={reel.post_url}
          target="_blank"
          rel="noreferrer"
          className="mb-3 inline-flex items-center gap-1 text-sm text-fg-muted hover:text-fg"
        >
          Open the post <ExternalLink className="h-3.5 w-3.5" />
        </a>
      ) : null}
      {latest ? (
        <>
          <div className="grid grid-cols-3 gap-3 sm:grid-cols-5">
            {(
              [
                ['Views', formatNumber(latest.views)],
                [
                  'Watched',
                  latest.retention_pct === null ? '–' : `${formatNumber(latest.retention_pct)}%`,
                ],
                ['Shares / sends', formatNumber(latest.shares)],
                ['Likes', formatNumber(latest.likes)],
                ['Avg. watch (s)', formatNumber(latest.avg_watch_seconds)],
                [
                  'Skipped in 3 s',
                  latest.skip_pct == null ? '–' : `${formatNumber(latest.skip_pct)}%`,
                ],
                ['Saves', formatNumber(latest.saves)],
                ['Follows', formatNumber(latest.follows)],
              ] as const
            ).map(([label, value]) => (
              <div key={label}>
                <div className="text-xl font-bold tabular-nums">{value}</div>
                <div className="text-xs text-fg-muted">{label}</div>
              </div>
            ))}
          </div>
          <p className="mt-2 text-xs text-fg-subtle">
            Entered {latest.hours_after_post ?? '?'} hours after posting
            {latest.note ? ` · ${latest.note}` : ''}
          </p>
        </>
      ) : (
        <p className="text-sm text-fg-muted">No numbers yet. Add them 48 hours after posting.</p>
      )}
    </Card>
  );
}

type ReelSound = {
  mode?: string;
  why?: string[];
  sounds?: { word: string; asset_id?: string; decision: string }[];
};

/** Why the reel sounds the way it does, and which bank sounds it used. */
function SoundCard({ sound }: { sound: ReelSound }) {
  const used = (sound.sounds ?? []).filter((s) => s.asset_id);
  return (
    <Card>
      <CardTitle hint={sound.mode}>Sound</CardTitle>
      <ul className="list-disc space-y-1 pl-5 text-sm text-fg-muted">
        {(sound.why ?? []).map((line, i) => (
          <li key={i}>{line}</li>
        ))}
      </ul>
      {used.length ? (
        <p className="mt-3 text-xs text-fg-subtle">
          From the bank:{' '}
          {used.map((s, i) => (
            <span key={`${s.asset_id}-${i}`}>
              {i ? ', ' : ''}
              <Link href={`/assets/${s.asset_id}`} className="font-mono hover:underline">
                {s.asset_id}
              </Link>{' '}
              ({s.word}
              {s.decision === 'create' ? ', new' : ''})
            </span>
          ))}
        </p>
      ) : null}
    </Card>
  );
}

interface ReelBrief {
  brief: Record<string, unknown> | null;
  topic: string;
  themes: string[];
  kind: string;
  angle: string;
  hook_shape: string;
  npc: { id: string; name: string; look: NpcLook } | null;
}

/** Which batch this reel came from: the NPC, the topic, its angle and hook shape. */
function BatchCard({ id }: { id: string }) {
  const { data } = useFactory<ReelBrief>(`/studio/reels/${id}/brief`);
  if (!data || (!data.brief && !data.npc)) return null;
  return (
    <Card>
      <CardTitle>From a batch</CardTitle>
      {data.npc ? (
        <Link
          href={`/npcs/${data.npc.id}`}
          className="mb-3 flex items-center gap-2 hover:underline"
        >
          <NpcAvatar look={data.npc.look} size={32} />
          <span className="text-sm font-semibold">Made by {data.npc.name}</span>
        </Link>
      ) : null}
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
        {data.topic ? (
          <>
            <dt className="text-fg-subtle">Topic</dt>
            <dd>{data.topic}</dd>
          </>
        ) : null}
        {data.angle ? (
          <>
            <dt className="text-fg-subtle">Angle</dt>
            <dd>{data.angle}</dd>
          </>
        ) : null}
        {data.hook_shape ? (
          <>
            <dt className="text-fg-subtle">Hook shape</dt>
            <dd>
              {data.hook_shape}{' '}
              <span className="text-xs text-fg-subtle">(learned from your hooks)</span>
            </dd>
          </>
        ) : null}
        {data.themes.length ? (
          <>
            <dt className="text-fg-subtle">In every one</dt>
            <dd>{data.themes.join(', ')}</dd>
          </>
        ) : null}
      </dl>
    </Card>
  );
}

function PlatformDownloads({ id }: { id: string }) {
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState('');
  async function download(platform: string, label: string) {
    setBusy(true);
    setReport('Preparing ' + label + ' and checking text…');
    try {
      const response = await fetch(FACTORY_BASE + '/reels/' + id + '/platform/' + platform);
      if (!response.ok) {
        const error = await response.json();
        setReport(error.detail || 'Download failed.');
        return;
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = id + '-' + platform + '.zip';
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 60000);
      setReport(
        label +
          ' · ' +
          (response.headers.get('x-text-check') || 'Check text placement in the app.'),
      );
    } catch {
      setReport('Download failed. Check the factory service.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <CardTitle>Platform downloads</CardTitle>
      <p className="mb-3 text-sm text-fg-muted">
        Each ZIP includes the original video, a cover frame, copy and placement checks. Nothing is
        posted. Buttons and captions can hide text near the edges.
      </p>
      <div className="flex flex-wrap gap-2">
        {Object.entries({
          instagram: 'Instagram Reels',
          shorts: 'YouTube Shorts',
          tiktok: 'TikTok',
        }).map(([platform, label]) => (
          <Button
            key={platform}
            variant="glass"
            disabled={busy}
            onClick={() => download(platform, label)}
          >
            <Download className="h-4 w-4" />
            {label}
          </Button>
        ))}
      </div>
      {report && (
        <p role="status" className="mt-3 text-sm">
          {report}
        </p>
      )}
    </Card>
  );
}
