// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { BatchBuilder } from './batch-builder';

const { send, data } = vi.hoisted(() => ({
  send: vi.fn(),
  data: {
    kinds: [
      { id: 'text', label: 'Text', status: 'built', typical_gbp: 0.01, minutes_each: 1 },
      {
        id: 'animation',
        label: 'Animation',
        status: 'experimental',
        typical_gbp: 0.07,
        minutes_each: 13 as number | null,
      },
      { id: 'real', label: 'Real-life video', status: 'not built' },
    ],
    templates: [
      { id: 'quote', name: 'Quote', kind: 'text', beats: 1 },
      { id: 'quiz', name: 'Quiz', kind: 'text', beats: 3 },
      { id: 'legacy', name: 'Old cartoon', kind: 'animation' },
    ],
  },
}));

vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams('topic=Space&count=5&themes=stars'),
}));
vi.mock('@/components/ui/toast', () => ({ useToast: () => vi.fn() }));
vi.mock('@/components/npc/avatar', () => ({ NpcAvatar: () => null }));
vi.mock('@/lib/factory', () => ({
  useFactory: (path: string) => ({
    data:
      path === '/npcs'
        ? {
            npcs: [
              { id: 'npc', name: 'Nova', themes: [], pages: [{ id: 'page', handle: '@nova' }] },
            ],
          }
        : path.startsWith('/studio/styles')
          ? {
              home: { id: 'noir', name: 'lamplit film noir', look: 'One lamp.' },
              styles: [
                { id: 'comic', name: 'newsprint comic', look: 'Dots.' },
                { id: 'noir', name: 'lamplit film noir', look: 'One lamp.' },
              ],
            }
          : data,
  }),
  sendJson: send,
  pence: String,
  gbp: String,
}));

afterEach(() => {
  cleanup();
  send.mockReset();
});

function setup() {
  send.mockImplementation(async (path: string) => {
    if (path === '/studio/preview') return { videos: [], themes: [] };
    if (path === '/studio/angles') return { angles: [] };
    return {
      reel_ids: ['one'],
      angles: [],
      themes: [],
      estimate_gbp: { typical_gbp: 0.1, most_gbp: 0.5 },
    };
  });
  render(<BatchBuilder />);
}

const base = { page_id: 'page', topic: 'Space', count: 5, themes: ['stars'] };

