'use client';

import { ArrowRight, Loader2, Play } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { Card, CardTitle, Notice, Pill } from '@/components/lab/ui';
import { NpcAvatar } from '@/components/npc/avatar';
import { Button } from '@/components/ui/button';
import { pence, sendJson, timeAgo, useFactory } from '@/lib/factory';
import type { NpcLook } from '@/lib/studio';

import { CatchUp, type CatchUpView } from './catch-up';
import { FullTest, type FullTestView } from './full-test';
import { TitleTest, type TitleTestView } from './title-test';

interface Habit {
  id: string;
  text: string;
  /** Of the pairs where only one of the two did this, how many times it was the hit. */
  hit: number;
  of: number;
}

export interface ScrollingNpc {
  id: string;
  name: string;
  look: NpcLook;
  pages: { handle: string; about: string }[];
  looks_for: string[];
  last_at: string | null;
  searched: string[];
  error: string | null;
  /** Its share of today’s budget is used: it scrolls again tomorrow. */
  done_today: boolean;
  spent_today_gbp: number;
  share_gbp: number;
  watched: number;
  skipped: number;
  lessons: {
    /** The part of a video it is about, in the NPC’s own words. */
    about?: string;
    lesson: string;
    next_reels: string;
    example: string;
    seen_in: number;
    platforms?: string[];
  }[];
  lessons_from: number;
  /** How many more useful videos before it can call anything a pattern. */
  needed: number;
  /** Hits against ordinary videos from the same channels. */
  compared: {
    pairs: number;
    sure: Habit[];
    hints: Habit[];
    guessed: number;
    guesses: number;
  };
  /** Questions it made up itself, tested on videos it watched afterwards. */
  own_questions?: {
    asking: {
      id: string;
      about: string;
      hits: string;
      hit: number;
      of: number;
      held_up: boolean;
    }[];
    dropped: string[];
  };
  recent: {
    id: string;
    link: string | null;
    at: string;
    topic: string | null;
    outside: boolean;
    first_frame: string | null;
    lesson: string | null;
    notices?: { about: string; what: string; effect: string }[];
  }[];
}

export interface FeedView {
  youtube_key: boolean;
  gemini_key: boolean;
  on: boolean;
  /** Hits against ordinary videos. Off until the owner accepts the risk. */
  comparing: boolean;
  paused: boolean;
  spent_today_gbp: number;
  daily_limit_gbp: number;
  scrolling: { npc_id: string; done: number; total: number } | null;
  npcs: ScrollingNpc[];
  catch_up?: CatchUpView;
  full_test?: FullTestView;
  title_test?: TitleTestView;
}

const PLATFORMS: Record<string, string> = {
  youtube: 'YouTube',
  instagram: 'Instagram',
  tiktok: 'TikTok',
};
const platformName = (id: string) => PLATFORMS[id] ?? 'an unknown app';

