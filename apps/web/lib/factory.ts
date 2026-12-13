'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

/** Browser-side client for the factory service (proxied at /api/factory/*). */
export const FACTORY_BASE = '/api/factory';

export class FactoryError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly reason?: string,
  ) {
    super(message);
  }
}

function messageFrom(detail: unknown, fallback: string): { message: string; reason?: string } {
  if (typeof detail === 'string') return { message: detail };
  if (detail && typeof detail === 'object') {
    const d = detail as { message?: string; reason?: string };
    if (d.message) return { message: d.message, reason: d.reason };
    if (Array.isArray(detail)) {
      const first = detail[0] as { msg?: string; loc?: unknown[] } | undefined;
      if (first?.msg) return { message: `${first.loc?.slice(-1)[0] ?? 'value'}: ${first.msg}` };
    }
  }
  return { message: fallback };
}

export async function factoryFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${FACTORY_BASE}${path}`, {
    ...init,
    headers:
      init?.body && !(init.body instanceof FormData)
        ? { 'Content-Type': 'application/json', ...(init?.headers ?? {}) }
        : init?.headers,
  });
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!response.ok) {
    const { message, reason } = messageFrom(
      (body as { detail?: unknown } | null)?.detail ?? body,
      `Request failed (${response.status})`,
    );
    throw new FactoryError(message, response.status, reason);
  }
  return body as T;
}

export const sendJson = <T>(path: string, method: string, data: unknown) =>
  factoryFetch<T>(path, { method, body: JSON.stringify(data) });

export interface Loaded<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

/** Fetch a factory path; refetches when the path changes or reload() is called. */
export function useFactory<T>(path: string | null, intervalMs?: number): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [tick, setTick] = useState(0);
  const current = useRef(path);
  current.current = path;

  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    setLoading(true);
    factoryFetch<T>(path)
      .then((value) => {
        if (!cancelled && current.current === path) {
          setData(value);
          setError(null);
        }
      })
      .catch((err: Error) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [path, tick]);

  useEffect(() => {
    if (!intervalMs) return;
    const id = setInterval(() => setTick((t) => t + 1), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload };
}

// ---- types ----------------------------------------------------------------------------

export type Tags = Record<string, string[]>;

export interface Asset {
  id: string;
  kind: string;
  title: string;
  status: 'draft' | 'approved' | 'rejected' | 'retired';
  page_id: string | null;
  tags: Tags;
  attrs: {
    width?: number;
    height?: number;
    duration?: number;
    has_alpha?: boolean;
    text?: string;
    spec?: Record<string, unknown>;
    [key: string]: unknown;
  };
  cast_ids: string[];
  rights: { source?: string; licence?: string; expires?: string; notes?: string };
  provenance: {
    provider?: string;
    model?: string;
    prompt?: string;
    source_asset_ids?: string[];
    cost_gbp?: number;
    [key: string]: unknown;
  };
  flags: string[];
  current_version: number;
  created_at: string;
  updated_at: string;
  has_file: boolean;
  uses?: number;
}

export interface AssetKind {
  name: string;
  label: string;
  family: string;
  media: 'image' | 'video' | 'audio' | 'text' | 'spec';
  description: string;
  makeable: boolean;
  transforms: string[];
  cooldown_reels: number;
  needs_alpha: boolean;
}

export interface SpendStatus {
  month: string;
  spent_gbp: number;
  cap_gbp: number;
  remaining_gbp: number;
  paused: boolean;
  calls: number;
  blocked_calls: number;
  used_pct: number;
}

export interface Capability {
  provider?: string;
  model: string;
  real: boolean;
  note: string;
}

export interface ActivityEvent {
  at: string;
  subject: string;
  kind: string;
  detail: Record<string, unknown>;
}

export interface Overview {
  spend: SpendStatus;
  spend_by_purpose: { purpose: string; calls: number; cost_gbp: number }[];
  capabilities: { image_maker: Capability; writer: Capability };
  assets: {
    total: number;
    approved: number;
    waiting_for_review: number;
    by_kind: Record<string, Record<string, number>>;
  };
  reels: Partial<Record<string, number>>;
  recent_activity: ActivityEvent[];
}

export interface Resolution {
  role: string;
  kind: string;
  decision: 'reuse' | 'reuse_with_transform' | 'create' | 'none';
  asset_id: string | null;
  transform: Record<string, unknown>;
  reason: string;
  flags: string[];
  considered: {
    asset_id: string;
    title: string;
    score: number;
    match: number;
    cooling: boolean;
    rejected: string | null;
  }[];
}

export const gbp = (value: number, digits = 2) =>
  `£${value.toLocaleString('en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

export function timeAgo(iso: string): string {
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.floor(hours / 24);
  return days === 1 ? 'yesterday' : `${days} days ago`;
}

// ---- templates & reels ----------------------------------------------------------------

export interface ShotSpec {
  route: 'scene_still' | 'composite' | 'background_only';
  setting_hint: string;
  cast_roles: string[];
  action_hint: string;
  cameras: string[];
}

export interface BeatSpec {
  role: string;
  seconds: number;
  text: 'hook' | 'line' | 'reveal' | 'cta' | 'none';
  text_hint: string;
  shot: ShotSpec;
}

export interface TemplateSpec {
  reel_type: string;
  summary: string;
  hook_style: string;
  visual_style: string;
  grade: string;
  grain: number;
  cast: { role: string; description: string }[];
  beats: BeatSpec[];
  text: {
    look: 'serif' | 'sans' | 'boxed';
    position: 'upper' | 'center' | 'lower';
    size: 's' | 'm' | 'l';
    case: 'as_written' | 'lower' | 'upper';
    max_words_hook: number;
    max_words_line: number;
  };
  sound: { mode: 'music' | 'none'; mood: string; note: string };
  caption: {
    variants: number;
    length: 'one_line' | 'short' | 'medium';
    hashtags_min: number;
    hashtags_max: number;
    cta: string;
    pinned_comment: boolean;
  };
  min_seconds: number;
  max_seconds: number;
  avoid: string[];
}

export interface Template {
  id: string;
  name: string;
  page_id: string | null;
  status: 'active' | 'draft' | 'archived';
  description: string;
  spec: TemplateSpec;
  version: number;
  created_at: string;
  updated_at: string;
  reels?: number;
}

export type ReelStatus =
  'queued' | 'planning' | 'rendering' | 'ready' | 'failed' | 'approved' | 'killed' | 'posted';

export interface ReelSummary {
  id: string;
  page_id: string | null;
  template_id: string;
  status: ReelStatus;
  hook: string | null;
  plan_source: string | null;
  postable: boolean | null;
  warnings: number;
  blockers: number;
  cost_gbp: number;
  error: string | null;
  for_date: string | null;
  posted_at: string | null;
  created_at: string;
  updated_at: string;
  has_video: boolean;
}

export interface QaFinding {
  check: string;
  severity: 'blocker' | 'warning';
  message: string;
}

export interface Decision {
  role: string;
  kind: string;
  decision: 'reuse' | 'reuse_with_transform' | 'create' | 'none';
  asset_id: string | null;
  transform: Record<string, unknown>;
  reason: string;
  flags: string[];
  considered: Resolution['considered'];
}

export interface ReelDetail extends ReelSummary {
  template_name: string | null;
  post_url: string | null;
  plan: {
    concept: string;
    hook: string;
    source: string;
    beats: { role: string; seconds: number; text: string; shot: Record<string, unknown> }[];
    captions: string[];
    hashtags: string[];
    pinned_comment: string;
    alt_text: string;
    cover_text: string;
    music_mood: string;
    posting_note: string;
  };
  recipe: {
    template?: { id: string; name: string; version: number };
    models?: { writer: string; images: string };
    beats?: {
      role: string;
      seconds: number;
      text: string;
      camera: string;
      route: string;
      parts: {
        asset_id: string;
        role: string;
        decision: string;
        transform: Record<string, unknown>;
      }[];
      decisions: Decision[];
      transform: Record<string, unknown>;
    }[];
    hook_asset?: { asset_id: string; decision: string } | null;
    sound?: Record<string, unknown>;
  };
  qa: { findings?: QaFinding[]; media?: Record<string, unknown>; postable?: boolean };
  events: ActivityEvent[];
  results: Record<string, unknown>[];
}

export const REEL_STATUS_LABELS: Record<ReelStatus, string> = {
  queued: 'Waiting',
  planning: 'Planning',
  rendering: 'Making',
  ready: 'Ready for review',
  failed: 'Failed checks',
  approved: 'Approved',
  killed: 'Killed',
  posted: 'Posted',
};

export const REEL_STATUS_TONES: Record<ReelStatus, string> = {
  queued: 'neutral',
  planning: 'neutral',
  rendering: 'neutral',
  ready: 'draft',
  failed: 'rejected',
  approved: 'approved',
  killed: 'retired',
  posted: 'approved',
};

export const inProgress = (status: ReelStatus) =>
  status === 'queued' || status === 'planning' || status === 'rendering';
