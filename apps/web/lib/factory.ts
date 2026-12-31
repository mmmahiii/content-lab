'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

import type { TextDeck, TextScene } from '@content-lab/reel-templates/text';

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

/** The laptop swaps the app over for a minute or two after each update. */
const RESTARTING = 'Content Lab is restarting after an update. Try again in a couple of minutes.';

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
  if ([502, 503, 504].includes(response.status) && !(body as { detail?: unknown } | null)?.detail) {
    throw new FactoryError(RESTARTING, response.status);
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
  reel_cap_gbp: number;
  informative_cap_gbp?: number;
  reels_made: number;
  avg_reel_gbp: number;
  top_reel_gbp: number;
  setup_gbp: number;
  strong_scenes: boolean;
  strong_scenes_gbp: number;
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
  pages: { id: string; handle: string; status: 'active' | 'paused'; dna_status: string }[];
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

/** Small amounts in pence (8.0p), larger ones in pounds. */
export const pence = (value: number) =>
  value < 1
    ? `${(value * 100).toLocaleString('en-GB', { maximumFractionDigits: 1 })}p`
    : gbp(value);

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

export type CardScene = TextScene;

/** "cards": a text look (notes app, texts, posters...). "pictures": a still picture per
 * scene, words on top and a narrator. */
export type DeckStyle = 'cards' | 'pictures';

export interface CardDeck extends TextDeck {
  style?: DeckStyle;
  /** Give each reel in a batch its own colours. */
  vary?: boolean;
  /** Still pictures only: how every picture looks. */
  look?: string;
  /** Still pictures only: how the words look and where they sit. */
  words?: 'tiktok' | 'serif' | 'sans' | 'boxed';
  place?: 'upper' | 'center' | 'lower';
}

export interface TemplateSpec {
  cards?: CardDeck;
  reel_type: string;
  summary: string;
  hook_style: string;
  visual_style: string;
  grade: string;
  grain: number;
  cast: { role: string; description: string }[];
  beats: BeatSpec[];
  text: {
    look: 'serif' | 'sans' | 'boxed' | 'note' | 'chat' | 'tiktok';
    position: 'upper' | 'center' | 'lower';
    size: 's' | 'm' | 'l';
    case: 'as_written' | 'lower' | 'upper';
    max_words_hook: number;
    max_words_line: number;
  };
  sound: { mode: 'music' | 'auto' | 'none'; mood: string; note: string };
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
  | 'queued'
  | 'planning'
  | 'rendering'
  | 'ready'
  | 'needs_look'
  | 'failed'
  | 'approved'
  | 'killed'
  | 'posted';

export interface ReelSummary {
  id: string;
  page_id: string | null;
  template_id: string | null;
  status: ReelStatus;
  kind?: string | null;
  hook: string | null;
  plan_source: string | null;
  postable: boolean | null;
  warnings: number;
  blockers: number;
  cost_gbp: number;
  error: string | null;
  for_date: string | null;
  posted_at: string | null;
  post_url: string | null;
  created_at: string;
  updated_at: string;
  has_video: boolean;
  topic?: string | null;
  redone_as?: string | null;
  redo_of?: string | null;
}

export interface RedoPreview {
  ready: string[];
  skipped: { id: string; why: string }[];
  /** How many keep their script and voices, because only their pictures failed. */
  same_script?: number;
  estimate_gbp: { typical_gbp: number; most_gbp: number };
}

/** Make these reels again with the choices they were first made with. */
export const redoReels = (ids: string[]) =>
  sendJson<{ made: { id: string; redo_of: string }[]; skipped: RedoPreview['skipped'] }>(
    '/reels/redo',
    'POST',
    { reel_ids: ids },
  );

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

export interface ScriptPattern {
  id: string;
  kind: 'hook' | 'pacing' | 'payoff' | 'retention';
  label: string;
  guide: string;
  examples: string[];
  count: number;
  posted: number;
}

export interface ReelReport {
  checks: Record<
    string,
    'Passed' | 'Weak' | 'Failed' | 'Not checked' | 'No text' | 'No facts' | 'Unconfirmed'
  >;
  /** What the script states as true, and what the sources said. */
  facts?: {
    claim: string;
    status: 'confirmed' | 'known' | 'fixed' | 'unsure' | 'wrong' | 'not_read';
    actually: string;
    source: string;
    url: string;
  }[];
  steps: { name: string; seconds: number | null; cost_gbp: number; interrupted: boolean }[];
}

/** What really made a reel, from its paid calls and its saved design. */
export interface MadeWith {
  /** When the running version of the app was merged; null for reels made before this was kept. */
  app_updated: string | null;
  lines: { label: string; value: string }[];
}

export interface ReelDetail extends ReelSummary {
  report?: ReelReport;
  made_with?: MadeWith | null;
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
    patterns?: (ScriptPattern & { supplied: boolean; cue: string })[];
    template?: { id: string; name: string; version: number };
    design?: { rendered?: boolean };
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
  needs_look: 'Needs a look',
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
  needs_look: 'draft',
  failed: 'rejected',
  approved: 'approved',
  killed: 'retired',
  posted: 'approved',
};

/** What a reel was made as. Reels saved from Quick Reel have no kind. */
export const REEL_KIND_LABELS: Record<string, string> = {
  animation: 'Animated',
  text: 'Text based',
  real: 'Live action',
};

export const inProgress = (status: ReelStatus) =>
  status === 'queued' || status === 'planning' || status === 'rendering';

// ---- pages & pilot --------------------------------------------------------------------

export interface Persona {
  role: string;
  name: string;
  archetype: string;
  age_band: string;
  look: string;
  fashion_signature: string;
  tone: string;
  phrases: string[];
  role_on_page: string;
}

export interface PageDNA {
  niche: string;
  niche_tags: string[];
  audience: string;
  language: string;
  voice: string;
  personas: Persona[];
  visual_style: string;
  sound_style: string;
  posting_rhythm: string;
  caption_style: string;
  hashtags: string[];
  off_limits: string[];
  past_winners: string;
  suggested_reel_type: string;
  open_questions: string[];
  _source?: string;
  _from?: number;
}

export interface PageSource {
  id: number;
  page_id: string;
  kind: 'screenshot' | 'caption' | 'note';
  file: string | null;
  text: string | null;
  created_at: string;
}

export interface CharacterProfile {
  archetype: string;
  age_band: string;
  look: string;
  fashion_signature: string;
  tone: string;
  phrases: string[];
  role_on_page: string;
  role_in_template: string;
}

export interface Character {
  id: string;
  page_id: string;
  name: string;
  status: 'draft' | 'approved' | 'retired';
  profile: CharacterProfile;
  reference_asset_ids: string[];
  created_at: string;
  updated_at: string;
  references?: Asset[];
}

export interface Page {
  id: string;
  handle: string;
  platform: string;
  status: 'active' | 'paused';
  dna: Partial<PageDNA>;
  dna_status: 'none' | 'draft' | 'approved';
  daily_target: number;
  template_id: string;
  pilot_start: string | null;
  /** Set on a test page: the real page whose couple, pictures and DNA it borrows. */
  test_page_of: string | null;
  /** The development page: reels made there are for judging quality, never posted. */
  test_page: boolean;
  /** What kind of page this is (cooking, couples...); picks which templates fit. */
  niche: string | null;
  created_at: string;
  updated_at: string;
  characters?: number;
}

export interface PageDetail extends Omit<Page, 'characters'> {
  template_name: string | null;
  sources: PageSource[];
  characters: Character[];
  events: ActivityEvent[];
}

export interface PilotReel {
  id: string;
  status: ReelStatus;
  hook: string | null;
  for_date: string | null;
  posted_at: string | null;
  post_url: string | null;
  cost_gbp: number;
  has_video: boolean;
  updated_at: string;
}

export interface ReelResult {
  id: number;
  reel_id: string;
  views: number | null;
  reach: number | null;
  likes: number | null;
  comments: number | null;
  shares: number | null;
  saves: number | null;
  follows: number | null;
  avg_watch_seconds: number | null;
  retention_pct: number | null;
  skip_pct: number | null;
  hours_after_post: number | null;
  note: string | null;
  entered_at: string;
}

export interface PilotStatus {
  page_id: string;
  today: string;
  pilot_start: string | null;
  goal: number;
  posted: number;
  recorded: number;
  done: boolean;
  days: {
    date: string;
    posted: number;
    with_results: number;
    target: number;
    is_today: boolean;
    future: boolean;
  }[];
  results_due: {
    id: string;
    hook: string | null;
    posted_at: string;
    post_url: string | null;
    results_from: string;
  }[];
  results_waiting: {
    id: string;
    hook: string | null;
    posted_at: string;
    post_url: string | null;
    results_from: string;
  }[];
  today_reels: PilotReel[];
}

export interface ResultsTable {
  reels: (PilotReel & { result: ReelResult | null })[];
  averages: {
    views: number | null;
    retention_pct: number | null;
    shares: number | null;
    follows: number | null;
  };
  measured: number;
}

export const formatNumber = (n: number | null | undefined) =>
  n === null || n === undefined
    ? '–'
    : new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 }).format(n);

