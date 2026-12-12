import type { ReactNode } from 'react';

import { cn } from '@/lib/cn';

/** Page heading used by every Studio workspace. */
export function WorkspaceHeader({
  eyebrow,
  title,
  body,
  actions,
}: {
  eyebrow: string;
  title: string;
  body?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-fg-subtle">{eyebrow}</p>
        <h1 className="font-display text-3xl font-black leading-tight sm:text-4xl">{title}</h1>
        {body ? <p className="max-w-2xl text-fg-muted">{body}</p> : null}
      </div>
      {actions}
    </header>
  );
}

export function Panel({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={cn('rounded-[var(--radius-card)] border border-line bg-ink-raised', className)}>
      {children}
    </div>
  );
}

/** Loading / empty / error notice with the same footprint, so views never jump. */
export function Notice({
  tone = 'neutral',
  children,
  action,
}: {
  tone?: 'neutral' | 'danger';
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div
      role={tone === 'danger' ? 'alert' : 'status'}
      className={cn(
        'flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-card)] border px-5 py-4 text-sm',
        tone === 'danger'
          ? 'border-danger/40 bg-danger/10 text-danger'
          : 'border-line bg-ink-raised text-fg-muted',
      )}
    >
      <span>{children}</span>
      {action}
    </div>
  );
}

export function Shimmer({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn(
        'animate-shimmer rounded-[var(--radius-card)] bg-[linear-gradient(90deg,rgb(255_255_255/0.04),rgb(255_255_255/0.09),rgb(255_255_255/0.04))] bg-[length:200%_100%]',
        className,
      )}
    />
  );
}
