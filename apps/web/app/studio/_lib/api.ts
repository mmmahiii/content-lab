import { ApiError } from '../../make/_lib/api';

import type { Org, Page, ReelAction, StudioReel } from './types';

export { ApiError };

type Fetch = typeof fetch;

async function request<T>(fetcher: Fetch, url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetcher(url, {
      ...init,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...init?.headers },
    });
  } catch {
    throw new ApiError(0, 'Could not reach the Content Lab server.');
  }
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    throw new ApiError(
      response.status,
      typeof detail === 'string' ? detail : `Request failed (${response.status})`,
    );
  }
  return body as T;
}

/** Browser client for the Studio's Next.js proxy routes. */
export function createStudioApi(fetcher: Fetch = (...args) => fetch(...args)) {
  const page = (orgId: string, pageId: string) => `/api/orgs/${orgId}/pages/${pageId}`;
  return {
    listOrgs: () => request<Org[]>(fetcher, '/api/orgs'),
    listPages: (orgId: string) => request<Page[]>(fetcher, `/api/orgs/${orgId}/pages`),
    listReels: (orgId: string, pageId: string) =>
      request<StudioReel[]>(fetcher, `${page(orgId, pageId)}/reels`),
    reelAction: (orgId: string, pageId: string, reelId: string, action: ReelAction) =>
      request<StudioReel>(fetcher, `${page(orgId, pageId)}/reels/${reelId}/${action}`, {
        method: 'POST',
        body: '{}',
      }),
  };
}

export type StudioApi = ReturnType<typeof createStudioApi>;
