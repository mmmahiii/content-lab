// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { Builder } from './builder';

const push = vi.fn();
vi.mock('next/navigation', () => ({ useRouter: () => ({ push }) }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('carries manual edits through chat and only queues the last saved version', async () => {
  const fetch = vi.fn(async (path: string, options: RequestInit) => {
    const body = JSON.parse(String(options.body));
    if (path.endsWith('/chat'))
      return Response.json({
        deck: { ...body.deck, name: 'Night quiz' },
        reply: 'Changed the name.',
      });
    if (path.includes('/save'))
      return Response.json({ id: 'TPL_101', version: 1, spec: { cards: body } });
    return Response.json({ image: 'data:image/png;base64,AAA' });
  });
  vi.stubGlobal('fetch', fetch);
  render(<Builder />);
  const change = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  change('Example text', 'How many moons?');
  change('Describe a change', 'Call this Night quiz');
  fireEvent.click(screen.getByLabelText('Send message'));
  await screen.findByDisplayValue('Night quiz');
  expect(screen.getByDisplayValue('How many moons?')).toBeTruthy();
  await screen.findByAltText('Rendered frame for scene 1');
  const batch = screen.getByRole('button', { name: 'Make batch' }) as HTMLButtonElement;
  change('Topic', 'Space');
  expect(batch.disabled).toBe(true);
  const save = screen.getByRole('button', { name: 'Save template' });
  fireEvent.click(save);
  await waitFor(() => expect(batch.disabled).toBe(false));
  fireEvent.click(screen.getByRole('button', { name: 'Scene' }));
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

it('updates the scene label while editing and previews the remaining screen', async () => {
  const fetch = vi.fn(async () => Response.json({ image: 'data:image/png;base64,AAA' }));
  vi.stubGlobal('fetch', fetch);
  render(<Builder />);
  expect(screen.getByText(/Multi-scene/)).toBeTruthy();
  fireEvent.click(screen.getByLabelText('Remove scene'));
  fireEvent.click(screen.getByLabelText('Remove scene'));
  expect(screen.getByText(/Single-scene/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText('Layout'), { target: { value: 'split' } });
  await screen.findByAltText('Rendered frame for scene 1');
  expect(fetch).toHaveBeenCalledWith(
    '/api/factory/builder/preview?scene=0',
    expect.objectContaining({ body: expect.stringContaining('"layout":"split"') }),
  );
});

it('switches to still pictures and sends the picture settings to the live preview', async () => {
  const fetch = vi.fn(async () => Response.json({ image: 'data:image/png;base64,AAA' }));
  vi.stubGlobal('fetch', fetch);
  render(<Builder />);
  expect(screen.getByLabelText('Layout')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: /Still pictures/ }));
  expect(screen.queryByLabelText('Layout')).toBeNull();
  expect(screen.queryByLabelText('Font')).toBeNull();
  fireEvent.change(screen.getByLabelText('Picture shows'), {
    target: { value: 'a watermelon on a market stall' },
  });
  fireEvent.change(screen.getByLabelText('Words position'), { target: { value: 'upper' } });
  await screen.findByAltText('Rendered frame for scene 1');
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      '/api/factory/builder/preview?scene=0',
      expect.objectContaining({
        body: expect.stringMatching(
          /"picture":"a watermelon on a market stall".*"style":"pictures".*"place":"upper"/,
        ),
      }),
    ),
  );
  expect(screen.getByRole('button', { name: /Still pictures/ }).getAttribute('aria-pressed')).toBe(
    'true',
  );
});
