'use client';

import { useEffect, useState } from 'react';

import { StopPosting } from '@/components/lab/posting';
import { Notice, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { sendJson, useFactory } from '@/lib/factory';

import { InstagramApp, type LoginState } from './instagram-app';
import { Section } from './key-row';

interface OwnPage {
  page_id: string;
  handle: string;
  connected: boolean;
  can_post: boolean;
  test_page: boolean;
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
  const login = useFactory<LoginState>('/instagram/login');
  const [open, setOpen] = useState<string | null>(null);
  const [offer, setOffer] = useState('');
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  async function save(path: string, method: string, body: unknown) {
    setBusy(true);
    setProblem('');
    try {
      const result = await sendJson<{ offer?: string }>(path, method, body);
      if (result.offer) {
        setOffer(result.offer);
        return;
      }
      setOffer('');
      setToken('');
      setOpen(null);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'Could not connect this page.');
    } finally {
      setBusy(false);
    }
  }

  // Logging in happens in another tab: look again when the owner comes back to this one.
  useEffect(() => {
    window.addEventListener('focus', reload);
    return () => window.removeEventListener('focus', reload);
  }, [reload]);

  async function logIn(page: OwnPage) {
    setBusy(true);
    setProblem('');
    const tab = window.open('', '_blank'); // now, or the browser blocks it as a pop-up
    try {
      const { url } = await sendJson<{ url: string }>(
        `/instagram/login/start/${page.page_id}`,
        'POST',
        {},
      );
      if (tab) tab.location.href = url;
      else window.location.assign(url);
      setOpen(page.page_id);
    } catch (err) {
      tab?.close();
      setProblem(err instanceof Error ? err.message : 'Could not open Instagram.');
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
        <InstagramApp login={login.data} reload={login.reload} />
        {error ? <Notice tone="danger">{error}</Notice> : null}
        {problem ? <Notice tone="danger">{problem}</Notice> : null}
        {connected ? (
          <Button
            size="sm"
            variant="glass"
            disabled={busy || data?.paused}
            onClick={() => save(`${root}/check`, 'POST', {})}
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
              <p>
                {page.test_page
                  ? 'Test page · Posting disabled'
                  : page.connected
                    ? page.can_post
                      ? 'Can post'
                      : 'Cannot confirm posting. Reconnect with posting access.'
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
            {page.connected && login.data?.ready ? (
              <Button
                size="sm"
                variant="ghost"
                className="ml-auto"
                disabled={busy}
                aria-label={`Log in again ${page.handle}`}
                onClick={() => {
                  setToken('');
                  void logIn(page);
                }}
              >
                Log in again
              </Button>
            ) : null}
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              aria-label={`${page.connected ? 'Disconnect' : 'Connect'} ${page.handle}`}
              onClick={() => {
                setOffer('');
                setProblem('');
                setToken('');
                if (page.connected) void save(`${root}/${page.page_id}`, 'PUT', { token: '' });
                else if (login.data?.ready && !page.test_page) void logIn(page);
                else setOpen(open === page.page_id ? null : page.page_id);
              }}
            >
              {page.connected ? 'Disconnect' : 'Connect'}
            </Button>
          </div>
          {page.error ? <Notice tone="danger">{page.error}</Notice> : null}
          {open === page.page_id && !page.connected && login.data?.ready ? (
            <p className="text-xs text-fg-muted">
              Finish in the Instagram tab. If it ends on a page that won’t open, copy that page’s
              whole address and paste it here.
            </p>
          ) : null}
          {open === page.page_id && !page.connected ? (
            <div className="flex flex-wrap gap-2">
              <input
                type="password"
                autoComplete="off"
                aria-label={`Token for ${page.handle}`}
                className={inputClass}
                placeholder={login.data?.ready ? 'Paste address or token' : 'Paste token'}
                value={token}
                onChange={(e) => {
                  setOffer('');
                  setToken(e.target.value);
                }}
              />
              <Button
                size="sm"
                disabled={busy || !token.trim()}
                onClick={() =>
                  token.trim().startsWith('https://')
                    ? save('/instagram/login/finish', 'POST', { address: token })
                    : save(
                        `${root}/${page.page_id}`,
                        'PUT',
                        offer ? { token, rename: offer } : { token },
                      )
                }
              >
                {offer ? `Use ${offer} for this page` : 'Save'}
              </Button>
            </div>
          ) : null}
        </div>
      ))}
    </Section>
  );
}
