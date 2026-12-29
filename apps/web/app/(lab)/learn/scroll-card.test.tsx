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
  compared: { pairs: 0, sure: [], hints: [], guessed: 0, guesses: 0 },
  recent: [],
  ...extra,
});

const view: FeedView = {
  youtube_key: true,
  gemini_key: true,
  on: true,
  comparing: false,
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

it('shows what hits do differently, how sure it is and how well it guesses', async () => {
  const compared = {
    pairs: 25,
    sure: [{ id: 'surprise', text: 'have a bigger surprise', hit: 11, of: 12 }],
    hints: [{ id: 'loops', text: 'more often loop', hit: 5, of: 6 }],
    guessed: 13,
    guesses: 20,
  };
  serve({
    ...view,
    comparing: true,
    npcs: [npc('NPC_001', 'Basil', { compared }), npc('NPC_002', 'Nova')],
  });
  render(<ScrollCard />);
  const basil = within(await screen.findByRole('region', { name: 'Basil' }));
  expect(basil.getByText(/used in scripts: it was the hit 11 of 12 times/)).toBeTruthy();
  expect(basil.getByText(/not used yet: it was the hit 5 of 6 times/)).toBeTruthy();
  expect(basil.getByText(/right 65% of 20 times/)).toBeTruthy();
  const nova = within(screen.getByRole('region', { name: 'Nova' }));
  expect(nova.getByText(/No pairs compared yet/)).toBeTruthy();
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

it('compares hits only once the owner turns it on, and says what it risks', async () => {
  serve(view);
  render(<ScrollCard />);
  const turnOn = await screen.findByRole('button', { name: 'Turn on comparing' });
  expect(screen.getByText(/close the Google account/)).toBeTruthy();
  expect(screen.queryByText(/No pairs compared yet/)).toBeNull();
  fireEvent.click(turnOn);
  await screen.findByRole('button', { name: 'Turn off comparing' });
  expect(screen.getAllByText(/No pairs compared yet/)).toHaveLength(2);
});

it('can be turned off', async () => {
  serve(view);
  render(<ScrollCard />);
  fireEvent.click(await screen.findByRole('button', { name: 'Turn off automatic scrolling' }));
  await waitFor(() => screen.getByRole('button', { name: 'Turn on automatic scrolling' }));
});

const catchUp = {
  next: 'first' as const,
  started: false,
  waiting: false,
  error: null,
  spent_gbp: 0,
  limits_gbp: { first: 0.06, rest: 0.45 },
  first_pairs: 5,
  pairs: 40,
  result: null,
};

it('starts the catch-up only from a button that shows its price limit', async () => {
  const fetch = serve({ ...view, comparing: true, catch_up: catchUp });
  render(<ScrollCard />);
  fireEvent.click(await screen.findByRole('button', { name: /Start the small test, up to 6/ }));
  await waitFor(() =>
    expect(fetch.mock.calls.some(([, o]) => o?.body === '{"stage":"first"}')).toBe(true),
  );
});

it('says at the end whether it beats luck, and never before', async () => {
  const result = { pairs: 15, right: 7, tried: 9, better: true, apart: 0.4 };
  serve({ ...view, comparing: true, catch_up: { ...catchUp, next: 'rest', result } });
  const { unmount } = render(<ScrollCard />);
  await screen.findByRole('button', { name: /Start the rest, up to 45/ });
  expect(screen.getByText(/too early to say/)).toBeTruthy();
  expect(screen.queryByText(/better than luck/)).toBeNull();
  unmount();
  const last = { pairs: 120, right: 54, tried: 105, better: false, apart: 0.4 };
  serve({ ...view, comparing: true, catch_up: { ...catchUp, next: null, result: last } });
  render(<ScrollCard />);
  expect(await screen.findByText(/Not shown to be better than luck/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: /up to/ })).toBeNull();
});

it('waits for tomorrow without a button when today’s searches are used', async () => {
  const error = 'It carries on by itself tomorrow.';
  serve({
    ...view,
    comparing: true,
    catch_up: { ...catchUp, next: 'rest', started: true, waiting: true, error },
  });
  render(<ScrollCard />);
  expect(await screen.findByText(error)).toBeTruthy();
  expect(screen.queryByRole('button', { name: /up to/ })).toBeNull();
});

it('shows ideas it made up, which held up, and what it noticed', async () => {
  const idea = { about: 'pauses', hits: 'wait longer before the joke', hit: 9, of: 10 };
  serve({
    ...view,
    comparing: true,
    npcs: [
      npc('NPC_001', 'Basil', {
        watched: 1,
        own_questions: {
          asking: [
            { ...idea, id: 'own1', held_up: true },
            {
              id: 'own2',
              about: 'sound',
              hits: 'cut the sound more',
              hit: 0,
              of: 0,
              held_up: false,
            },
          ],
          dropped: ['use more red'],
        },
        recent: [
          {
            id: 'a',
            link: null,
            at: '2026-12-27T10:00:00Z',
            topic: 'pans',
            outside: false,
            first_frame: 'smoke',
            lesson: 'start late',
            notices: [{ about: 'a silence', what: 'nobody speaks', effect: 'you lean in' }],
          },
        ],
      }),
    ],
  });
  render(<ScrollCard />);
  expect(
    await screen.findByText(/Held up so far, used in reels: true for 9 of the 10/),
  ).toBeTruthy();
  expect(screen.getByText('Still testing, not used yet.')).toBeTruthy();
  expect(screen.getByText(/Hits use more red/)).toBeTruthy();
  expect(screen.getByText(/Noticed about a silence: nobody speaks/)).toBeTruthy();
});

const fullTest = {
  pairs: 123,
  started: false,
  finished: false,
  step: 0,
  error: null,
  spent_gbp: 0,
  limit_gbp: 0.85,
  result: null,
};

it('starts the full test only from a button that shows its price limit', async () => {
  const fetch = serve({ ...view, comparing: true, full_test: fullTest });
  render(<ScrollCard />);
  fireEvent.click(await screen.findByRole('button', { name: /Start the full test, up to 85/ }));
  await waitFor(() =>
    expect(fetch.mock.calls.some(([url]) => String(url).includes('/feed/full-test'))).toBe(true),
  );
});

it('shows how far the full test is, then one plain answer', async () => {
  const going = { ...fullTest, started: true, step: 3 };
  const scrolling = { npc_id: '', done: 40, total: 246 };
  serve({ ...view, comparing: true, scrolling, full_test: going });
  const { unmount } = render(<ScrollCard />);
  expect(await screen.findByText(/Step 3 of 3.*40 of 246/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: /full test/ })).toBeNull();
  unmount();
  const npcs = [{ id: 'NPC_001', name: 'Basil', right: 25, tried: 42 }];
  const result = { right: 80, tried: 123, channels: 72, luck: 0.002, better: true, npcs };
  serve({ ...view, comparing: true, full_test: { ...going, finished: true, result } });
  render(<ScrollCard />);
  expect(await screen.findByText(/Passed: its own ideas pick hits better than luck/)).toBeTruthy();
  expect(screen.getByText(/80 of 123 times \(65%\).*less than 1 time in 100/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: /full test/ })).toBeNull();
});