/** Every NPC scrolling through its own kind of video: who watched what, and what changes. */
export function ScrollCard() {
  const [fast, setFast] = useState(false);
  const { data, error, reload } = useFactory<FeedView>('/feed', fast ? 3000 : 30000);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const scrolling = data?.scrolling ?? null;
  if (data && fast !== Boolean(scrolling)) setFast(Boolean(scrolling));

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
  const blocked = busy || data.paused || Boolean(scrolling);
  return (
    <Card>
      <CardTitle hint={<Pill tone={running ? 'approved' : 'neutral'}>{state}</Pill>}>
        Who is learning what
      </CardTitle>
      <p className="text-sm text-fg-muted">
        Each NPC scrolls YouTube for popular short videos like the ones it makes, plus one from a
        random subject for fresh ideas. What it learns goes only into its own reels.
      </p>
      {!ready ? (
        <p className="mt-3 text-sm">
          Add a free{' '}
          <Link href="/settings" className="underline">
            {data.youtube_key ? 'Gemini' : 'YouTube'} key in Settings
          </Link>{' '}
          first.
        </p>
      ) : (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="glass"
            disabled={blocked || !data.npcs.length}
            onClick={() => send('/feed/scroll', 'POST', {})}
          >
            <Play className="h-4 w-4" />
            Everyone scroll now
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => send('/feed', 'PUT', { on: !data.on })}
          >
            {data.on ? 'Turn off automatic scrolling' : 'Turn on automatic scrolling'}
          </Button>
          <span className="text-xs text-fg-subtle">
            {pence(data.spent_today_gbp)} of {pence(data.daily_limit_gbp)} used today, shared
            equally
          </span>
        </div>
      )}
      {problem ? (
        <div className="mt-3">
          <Notice tone="danger">{problem}</Notice>
        </div>
      ) : null}
      {ready ? (
        <div className="mt-4 rounded-xl border border-line p-4 text-sm">
          <div className="flex flex-wrap items-center gap-3">
            <b className="flex-1 basis-40">Compare hits with ordinary videos</b>
            <Button
              size="sm"
              variant="glass"
              disabled={busy}
              onClick={() => send('/feed', 'PUT', { comparing: !data.comparing })}
            >
              {data.comparing ? 'Turn off comparing' : 'Turn on comparing'}
            </Button>
          </div>
          <p className="mt-2 text-fg-muted">
            Uses public view counts to find a channel’s hit, then learns what it does that the
            channel’s ordinary videos don’t.
          </p>
          <p className="mt-1 text-xs text-fg-subtle">
            YouTube’s rules don’t clearly allow or forbid this. If YouTube objected, it could limit
            or remove your key, or close the Google account behind it.
          </p>
          {data.comparing && data.title_test ? (
            <TitleTest
              view={data.title_test}
              progress={scrolling}
              blocked={blocked}
              onStart={() => send('/feed/title-test', 'POST', {})}
            />
          ) : null}
          {data.comparing && data.full_test ? (
            <FullTest
              view={data.full_test}
              progress={scrolling}
              blocked={blocked}
              onStart={() => send('/feed/full-test', 'POST', {})}
            />
          ) : null}
          {data.comparing && data.catch_up ? (
            <CatchUp
              view={data.catch_up}
              pairs={data.npcs.map((n) => `${n.name} ${n.compared.pairs}`).join(', ')}
              running={Boolean(scrolling)}
              blocked={blocked}
              onStart={(stage) => send('/feed/catch-up', 'POST', { stage })}
            />
          ) : null}
        </div>
      ) : null}
      <div className="mt-4 space-y-4">
        {data.npcs.map((npc) => (
          <NpcScroll
            key={npc.id}
            npc={npc}
            comparing={data.comparing}
            progress={scrolling?.npc_id === npc.id ? scrolling : null}
            onScroll={ready ? () => send('/feed/scroll', 'POST', { npc_id: npc.id }) : undefined}
            blocked={blocked}
          />
        ))}
      </div>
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

function NpcScroll({
  npc,
  comparing,
  progress,
  onScroll,
  blocked,
}: {
  npc: ScrollingNpc;
  comparing: boolean;
  progress: FeedView['scrolling'];
  onScroll?: () => void;
  blocked: boolean;
}) {
  const heading = 'mb-1.5 text-xs font-bold text-fg-muted';
  return (
    <section aria-label={npc.name} className="rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-center gap-3">
        <NpcAvatar look={npc.look} size={44} />
        <div className="min-w-0 flex-1 basis-40">
          <Link href={`/npcs/${npc.id}`} className="font-bold hover:underline">
            {npc.name}
          </Link>
          <p className="text-xs text-fg-subtle">
            {npc.pages.map((p) => p.handle).join(', ')} ·{' '}
            {progress
              ? `watching video ${Math.min(progress.done + 1, progress.total)} of ${progress.total}`
              : npc.last_at
                ? `scrolled ${timeAgo(npc.last_at)}`
                : 'hasn’t scrolled yet'}
          </p>
        </div>
        {onScroll ? (
          <Button
            size="sm"
            variant="glass"
            disabled={blocked || npc.done_today}
            onClick={onScroll}
            aria-label={`${npc.name}, scroll now`}
          >
            {progress ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {progress ? 'Scrolling' : 'Scroll now'}
          </Button>
        ) : null}
      </div>
      {npc.error && !progress ? <p className="mt-3 text-xs text-danger">{npc.error}</p> : null}
      {npc.done_today && !progress ? (
        <p className="mt-3 text-xs text-fg-subtle">
          Done for today: its share of the learning budget is used. It scrolls again tomorrow.
        </p>
      ) : null}

      <div className="mt-4">
        <h3 className={heading}>What {npc.name} learned</h3>
        {npc.lessons.length ? (
          <ul className="space-y-3 text-sm">
            {npc.lessons.map((l) => (
              <li key={l.lesson}>
                <p>
                  {l.about ? <b>About {l.about}: </b> : null}
                  {l.lesson}
                </p>
                {l.next_reels ? (
                  <p className="mt-0.5 flex gap-1.5 text-fg-muted">
                    <ArrowRight className="mt-1 h-3.5 w-3.5 shrink-0 text-accent" />
                    <span>
                      <b className="text-fg">Next reels:</b> {l.next_reels}
                    </span>
                  </p>
                ) : null}
                <p className="mt-0.5 text-xs text-fg-subtle">
                  {l.seen_in < 3 ? 'Early sign, seen' : 'Seen'} in {l.seen_in} of {npc.lessons_from}{' '}
                  videos
                  {l.platforms?.length
                    ? ` on ${l.platforms.map(platformName).join(', ')}`
                    : ''}. {l.example}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">
            {npc.watched
              ? npc.needed
                ? `Nothing certain yet. ${npc.needed} more useful video${npc.needed === 1 ? '' : 's'} and ${npc.name} can look for patterns.`
                : 'No pattern shared by several videos yet.'
              : 'Nothing yet.'}
          </p>
        )}
      </div>

      {comparing ? <Compared npc={npc} heading={heading} /> : null}
      {comparing ? <OwnQuestions npc={npc} heading={heading} /> : null}

      {npc.recent.length ? (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer text-xs font-bold text-fg-muted">
            What {npc.name} watched ({npc.watched} useful
            {npc.skipped ? `, ${npc.skipped} skipped as adverts or similar` : ''})
          </summary>
          <ul className="mt-2 space-y-3">
            {npc.recent.map((r) => (
              <li key={r.id}>
                <b>{r.topic}</b>{' '}
                <span className="text-xs text-fg-subtle">
                  {r.outside ? 'outside its subject ' : ''}
                  {r.link ? (
                    <a href={r.link} target="_blank" rel="noreferrer" className="underline">
                      Watch on YouTube
                    </a>
                  ) : null}
                </span>
                <p className="text-fg-muted">Opens on: {r.first_frame}</p>
                <p className="text-fg-muted">Idea to borrow: {r.lesson}</p>
                {r.notices?.map((x) => (
                  <p key={x.about + x.what} className="text-fg-muted">
                    Noticed about {x.about}: {x.what} ({x.effect})
                  </p>
                ))}
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {npc.looks_for.length ? (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-xs font-bold text-fg-muted">
            What {npc.name} searches for
          </summary>
          <p className="mt-2 text-fg-muted">{npc.looks_for.join(', ')}</p>
          {npc.searched.length ? (
            <p className="mt-1 text-xs text-fg-subtle">Last time: {npc.searched.join(', ')}</p>
          ) : null}
        </details>
      ) : null}
    </section>
  );
}

function Compared({ npc, heading }: { npc: ScrollingNpc; heading: string }) {
  const { pairs, sure, hints, guessed, guesses } = npc.compared;
  return (
    <div className="mt-4">
      <h3 className={heading}>What hits do that ordinary videos don’t</h3>
      {sure.length || hints.length ? (
        <ul className="space-y-1.5 text-sm">
          {[...sure, ...hints].map((h) => (
            <li key={h.id}>
              Hits {h.text}.{' '}
              <span className="text-xs text-fg-subtle">
                {sure.includes(h) ? 'Well supported, used in scripts' : 'Early sign, not used yet'}:
                it was the hit {h.hit} of {h.of} times.
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="mt-1 text-xs text-fg-subtle">
        {pairs
          ? `${pairs} pair${pairs === 1 ? '' : 's'} compared in the last 30 days.`
          : 'No pairs compared yet.'}
        {!sure.length ? ' It needs at least 8 pairs, often more, before it trusts a pattern.' : ''}
        {guesses >= 10
          ? ` Guessing which one was the hit, it was right ${Math.round((100 * guessed) / guesses)}% of ${guesses} times. Luck alone gives 50%.`
          : ''}
      </p>
    </div>
  );
}

function OwnQuestions({ npc, heading }: { npc: ScrollingNpc; heading: string }) {
  const { asking = [], dropped = [] } = npc.own_questions ?? {};
  return (
    <div className="mt-4">
      <h3 className={heading}>Ideas {npc.name} came up with and is testing</h3>
      {asking.length ? (
        <ul className="space-y-1.5 text-sm">
          {asking.map((q) => (
            <li key={q.id}>
              <b>{q.about}:</b> maybe hits {q.hits}.{' '}
              <span className="text-xs text-fg-subtle">
                {q.held_up ? 'Held up so far, used in reels' : 'Still testing, not used yet'}
                {q.of ? `: true for ${q.hit} of the ${q.of} pairs that differed.` : '.'}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-fg-muted">None yet. It writes some after its next scroll.</p>
      )}
      {dropped.length ? (
        <details className="mt-2 text-xs text-fg-subtle">
          <summary className="cursor-pointer">Dropped because they didn’t hold up</summary>
          <p className="mt-1">Hits {dropped.join('; hits ')}.</p>
        </details>
      ) : null}
    </div>
  );
}
