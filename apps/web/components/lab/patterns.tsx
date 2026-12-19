'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

import { Card, CardTitle, inputClass, Notice, Pill, Skeleton } from '@/components/lab/ui';
import { useFactory, type Page, type ReelDetail, type ScriptPattern } from '@/lib/factory';

const labels = {
  hook: 'Hook',
  pacing: 'Pacing',
  payoff: 'Payoff',
  retention: 'Retention',
} as const;

export function PatternLibrary({ refresh }: { refresh: unknown }) {
  const [page, setPage] = useState('');
  const [kind, setKind] = useState<ScriptPattern['kind']>('hook');
  const pages = useFactory<{ pages: Page[] }>('/pages');
  const { data, loading, error, reload } = useFactory<{ patterns: ScriptPattern[] }>(
    '/studio/patterns' + (page ? `?page_id=${encodeURIComponent(page)}` : ''),
  );
  useEffect(() => {
    if (refresh) reload();
  }, [refresh, reload]);
  const items = data?.patterns.filter((p) => p.kind === kind) ?? [];
  return (
    <Card>
      <CardTitle>Pattern library</CardTitle>
      <p className="mb-3 text-sm text-fg-muted">
        Hooks and screenshots suggest ideas to try. Posted reels with recorded retention also show
        which timings and endings appeared in those scripts.
      </p>
      <select
        aria-label="Patterns for page"
        className={inputClass}
        value={page}
        onChange={(e) => setPage(e.target.value)}
      >
        <option value="">All pages</option>
        {pages.data?.pages.map((p) => (
          <option key={p.id} value={p.id}>
            {p.handle}
          </option>
        ))}
      </select>
      <div className="my-3 flex flex-wrap gap-2">
        {(Object.keys(labels) as ScriptPattern['kind'][]).map((k) => (
          <button
            key={k}
            aria-pressed={kind === k}
            className={`rounded-full px-3 py-2 text-xs font-bold ${kind === k ? 'bg-accent text-accent-ink' : 'bg-white/5 text-fg-muted'}`}
            onClick={() => setKind(k)}
          >
            {labels[k]}
          </button>
        ))}
      </div>
      {error ? (
        <Notice tone="danger">{error}</Notice>
      ) : loading && !data ? (
        <Skeleton className="h-24" />
      ) : items.length ? (
        items.map((p) => (
          <details key={p.id} className="border-t border-line py-3 text-sm">
            <summary className="cursor-pointer font-semibold">
              {p.label}{' '}
              <span className="ml-1 text-xs font-normal text-fg-muted">
                {p.count} {p.count === 1 ? 'example' : 'examples'} · {p.posted} posted
              </span>
            </summary>
            <p className="mt-2 text-signal">{p.guide}</p>
            {p.examples.map((example, i) => (
              <blockquote key={i} className="mt-3 border-l-2 border-line-strong pl-3 text-fg-muted">
                {example}
              </blockquote>
            ))}
          </details>
        ))
      ) : (
        <p className="text-sm text-fg-muted">
          No examples for this group yet. Add hooks or screenshots above.
        </p>
      )}
    </Card>
  );
}

export function ReelPatterns({ patterns }: { patterns: ReelDetail['recipe']['patterns'] }) {
  if (!patterns?.length) return null;
  return (
    <Card>
      <CardTitle>Patterns in this reel</CardTitle>
      <p className="mb-3 text-xs text-fg-muted">
        These were found in the finished script. A planner badge means the planner also requested
        that pattern.
      </p>
      <ul className="space-y-4 text-sm">
        {patterns.map((p) => (
          <li key={p.id}>
            <div className="flex flex-wrap items-center gap-2">
              <Pill>{labels[p.kind]}</Pill>
              <strong>{p.label}</strong>
              {p.supplied && <Pill tone="approved">Planner</Pill>}
            </div>
            <p className="mt-1">{p.cue}</p>
            <details className="mt-1 text-xs text-fg-muted">
              <summary className="cursor-pointer">Learning example</summary>
              <p className="mt-1">{p.examples[0]}</p>
            </details>
          </li>
        ))}
      </ul>
      <Link className="mt-4 inline-block text-sm text-accent" href="/learn">
        View pattern library
      </Link>
    </Card>
  );
}
