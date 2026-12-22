// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { BatchBuilder } from './batch-builder';

const { send, data } = vi.hoisted(() => ({
  send: vi.fn(),
  data: {
    kinds: [
      { id: 'text', label: 'Text', status: 'built', typical_gbp: 0.01 },
      { id: 'animation', label: 'Animation', status: 'experimental', typical_gbp: 0.07 },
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