it('previews and queues animation from the brief alone even after picking a text template', async () => {
  setup();
  expect(screen.queryByText('Formats to use')).toBeNull();
  expect(screen.queryByText(/Old cartoon/)).toBeNull();
  expect(
    (screen.getByRole('button', { name: /Real-life video/ }) as HTMLButtonElement).disabled,
  ).toBe(true);
  fireEvent.change(screen.getByLabelText('Text template'), { target: { value: 'quiz' } });
  fireEvent.click(screen.getByRole('button', { name: /Text Works/ }));
  expect(screen.queryByLabelText('Text template')).toBeNull();
  const body = { ...base, kinds: ['animation'] };
  await waitFor(() => expect(send).toHaveBeenCalledWith('/studio/preview', 'POST', body), {
    timeout: 3000,
  });
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it.each(['', 'quote'])(
  'sends only the selected text template or leaves the choice open (%s)',
  async (id) => {
    setup();
    fireEvent.click(screen.getByRole('button', { name: /Animation Experimental/ }));
    const picker = screen.getByRole('combobox') as HTMLSelectElement;
    expect(picker.selectedOptions[0].textContent).toBe('Let the system choose');
    fireEvent.change(picker, { target: { value: id } });
    const body = { ...base, kinds: ['text'], ...(id ? { template_ids: [id] } : {}) };
    await waitFor(() => expect(send).toHaveBeenCalledWith('/studio/preview', 'POST', body), {
      timeout: 3000,
    });
    fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
    expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
  },
);

it.each([false, true])('sends a suggested angle only when you pick it (%s)', async (picked) => {
  setup();
  const fallback = send.getMockImplementation()!;
  send.mockImplementation(async (path: string) =>
    path === '/studio/angles' ? { angles: ['Space at 5am'], by: 'built-in' } : fallback(path),
  );
  fireEvent.click(screen.getByRole('button', { name: /Animation Experimental/ }));
  const idea = await screen.findByRole('button', { name: 'Space at 5am' }, { timeout: 3000 });
  if (picked) fireEvent.click(idea);
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenLastCalledWith('/studio/batch', 'POST', {
    ...base,
    kinds: ['text'],
    ...(picked ? { angles: ['Space at 5am'] } : {}),
  });
});

it('keeps one text choice when making both kinds together', async () => {
  setup();
  fireEvent.change(screen.getByLabelText('Text template'), { target: { value: 'quiz' } });
  const body = { ...base, kinds: ['text', 'animation'], template_ids: ['quiz'] };
  await waitFor(() => expect(send).toHaveBeenCalledWith('/studio/preview', 'POST', body), {
    timeout: 3000,
  });
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('works out the time from the kinds in the batch', () => {
  setup(); // five videos: two animations and three text reels
  expect(screen.getByText(/a batch of 5 takes roughly 29 minutes/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: /Animation Experimental/ }));
  expect(screen.getByText(/a batch of 5 takes roughly 5 minutes/)).toBeTruthy();
});

it('gives no time for a kind that has never been timed', () => {
  const animation = data.kinds[1];
  animation.minutes_each = null;
  setup();
  expect(screen.getByText(/Each reel takes several minutes/)).toBeTruthy();
  animation.minutes_each = 13;
});

it('chooses the animation style automatically unless one is picked', async () => {
  setup();
  fireEvent.click(screen.getByRole('button', { name: /Text Works/ }));
  const picker = screen.getByRole('combobox') as HTMLSelectElement;
  expect(picker.selectedOptions[0].textContent).toContain('Automatic');
  expect(screen.getByText(/this page's usual look, lamplit film noir/)).toBeTruthy();
  fireEvent.change(picker, { target: { value: 'comic' } });
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', {
    ...base,
    kinds: ['animation'],
    style: 'comic',
  });
});

it('chooses a topic you can see, swap or edit before anything is made', async () => {
  const ideas = [
    { topic: 'a rocket made of bins', first_picture: 'bins on a launch pad', why: 'New for you.' },
    { topic: 'the last biscuit in orbit', first_picture: 'a floating biscuit', why: '' },
  ];
  setup();
  const fallback = send.getMockImplementation()!;
  send.mockImplementation(async (path: string) =>
    path === '/studio/topic' ? { ideas, by: 'ai' } : fallback(path),
  );
  const box = screen.getByLabelText("What's it about?") as HTMLInputElement;
  expect(box.value).toBe('Space');
  fireEvent.click(screen.getByRole('button', { name: 'Choose for me' }));
  await waitFor(() => expect(box.value).toBe('a rocket made of bins'));
  expect(screen.getByText('bins on a launch pad')).toBeTruthy();
  // The second idea came with the first, so it costs nothing more.
  fireEvent.click(screen.getByRole('button', { name: 'Another idea' }));
  expect(box.value).toBe('the last biscuit in orbit');
  expect(send.mock.calls.filter(([p]) => p === '/studio/topic')).toHaveLength(1);
  expect(send.mock.calls.some(([p]) => p === '/studio/batch')).toBe(false);
  fireEvent.change(box, { target: { value: 'my own idea' } });
  expect(screen.getByRole('button', { name: 'Choose for me' })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenCalledWith(
    '/studio/batch',
    'POST',
    expect.objectContaining({ topic: 'my own idea' }),
  );
});

it('keeps what you type when a suggestion arrives late', async () => {
  setup();
  const fallback = send.getMockImplementation()!;
  let arrive: (v: unknown) => void = () => {};
  send.mockImplementation((path: string) =>
    path === '/studio/topic' ? new Promise((r) => (arrive = r)) : fallback(path),
  );
  const box = screen.getByLabelText("What's it about?") as HTMLInputElement;
  fireEvent.click(screen.getByRole('button', { name: 'Choose for me' }));
  fireEvent.change(box, { target: { value: 'mine' } });
  arrive({ ideas: [{ topic: 'late', first_picture: '', why: '' }], by: 'ai' });
  await new Promise((r) => setTimeout(r, 20));
  expect(box.value).toBe('mine');
});
