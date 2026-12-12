'use client';

import Link from 'next/link';

import { Button, buttonVariants } from '@/components/ui/button';
import { cn } from '@/lib/cn';

import { countLanes } from '../_lib/reels';
import type { Page } from '../_lib/types';
import { Notice, Panel, Shimmer, WorkspaceHeader } from './Section';
import { useStudio } from './StudioData';

function PageCard({ page }: { page: Page }) {
  const { reels } = useStudio();
  const list = reels.status === 'ready' ? reels.data[page.id] : undefined;
  const counts = Array.isArray(list) ? countLanes(list) : null;
  const niche = page.metadata.niche;
  const audience = page.metadata.persona?.audience;
  const pillars = page.metadata.persona?.content_pillars ?? [];

  const stats = [
    { label: 'To review', value: counts?.review },
    { label: 'Ready', value: counts?.approved },
    { label: 'Posted', value: counts?.posted },
  ];

  return (
    <Panel className="flex h-full flex-col gap-4 p-5">
      <div className="space-y-1">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="text-lg font-bold">{page.display_name}</h2>
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-fg-subtle">
            {page.platform}
          </span>
        </div>
        <p className="text-sm text-fg-muted">
          {[page.handle ? `@${page.handle.replace(/^@/, '')}` : null, niche]
            .filter(Boolean)
            .join(' · ') || 'No niche set'}
        </p>
        {audience ? <p className="text-sm text-fg-subtle">For {audience}</p> : null}
      </div>
      {pillars.length > 0 ? (
        <ul className="flex flex-wrap gap-1.5">
          {pillars.slice(0, 4).map((pillar) => (
            <li
              key={pillar}
              className="rounded-full bg-white/6 px-2.5 py-0.5 text-xs text-fg-muted"
            >
              {pillar}
            </li>
          ))}
        </ul>
      ) : null}
      <dl className="grid grid-cols-3 gap-2">
        {stats.map((stat) => (
          <div key={stat.label} className="rounded-xl bg-ink-sunken px-3 py-2">
            <dt className="text-[11px] font-semibold uppercase tracking-[0.12em] text-fg-subtle">
              {stat.label}
            </dt>
            <dd className="font-display text-xl font-black tabular-nums">
              {stat.value ?? (Array.isArray(list) || reels.status === 'loading' ? '–' : '!')}
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-auto flex gap-2">
        <Link href="/make" className={cn(buttonVariants({ variant: 'accent', size: 'sm' }))}>
          Make a reel
        </Link>
        <Link
          href="/studio/review"
          className={cn(buttonVariants({ variant: 'ghost', size: 'sm' }))}
        >
          Review
        </Link>
      </div>
    </Panel>
  );
}

export function PagesView() {
  const { pages, orgs, refresh } = useStudio();
  const orgError =
    orgs.status === 'error'
      ? orgs.message
      : orgs.status === 'ready' && orgs.data.length === 0
        ? 'No orgs found. Seed an org in the database first.'
        : null;

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-6 px-5 py-8 sm:px-8 sm:py-12">
      <WorkspaceHeader
        eyebrow="Pages"
        title="Your pages"
        body="Each page has its own niche and voice. Quick Reel writes hooks for the page you pick."
      />
      {orgError || pages.status === 'error' ? (
        <Notice
          tone="danger"
          action={
            <Button size="sm" onClick={refresh}>
              Try again
            </Button>
          }
        >
          {orgError ?? (pages.status === 'error' ? pages.message : '')}
        </Notice>
      ) : pages.status === 'loading' ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <Shimmer className="h-56" />
          <Shimmer className="h-56" />
        </div>
      ) : pages.data.length === 0 ? (
        <Notice>
          No pages yet. Create one through the API (POST /orgs/:org/pages) or run the seed script.
        </Notice>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {pages.data.map((page) => (
            <li key={page.id}>
              <PageCard page={page} />
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
