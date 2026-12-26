// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { ScrollCard, type FeedView, type ScrollingNpc } from './scroll-card';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const npc = (id: string, name: string, extra: Partial<ScrollingNpc> = {}): ScrollingNpc => ({
  id,
  name,
  look: {} as ScrollingNpc['look'],
  pages: [{ handle: `@${name.toLowerCase()}`, about: '' }],
  looks_for: [],
  last_at: null,
  searched: [],
  error: null,
  done_today: false,
  spent_today_gbp: 0,
  share_gbp: 0.01,
  watched: 0,
  skipped: 0,
  lessons: [],
  lessons_from: 0,
  needed: 5,
  recent: [],
  ...extra,
});

const view: FeedView = {
  youtube_key: true,
  gemini_key: true,
  on: true,
  paused: false,
  spent_today_gbp: 0.004,
  daily_limit_gbp: 0.03,
  scrolling: null,
  npcs: [
    npc('NPC_001', 'Basil', {
      watched: 7,
      lessons_from: 7,
      lessons: [
        {
          lesson: 'Start mid-trouble.',
          next_reels: 'Open on the burnt pan.',
          example: 'Smoke first.',
          seen_in: 2,
          platforms: ['youtube'],
        },
      ],
    }),
    npc('NPC_002', 'Nova', { watched: 3, needed: 2 }),
  ],
};

function serve(start: FeedView) {
  let current = start;
  const fetch = vi.fn(async (url: string, options?: RequestInit) => {
    const body = options?.body ? JSON.parse(String(options.body)) : {};
    if (options?.method === 'PUT') current = { ...current, ...body };
    if (options?.method === 'POST')
      current = { ...current, scrolling: { npc_id: body.npc_id, done: 1, total: 6 } };
    return Response.json(current);
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

it('asks for a key first', async () => {
  serve({ ...view, youtube_key: false });
  render(<ScrollCard />);
  await screen.findByText('YouTube key in Settings');
  expect(screen.queryByRole('button', { name: /scroll now/ })).toBeNull();
});

it('shows what each NPC learned and what changes in its reels', async () => {
  serve(view);
  render(<ScrollCard />);
  const basil = within(await screen.findByRole('region', { name: 'Basil' }));
  expect(basil.getByText('Start mid-trouble.')).toBeTruthy();
  expect(basil.getByText('Open on the burnt pan.')).toBeTruthy();
  expect(basil.getByText(/Early sign, seen in 2 of 7 videos on YouTube/)).toBeTruthy();
  const nova = within(screen.getByRole('region', { name: 'Nova' }));
  expect(nova.queryByText('Start mid-trouble.')).toBeNull();
  expect(nova.getByText(/2 more useful videos and Nova can look/)).toBeTruthy();
});

it('sends one NPC to scroll and shows how far it is', async () => {
  const fetch = serve(view);
  render(<ScrollCard />);
  fireEvent.click(await screen.findByRole('button', { name: 'Nova, scroll now' }));
  await screen.findByText(/watching video 2 of 6/);
  expect(fetch.mock.calls.some(([, o]) => o?.body === '{"npc_id":"NPC_002"}')).toBe(true);
  expect(screen.getByRole('button', { name: 'Basil, scroll now' })).toHaveProperty(
    'disabled',
    true,
  );
});

it('can be turned off', async () => {
  serve(view);
  render(<ScrollCard />);
  fireEvent.click(await screen.findByRole('button', { name: 'Turn off automatic scrolling' }));
  await waitFor(() => screen.getByRole('button', { name: 'Turn on automatic scrolling' }));
});
