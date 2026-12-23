// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { forwardRef, useImperativeHandle } from 'react';
import { afterEach, expect, it, vi } from 'vitest';

import { STARTERS, type TextDeck } from '@content-lab/reel-templates/text';

import type { CardDeck } from '@/lib/factory';

import { Builder } from './builder';
import { Start } from './start';

const push = vi.fn();
vi.mock('./offline', () => ({ PreviewsOffline: () => null }));
vi.mock('next/navigation', () => ({ useRouter: () => ({ push }) }));
// The real player needs a browser that can play video. This one shows what it was given.
vi.mock('./reel-view', () => ({
  ReelView: forwardRef(function ReelView(
    { deck, onTap }: { deck: TextDeck; onTap: (scene: number, y: number) => void },
    ref,
  ) {
    useImperativeHandle(ref, () => ({ play: vi.fn(), pause: vi.fn(), show: vi.fn() }));
    return (
      <button data-testid="reel" onClick={() => onTap(3, 0.5)}>
        {JSON.stringify(deck)}
      </button>
    );
  }),
  ReelThumb: () => null,
}));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const change = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }));
const starterDeck = (id: string) => STARTERS.find((s) => s.id === id)!.deck as CardDeck;
const playing = () => JSON.parse(screen.getByTestId('reel').textContent!) as TextDeck;

it('carries manual edits through chat and only queues the last saved version', async () => {
  const fetch = vi.fn(async (path: string, options: RequestInit) => {
    const body = JSON.parse(String(options.body));
    if (path.endsWith('/chat'))
      return Response.json({
        deck: { ...body.deck, name: 'Night quiz' },
        reply: 'Changed the name.',
      });
    return Response.json({ id: 'TPL_101', version: 1, spec: { cards: body } });
  });
  vi.stubGlobal('fetch', fetch);
  render(<Builder />);
  change(/^Example text/, 'How many moons?');
  change('Describe a change', 'Call this Night quiz');
  fireEvent.click(screen.getByLabelText('Send message'));
  await screen.findByDisplayValue('Night quiz');
  expect(screen.getByDisplayValue('How many moons?')).toBeTruthy();
  expect(playing().scenes[0]!.text).toBe('How many moons?');
  const batch = screen.getByRole('button', { name: 'Make batch' }) as HTMLButtonElement;
  change('Topic', 'Space');
  expect(batch.disabled).toBe(true);
  const save = screen.getByRole('button', { name: 'Save template' });
  fireEvent.click(save);
  await waitFor(() => expect(batch.disabled).toBe(false));
  click('Scene');
  expect(batch.disabled).toBe(true);
  fireEvent.click(save);
  await waitFor(() => expect(batch.disabled).toBe(false));
  fireEvent.click(batch);
  await waitFor(() => expect(push).toHaveBeenCalledWith('/reels'));
  expect(fetch).toHaveBeenCalledWith(
    '/api/factory/reels/batch',
    expect.objectContaining({
      body: JSON.stringify({
        template_id: 'TPL_101',
        count: 3,
        brief: { topic: 'Space', kind: 'text' },
      }),
    }),
  );
});

it('shows every edit in the preview without asking the server', () => {
  const fetch = vi.fn();
  vi.stubGlobal('fetch', fetch);
  render(<Builder />);
  expect(screen.getByText(/Multi-scene/)).toBeTruthy();
  while (playing().scenes.length > 1) fireEvent.click(screen.getByLabelText('Remove scene'));
  expect(screen.getByText(/Single-scene/)).toBeTruthy();
  change('Layout', 'split');
  change('Movement', 'loud');
  expect(playing().scenes[0]!.layout).toBe('split');
  expect(playing().motion).toBe('loud');
  expect(fetch).not.toHaveBeenCalled();
});

it('undoes and redoes, counting typing in one box as one step', () => {
  render(<Builder />);
  const first = playing().scenes[0]!.text;
  change(/^Example text/, 'a');
  change(/^Example text/, 'ab');
  click('Undo');
  expect(playing().scenes[0]!.text).toBe(first);
  click('Redo');
  expect(playing().scenes[0]!.text).toBe('ab');
  expect((screen.getByLabelText('Redo') as HTMLButtonElement).disabled).toBe(true);
});

