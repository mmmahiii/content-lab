'use client';

import { Clapperboard, Inbox, LayoutGrid, Sparkles } from 'lucide-react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';

import { countLanes } from '../_lib/reels';
import { useAllReels, useStudio } from './StudioData';

const NAV = [
  { href: '/studio', label: 'Create', icon: Sparkles },
  { href: '/studio/review', label: 'Review', icon: Inbox },
  { href: '/studio/pages', label: 'Pages', icon: LayoutGrid },
] as const;

function isActive(pathname: string, href: string) {
  return href === '/studio' ? pathname === '/studio' : pathname.startsWith(href);
}

function OrgPicker() {
  const { orgs, orgId, selectOrg } = useStudio();
  if (orgs.status !== 'ready' || orgs.data.length === 0) return null;
  if (orgs.data.length === 1) {
    return <p className="truncate text-sm text-fg-muted">{orgs.data[0]!.name}</p>;
  }
  return (
    <label className="block space-y-1">
      <span className="text-xs font-semibold uppercase tracking-[0.16em] text-fg-subtle">Org</span>
      <select
        value={orgId ?? ''}
        onChange={(event) => selectOrg(event.target.value)}
        className="h-9 w-full rounded-xl border border-line bg-ink px-2 text-sm text-fg"
      >
        {orgs.data.map((org) => (
          <option key={org.id} value={org.id}>
            {org.name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function StudioShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? '/studio';
  const { reels, loading } = useAllReels();
  const toReview = loading ? null : countLanes(reels).review;

  const links = NAV.map(({ href, label, icon: Icon }) => {
    const active = isActive(pathname, href);
    return (
      <Link
        key={href}
        href={href}
        aria-current={active ? 'page' : undefined}
        className={cn(
          'flex h-10 shrink-0 items-center gap-3 rounded-xl px-3 text-sm font-semibold transition-colors',
          active ? 'bg-white/10 text-fg' : 'text-fg-muted hover:bg-white/6 hover:text-fg',
        )}
      >
        <Icon className="h-4 w-4" aria-hidden />
        <span>{label}</span>
        {href === '/studio/review' && toReview ? (
          <span
            className="ml-auto rounded-full bg-accent px-2 py-0.5 text-xs font-bold text-accent-ink"
            aria-label={`${toReview} to review`}
          >
            {toReview}
          </span>
        ) : null}
      </Link>
    );
  });

  return (
    <div className="min-h-[100dvh] md:grid md:grid-cols-[15rem_1fr]">
      <aside className="sticky top-0 z-20 flex flex-col gap-4 border-b border-line bg-ink-sunken/90 px-4 py-3 backdrop-blur-md md:h-[100dvh] md:border-b-0 md:border-r md:py-6">
        <Link href="/studio" className="flex items-center gap-2">
          <span className="grid h-8 w-8 place-items-center rounded-xl bg-accent text-accent-ink">
            <Clapperboard className="h-4 w-4" aria-hidden />
          </span>
          <span className="leading-tight">
            <span className="block text-sm font-black">Content Lab</span>
            <span className="block text-xs font-semibold uppercase tracking-[0.16em] text-fg-subtle">
              Studio
            </span>
          </span>
        </Link>
        <nav
          aria-label="Studio"
          className="-mx-1 flex gap-1 overflow-x-auto px-1 md:flex-col md:overflow-visible"
        >
          {links}
        </nav>
        <div className="mt-auto hidden md:block">
          <OrgPicker />
        </div>
      </aside>
      <div className="min-w-0">{children}</div>
    </div>
  );
}
