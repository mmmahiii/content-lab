'use client';

import { Plus } from 'lucide-react';
import { useState } from 'react';
import Link from 'next/link';

import { Button } from '@/components/ui/button';
import { Card, Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { useFactory, type Template } from '@/lib/factory';

import { BeatBar } from './beat-bar';
import { ReelThumb } from './builder/reel-view';
import { sceneLabel } from './scenes';

function scenes(t: Template) {
  return sceneLabel(t.spec.cards?.scenes.length ?? t.spec.beats.length);
}

export function TemplateList() {
  const { data, error } = useFactory<{ templates: Template[] }>('/templates');
  const [filter, setFilter] = useState('All');
  const visible = data?.templates.filter((t) => filter === 'All' || scenes(t) === filter);
  return (
    <>
      <PageHeader
        title="Templates"
        subtitle="Design a reel once, then reuse it with fresh writing for each topic."
        actions={
          <Button asChild size="sm" variant="accent">
            <Link href="/templates/builder">
              <Plus size={16} /> New template
            </Link>
          </Button>
        }
      />
      <div role="group" aria-label="Filter by scenes" className="mb-4 flex flex-wrap gap-2">
        {['All', 'Single-scene', 'Multi-scene'].map((label) => (
          <Button
            key={label}
            size="sm"
            variant={label === filter ? 'primary' : 'glass'}
            aria-pressed={label === filter}
            onClick={() => setFilter(label)}
          >
            {label}
          </Button>
        ))}
      </div>
      {visible?.length === 0 && <Notice>No matching templates yet.</Notice>}
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {!data && !error ? <Skeleton className="h-40" /> : null}
      <div className="grid gap-4 md:grid-cols-2">
        {visible?.map((t) => (
          <Link key={t.id} href={`/templates/${t.id}`}>
            <Card className="flex h-full gap-5 transition-colors hover:border-line-strong">
              {t.spec.cards && t.spec.cards.style !== 'pictures' ? (
                <div className="w-28 shrink-0 self-start overflow-hidden rounded-xl">
                  <ReelThumb deck={t.spec.cards} />
                </div>
              ) : null}
              <div className="min-w-0 flex-1">
                <div className="mb-1 flex items-center justify-between gap-2 text-xs text-fg-subtle">
                  <span className="font-mono">
                    {t.id} · v{t.version}
                  </span>
                  <span className="flex gap-1.5">
                    {t.status !== 'active' ? <Pill>{t.status}</Pill> : null}
                    {t.spec.cards?.style === 'pictures' ? <Pill>Still pictures</Pill> : null}
                    <Pill>{scenes(t)}</Pill>
                    <Pill>{t.reels ?? 0} reels</Pill>
                  </span>
                </div>
                <h2 className="text-lg font-bold">{t.name}</h2>
                <p className="mb-4 line-clamp-2 text-sm text-fg-muted">
                  {t.spec.summary || t.spec.reel_type}
                </p>
                <BeatBar beats={t.spec.beats} />
              </div>
            </Card>
          </Link>
        ))}
      </div>
    </>
  );
}
