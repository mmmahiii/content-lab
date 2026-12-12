// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { Toaster } from '@/components/ui/toast';

import type { StudioApi } from '../_lib/api';
import { ORG, PAGES, reel } from '../_lib/fixtures.test-data';
import type { StudioReel } from '../_lib/types';
import { CreateHub } from './CreateHub';
import { PagesView } from './PagesView';
import { ReviewQueue } from './ReviewQueue';
import { StudioDataProvider } from './StudioData';

vi.mock('next/navigation', () => ({ usePathname: () => '/studio' }));

afterEach(cleanup);
beforeEach(() => window.localStorage.clear());

function fakeApi(
  reelsByPage: Record<string, StudioReel[] | Error>,
): StudioApi & { reelAction: ReturnType<typeof vi.fn> } {
  return {
    listOrgs: vi.fn(async () => [ORG]),
    listPages: vi.fn(async () => PAGES),
    listReels: vi.fn(async (_org: string, pageId: string) => {
      const value = reelsByPage[pageId] ?? [];
      if (value instanceof Error) throw value;
      return value;
    }),
    reelAction: vi.fn(async (_org: string, _page: string, reelId: string, action: string) => {
      const all = Object.values(reelsByPage).flatMap((v) => (Array.isArray(v) ? v : []));
      const found = all.find((r) => r.id === reelId)!;
      return action === 'approve'
        ? { ...found, approved_at: '2026-12-12T00:00:00Z' }
        : action === 'mark-posted'
          ? { ...found, status: 'posted', posted_at: '2026-12-12T00:00:00Z' }
          : { ...found, status: 'archived' };
    }),
  };
}

function wrap(api: StudioApi, ui: ReactNode) {
  return render(
    <Toaster>
      <StudioDataProvider api={api}>{ui}</StudioDataProvider>
    </Toaster>,
  );
}

describe('ReviewQueue', () => {
  it('shows reels waiting for review across pages and approves one into Ready to post', async () => {
    const waiting = reel();
    const other = reel(
      { page_id: PAGES[1]!.id },
      { hook: { overlay_text: 'Desk stretch in 30s' } },
    );
    const approved = reel(
      { approved_at: '2026-12-11T00:00:00Z' },
      { hook: { overlay_text: 'Already approved' } },
    );
    const api = fakeApi({ [PAGES[0]!.id]: [waiting, approved], [PAGES[1]!.id]: [other] });
    wrap(api, <ReviewQueue />);

    expect(await screen.findByText('Stop overcooking salmon')).toBeTruthy();
    expect(screen.getByText('Desk stretch in 30s')).toBeTruthy();
    expect(screen.queryByText('Already approved')).toBeNull();
    expect(screen.getByRole('tab', { name: /To review/ }).textContent).toContain('2');

    const card = screen.getByText('Stop overcooking salmon').closest('li')!;
    expect(card.querySelector('video')?.getAttribute('src')).toContain(
      '/quick-reel/renders/abcdef0123456789/file',
    );
    fireEvent.click(within(card).getByRole('button', { name: /Approve/ }));

    await waitFor(() => expect(screen.queryByText('Stop overcooking salmon')).toBeNull());
    expect(api.reelAction).toHaveBeenCalledWith(ORG.id, PAGES[0]!.id, waiting.id, 'approve');
    expect(screen.getByRole('tab', { name: /Ready to post/ }).textContent).toContain('2');

    fireEvent.click(screen.getByRole('tab', { name: /Ready to post/ }));
    expect(screen.getByText('Stop overcooking salmon')).toBeTruthy();
    expect(screen.getAllByRole('button', { name: /Record manual post/ })).toHaveLength(2);
  });

  it('filters by page and opens on the lane in the URL', async () => {
    const api = fakeApi({
      [PAGES[0]!.id]: [reel({ status: 'posted' })],
      [PAGES[1]!.id]: [
        reel({ page_id: PAGES[1]!.id, status: 'posted' }, { hook: { overlay_text: 'Desk post' } }),
      ],
    });
    wrap(api, <ReviewQueue initialLane="posted" />);
    expect(await screen.findByText('Desk post')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Crispy Kitchen' }));
    expect(screen.queryByText('Desk post')).toBeNull();
    expect(screen.getByText('Stop overcooking salmon')).toBeTruthy();
  });

  it('says so when the queue is empty, and names pages whose reels failed to load', async () => {
    const api = fakeApi({ [PAGES[1]!.id]: new Error('boom') });
    wrap(api, <ReviewQueue />);
    expect(await screen.findByText(/Nothing waiting/)).toBeTruthy();
    expect(screen.getByText(/Could not load reels for Desk Fit/)).toBeTruthy();
  });

  it('shows the API error when the backend is down', async () => {
    const api = fakeApi({});
    api.listOrgs = vi.fn(async () => {
      throw new Error('Could not reach the Content Lab server.');
    });
    wrap(api, <ReviewQueue />);
    expect(await screen.findByText('Could not reach the Content Lab server.')).toBeTruthy();
  });
});

describe('CreateHub and PagesView', () => {
  it('links Quick Reel and counts reels by lane', async () => {
    const api = fakeApi({ [PAGES[0]!.id]: [reel(), reel({ status: 'posted' })] });
    wrap(api, <CreateHub />);
    expect(screen.getByRole('link', { name: /Make a reel/ }).getAttribute('href')).toBe('/make');
    expect(screen.getAllByText('Coming next').length).toBeGreaterThan(0);
    const toReview = screen.getByRole('link', { name: /To review/ });
    await waitFor(() => expect(toReview.textContent).toContain('1'));
    expect(toReview.getAttribute('href')).toBe('/studio/review?lane=review');
  });

  it('lists pages with their niche and counts', async () => {
    const api = fakeApi({ [PAGES[0]!.id]: [reel(), reel()] });
    wrap(api, <PagesView />);
    expect(await screen.findByText('Crispy Kitchen')).toBeTruthy();
    expect(screen.getByText('@crispykitchen · cooking')).toBeTruthy();
    expect(screen.getByText('air fryer')).toBeTruthy();
    const card = screen.getByText('Crispy Kitchen').closest('li')!;
    await waitFor(() =>
      expect(within(card).getByText('To review').nextSibling?.textContent).toBe('2'),
    );
  });
});
