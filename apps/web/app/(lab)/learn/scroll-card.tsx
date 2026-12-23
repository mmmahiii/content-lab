'use client';

import { Loader2, Play } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Card, CardTitle, Notice, Pill } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { pence, sendJson, timeAgo, useFactory } from '@/lib/factory';

export interface FeedView {
  youtube_key: boolean;
  gemini_key: boolean;
  on: boolean;
  paused: boolean;
  last_at: string | null;
  topics: string[];
  error: string | null;
  spent_today_gbp: number;
  daily_limit_gbp: number;
  watched_total: number;
  lessons: { lesson: string; example: string; seen_in: number; platforms?: string[] }[];
  lessons_from: number;
  recent: {
    id: string;
    link: string | null;
    at: string;
    topic: string | null;
    first_frame: string | null;
    lesson: string | null;
  }[];
}

const PLATFORMS: Record<string, string> = {
  youtube: 'YouTube',
  instagram: 'Instagram',
  tiktok: 'TikTok',
};
const platformName = (id: string) => PLATFORMS[id] ?? 'an unknown app';

/** The app scrolling by itself: what it just watched and what that taught the script writer. */
export function ScrollCard() {
  const { data, error, reload } = useFactory<FeedView>('/feed', 30000);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  async function send(path: string, method: string, body: unknown) {
    setBusy(true);
    setProblem('');
    try {
      await sendJson(path, method, body);
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'That didn’t work. Try again.');
    } finally {
      setBusy(false);
    }
  }

  if (!data) return error ? <Notice tone="danger">{error}</Notice> : null;
  const ready = data.youtube_key && data.gemini_key;
  const running = ready && data.on && !data.paused;
  const state = running
    ? 'On'
    : !ready
      ? 'Needs a key'
      : data.paused
        ? 'Paused with the factory'
        : 'Off';
  return (
    <Card>
      <CardTitle hint={<Pill tone={running ? 'approved' : 'neutral'}>{state}</Pill>}>
        Scrolling by itself
      </CardTitle>
      <p className="text-sm text-fg-muted">
        Every few hours the app looks up random topics on YouTube and watches short videos that
        reached more people than follow their channel. What they do well becomes ideas for every
        script, whatever your page is about.
      </p>
      {!ready ? (
        <p className="mt-3 text-sm">
          Add a free{' '}
          <Link href="/settings" className="underline">
            {data.youtube_key ? 'Gemini' : 'YouTube'} key in Settings
          </Link>{' '}
          and it starts by itself.
        </p>
      ) : (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="glass"
            disabled={busy || data.paused}
            onClick={() => send('/feed/scroll', 'POST', {})}
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            Scroll now
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => send('/feed', 'PUT', { on: !data.on })}
          >
            {data.on ? 'Turn off' : 'Turn on'}
          </Button>
          <span className="text-xs text-fg-subtle">
            {pence(data.spent_today_gbp)} of {pence(data.daily_limit_gbp)} used today ·{' '}
            {data.watched_total} videos watched
            {data.last_at ? ` · last scroll ${timeAgo(data.last_at)}` : ''}
            {data.topics.length ? ` (${data.topics.join(', ')})` : ''}
          </span>
        </div>
      )}
      {problem || data.error ? (
        <div className="mt-3">
          <Notice tone="danger">{problem || data.error}</Notice>
        </div>
      ) : null}
      {data.lessons.length ? (
        <div className="mt-4 border-t border-line pt-3">
          <h3 className="mb-2 text-sm font-semibold">
            What spreads right now{' '}
            <span className="font-normal text-fg-subtle">
              from the last {data.lessons_from} videos
            </span>
          </h3>
          <ul className="space-y-2 text-sm">
            {data.lessons.map((l) => (
              <li key={l.lesson}>
                {l.lesson}{' '}
                <span className="text-xs text-fg-subtle">
                  Seen in {l.seen_in} videos
                  {l.platforms?.length
                    ? ` on ${l.platforms.map(platformName).join(', ')}`
                    : ''}. {l.example}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {data.recent.length ? (
        <details className="mt-4 border-t border-line pt-3 text-sm">
          <summary className="cursor-pointer font-semibold">Just watched</summary>
          <ul className="mt-2 space-y-3">
            {data.recent.map((r) => (
              <li key={r.id}>
                <b>{r.topic}</b>{' '}
                {r.link ? (
                  <a
                    href={r.link}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs text-fg-subtle underline"
                  >
                    Watch on YouTube
                  </a>
                ) : null}
                <p className="text-fg-muted">Opens on: {r.first_frame}</p>
                <p className="text-fg-muted">Lesson: {r.lesson}</p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <p className="mt-4 text-[11px] text-fg-subtle">
        Videos and numbers come from YouTube. By using this you agree to{' '}
        <a
          className="underline"
          href="https://www.youtube.com/t/terms"
          target="_blank"
          rel="noreferrer"
        >
          YouTube’s Terms of Service
        </a>{' '}
        and{' '}
        <a
          className="underline"
          href="https://policies.google.com/privacy"
          target="_blank"
          rel="noreferrer"
        >
          Google’s Privacy Policy
        </a>
        . The lessons are our own notes, not YouTube’s.
      </p>
    </Card>
  );
}
