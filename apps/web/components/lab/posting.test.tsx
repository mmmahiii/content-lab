// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import type { ReelSummary } from '@/lib/factory';
import { PostingToday, ReelPosting } from './posting';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it('asks before replacing a scheduled post with a test', async () => {
  let tested = false;
  const fetch = vi.fn(async (_: string, options?: RequestInit) => {
    if (options?.method === 'POST') tested = true;
    return Response.json({
      stopped: false,
      timezone: 'UTC',
      pages: [{ id: 'P', handle: '@sample' }],
      job: tested
        ? { state: 'tested', kind: 'test', caption: 'Hello' }
        : { state: 'queued', kind: 'slot', caption: 'Hello', scheduled: '2027-01-01T18:00:00Z' },
    });
  });
  vi.stubGlobal('fetch', fetch);
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
  render(
    <ReelPosting
      reel={{ id: 'R', page_id: 'P', status: 'approved' } as ReelSummary}
      reload={vi.fn()}
    />,
  );
  const button = await screen.findByRole('button', { name: 'Test without posting' });
  fireEvent.click(button);
  expect(fetch).toHaveBeenCalledTimes(1);
  confirm.mockReturnValue(true);
  fireEvent.click(button);
  expect(fetch).toHaveBeenCalledWith(
    '/api/factory/posting/reels/R',
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({
        kind: 'test',
        page: 'P',
        move: false,
        caption: 'Hello',
        replace: true,
      }),
    }),
  );
  await screen.findByText(/Instagram accepted the video/);
});

it('does not enable hands-free posting after a cancelled confirmation', async () => {
  const fetch = vi.fn(async () =>
    Response.json({
      can_post: true,
      stopped: false,
      mode: 'off',
      queue: [],
      timezone: 'UTC',
      slots: { 0: '18:00' },
    }),
  );
  vi.stubGlobal('fetch', fetch);
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
  render(<PostingToday page="P" />);
  fireEvent.change(await screen.findByLabelText('Posting mode'), { target: { value: 'auto' } });
  fireEvent.click(screen.getByText('Save posting settings'));
  expect(confirm).toHaveBeenCalledOnce();
  expect(fetch).not.toHaveBeenCalledWith('/api/factory/posting/pages/P', expect.anything());
});
