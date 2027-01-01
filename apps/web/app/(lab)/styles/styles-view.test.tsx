// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import type { CopiedStyle, CopiedStylesResponse } from '@/lib/studio';

import { StylesView } from './styles-view';

const { send, load, view } = vi.hoisted(() => ({
  send: vi.fn(),
  load: vi.fn(),
  view: { data: null as unknown },
}));
vi.mock('@/lib/factory', () => ({
  FACTORY_BASE: '/api/factory',
  useFactory: () => ({ data: view.data, reload: vi.fn(), error: null }),
  factoryFetch: load,
  sendJson: send,
  pence: (v: number) => `${Math.round(v * 100)}p`,
}));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const style = (extra: Partial<CopiedStyle> = {}): CopiedStyle => ({
  id: 'copy-1',
  name: 'White on black',
  status: 'ready',
  cost_gbp: 0.07,
  made: 'neon',
  match: 'close',
  sees: 'Words land on black.',
  hears: 'A quick voice over a soft beat.',
  cannot: ['No filmed footage.'],
  look: { accent: '#ff0000', back: '#000000' },
  voice: { name: 'Charon', pace: 3 },
  stills: { original: [1], sample: [1] },
  sample: true,
  ...extra,
});

const show = (styles: CopiedStyle[] = []) => {
  view.data = {
    styles,
    price: { typical_gbp: 0.05, most_gbp: 0.15, minutes: 3 },
    good: { typical_gbp: 0.45, from_gbp: 0.3, most_gbp: 0.6, minutes: 12 },
    ready: true,
    hears: true,
    tracks: [{ id: 'AST_1', title: 'My beat' }],
    voices: [
      { id: 'Charon', what: 'male, informative' },
      { id: 'Kore', what: 'female, firm' },
    ],
  } satisfies CopiedStylesResponse;
  render(<StylesView />);
};

it('says the price and spends nothing until the button is pressed', async () => {
  show();
  load.mockResolvedValue({ id: 'up' });
  send.mockResolvedValue({});
  fireEvent.change(screen.getByLabelText('Reel to study'), {
    target: { files: [new File(['x'], 'reel.mp4')] },
  });
  expect(screen.getByText(/Never more than 15p/)).toBeTruthy();
  expect(screen.getByText(/Never more than 60p/)).toBeTruthy();
  const none = screen.getByRole('button', { name: 'Choose one of the two first' });
  expect(none.hasAttribute('disabled')).toBe(true);
  expect(load).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('radio', { name: /Cheap copy · about 5p/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Make the cheap copy · up to 15p' }));
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith('/copied-styles', 'POST', {
      upload: 'up',
      name: '',
      copy: 'cheap',
    }),
  );
});

it('sends the good copy only when that was chosen', async () => {
  show();
  load.mockResolvedValue({ id: 'up' });
  send.mockResolvedValue({});
  fireEvent.change(screen.getByLabelText('Reel to study'), {
    target: { files: [new File(['x'], 'reel.mp4')] },
  });
  fireEvent.click(screen.getByRole('radio', { name: /Good copy · about 30p to 60p/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Make the good copy · up to 60p' }));
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith('/copied-styles', 'POST', {
      upload: 'up',
      name: '',
      copy: 'good',
    }),
  );
});

it('offers no colours to change where the style draws with parts of its own', () => {
  show([style({ copy: 'good', kit: {} })]);
  expect(screen.getByText('Good copy')).toBeTruthy();
  expect(screen.queryByLabelText('Accent colour')).toBeNull();
});

it('shows what it saw and heard, what differs, and leads to Create', () => {
  show([style()]);
  expect(screen.getByText('A quick voice over a soft beat.')).toBeTruthy();
  expect(screen.getByText('No filmed footage.')).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Make reels in this style' }).getAttribute('href')).toBe(
    '/create?style=copy-1',
  );
});

it('lets you put right what it heard wrong', async () => {
  show([style()]);
  send.mockResolvedValue({});
  fireEvent.change(screen.getByLabelText('Narrator'), { target: { value: 'Kore' } });
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith('/copied-styles/copy-1', 'PATCH', { voice: 'Kore' }),
  );
});

it('offers to try again only when that can work', () => {
  show([style({ status: 'failed', error: 'No answer.', again: true })]);
  expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
  cleanup();
  show([style({ status: 'failed', error: 'Not a video.', again: false })]);
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
});

it('says before you pay which reels it can make and which it cannot', () => {
  show();
  expect(screen.getByText(/Filmed reels, even with words on top/)).toBeTruthy();
});

it('offers nothing to make from a reel the app cannot copy', () => {
  show([style({ status: 'cannot', match: undefined, error: 'This reel is filmed.' })]);
  expect(screen.getByText('This reel is filmed.')).toBeTruthy();
  expect(screen.queryByRole('link', { name: 'Make reels in this style' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
});

it('sends a text style to its template, without a narrator to change', () => {
  show([style({ made: 'text', template_id: 'tpl-4', look: { accent: '#ff0000', paper: '#fff' } })]);
  expect(screen.getByRole('link', { name: 'Make reels in this style' }).getAttribute('href')).toBe(
    '/create?template=tpl-4',
  );
  expect(screen.queryByLabelText('Narrator')).toBeNull();
  expect(screen.getByLabelText('Accent colour')).toBeTruthy();
});

it('lets you put right what the app took a reel for before trying again', async () => {
  show([style({ status: 'failed', error: 'No answer.', again: true, kind: 'modelled' })]);
  send.mockResolvedValue({});
  fireEvent.change(screen.getByLabelText('The app took this reel for'), {
    target: { value: 'drawn' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
  await waitFor(() =>
    expect(send).toHaveBeenCalledWith('/copied-styles/copy-1/again', 'POST', { kind: 'drawn' }),
  );
});
