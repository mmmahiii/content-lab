'use client';

import {
  Boxes,
  Eye,
  Clapperboard,
  Film,
  Gauge,
  Heart,
  LayoutTemplate,
  Settings,
  Sparkles,
} from 'lucide-react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

import { cn } from '@/lib/cn';

const ITEMS = [
  { href: '/', label: 'Control panel', icon: Gauge },
  { href: '/pages', label: 'Pages', icon: Heart },
  { href: '/reels', label: 'Reels', icon: Film },
  { href: '/eyes', label: 'Eyes', icon: Eye },
  { href: '/templates', label: 'Templates', icon: LayoutTemplate },
  { href: '/assets', label: 'Asset bank', icon: Boxes },
] as const;

const TOOLS = [
  { href: '/make', label: 'Quick Reel', icon: Clapperboard },
  { href: '/settings', label: 'Settings', icon: Settings },
] as const;

function isActive(pathname: string, href: string) {
  return href === '/' ? pathname === '/' : pathname === href || pathname.startsWith(`${href}/`);
}

export function LabNav() {
  const pathname = usePathname() ?? '/';
  const link = (item: { href: string; label: string; icon: typeof Gauge }) => {
    const Icon = item.icon;
    const active = isActive(pathname, item.href);
    return (
      <Link
        key={item.href}
        href={item.href}
        aria-current={active ? 'page' : undefined}
        className={cn(
          'flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-colors',
          active ? 'bg-white/12 text-fg' : 'text-fg-muted hover:bg-white/6 hover:text-fg',
        )}
      >
        <Icon className="h-4 w-4" aria-hidden />
        {item.label}
      </Link>
    );
  };
  return (
    <nav
      aria-label="Main"
      className="flex gap-1 overflow-x-auto border-b border-line px-3 py-2 md:sticky md:top-0 md:h-screen md:w-60 md:shrink-0 md:flex-col md:overflow-visible md:border-b-0 md:border-r md:px-3 md:py-5"
    >
      <Link href="/" className="mr-2 flex shrink-0 items-center gap-2 px-3 py-2 md:mb-4 md:mr-0">
        <Sparkles className="h-5 w-5 text-accent" aria-hidden />
        <span className="text-[15px] font-bold tracking-tight">Content Lab</span>
      </Link>
      {ITEMS.map(link)}
      <div className="hidden px-3 pb-1 pt-5 text-[11px] font-semibold uppercase tracking-wider text-fg-subtle md:block">
        Tools
      </div>
      {TOOLS.map(link)}
    </nav>
  );
}
