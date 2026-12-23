'use client';

import { useState } from 'react';

import { Field, Notice, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { sendJson, useFactory } from '@/lib/factory';

import { Section } from './key-row';

interface WatchedReel {
  media_id: string;
  caption: string;
  likes: number | null;
  comments: number | null;
  views: number | null;
  score: number | null;
  learned: number;
}

interface Watchlist {
  account_id: string;
  token_set: boolean;
  paused: boolean;
  pages: {
    handle: string;
    niche: string;
    checked_at: string | null;
    error: string | null;
    reels: WatchedReel[];
  }[];
}

const root = '/eyes/watchlist';

export function InstagramWatchlist() {
  const { data, error, reload } = useFactory<Watchlist>(root);
  const [id, setId] = useState<string | null>(null);
  const [token, setToken] = useState('');
  const [handle, setHandle] = useState('');
  const [topic, setTopic] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [message, setMessage] = useState('');

  async function change(path: string, method: string, body: unknown, success: string) {
    setBusy(true);
    setProblem('');
    setMessage('');
    try {
      await sendJson(root + path, method, body);
      setMessage(success);
      if (path === '/connection') {
        setToken('');
        setId(null);
      }
      if (path === '/pages') setHandle('');
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'Could not update the watchlist.');
    } finally {
      setBusy(false);
    }
  }

  const account = id ?? data?.account_id ?? '';
  const ready = Boolean(data?.token_set && data.account_id);
  return (
    <Section title="Instagram watchlist" hint={ready ? 'Business Discovery' : 'Optional'}>
      <div className="space-y-3 py-4 text-sm text-fg-muted">
        <p>
          Follow public business and creator pages. While the factory is running it checks each page
          once a day, using Meta’s official API.
        </p>
        <details>
          <summary className="cursor-pointer font-semibold text-fg">
            Set up Business Discovery
          </summary>
          <ol className="my-3 list-decimal space-y-2 pl-5">
            <li>Link your professional Instagram account to a Facebook Page you manage.</li>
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
              , create a business app and add the Instagram API with Facebook Login.
            </li>
            <li>
              Request instagram_basic, instagram_manage_insights, pages_show_list and
              pages_read_engagement. Keep the app at Standard Access: watching from your own account
              doesn’t need App Review.
            </li>
            <li>
              Use Meta’s Graph API Explorer to get a long-lived access token with those permissions
              and paste it below. The app finds your account ID from it.
            </li>
          </ol>
          <p>Never paste your Instagram password. Renew the token here when it expires.</p>
        </details>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Your Instagram account ID (found for you)">
            <input
              className={inputClass}
              inputMode="numeric"
              value={account}
              onChange={(e) => setId(e.target.value)}
            />
          </Field>
          <Field label="Meta access token">
            <input
              type="password"
              autoComplete="off"
              className={inputClass}
              placeholder={data?.token_set ? 'Saved · leave blank to keep' : 'Paste token'}
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          </Field>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="glass"
            disabled={busy || (!token.trim() && !(account.trim() && data?.token_set))}
            onClick={() =>
              change(
                '/connection',
                'PUT',
                { account_id: account, token: token.trim() || undefined },
                'Saved. Add a page and check it below.',
              )
            }
          >
            Save connection
          </Button>
          {ready && (
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() =>
                change('/connection', 'PUT', { account_id: '', token: '' }, 'Daily checks stopped.')
              }
            >
              Disconnect
            </Button>
          )}
        </div>
      </div>
      <div className="space-y-3 py-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Page to watch">
            <input
              className={inputClass}
              value={handle}
              placeholder="@page"
              onChange={(e) => setHandle(e.target.value)}
            />
          </Field>
          <Field label="Topic for learning">
            <input
              className={inputClass}
              value={topic}
              maxLength={30}
              list="watch-topics"
              placeholder="e.g. cooking"
              onChange={(e) => setTopic(e.target.value)}
            />
            <datalist id="watch-topics">
              {['cooking', 'comics', 'couples', 'visionary'].map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </Field>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            disabled={busy || !handle.trim() || !topic.trim()}
            onClick={() => change('/pages', 'POST', { handle, niche: topic }, 'Page saved.')}
          >
            Add page
          </Button>
          <Button
            size="sm"
            variant="glass"
            disabled={busy || !ready || !data?.pages.length || data.paused}
            onClick={() => change('/check', 'POST', {}, 'Checked pages due today.')}
          >
            Check pages due today
          </Button>
        </div>
        {data?.paused && (
          <p className="text-sm text-fg-muted">
            Network paused. Daily checks will resume with the factory.
          </p>
        )}
        {problem || error ? (
          <Notice tone="danger">{problem || error}</Notice>
        ) : (
          <p role="status" className="text-xs text-fg-muted">
            {busy ? 'Working…' : message}
          </p>
        )}
        <p className="text-xs text-fg-muted">
          We compare likes, comments and views with the middle value for each across at least three
          other reels on the same page. At an average of 2× or more, Claude looks at the first two
          seconds, or the cover when Meta withholds the video, and the opening goes to Learning.
          That costs about 0.05p per reel, at most 3 reels per page and 60 a day (about 3p). A dash
          means the number is unavailable.
        </p>
      </div>
      {data?.pages.map((page) => (
        <div key={page.handle} className="py-3">
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0 break-words text-sm">
              <b>@{page.handle}</b> · {page.niche}
              <p className="text-xs text-fg-muted">
                {page.checked_at
                  ? 'Last checked ' + new Date(page.checked_at).toLocaleString()
                  : 'Waiting for the first check'}
              </p>
            </div>
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() =>
                change(
                  '/pages/' + encodeURIComponent(page.handle),
                  'DELETE',
                  {},
                  'Stopped watching. Previously learned hooks stay in Eyes.',
                )
              }
            >
              Remove
            </Button>
          </div>
          {page.error && <Notice tone="danger">{page.error}</Notice>}
          {page.reels.length ? (
            <details className="mt-2 text-sm">
              <summary className="cursor-pointer">
                {page.reels.length} recent reels · {page.reels.filter((r) => r.learned).length}{' '}
                openings learned
              </summary>
              {page.reels.map((r) => (
                <div className="space-y-1 border-b border-line py-2" key={r.media_id}>
                  <p className="line-clamp-2 break-words">{r.caption || 'No caption'}</p>
                  <p className="text-xs text-fg-muted">
                    {r.likes ?? '—'} likes · {r.comments ?? '—'} comments · {r.views ?? '—'} views ·{' '}
                    {r.score === null ? 'Building a baseline' : r.score.toFixed(1) + '× usual'}
                    {r.learned ? ' · Learned' : ''}
                  </p>
                </div>
              ))}
            </details>
          ) : page.checked_at && !page.error ? (
            <p className="text-xs text-fg-muted">No recent public reels found.</p>
          ) : null}
        </div>
      ))}
    </Section>
  );
}
