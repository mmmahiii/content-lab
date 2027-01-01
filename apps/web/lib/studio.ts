'use client';

/** Types for the NPCs, the batch builder (Create) and the Ears. */

import { factoryFetch } from '@/lib/factory';

export type CreationKind = 'text' | 'animation' | 'real';

export interface NpcLook {
  color: string;
  shape: 'bean' | 'orb' | 'block' | 'ghost';
  eyes: 'happy' | 'calm' | 'wide' | 'sleepy';
  accessory: 'none' | 'chef_hat' | 'glasses' | 'headphones' | 'cap' | 'mask' | 'halo' | 'beanie';
}

export interface PageStats {
  made: number;
  waiting: number;
  approved: number;
  killed: number;
  posted: number;
  failed: number;
  in_progress: number;
  results: number;
  avg_views: number | null;
}

export interface NpcPage {
  id: string;
  handle: string;
  status: string;
  dna_status: string;
  niche: string | null;
  about: string;
  demo: boolean;
  test: boolean;
  kind: CreationKind | '';
  kinds: Record<CreationKind, number>;
  stats: PageStats;
}

export interface Proposal {
  type: 'batch';
  page_id: string | null;
  pages: string[];
  count: number;
  topic: string;
  themes: string[];
  kind: CreationKind | '';
  templates: { id: string; name: string; kind?: CreationKind }[];
  kinds?: CreationKind[];
  status: 'proposed' | 'made';
  reel_ids?: string[];
}

export interface NpcMessage {
  id: number;
  npc_id: string;
  role: 'npc' | 'you';
  text: string;
  at: string;
  meta: {
    by?: string;
    proposal?: Proposal;
    reels?: string[];
    lessons?: string[];
    remembered?: string[];
    link?: string;
    batch?: boolean;
  };
}

export interface NpcQuestion {
  id: string;
  q: string;
  why: string;
  roi: number;
  chips: string[];
  link?: string;
}

export interface Lesson {
  text: string;
  from: string;
  at: string;
}

export interface NpcBrain {
  answers: Record<string, string>;
  themes: string[];
  never: string[];
  lessons: Lesson[];
  template_scores: Record<string, number>;
  last_learned_at?: string;
  learn_count?: number;
  last_report?: LearnReport | null;
  hook_shares?: Record<string, number>;
}

export interface HookPlanItem {
  id: string;
  label: string;
  count: number;
  why: 'proven' | 'explore';
}

export interface LearnReport {
  at: string;
  studied: {
    videos: number;
    results: number;
    new_hooks: number;
    hooks_total: number;
    eyes_new: number;
  };
  learned: string[];
  next_count: number;
  hook_plan: HookPlanItem[];
  hook_moves: { label: string; before: number; after: number }[];
  top_shapes: { id: string; label: string; pct: number; examples: string[] }[];
  formats: { id: string; name: string; before: number; after: number }[];
  formats_changed: boolean;
  how_applied: string[];
}

export interface HookDigest {
  total: number;
  new: number;
  pasted: number;
  screenshots: number;
  watchlist: number;
  feed?: number;
  top_shapes: { id: string; label: string; pct: number; examples: string[] }[];
  moves: { id: string; label: string; before: number; after: number }[];
  next: { count: number; shapes: HookPlanItem[] };
  findings: string[];
  avg_words: number | null;
}

export interface LearningResponse {
  npcs: {
    id: string;
    name: string;
    look: NpcLook;
    niches: string[];
    report: LearnReport | null;
    learn_count: number;
  }[];
  hooks: HookDigest;
  cost?: {
    month: string;
    total_gbp: number;
    calls: number;
    eyes: number;
    hooks: number;
    npcs: number;
  };
  modes: { id: string; label: string; status: string; what: string }[];
  shapes: { id: string; label: string }[];
}

export interface HookDropResult {
  drop_id: string;
  added: number;
  duplicates: number;
  niche: string;
  shapes: { id: string; label: string; count: number }[];
  read_by: 'ai' | 'rules';
  reports: { npc_id: string; name: string; report: LearnReport }[];
  /** screenshots pasted with the hooks and read before learning */
  screenshots?: number;
}