it('puts the same words in another look and asks for what that look needs', () => {
  render(<Builder />);
  const text = playing().scenes[0]!.text;
  click(/Change look/);
  click(/Text messages/);
  expect(playing().screen).toBe('texts');
  expect(playing().scenes[0]!.text).toBe(text);
  click('Sent by me');
  expect(playing().scenes[0]!.side).toBe('me');
  expect(screen.queryByLabelText('Layout')).toBeNull();
});

it('lets a message be typed, deleted and typed again', () => {
  render(<Builder />);
  click(/Change look/);
  click(/Text messages/);
  click('2');
  click('Sent by me');
  expect(screen.queryByLabelText(/nearly said/)).toBeNull();
  change('What happens to it', 'rethink');
  fireEvent.change(screen.getByLabelText(/nearly said/), { target: { value: 'no chance' } });
  expect(playing().scenes[1]).toMatchObject({ act: 'rethink', extras: ['no chance'], side: 'me' });
  click(/Sent by them/);
  expect(playing().scenes[1]!.extras).toBeUndefined();
});

it('offers to slow down a scene that is too quick to read', () => {
  render(<Builder />);
  change(/^Example text/, 'one two three four five six seven eight nine ten eleven twelve');
  change('Seconds', '1');
  click(/Give them time/);
  expect(playing().scenes[0]!.seconds).toBeGreaterThanOrEqual(3.5);
  expect(screen.queryByText(/too quick/)).toBeNull();
});

it('switches to still pictures and sends the picture settings to the live preview', async () => {
  const fetch = vi.fn(async () => Response.json({ image: 'data:image/png;base64,AAA' }));
  vi.stubGlobal('fetch', fetch);
  render(<Builder />);
  expect(screen.getByLabelText('Layout')).toBeTruthy();
  click(/Still pictures/);
  expect(screen.queryByLabelText('Layout')).toBeNull();
  expect(screen.queryByLabelText('Lettering')).toBeNull();
  change('Picture shows', 'a watermelon on a market stall');
  change('Words position', 'upper');
  await screen.findByAltText('Rendered frame for scene 1');
  await waitFor(() => {
    const [path, options] = fetch.mock.lastCall as unknown as [string, RequestInit];
    const sent = JSON.parse(String(options.body));
    expect(path).toBe('/api/factory/builder/preview?scene=0');
    expect(sent).toMatchObject({ style: 'pictures', place: 'upper' });
    expect(sent.scenes[0].picture).toBe('a watermelon on a market stall');
  });
  expect(screen.getByRole('button', { name: /Still pictures/ }).getAttribute('aria-pressed')).toBe(
    'true',
  );
});

it('starts from a ready design, or sends a description to the chat once', async () => {
  const fetch = vi.fn(async (_path: string, options: RequestInit) =>
    Response.json({ deck: JSON.parse(String(options.body)).deck, reply: 'Here it is.' }),
  );
  vi.stubGlobal('fetch', fetch);
  render(<Start />);
  click(/Family group energy/);
  expect(playing().screen).toBe('texts');
  cleanup();
  render(<Start />);
  change('Describe your template', 'A quiz about cheese');
  click('Design it');
  await screen.findByText('Here it is.');
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(String(fetch.mock.calls[0]![1].body)).toContain('A quiz about cheese');
});

it('changes the words from the preview itself', () => {
  render(<Builder initial={starterDeck('group-chat')} />);
  fireEvent.click(screen.getByTestId('reel'));
  const box = screen.getByLabelText('Change these words');
  fireEvent.change(box, { target: { value: 'i only eat toast' } });
  expect(playing().scenes[3]!.text).toBe('i only eat toast');
  fireEvent.keyDown(box, { key: 'Enter' });
  expect(screen.queryByLabelText('Change these words')).toBeNull();
  change(/^Who says it/, 'Dee');
  expect(playing().scenes[3]!.label).toBe('Dee');
});
