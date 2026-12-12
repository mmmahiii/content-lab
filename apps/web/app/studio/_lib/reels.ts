import type { StudioReel } from './types';

/**
 * Where a reel sits in the Studio's review flow. The API's lifecycle is
 * draft → … → qa → ready → posted (plus qa_failed / archived); "approved" is a review stamp
 * on a ready reel, so `review` and `approved` are both `status: ready`.
 */
export type Lane = 'review' | 'approved' | 'posted' | 'failed' | 'archived' | 'working';

export const LANES: ReadonlyArray<{ id: Lane; label: string; empty: string }> = [
  {
    id: 'review',
    label: 'To review',
    empty: 'Nothing waiting. Reels you send from Quick Reel land here.',
  },
  {
    id: 'approved',
    label: 'Ready to post',
    empty: 'Approved reels wait here until you record the post.',
  },
  { id: 'posted', label: 'Posted', empty: 'No posts recorded yet.' },
  { id: 'failed', label: 'Failed QA', empty: 'No reels failed QA.' },
  { id: 'archived', label: 'Archived', empty: 'Nothing archived.' },
  { id: 'working', label: 'In progress', empty: 'No reels are being made right now.' },
];

export function laneOf(reel: Pick<StudioReel, 'status' | 'approved_at'>): Lane {
  switch (reel.status) {
    case 'ready':
      return reel.approved_at ? 'approved' : 'review';
    case 'posted':
      return 'posted';
    case 'qa_failed':
      return 'failed';
    case 'archived':
      return 'archived';
    default:
      return 'working';
  }
}

/** The review actions the API accepts for a reel in this lane (see routes/reels.py). */
export function actionsFor(lane: Lane): Array<'approve' | 'archive' | 'mark-posted'> {
  if (lane === 'review') return ['approve', 'archive'];
  if (lane === 'approved') return ['mark-posted', 'archive'];
  return [];
}

export type QaStatus = 'pass' | 'warn' | 'fail' | 'not_run' | 'unknown';

/** The creative view of a reel: what a reviewer looks at first. IDs stay behind "Details". */
export interface ReelView {
  title: string;
  hookLine: string | null;
  caption: string | null;
  topic: string | null;
  source: string;
  videoPath: string | null;
  durationSeconds: number | null;
  qa: { status: QaStatus; note: string | null; blocking: string[]; warnings: string[] };
}

const record = (value: unknown): Record<string, unknown> | null =>
  value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
const text = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() ? value.trim() : null;
const strings = (value: unknown): string[] =>
  Array.isArray(value)
    ? value
        .map((item) => (typeof item === 'string' ? item : text(record(item)?.gate_name)))
        .filter((item): item is string => Boolean(item))
    : [];

const QA_STATUSES: readonly QaStatus[] = ['pass', 'warn', 'fail', 'not_run'];

export function viewOf(reel: StudioReel): ReelView {
  const quick = record(reel.metadata.quick_reel);
  const hook = record(quick?.hook);
  const render = record(quick?.render);
  const qa = record(quick?.qa);
  const renderId = text(render?.render_id);
  const rawStatus = text(qa?.status);
  const qaStatus = QA_STATUSES.includes(rawStatus as QaStatus)
    ? (rawStatus as QaStatus)
    : 'unknown';
  const hookLine = text(hook?.overlay_text) ?? text(hook?.spoken_line);
  return {
    title: hookLine ?? reel.variant_label ?? 'Untitled reel',
    hookLine,
    caption: text(quick?.caption),
    topic: text(quick?.topic),
    source: quick ? 'Quick Reel' : (text(reel.metadata.source) ?? 'Pipeline'),
    videoPath:
      renderId && /^[0-9a-f]{8,64}$/.test(renderId)
        ? `/api/orgs/${reel.org_id}/quick-reel/renders/${renderId}/file`
        : null,
    durationSeconds: typeof render?.duration_seconds === 'number' ? render.duration_seconds : null,
    qa: {
      status: qa ? qaStatus : 'unknown',
      note: text(qa?.reason),
      blocking: strings(qa?.blocking_gates),
      warnings: strings(qa?.warnings),
    },
  };
}

export type LaneCounts = Record<Lane, number>;

export function countLanes(
  reels: ReadonlyArray<Pick<StudioReel, 'status' | 'approved_at'>>,
): LaneCounts {
  const counts: LaneCounts = {
    review: 0,
    approved: 0,
    posted: 0,
    failed: 0,
    archived: 0,
    working: 0,
  };
  for (const reel of reels) counts[laneOf(reel)] += 1;
  return counts;
}

/** Newest first, so the queue reads like a feed. */
export function newestFirst<T extends Pick<StudioReel, 'created_at'>>(reels: readonly T[]): T[] {
  return [...reels].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
}

/** "just now", "5m ago", "3h ago", "2d ago", or a short date. */
export function timeAgo(iso: string, now: number = Date.now()): string {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return '';
  const minutes = Math.round((now - then) / 60_000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(then).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}
