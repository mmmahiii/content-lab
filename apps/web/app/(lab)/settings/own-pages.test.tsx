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
  const fetch = vi.fn(async (url: string, options?: RequestInit) => {
    if (url.endsWith('/instagram/login'))
      return Response.json({ ready: false, app_id: '', address: '' });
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

it('opens Instagram to log in once the app is set up', async () => {
  const tab = { location: { href: '' }, close: vi.fn() };
  const fetch = vi.fn(async (url: string) => {
    if (url.endsWith('/instagram/login'))
      return Response.json({ ready: true, app_id: '123456', address: 'https://x.ts.net' });
    if (url.includes('/login/start/')) return Response.json({ url: 'https://www.instagram.com/x' });
    return Response.json({
      paused: false,
      pages: [{ page_id: 'PAGE_007', handle: '@pan', connected: false, posted: 0, measured: 0 }],
    });
  });
  vi.stubGlobal('fetch', fetch);
  vi.stubGlobal(
    'open',
    vi.fn(() => tab),
  );
  render(<OwnPages />);
  await screen.findByText('Instagram login is set up');
  fireEvent.click(await screen.findByRole('button', { name: 'Connect @pan' }));
  await screen.findByPlaceholderText('Paste address or token');
  expect(tab.location.href).toBe('https://www.instagram.com/x');
  const address = 'https://x.ts.net/instagram?code=a&state=b';
  fireEvent.change(screen.getByLabelText('Token for @pan'), { target: { value: address } });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await vi.waitFor(() =>
    expect(fetch).toHaveBeenCalledWith(
      '/api/factory/instagram/login/finish',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ address }) }),
    ),
  );
});
