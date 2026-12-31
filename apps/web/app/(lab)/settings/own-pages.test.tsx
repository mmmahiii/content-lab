// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { OwnPages } from './own-pages';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('shows what is measured and opens the connect steps', async () => {
  const own = { page_id: 'PAGE_003', handle: '@pan', posted: 3, measured: 1, missing_link: 1 };
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      url.endsWith('/instagram/login')
        ? Response.json({ ready: false, app_id: '', address: '', meta_app: '', result: null })
        : Response.json({ paused: false, pages: [{ ...own, connected: false }] }),
    ),
  );
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
  });
  render(<OwnPages />);
  await screen.findByText(/1 of 3 posted reels measured · 1 need/);
  fireEvent.click(screen.getByRole('button', { name: 'Connect @pan' }));
  await screen.findByText(/Step 1 of 6/);
});
