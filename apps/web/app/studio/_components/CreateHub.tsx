'use client';

import { ArrowRight } from 'lucide-react';
import Link from 'next/link';

import { buttonVariants } from '@/components/ui/button';
import { cn } from '@/lib/cn';

import { CONTENT_TYPES } from '../_lib/content-types';
import { countLanes, type Lane } from '../_lib/reels';
import { Panel, WorkspaceHeader } from './Section';
import { useAllReels, useStudio } from './StudioData';

const PULSE: ReadonlyArray<{ lane: Lane; label: string }> = [
  { lane: 'review', label: 'To review' },
  { lane: 'approved', label: 'Ready to post' },
  { lane: 'posted', label: 'Posted' },
];

function Pulse() {
  const { pages } = useStudio();
  const { reels, loading, error } = useAllReels();
  const counts = countLanes(reels);
  const pageCount = pages.status === 'ready' ? pages.data.length : null;
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {PULSE.map(({ lane, label }) => (
        <Link
          key={lane}
          href={`/studio/review?lane=${lane}`}
          className="group rounded-[var(--radius-card)] border border-line bg-ink-raised px-5 py-4 transition-colors hover:border-line-strong"
        >
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-fg-subtle">
            {label}
          </p>
          <p className="mt-1 font-display text-3xl font-black tabular-nums">
            {loading || error ? '–' : counts[lane]}
          </p>
        </Link>
      ))}
      <Link
        href="/studio/pages"
        className="rounded-[var(--radius-card)] border border-line bg-ink-raised px-5 py-4 transition-colors hover:border-line-strong"
      >
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-fg-subtle">Pages</p>
        <p className="mt-1 font-display text-3xl font-black tabular-nums">{pageCount ?? '–'}</p>
      </Link>
    </div>
  );
}

export function CreateHub() {
  const [featured, ...rest] = CONTENT_TYPES;
  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-8 px-5 py-8 sm:px-8 sm:py-12">
      <WorkspaceHeader
        eyebrow="Create"
        title="What are we making?"
        body="Pick a format. Everything you make lands in Review before it goes anywhere. Nothing here posts on its own."
      />

      {featured ? (
        <Panel className="relative overflow-hidden p-6 sm:p-8">
          <div
            aria-hidden
            className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-accent/15 blur-3xl"
          />
          <div className="relative flex flex-wrap items-end justify-between gap-6">
            <div className="max-w-xl space-y-2">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-signal">
                Live · {featured.format}
              </p>
              <h2 className="font-display text-2xl font-black sm:text-3xl">{featured.title}</h2>
              <p className="text-fg-muted">{featured.pitch}</p>
              <p className="text-sm text-fg-subtle">{featured.cost}</p>
            </div>
            <Link
              href={featured.href ?? '/make'}
              className={cn(buttonVariants({ variant: 'accent', size: 'lg' }))}
            >
              Make a reel
              <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          </div>
        </Panel>
      ) : null}

      <section aria-labelledby="formats" className="space-y-3">
        <h2
          id="formats"
          className="text-sm font-semibold uppercase tracking-[0.16em] text-fg-subtle"
        >
          More formats
        </h2>
        <ul className="grid gap-3 sm:grid-cols-2">
          {rest.map((type) => (
            <li key={type.id}>
              <Panel className="flex h-full flex-col gap-3 p-5">
                <div className="flex items-center justify-between gap-3">
                  <h3 className="text-lg font-bold">{type.title}</h3>
                  <span className="rounded-full border border-line px-2.5 py-0.5 text-xs font-semibold text-fg-subtle">
                    {type.href ? 'Live' : 'Coming next'}
                  </span>
                </div>
                <p className="text-sm leading-relaxed text-fg-muted">{type.pitch}</p>
                <p className="mt-auto text-xs text-fg-subtle">
                  {type.format} · {type.cost}
                </p>
              </Panel>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="pulse" className="space-y-3">
        <h2 id="pulse" className="text-sm font-semibold uppercase tracking-[0.16em] text-fg-subtle">
          Across your pages
        </h2>
        <Pulse />
      </section>
    </main>
  );
}
