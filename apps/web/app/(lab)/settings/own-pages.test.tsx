// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { OwnPages } from './own-pages';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('connects a page with its token and shows what is measured', async () => {
  let connected = false;
  const fetch = vi.fn(async (_: string, options?: RequestInit) => {
    if (options?.method === 'PUT') connected = true;
    return Response.json({
      paused: false,
      pages: [
        {
          page_id: 'PAGE_003',
          handle: '@pan',
          connected,
          checked_at: null,
          error: null,
          posted: 3,
          measured: 1,
          missing_link: 1,
        },
      ],
    });
  });
  vi.stubGlobal('fetch', fetch);
  render(<OwnPages />);
  fireEvent.click(await screen.findByRole('button', { name: 'Connect @pan' }));
  fireEvent.change(screen.getByLabelText('Token for @pan'), { target: { value: 'secret' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await screen.findByRole('button', { name: 'Disconnect @pan' });
  expect(screen.getByText(/1 of 3 posted reels measured · 1 need/)).toBeTruthy();
  expect(fetch).toHaveBeenCalledWith(
    '/api/factory/instagram/pages/PAGE_003',
    expect.objectContaining({ method: 'PUT', body: JSON.stringify({ token: 'secret' }) }),
  );
});