export interface NpcReel {
  id: string;
  page_id: string;
  template_id: string | null;
  status: string;
  hook: string | null;
  cost_gbp: number;
  error: string | null;
  has_video: boolean;
  visual_sources: Record<string, number> | string | null;
  sound_why: string | string[] | null;
  brief: { topic?: string; themes?: string[]; angle?: string; angles?: string[] } | null;
  created_at: string;
}

export interface NpcSummary {
  last_lesson?: string | null;
  next_shapes?: { label: string; count: number }[];
  id: string;
  name: string;
  title: string;
  status: string;
  look: NpcLook;
  persona: { vibe?: string; voice?: string; goal?: string };
  demo: boolean;
  pages: NpcPage[];
  questions: number;
  last_message: NpcMessage | null;
  lessons: number;
  themes: string[];
  last_learned_at: string | null;
  making?: {
    id: string;
    hook: string | null;
    status: string;
    has_video: boolean;
    kind: CreationKind;
  }[];
  watching?: { id: string; hook: string; has_file: boolean }[];
}

export interface TopicIdea {
  topic: string;
  first_picture: string;
  why: string;
}

export interface TopicIdeasResponse {
  ideas: TopicIdea[];
  by: 'ai' | 'built-in';
}

export interface NpcDetail extends NpcSummary {
  brain: NpcBrain;
  questions_list: NpcQuestion[];
  reels: NpcReel[];
  messages: NpcMessage[];
}

export interface KindInfo {
  id: CreationKind;
  label: string;
  short: string;
  cost: string;
  status: 'built' | 'experimental' | 'not built';
  typical_gbp: number;
  /** How long the last few finished reels took; null until some have been timed. */
  minutes_each?: number | null;
}

export interface StudioTemplate {
  id: string;
  name: string;
  summary: string;
  kind: CreationKind;
  niche: string;
  fits: boolean;
  recommended: boolean;
  look: string;
  beats: number;
  seconds: [number, number];
  example: string;
}

/** How finely animation is drawn. Changes the drawing's finish and nothing else. */
export interface QualityLevel {
  id: string;
  name: string;
  look: string;
  /** What a whole reel usually costs at this level, and how much of that is the level's own. */
  typical_gbp: number;
  extra_gbp: number;
  /** The most this level can add to one reel, on top of the usual limit. */
  most_extra_gbp: number;
  minutes_each: number | null;
  extra_minutes: number;
  status: 'built';
}

export interface KindsResponse {
  kinds: KindInfo[];
  qualities?: QualityLevel[];
  /** What an animation told this way costs and takes, and whether it can be made yet. */
  tellings?: { clips?: { typical_gbp: number; minutes_each: number | null; ready: boolean } };
  templates: StudioTemplate[];
  page_kind: CreationKind | null;
  spend: { spent_gbp: number; cap_gbp: number; paused: boolean; reel_cap_gbp: number };
  reel_cap_gbp: number;
  informative_cap_gbp?: number;
}

export interface BatchResult {
  reel_ids: string[];
  templates: { id: string; count: number }[];
  themes: string[];
  angles: string[];
  estimate_gbp: { typical_gbp: number; most_gbp: number };
  brief_supported: boolean;
}

export const KIND_STYLE: Record<CreationKind, { tint: string; ring: string; emoji: string }> = {
  text: { tint: 'from-sky-400/20 to-sky-400/0', ring: 'border-sky-300/50', emoji: 'Aa' },
  animation: {
    tint: 'from-violet-400/25 to-violet-400/0',
    ring: 'border-violet-300/50',
    emoji: '✦',
  },
  real: { tint: 'from-amber-400/20 to-amber-400/0', ring: 'border-amber-300/50', emoji: '▶' },
};

