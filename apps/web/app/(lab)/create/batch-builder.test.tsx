// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { BatchBuilder } from './batch-builder';

const { send, data } = vi.hoisted(() => ({
  send: vi.fn(),
  data: {
    from: '',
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
    qualities: [
      { id: 'standard', name: 'Standard', minutes_each: 13 as number | null, extra_minutes: 0 },
      { id: '3d', name: '3D look', minutes_each: 15, extra_minutes: 2 },
      { id: 'filmed', name: 'AI-filmed 3D', minutes_each: 18, extra_minutes: 5 },
      { id: 'modelled', name: 'Best 3D', minutes_each: 113, extra_minutes: 100 },
    ].map((q) => ({
      ...q,
      look: '',
      typical_gbp: q.id === 'filmed' ? 1.17 : 0.07,
      extra_gbp: q.id === 'filmed' ? 1.1 : 0,
      most_extra_gbp: q.id === 'filmed' ? 2 : 0,
      status: 'built',
    })),
    tellings: { clips: { typical_gbp: 0.085, minutes_each: 4 as number | null, ready: true } },
    templates: [
      { id: 'quote', name: 'Quote', kind: 'text', beats: 1 },
      { id: 'quiz', name: 'Quiz', kind: 'text', beats: 3 },
      { id: 'legacy', name: 'Old cartoon', kind: 'animation' },
    ],
  },
}));

vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(`topic=Space&count=5&themes=stars${data.from}`),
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
          : path === '/copied-styles'
            ? {
                styles: [
                  {
                    id: 'copy-1',
                    name: 'Loud poster',
                    status: 'ready',
                    made: 'neon',
                    sees: 'Big.',
                  },
                  {
                    id: 'copy-3',
                    name: 'Toy town',
                    status: 'ready',
                    made: 'informative',
                    quality: '3d',
                  },
                  {
                    id: 'copy-4',
                    name: 'Family chat',
                    status: 'ready',
                    made: 'text',
                    template_id: 'tpl-4',
                  },
                  { id: 'copy-2', name: 'Half done', status: 'studying', made: 'neon' },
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
  data.from = '';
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
  const [animation, standard] = [data.kinds[1], data.qualities[0]];
  animation.minutes_each = standard.minutes_each = null;
  setup();
  expect(screen.getByText(/Each reel takes several minutes/)).toBeTruthy();
  animation.minutes_each = standard.minutes_each = 13;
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

it('shows what each animation quality costs and sends only the level you pick', async () => {
  setup();
  const level = (name: string) => screen.getByRole('radio', { name }) as HTMLInputElement;
  expect(level('Standard').checked).toBe(true);
  expect(screen.getByText('About 1.17 a reel')).toBeTruthy();
  expect(screen.getByText('Animation quality: Standard')).toBeTruthy();
  fireEvent.click(level('3D look'));
  expect(screen.getByText('Animation quality: 3D look')).toBeTruthy();
  expect(screen.getByText('no extra cost')).toBeTruthy();
  // Two animations at 15 minutes and three text reels at 1.
  expect(screen.getByText(/a batch of 5 takes roughly 33 minutes/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['text', 'animation'], quality: '3d' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
  await new Promise((r) => setTimeout(r, 0));
});

it('puts the price of filming on the button before anything is made', () => {
  setup();
  fireEvent.click(screen.getByRole('radio', { name: 'AI-filmed 3D' }));
  // Two of the five are animations, so two are filmed.
  expect(screen.getByText(/plus up to 2 of filming for each animation/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: /^Make 5 videos for about 2\.\d+$/ }));
  const body = { ...base, kinds: ['text', 'animation'], quality: 'filmed' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('says how long real 3D takes and that it costs nothing more', () => {
  setup();
  fireEvent.click(screen.getByRole('radio', { name: 'Best 3D' }));
  expect(screen.getByText('no extra cost')).toBeTruthy();
  expect(screen.getByText(/a batch of 5 takes roughly 4 hours/)).toBeTruthy();
  expect(screen.getByAltText('The same scene drawn at Best 3D')).toBeTruthy();
});

it('has a narrator explain it unless you pick characters who act it out', () => {
  setup();
  const way = (name: string) => screen.getByRole('radio', { name }) as HTMLInputElement;
  expect(way('Informative').checked).toBe(true);
  fireEvent.click(way('Characters talking'));
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['text', 'animation'], telling: 'acted' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('has glowing lines as a third way, with its own look instead of a style or quality', () => {
  setup();
  fireEvent.click(screen.getByRole('radio', { name: '3D look' }));
  fireEvent.click(screen.getByRole('radio', { name: 'Glowing lines' }));
  expect(screen.queryByRole('radio', { name: '3D look' })).toBeNull();
  expect(screen.queryByText('Animation style')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['text', 'animation'], telling: 'neon' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('has real clips as a way of its own, with its own price and time', () => {
  setup();
  fireEvent.click(screen.getByRole('radio', { name: 'Real clips' }));
  expect(screen.queryByRole('radio', { name: '3D look' })).toBeNull();
  expect(screen.getByText('0.085')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['text', 'animation'], telling: 'clips' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('says what real clips needs before anything can be made', () => {
  data.tellings.clips.ready = false;
  setup();
  fireEvent.click(screen.getByRole('radio', { name: 'Real clips' }));
  expect(screen.getByRole('link', { name: 'Add it in Settings' })).toBeTruthy();
  const make = screen.getByRole('button', { name: 'Make 5 videos' }) as HTMLButtonElement;
  expect(make.disabled).toBe(true);
  data.tellings.clips.ready = true;
});

it('offers finished styles from uploaded reels as a way to tell it', () => {
  setup();
  expect(screen.queryByRole('radio', { name: 'Half done' })).toBeNull();
  fireEvent.click(screen.getByRole('radio', { name: 'Loud poster' }));
  expect(screen.queryByText('Animation style')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['text', 'animation'], reel_style: 'copy-1' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('starts a 3D style at its own quality, and sends another one you pick', () => {
  data.from = '&style=copy-3';
  setup();
  expect((screen.getByRole('radio', { name: '3D look' }) as HTMLInputElement).checked).toBe(true);
  fireEvent.click(screen.getByRole('radio', { name: 'Standard' }));
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['animation'], reel_style: 'copy-3', quality: 'standard' };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('makes a text style with its own template, never as an animation', () => {
  data.from = '&template=tpl-4';
  setup();
  expect(screen.queryByRole('radio', { name: 'Family chat' })).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  const body = { ...base, kinds: ['text'], template_ids: ['tpl-4'] };
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', body);
});

it('sends no animation quality for text reels', () => {
  setup();
  fireEvent.click(screen.getByRole('radio', { name: '3D look' }));
  fireEvent.click(screen.getByRole('button', { name: /Animation Experimental/ }));
  expect(screen.queryByRole('radio')).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenCalledWith('/studio/batch', 'POST', { ...base, kinds: ['text'] });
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

it('takes a long brief whole and counts near the end', () => {
  setup();
  const box = screen.getByLabelText("What's it about?") as HTMLTextAreaElement;
  expect(box.maxLength).toBe(1000);
  expect(screen.queryByText(/of 1000 characters/)).toBeNull();
  const brief = 'a'.repeat(900);
  fireEvent.change(box, { target: { value: brief } });
  expect(screen.getByText('900 of 1000 characters')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Make 5 videos' }));
  expect(send).toHaveBeenCalledWith(
    '/studio/batch',
    'POST',
    expect.objectContaining({ topic: brief }),
  );
});