export const formatWhen = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });

// ---- the eyes ---------------------------------------------------------------------------

export interface ReelReading {
  is_reel?: boolean;
  page_handle?: string;
  hook_text?: string;
  hook_style?: string;
  format?: string;
  first_frame?: string;
  feel?: string;
  sound?: string;
  caption_excerpt?: string;
  likes?: string;
  comments?: string;
  shares?: string;
  views?: string;
  why_it_works?: string;
  closest_template?: string;
}

export interface Sighting {
  id: string;
  source: string;
  file?: string | null;
  link: string | null;
  note: string | null;
  status: 'reading' | 'read' | 'waiting' | 'failed' | 'not_a_reel';
  reading: ReelReading;
  error: string | null;
  created_at: string;
  weight: number;
}

export interface BoardRow {
  id: string;
  label: string;
  score: number;
  count: number;
  examples: { hook: string; sighting: string }[];
}

export interface TrendBoard {
  sightings: number;
  formats: BoardRow[];
  hook_styles: BoardRow[];
  templates: { id: string; name: string; score: number; count: number }[];
  gaps: { id: string; label: string; score: number; count: number; examples: string[] }[];
  matched: number;
  needed: number;
  steering: boolean;
  exploit_share: number;
}

export interface EyesPreview {
  chances: { id: string; name: string; pct: number }[];
  template: string | null;
  hooks: string[];
}

