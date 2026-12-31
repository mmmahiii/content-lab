'use client';

import {
  Boxes,
  CalendarDays,
  Ear,
  Eye,
  Clapperboard,
  Film,
  Gauge,
  GraduationCap,
  Heart,
  LayoutTemplate,
  Map as MapIcon,
  Palette,
  Repeat2,
  Settings,
  Sparkles,
  Users,
  Wand2,
} from 'lucide-react';
import { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

import { cn } from '@/lib/cn';

type Item = { href: string; label: string; icon: typeof Gauge; badge?: string };

const GROUPS: { title?: string; items: Item[] }[] = [
  {
    items: [
      { href: '/', label: 'NPCs', icon: Users, badge: 'new' },
      { href: '/create', label: 'Create', icon: Wand2, badge: 'new' },
      { href: '/routine', label: 'Routine', icon: CalendarDays, badge: 'new' },
      { href: '/reels', label: 'Reels', icon: Film },
      { href: '/reposts', label: 'Reposts', icon: Repeat2 },
    ],
  },
  {
    title: 'Senses',
    items: [
      { href: '/eyes', label: 'Eyes', icon: Eye },
      { href: '/ears', label: 'Ears', icon: Ear },
      { href: '/learn', label: 'Learning', icon: GraduationCap, badge: 'new' },
    ],
  },
  {
    title: 'Factory',
    items: [
      { href: '/pages', label: 'Pages', icon: Heart },
      { href: '/styles', label: 'Styles from reels', icon: Palette, badge: 'new' },
      { href: '/templates', label: 'Templates', icon: LayoutTemplate },
      { href: '/assets', label: 'Asset bank', icon: Boxes },
    ],
  },
  {
    title: 'Control',
    items: [
      { href: '/control', label: 'Control panel', icon: Gauge },
      { href: '/plan', label: 'The plan', icon: MapIcon },
      { href: '/settings', label: 'Settings', icon: Settings },
    ],
  },
  {
    title: 'Tools',
    items: [{ href: '/make', label: 'Quick Reel', icon: Clapperboard }],
  },
];

const UPDATED = process.env.NEXT_PUBLIC_APP_UPDATED;

export function updatedLabel(iso: string | undefined) {
  const date = iso ? new Date(iso) : null;
  if (!date || Number.isNaN(date.getTime())) return null;
  return `Updated ${date.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}`;
}

function isActive(pathname: string, href: string) {
  if (href === '/') return pathname === '/' || pathname.startsWith('/npcs');
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function LabNav() {
  const pathname = usePathname() ?? '/';
  const [menu, setMenu] = useState<string | null>(null);
  const open = menu === pathname;
  const link = (item: Item) => {
    const Icon = item.icon;
    const active = isActive(pathname, item.href);
    return (
      <Link
        key={item.href}
        onClick={() => setMenu(null)}
        href={item.href}
        aria-current={active ? 'page' : undefined}
        className={cn(
          'flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors',
          active ? 'bg-white/12 text-fg' : 'text-fg-muted hover:bg-white/6 hover:text-fg',
        )}
      >
        <Icon className="h-4 w-4" aria-hidden />
        {item.label}
        {item.badge ? (
          <span className="ml-auto hidden rounded-full bg-accent/15 px-1.5 text-[10px] font-semibold text-accent md:inline">
            {item.badge}
          </span>
        ) : null}
      </Link>
    );
  };
  return (
    <nav
      aria-label="Main"
      data-phone
      data-open={open}
      className="flex gap-1 overflow-x-auto border-b border-line px-3 py-2 md:sticky md:top-0 md:h-screen md:w-60 md:shrink-0 md:flex-col md:overflow-y-auto md:border-b-0 md:border-r md:px-3 md:py-5"
    >
      <Link href="/" className="mr-2 flex shrink-0 items-center gap-2 px-3 py-2 md:mb-3 md:mr-0">
        <Sparkles className="h-5 w-5 text-accent" aria-hidden />
        <span className="flex flex-col">
          <span className="text-[15px] font-bold tracking-tight">Content Lab</span>
          {updatedLabel(UPDATED) ? (
            <span suppressHydrationWarning className="text-[10px] font-medium text-fg-subtle">
              {updatedLabel(UPDATED)}
            </span>
          ) : null}
        </span>
      </Link>
      <button
        type="button"
        aria-expanded={open}
        className="ml-auto min-h-11 rounded-xl border border-line px-4 text-sm md:hidden"
        onClick={() => setMenu(open ? null : pathname)}
      >
        {open ? 'Close' : 'Menu'}
      </button>
      {GROUPS.map((g, i) => (
        <div key={g.title ?? i} className="contents md:block">
          {g.title ? (
            <div className="hidden px-3 pb-1 pt-4 text-[11px] font-semibold uppercase tracking-wider text-fg-subtle md:block">
              {g.title}
            </div>
          ) : null}
          {g.items.map(link)}
        </div>
      ))}
    </nav>
  );
}
