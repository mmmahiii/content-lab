// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { PatternLibrary, ReelPatterns } from './patterns';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const question = {
  id: 'hook:question',
  kind: 'hook' as const,
  label: 'Question',
  guide: 'Ask one concrete question.',
  examples: ['Why do eggs float?'],
  posted: 0,
  count: 1,
};

it('shows the selected page and family, including the empty state', async () => {
  const fetch = vi.fn(async (path: string) => {
    if (path.endsWith('/pages')) return Response.json({ pages: [{ id: 'P', handle: '@kitchen' }] });
    return Response.json({ patterns: path.endsWith('page_id=P') ? [] : [question] });
  });
  vi.stubGlobal('fetch', fetch);
  render(<PatternLibrary refresh={null} />);
  await screen.findByText('Why do eggs float?');
  fireEvent.click(screen.getByRole('button', { name: 'Payoff' }));
  expect(screen.getByText(/No examples/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Hook' }));
  fireEvent.change(screen.getByLabelText('Patterns for page'), { target: { value: 'P' } });
  await waitFor(() => expect(screen.queryByText('Why do eggs float?')).toBeNull());
  expect(fetch).toHaveBeenCalledWith('/api/factory/studio/patterns?page_id=P', expect.anything());
});

it('distinguishes a matched line from a requested pattern and hides empty history', () => {
  const match = { ...question, cue: 'Why does bread rise?', supplied: false };
  const { rerender } = render(<ReelPatterns patterns={[match]} />);
  expect(screen.getByText(match.cue)).toBeTruthy();
  expect(screen.queryByText('Planner')).toBeNull();
  rerender(<ReelPatterns patterns={[{ ...match, supplied: true }]} />);
  expect(screen.getByText('Planner')).toBeTruthy();
  rerender(<ReelPatterns patterns={undefined} />);
  expect(screen.queryByText('Patterns in this reel')).toBeNull();
});