export interface EyesOverview {
  pasted?: number;
  board: TrendBoard;
  preview: EyesPreview;
  sightings: Sighting[];
  reader_ready: boolean;
}

// ---- money left on each AI account ------------------------------------------------------

export type Currency = 'GBP' | 'USD';

export interface CreditEntry {
  id: number;
  at: string;
  provider: string;
  kind: 'balance' | 'topup';
  amount: number;
  currency: Currency;
}

/** How sure a "money left" figure is: from the provider's own bill, or the app's record. */
export type MoneyAccuracy = 'exact' | 'estimate' | 'waiting';

export interface MoneyAccount {
  provider: 'anthropic' | 'openai' | 'gemini';
  label: string;
  role: string;
  console: string;
  known: boolean;
  currency: Currency;
  entries: CreditEntry[];
  loaded_gbp: number;
  spent_gbp: number;
  left_gbp: number | null;
  left: number | null;
  /** loaded / spent in the account's own currency */
  loaded: number;
  spent: number;
  as_of: string | null;
  /** null until a balance is typed in */
  accuracy: MoneyAccuracy | null;
  /** can an optional admin key make this account exact (Claude, OpenAI: yes; Gemini: no) */
  admin_key_possible: boolean;
  admin_key: boolean;
  /** GBP spent on this account by other tools since the balance was typed (exact only) */
  outside_gbp: number | null;
  /** last UTC day the provider's bill covers */
  exact_through: string | null;
  billing_checked_at: string | null;
  billing_error: string | null;
}

export interface MoneyDay {
  day: number;
  date: string;
  anthropic: number;
  openai: number;
  gemini: number;
  other: number;
}

export interface MoneySummary {
  month: string;
  today: number;
  days_in_month: number;
  is_current_month: boolean;
  cap_gbp: number;
  spent_gbp: number;
  setup_gbp: number;
  reels_gbp: number;
  reels_made: number;
  avg_reel_gbp: number;
  reel_cap_gbp: number;
  pace_gbp_per_day: number;
  forecast_gbp: number;
  accounts: MoneyAccount[];
  total_left_gbp: number | null;
  all_accounts_known: boolean;
  runs_out_on: string | null;
  /** every account with a balance is read from its provider's bill */
  all_exact: boolean;
  usd_to_gbp: number;
  daily: MoneyDay[];
}

/** An amount in its own currency: pence/cents under one unit, else £1.23 / $1.23. */
export function money(value: number, currency: Currency = 'GBP'): string {
  if (currency === 'GBP') return Math.abs(value) < 1 ? pence(value) : gbp(value);
  const sign = value < 0 ? '-' : '';
  const abs = Math.abs(value);
  return abs < 1
    ? `${sign}${(abs * 100).toLocaleString('en-GB', { maximumFractionDigits: 1 })}¢`
    : `${sign}$${abs.toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