export const STATUS_BADGE: Record<string, { label: string; tone: string }> = {
  built: { label: 'Works', tone: 'approved' },
  experimental: { label: 'Experimental', tone: 'draft' },
  'not built': { label: 'Not built yet', tone: 'neutral' },
  partly: { label: 'Partly built', tone: 'draft' },
};

export function describeSources(src: NpcReel['visual_sources']): string | null {
  if (!src) return null;
  if (typeof src === 'string') return src;
  const names: Record<string, string> = {
    clip: 'real footage',
    ai_video: 'AI video',
    moving_still: 'moving stills',
    still: 'stills',
  };
  return Object.entries(src)
    .filter(([, n]) => n)
    .map(([k, n]) => `${n} ${names[k] ?? k}`)
    .join(', ');
}

/** How animation reels are drawn: saved looks, and the one a page starts from. */
export interface VisualStyle {
  id: string;
  name: string;
  look: string;
}

export interface VisualStylesResponse {
  home: VisualStyle | null;
  styles: VisualStyle[];
}

export interface BatchPreview {
  videos: { template_id: string | null; template: string; kind: string; angle: string }[];
  count: number;
  templates: { id: string; count: number }[];
  themes: string[];
  estimate_gbp: { typical_gbp: number; most_gbp: number };
}

/** Upload screenshots to the Eyes in groups of 20 (the most the service takes at once). */
/** A screenshot as the Eyes stored it: a repeat of an earlier one comes back already read. */
export interface UploadedShot {
  id: string;
  status: string;
  error: string | null;
}

export async function uploadScreenshots(
  images: File[],
  note = '',
  onProgress?: (done: number, total: number) => void,
): Promise<UploadedShot[]> {
  const ids: UploadedShot[] = [];
  let done = 0;
  for (let i = 0; i < images.length; i += 20) {
    const form = new FormData();
    images
      .slice(i, i + 20)
      .forEach((f, j) => form.append('files', f, f.name || `pasted-${i + j}.png`));
    form.append('note', note);
    const out = await factoryFetch<{ added: UploadedShot[] }>('/eyes/screenshots', {
      method: 'POST',
      body: form,
    });
    ids.push(...(out?.added ?? []).map(({ id, status, error }) => ({ id, status, error })));
    done = Math.min(images.length, i + 20);
    onProgress?.(done, images.length);
  }
  return ids;
}

// ---- styles copied from an uploaded reel (packages/factory studio/copycat.py) ----

export interface CopiedStyle {
  id: string;
  name: string;
  /** cannot: a kind of reel nothing in the app can make yet, so there is no style to pick. */
  status: 'studying' | 'ready' | 'failed' | 'cannot';
  step?: string;
  error?: string;
  again?: boolean;
  drawing?: boolean;
  cost_gbp: number;
  /** Which part of the app makes its reels. */
  made: 'neon' | 'informative' | 'acted' | 'text' | 'pictures';
  /** good: it draws with parts written for this style alone. */
  copy?: 'cheap' | 'good';
  kit?: object;
  /** What the app took the uploaded reel for. */
  kind?: string;
  /** The text template that makes them, for text and pictures. */
  template_id?: string;
  /** The animation quality that comes closest to a 3D reel. */
  quality?: string;
  match?: 'close' | 'partly' | 'far';
  sees?: string;
  hears?: string;
  unsure?: string;
  cannot?: string[];
  look?: { accent?: string; back?: string; paper?: string };
  voice?: { name?: string; talks?: string; pace?: number };
  effects?: { much?: 'none' | 'few' | 'many' };
  music?: { want: 'none' | 'under' | 'leads'; mood?: string; asset_id?: string } | null;
  stills: { original: number[]; sample: number[] };
  sample: boolean;
}

export interface CopiedStylesResponse {
  styles: CopiedStyle[];
  price: { typical_gbp: number; most_gbp: number; minutes: number };
  /** The good copy. */
  good: { typical_gbp: number; from_gbp: number; most_gbp: number; minutes: number };
  ready: boolean;
  hears: boolean;
  tracks: { id: string; title: string }[];
  voices: { id: string; what: string }[];
}
