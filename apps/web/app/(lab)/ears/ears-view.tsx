'use client';

import { Ear, Music, Volume2 } from 'lucide-react';
import Link from 'next/link';

import { Card, CardTitle, Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useFactory } from '@/lib/factory';

interface EarsData {
  sounds: number;
  sound_words: Record<string, number>;
  tracks: { id: string; title: string }[];
  decisions: { reel_id: string; page_id: string; hook: string | null; mode: string | null; why: string | string[] | null }[];
}

const STEPS = [
  ['Look', 'For every shot it checks what is on screen (a pan, a chat, a notes app, a street) and lists the sounds that thing would really make.', 'built'],
  ['Find', 'It takes those sounds from the asset bank, like pictures. If one is missing it makes a free one and keeps it for next time.', 'built'],
  ['Decide', 'Music or no music, how loud, a cold open, a drop on the payoff, silence before the reveal.', 'built'],
  ['Music', 'Only ever from tracks you add (yours or licensed). Computer-made music is switched off for good.', 'built'],
  ['Rhythm mapping', "Borrow a song's timing without its audio, and put chops, clicks and whooshes on that beat.", 'not built'],
  ['Trending sounds', 'Know which sounds are rising on Instagram and TikTok and suggest one when you post.', 'not built'],
] as const;

export function EarsView() {
  const ears = useFactory<EarsData>('/ears', 10000);
  const d = ears.data;
  return (
    <>
      <PageHeader
        title="Ears"
        subtitle="How reels get their sound. What is on screen decides what you hear: a sizzle when a pan is shown, a ping when a chat bubble lands, typing when a note is written. Every NPC uses the same ears."
        actions={
          <Button asChild size="sm">
            <Link href="/assets?kind=music">
              <Music className="h-4 w-4" /> Add a music track
            </Link>
          </Button>
        }
      />
      {ears.error && !d ? <Notice tone="danger">{ears.error}</Notice> : null}
      {!d && !ears.error ? <Skeleton className="h-64" /> : null}
      {d ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <CardTitle>In the bank</CardTitle>
            <div className="flex gap-6">
              <div>
                <div className="text-3xl font-bold tabular-nums">{d.sounds}</div>
                <div className="text-xs text-fg-subtle">real sounds</div>
              </div>
              <div>
                <div className="text-3xl font-bold tabular-nums">{d.tracks.length}</div>
                <div className="text-xs text-fg-subtle">music tracks</div>
              </div>
            </div>
            {!d.tracks.length ? (
              <p className="mt-3 text-xs text-fg-muted">
                No music tracks yet, so reels use real sounds only. Add a track you own or have a licence for and the
                sound director will use it when a reel needs music.
              </p>
            ) : (
              <ul className="mt-3 space-y-1 text-xs text-fg-muted">
                {d.tracks.map((t) => (
                  <li key={t.id}>
                    <Link className="hover:text-fg" href={`/assets/${t.id}`}>{t.title}</Link>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-4 flex flex-wrap gap-1.5">
              {Object.entries(d.sound_words).map(([w, n]) => (
                <span key={w} className="rounded-full border border-line px-2 py-0.5 text-[11px] text-fg-muted">
                  {w} <span className="text-fg-subtle">×{n}</span>
                </span>
              ))}
            </div>
          </Card>
          <Card className="lg:col-span-2">
            <CardTitle>How it decides</CardTitle>
            <ol className="space-y-2">
              {STEPS.map(([title, text, status], i) => (
                <li key={title} className="flex gap-3 rounded-2xl border border-line p-3">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-bold">{i + 1}</span>
                  <div className="flex-1">
                    <div className="flex items-center gap-2 text-sm font-semibold">
                      {title}
                      {status === 'built' ? <Pill tone="approved">Works</Pill> : <Pill>Not built yet</Pill>}
                    </div>
                    <p className="text-xs text-fg-muted">{text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </Card>
          <Card className="lg:col-span-3">
            <CardTitle>Latest sound decisions</CardTitle>
            {d.decisions.length ? (
              <div className="space-y-2">
                {d.decisions.map((s) => (
                  <Link key={s.reel_id} href={`/reels/${s.reel_id}`} className="flex gap-3 rounded-2xl border border-line p-3 hover:border-line-strong">
                    <Volume2 className="mt-0.5 h-4 w-4 shrink-0 text-fg-muted" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2 text-sm font-semibold">
                        <span className="font-mono text-xs text-fg-subtle">{s.reel_id}</span>
                        {s.hook}
                        {s.mode ? <Pill>{s.mode}</Pill> : null}
                      </div>
                      <p className="mt-0.5 text-xs text-fg-muted">
                        {Array.isArray(s.why) ? s.why.join(' · ') : (s.why ?? 'no notes')}
                      </p>
                    </div>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="flex items-center gap-2 text-sm text-fg-muted">
                <Ear className="h-4 w-4" /> No reels with sound notes yet. Make a batch and they show up here.
              </p>
            )}
          </Card>
        </div>
      ) : null}
    </>
  );
}
