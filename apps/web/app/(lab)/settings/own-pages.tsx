'use client';

import { useState } from 'react';

import { ConnectInstagram, type OwnPage } from '@/components/lab/connect-instagram';
import { StopPosting } from '@/components/lab/posting';
import { Notice } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { sendJson, useFactory } from '@/lib/factory';

import { Section } from './key-row';

const root = '/instagram/pages';

/** Connect our own pages, so the app can post to them and read how their reels did. */
export function OwnPages() {
  const { data, error, reload } = useFactory<{ pages: OwnPage[]; paused: boolean }>(root);
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  async function save(path: string, method: string, body: unknown) {
    setBusy(true);
    setProblem('');
    try {
      await sendJson(root + path, method, body);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'Could not change this page.');
    } finally {
      setBusy(false);
    }
  }

  const connected = data?.pages.filter((p) => p.connected).length ?? 0;
  return (
    <Section title="Your own pages" hint={connected ? `${connected} connected` : 'Optional'}>
      <div className="space-y-3 py-4 text-sm text-fg-muted">
        <StopPosting />
        <p>
          Two days after you post a reel, its views, shares, saves, watch time and skips in the
          first 3 seconds are collected here for free. The scripts learn from them once a page has
          10 measured reels.
        </p>
        {error ? <Notice tone="danger">{error}</Notice> : null}
        {problem ? <Notice tone="danger">{problem}</Notice> : null}
        {connected ? (
          <Button
            size="sm"
            variant="glass"
            disabled={busy || data?.paused}
            onClick={() => save('/check', 'POST', {})}
          >
            Check pages due today
          </Button>
        ) : null}
      </div>
      {data?.pages.map((page) => (
        <div key={page.page_id} className="space-y-2 py-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <b>{page.handle}</b>
              <p>
                {page.test_page
                  ? 'Test page · Posting disabled'
                  : page.connected
                    ? page.can_post
                      ? 'Can post'
                      : 'Can’t post yet. Log in again.'
                    : null}
              </p>
              <p className="text-xs text-fg-muted">
                {page.connected ? 'Connected' : 'Not connected'} · {page.measured} of {page.posted}{' '}
                posted reels measured
                {page.missing_link
                  ? ` · ${page.missing_link} need their Instagram link added to be found`
                  : ''}
              </p>
            </div>
            <div className="flex gap-1">
              {page.test_page ? null : (
                <Button
                  size="sm"
                  variant={page.connected ? 'ghost' : 'accent'}
                  disabled={busy}
                  aria-label={`${page.connected ? 'Log in again to' : 'Connect'} ${page.handle}`}
                  onClick={() => setOpen(page.page_id)}
                >
                  {page.connected ? 'Log in again' : 'Connect'}
                </Button>
              )}
              {page.connected ? (
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy}
                  aria-label={`Disconnect ${page.handle}`}
                  onClick={() => {
                    if (window.confirm(`Disconnect ${page.handle}? The app can’t post to it then.`))
                      void save(`/${page.page_id}`, 'PUT', { token: '' });
                  }}
                >
                  Disconnect
                </Button>
              ) : null}
            </div>
          </div>
          {page.error ? <Notice tone="danger">{page.error}</Notice> : null}
        </div>
      ))}
      {open ? (
        <ConnectInstagram
          page={open}
          onClose={() => {
            setOpen(null);
            reload();
          }}
        />
      ) : null}
    </Section>
  );
}
