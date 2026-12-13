import type { ReelTimeline } from '@content-lab/reel-templates';

import type {
  BranchGenerationResult,
  BranchSet,
  ComposedReel,
  HookCandidate,
  HookGenerationResult,
  RenderJobView,
  Selection,
} from './types';

/** Target reel length handed to branches / compose (the energy choice stretches it). */
export const REEL_SECONDS = 15;

/** A stored FFmpeg export: its QA report plus where to fetch the MP4. */
export interface ExportResult {
  export_id: string;
  status: 'pass' | 'warn' | 'fail';
  video_url: string;
  duration_seconds: number;
  checks: Array<{ gate_name: string; verdict: string }>;
  timings?: Record<string, number>;
}

/** Voice + music for a composed reel (`src` is null when neither TTS nor music is enabled). */
export interface SoundtrackResult {
  soundtrack_id: string;
  src: string | null;
  duration_seconds: number;
  voiceover: { provider: string; mock: boolean } | null;
  music: { provider: string; mood: string } | null;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

type Fetch = typeof fetch;

function detailOf(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const detail = (body as { detail?: unknown; message?: unknown }).detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail) && detail[0] && typeof detail[0] === 'object') {
      const msg = (detail[0] as { msg?: unknown }).msg;
      if (typeof msg === 'string') return msg;
    }
    const message = (body as { message?: unknown }).message;
    if (typeof message === 'string') return message;
  }
  return `Request failed (${status})`;
}

async function request<T>(fetcher: Fetch, url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetcher(url, {
      ...init,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...init?.headers },
    });
  } catch {
    throw new ApiError(0, 'Could not reach the Quick Reel app.');
  }
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) throw new ApiError(response.status, detailOf(body, response.status));
  return body as T;
}

const post = <T>(fetcher: Fetch, url: string, body: unknown) =>
  request<T>(fetcher, url, { method: 'POST', body: JSON.stringify(body) });

/** Where the Next.js app forwards Quick Reel calls (to the local Quick Reel service). */
export const ENGINE = '/api/quick-reel/engine';

/** Browser client for the Next.js proxy routes (`/api/quick-reel/...`). */
export function createApi(fetcher: Fetch = (...args) => fetch(...args)) {
  return {
    hooks: (body: { topic: string; asset_labels: string[]; count?: number }) =>
      post<HookGenerationResult>(fetcher, `${ENGINE}/hooks`, { count: 3, ...body }),
    branches: (body: { hook: HookCandidate; topic: string; asset_labels: string[] }) =>
      post<BranchGenerationResult>(fetcher, `${ENGINE}/branches`, {
        duration_seconds: REEL_SECONDS,
        ...body,
      }),
    compose: (body: { hook: HookCandidate; branches: BranchSet; selection: Selection }) =>
      post<ComposedReel>(fetcher, `${ENGINE}/compose`, {
        duration_seconds: REEL_SECONDS,
        ...body,
      }),
    soundtrack: async (body: {
      hook: HookCandidate;
      branches: BranchSet;
      selection: Selection;
    }): Promise<SoundtrackResult> => {
      const result = await post<Omit<SoundtrackResult, 'src'> & { has_audio: boolean }>(
        fetcher,
        `${ENGINE}/soundtrack`,
        { duration_seconds: REEL_SECONDS, ...body },
      );
      const src = result.has_audio ? `${ENGINE}/soundtracks/${result.soundtrack_id}/file` : null;
      return { ...result, src };
    },
    exportReel: async (body: {
      hook: HookCandidate;
      branches: BranchSet;
      selection: Selection;
    }): Promise<ExportResult> => {
      const result = await post<Omit<ExportResult, 'video_url'>>(fetcher, `${ENGINE}/exports`, {
        duration_seconds: REEL_SECONDS,
        ...body,
      });
      return { ...result, video_url: `${ENGINE}/exports/${result.export_id}/file` };
    },
    startRender: (timeline: ReelTimeline, replaces?: string | null) =>
      post<RenderJobView>(fetcher, '/api/quick-reel/renders', { timeline, replaces: replaces ?? null }),
    getRender: (renderId: string) =>
      request<RenderJobView>(fetcher, `/api/quick-reel/renders/${renderId}`),
  };
}

export type QuickReelApi = ReturnType<typeof createApi>;
