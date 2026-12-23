'use client';

import { useState } from 'react';

import { Notice, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { sendJson, useFactory } from '@/lib/factory';

import { Section } from './key-row';

interface OwnPage {
  page_id: string;
  handle: string;
  connected: boolean;
  checked_at: string | null;
  error: string | null;
  posted: number;
  measured: number;
  missing_link: number;
}

const root = '/instagram/pages';

/** Connect our own pages, so the numbers of posted reels arrive by themselves. */
export function OwnPages() {
  const { data, error, reload } = useFactory<{ pages: OwnPage[]; paused: boolean }>(root);
  const [open, setOpen] = useState<string | null>(null);
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  async function save(path: string, method: string, body: unknown) {
    setBusy(true);
    setProblem('');
    try {
      await sendJson(root + path, method, body);
      setToken('');
      setOpen(null);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'Could not connect this page.');
    } finally {
      setBusy(false);
    }
  }

  const connected = data?.pages.filter((p) => p.connected).length ?? 0;
  return (
    <Section title="Your own pages" hint={connected ? `${connected} connected` : 'Optional'}>
      <div className="space-y-3 py-4 text-sm text-fg-muted">
        <p>
          Two days after you post a reel, its views, shares, saves, watch time and skips in the
          first 3 seconds are collected here for free. The scripts learn from them once a page has
          10 measured reels.
        </p>
        <details>
          <summary className="cursor-pointer font-semibold text-fg">How to get a token</summary>
          <ol className="my-3 list-decimal space-y-2 pl-5">
            <li>Make the Instagram page a creator or business account. No Facebook Page needed.</li>
            <li>
              In{' '}
              <a
                className="underline"
                href="https://developers.facebook.com/apps/"
                target="_blank"
                rel="noreferrer"
              >
                Meta for Developers
              </a>
              , open your business app and choose Instagram, then API setup with Instagram login.
            </li>
            <li>Add the page’s account, press Generate token, log in and copy it.</li>
            <li>Paste it below. The app renews it by itself while it keeps running.</li>
          </ol>
        </details>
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
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <b>{page.handle}</b>
              <p className="text-xs text-fg-muted">
                {page.connected ? 'Connected' : 'Not connected'} · {page.measured} of {page.posted}{' '}
                posted reels measured
                {page.missing_link
                  ? ` · ${page.missing_link} need their Instagram link added to be found`
                  : ''}
              </p>
            </div>
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              aria-label={`${page.connected ? 'Disconnect' : 'Connect'} ${page.handle}`}
              onClick={() => {
                setProblem('');
                setToken('');
                if (page.connected) void save(`/${page.page_id}`, 'PUT', { token: '' });
                else setOpen(open === page.page_id ? null : page.page_id);
              }}
            >
              {page.connected ? 'Disconnect' : 'Connect'}
            </Button>
          </div>
          {page.error ? <Notice tone="danger">{page.error}</Notice> : null}
          {open === page.page_id ? (
            <div className="flex gap-2">
              <input
                type="password"
                autoComplete="off"
                aria-label={`Token for ${page.handle}`}
                className={inputClass}
                placeholder="Paste token"
                value={token}
                onChange={(e) => setToken(e.target.value)}
              />
              <Button
                size="sm"
                disabled={busy || !token.trim()}
                onClick={() => save(`/${page.page_id}`, 'PUT', { token })}
              >
                Save
              </Button>
            </div>
          ) : null}
        </div>
      ))}
    </Section>
  );
}
