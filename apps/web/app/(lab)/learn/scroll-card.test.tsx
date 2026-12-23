// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { ScrollCard, type FeedView } from './scroll-card';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const view: FeedView = {
  youtube_key: true,
  gemini_key: true,
  on: true,
  paused: false,
  last_at: null,
  topics: ['bees', 'trains'],
  error: null,
  spent_today_gbp: 0.004,
  daily_limit_gbp: 0.03,
  watched_total: 5,
  lessons: [{ lesson: 'Start mid-trouble.', example: 'Smoke first.', seen_in: 4 }],
  lessons_from: 9,
  recent: [],
};

it('asks for a key first, then shows lessons and can be turned off', async () => {
  let current = { ...view, youtube_key: false };
  const fetch = vi.fn(async (_: string, options?: RequestInit) => {
    if (options?.method === 'PUT') current = { ...current, ...JSON.parse(String(options.body)) };
    return Response.json(current);
  });
  vi.stubGlobal('fetch', fetch);
  const { unmount } = render(<ScrollCard />);
  await screen.findByText('YouTube key in Settings');
  expect(screen.queryByRole('button', { name: 'Scroll now' })).toBeNull();
  unmount();
  current = { ...view };
  render(<ScrollCard />);
  await screen.findByText(/Start mid-trouble/);
  expect(screen.getByText(/0.4p of 3p used today/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Turn off' }));
  await waitFor(() => screen.getByRole('button', { name: 'Turn on' }));
});
