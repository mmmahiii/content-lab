'use client';

/** Types for the NPCs, the batch builder (Create) and the Ears. */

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
  templates: { id: string; name: string }[];
  angles: string[];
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
}

export interface NpcReel {
  id: string;
  page_id: string;
  template_id: string;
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
}

export interface StudioTemplate {
  id: string;
  name: string;
  summary: string;
  kind: CreationKind;
  niche: string;
  fits: boolean;
  look: string;
  beats: number;
  seconds: [number, number];
  example: string;
}

export interface KindsResponse {
  kinds: KindInfo[];
  templates: StudioTemplate[];
  page_kind: CreationKind | null;
  spend: { spent_gbp: number; cap_gbp: number; paused: boolean; reel_cap_gbp: number };
  reel_cap_gbp: number;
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
  animation: { tint: 'from-violet-400/25 to-violet-400/0', ring: 'border-violet-300/50', emoji: '✦' },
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
