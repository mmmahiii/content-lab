'use client';

import { Plus } from 'lucide-react';
import Link from 'next/link';

import { Button } from '@/components/ui/button';
import { Card, Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { useFactory, type Template } from '@/lib/factory';

import { BeatBar } from './beat-bar';

export function TemplateList() {
  const { data, error } = useFactory<{ templates: Template[] }>('/templates');
  return (
    <>
      <PageHeader
        title="Templates"
        subtitle="Define a reel type once and the factory makes it in bulk. Describe it in plain English, or edit one that's already here. Any format, style or genre can be a template."
        actions={
          <>
            <Button asChild size="sm" variant="accent">
              <Link href="/templates/builder">Template builder</Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/templates/new">
                <Plus className="h-4 w-4" /> New template
              </Link>
            </Button>
          </>
        }
      />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {!data && !error ? <Skeleton className="h-40" /> : null}
      <div className="grid gap-4 md:grid-cols-2">
        {data?.templates.map((t) => (
          <Link key={t.id} href={`/templates/${t.id}`}>
            <Card className="h-full transition-colors hover:border-line-strong">
              <div className="mb-1 flex items-center justify-between gap-2 text-xs text-fg-subtle">
                <span className="font-mono">
                  {t.id} · v{t.version}
                </span>
                <span className="flex gap-1.5">
                  {t.status !== 'active' ? <Pill>{t.status}</Pill> : null}
                  <Pill>{t.reels ?? 0} reels</Pill>
                </span>
              </div>
              <h2 className="text-lg font-bold">{t.name}</h2>
              <p className="mb-4 line-clamp-2 text-sm text-fg-muted">
                {t.spec.summary || t.spec.reel_type}
              </p>
              <BeatBar beats={t.spec.beats} />
            </Card>
          </Link>
        ))}
      </div>
    </>
  );
}