const standouts = {
  started: false,
  finished: false,
  step: 0,
  error: null,
  spent_gbp: 0,
  limit_gbp: 0.4,
  result: null,
  npcs: [],
};

it('learns from standouts only after a button that shows its price limit', async () => {
  const fetch = serve({ ...view, comparing: true, standouts });
  render(<ScrollCard />);
  fireEvent.click(await screen.findByRole('button', { name: /Start, up to 40/ }));
  await waitFor(() =>
    expect(fetch.mock.calls.some(([url]) => String(url).includes('/feed/standouts'))).toBe(true),
  );
});

it('shows whether standout ideas carry over, and what each NPC learned', async () => {
  const result = {
    standouts: 200,
    ordinary: 600,
    standouts_using: 0.4,
    ordinary_using: 0.2,
    channels: 40,
    luck: 0.02,
    better: true,
  };
  const idea = {
    idea: 'Two sides race.',
    format: 'Split screen.',
    own_version: 'soup v stew',
    pages: 4,
  };
  const done = {
    ...standouts,
    started: true,
    finished: true,
    npcs: [{ id: 'NPC_001', name: 'Basil', ideas: [idea] }],
  };
  serve({ ...view, comparing: true, standouts: { ...done, result } });
  const { unmount } = render(<ScrollCard />);
  expect(await screen.findByText(/40% of 200 standouts used one, and 20% of 600/)).toBeTruthy();
  expect(screen.getByText('Basil learned 1 idea')).toBeTruthy();
  expect(screen.getByText(/Two sides race/)).toBeTruthy();
  unmount();
  serve({ ...view, comparing: true, standouts: { ...done, result: { ...result, better: false } } });
  render(<ScrollCard />);
  expect(await screen.findByText(/aren’t shown to carry over/)).toBeTruthy();
  expect(screen.getByText(/only get the ones seen on 3 or more pages/)).toBeTruthy();
});
