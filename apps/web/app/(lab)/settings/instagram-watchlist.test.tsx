// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { InstagramWatchlist } from './instagram-watchlist';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('adds a page, shows missing views and lets the owner stop watching', async () => {
  const page = {
    handle: 'pan',
    niche: 'cooking',
    checked_at: '2026-10-03T12:00:00Z',
    reels: [
      {
        media_id: '1',
        caption: 'Crispy rice',
        likes: 32,
        comments: 0,
        views: null,
        score: 2.5,
        learned: 1,
      },
    ],
  };
  let watching = false;
  const fetch = vi.fn(async (path: string, options: RequestInit) => {
    if (options.method === 'POST' && path.endsWith('/pages')) watching = true;
    if (options.method === 'DELETE') watching = false;
    if (path.endsWith('/reading/login'))
      return Response.json({ ready: true, connected: true, warning: false, expires_at: null });
    return Response.json({
      account_id: '1234',
      token_set: true,
      paused: false,
      pages: watching ? [page] : [],
    });
  });
  vi.stubGlobal('fetch', fetch);
  render(<InstagramWatchlist />);
  await screen.findByText(/Reading other pages is connected/);
  fireEvent.change(screen.getByLabelText('Page to watch'), { target: { value: '@pan' } });
  fireEvent.change(screen.getByLabelText('Topic for learning'), { target: { value: 'cooking' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add page' }));
  await screen.findByText('Crispy rice');
  expect(screen.getByText(/0 comments · — views · 2.5× usual/)).toBeTruthy();
  expect(fetch).toHaveBeenCalledWith(
    '/api/factory/eyes/watchlist/pages',
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ handle: '@pan', niche: 'cooking' }),
    }),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
  await waitFor(() => expect(screen.queryByText('Crispy rice')).toBeNull());
});
