// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import type { RoutineView } from '@/lib/routine';

import { RoutineScreen } from './routine-view';

const { send, view, npcs } = vi.hoisted(() => {
  const post = (id: string, topic: string, day: string, more = {}) => ({
    id,
    topic,
    day,
    first_picture: 'a pan',
    why: '',
    this_time: '',
    storyline_id: null,
    storyline: null,
    kind: 'animation',
    template_id: null,
    template: '',
    only_on: null,
    made_by: 'page',
    yours: false,
    reel_id: null,
    ...more,
  });
  return {
    send: vi.fn(),
    npcs: { npcs: [{ id: 'N', name: 'Basil', look: {}, pages: [{ id: 'P', handle: '@food' }] }] },
    view: {
      page: { id: 'P', handle: '@food', status: 'active' },
      settings: { mode: 'off', per_day: 2, kinds: ['animation'] },
      kinds_allowed: ['text', 'animation'],
      templates: [{ id: 'T1', name: 'Quiz' }],
      today: '2026-12-23',
      posts: [
        post('A', 'gran weighs the rice', '2026-12-23', {
          storyline_id: 'S',
          storyline: 'Gran v the cooker',
          this_time: 'teacups',
        }),
        post('B', 'my soup idea', '2026-12-24', { yours: true }),
      ],
      missed: [],
      open_slots: 3,
      made: [],
      storylines: [
        {
          id: 'S',
          name: 'Gran v the cooker',
          premise: 'She will not trust it.',
          who: 'Gran, green cardigan',
          direction: '',
          status: 'active',
          made_by: 'page',
          yours: false,
          planned: 1,
          so_far: [],
        },
      ],
      note: '',
      planning: false,
      paused: false,
      can_think: true,
      cost: { plan_gbp: 0.03, day_typical_gbp: 0.08, day_most_gbp: 0.2 },
    } as unknown as RoutineView,
  };
});

vi.mock('next/navigation', () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ replace: vi.fn() }),
}));
vi.mock('@/components/ui/toast', () => ({ useToast: () => vi.fn() }));
vi.mock('@/components/npc/avatar', () => ({ NpcAvatar: () => null }));
vi.mock('@/lib/factory', async (original) => ({
  ...(await original<object>()),
  sendJson: send,
  useFactory: (path: string) => ({
    data: path === '/npcs' ? npcs : view,
    error: null,
    loading: false,
    reload: vi.fn(),
  }),
}));

beforeEach(() => send.mockResolvedValue(view));
afterEach(() => {
  cleanup();
  send.mockReset();
});

it('is off, and asks with the cost before making videos by itself', async () => {
  render(<RoutineScreen />);
  expect(screen.getByRole('radio', { name: /^Off/ }).getAttribute('aria-checked')).toBe('true');
  fireEvent.click(screen.getByRole('radio', { name: /^Plan and make/ }));
  const dialog = screen.getByRole('dialog');
  expect(dialog.textContent).toContain('never more than 20p');
  expect(send).not.toHaveBeenCalled();
  fireEvent.click(within(dialog).getByRole('button', { name: 'Turn it on' }));
  await waitFor(() => expect(send).toHaveBeenCalledWith('/routine/P', 'PUT', { mode: 'make' }));
});

it('replans only after saying how many posts it replaces', async () => {
  render(<RoutineScreen />);
  fireEvent.click(screen.getByRole('button', { name: 'Plan again' }));
  const dialog = screen.getByRole('dialog');
  expect(dialog.textContent).toContain('the 1 post you');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Plan again' }));
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith('/routine/P/plan', 'POST', { replace: true }),
  );
});

it('changes a post and can take it out of its storyline', async () => {
  render(<RoutineScreen />);
  fireEvent.click(screen.getAllByRole('button', { name: 'Change' })[0]);
  const dialog = screen.getByRole('dialog');
  fireEvent.change(within(dialog).getByLabelText("What's it about?"), {
    target: { value: 'gran hides the cooker' },
  });
  fireEvent.change(within(dialog).getByLabelText('Storyline'), { target: { value: '' } });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith('/routine/posts/A', 'PATCH', {
      topic: 'gran hides the cooker',
      first_picture: 'a pan',
      storyline_id: null,
      this_time: '',
      kind: 'animation',
      template_id: null,
      only_on: null,
    }),
  );
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
});

it('makes, moves, removes and rests by hand', async () => {
  render(<RoutineScreen />);
  const press = async (name: string | RegExp, path: string, method: string, body: object) => {
    const button = screen.getAllByRole('button', { name })[0] as HTMLButtonElement;
    await waitFor(() => expect(button.disabled).toBe(false));
    fireEvent.click(button);
    await waitFor(() => expect(send).toHaveBeenCalledWith(path, method, body));
  };
  await press(/Make now/, '/routine/posts/A/make', 'POST', {});
  await press('Move later: gran weighs the rice', '/routine/posts/A/move', 'POST', { step: 1 });
  await press('Remove: my soup idea', '/routine/posts/B', 'DELETE', {});
  await press('Rest', '/routine/storylines/S', 'PATCH', { status: 'resting' });
});
