'use client';

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

import { createStudioApi, type StudioApi } from '../_lib/api';
import type { Org, Page, StudioReel } from '../_lib/types';

const ORG_KEY = 'content-lab.studio.org';

type Load<T> =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: T };

export interface StudioData {
  api: StudioApi;
  orgs: Load<Org[]>;
  orgId: string | null;
  selectOrg: (orgId: string) => void;
  pages: Load<Page[]>;
  /** Every page's reels, keyed by page id. A page whose list failed carries its error. */
  reels: Load<Record<string, StudioReel[] | { error: string }>>;
  refresh: () => void;
  /** Swap one reel in place after a review action, without refetching everything. */
  replaceReel: (reel: StudioReel) => void;
}

const StudioContext = createContext<StudioData | null>(null);

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function StudioDataProvider({
  children,
  api: injected,
}: {
  children: ReactNode;
  api?: StudioApi;
}) {
  const api = useMemo(() => injected ?? createStudioApi(), [injected]);
  const [orgs, setOrgs] = useState<Load<Org[]>>({ status: 'loading' });
  const [orgId, setOrgId] = useState<string | null>(null);
  const [pages, setPages] = useState<Load<Page[]>>({ status: 'loading' });
  const [reels, setReels] = useState<StudioData['reels']>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    setOrgs({ status: 'loading' });
    api
      .listOrgs()
      .then((list) => {
        if (!live) return;
        setOrgs({ status: 'ready', data: list });
        const saved = typeof window === 'undefined' ? null : window.localStorage.getItem(ORG_KEY);
        setOrgId((current) => {
          const keep = [current, saved].find((id) => id && list.some((org) => org.id === id));
          return keep ?? list[0]?.id ?? null;
        });
      })
      .catch((e) => live && setOrgs({ status: 'error', message: message(e) }));
    return () => {
      live = false;
    };
  }, [api, attempt]);

  useEffect(() => {
    if (!orgId) return;
    let live = true;
    setPages({ status: 'loading' });
    setReels({ status: 'loading' });
    (async () => {
      const pageList = await api.listPages(orgId);
      if (!live) return;
      setPages({ status: 'ready', data: pageList });
      const entries = await Promise.all(
        pageList.map(async (page) => {
          try {
            return [page.id, await api.listReels(orgId, page.id)] as const;
          } catch (e) {
            return [page.id, { error: message(e) }] as const;
          }
        }),
      );
      if (live) setReels({ status: 'ready', data: Object.fromEntries(entries) });
    })().catch((e) => {
      if (!live) return;
      setPages({ status: 'error', message: message(e) });
      setReels({ status: 'error', message: message(e) });
    });
    return () => {
      live = false;
    };
  }, [api, orgId, attempt]);

  const selectOrg = useCallback((id: string) => {
    window.localStorage.setItem(ORG_KEY, id);
    setOrgId(id);
  }, []);

  const replaceReel = useCallback((reel: StudioReel) => {
    setReels((current) => {
      if (current.status !== 'ready') return current;
      const list = current.data[reel.page_id];
      if (!Array.isArray(list)) return current;
      return {
        status: 'ready',
        data: { ...current.data, [reel.page_id]: list.map((r) => (r.id === reel.id ? reel : r)) },
      };
    });
  }, []);

  const value = useMemo<StudioData>(
    () => ({
      api,
      orgs,
      orgId,
      selectOrg,
      pages,
      reels,
      refresh: () => setAttempt((n) => n + 1),
      replaceReel,
    }),
    [api, orgs, orgId, selectOrg, pages, reels, replaceReel],
  );

  return <StudioContext.Provider value={value}>{children}</StudioContext.Provider>;
}

export function useStudio(): StudioData {
  const value = useContext(StudioContext);
  if (!value) throw new Error('useStudio must be used inside <StudioDataProvider>');
  return value;
}

/** All loaded reels, flattened, plus the pages whose reel list failed. */
export function useAllReels(): {
  reels: StudioReel[];
  failedPages: string[];
  loading: boolean;
  error: string | null;
} {
  const { reels } = useStudio();
  return useMemo(() => {
    if (reels.status === 'loading')
      return { reels: [], failedPages: [], loading: true, error: null };
    if (reels.status === 'error')
      return { reels: [], failedPages: [], loading: false, error: reels.message };
    const all: StudioReel[] = [];
    const failedPages: string[] = [];
    for (const [pageId, list] of Object.entries(reels.data)) {
      if (Array.isArray(list)) all.push(...list);
      else failedPages.push(pageId);
    }
    return { reels: all, failedPages, loading: false, error: null };
  }, [reels]);
}
