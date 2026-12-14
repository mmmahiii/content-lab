'use client';

import { ArrowLeft, Check, Pause, Play } from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';

import { Button } from '@/components/ui/button';
import { Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import { sendJson, useFactory, type PageDetail } from '@/lib/factory';

import { CastTab } from './cast';
import { DnaTab } from './dna';
import { ResultsTab } from './results';
import { TodayTab } from './today';

const TABS = [
  { key: 'today', label: 'Pilot' },
  { key: 'dna', label: 'Page DNA' },
  { key: 'cast', label: 'Cast' },
  { key: 'results', label: 'Results' },
] as const;

type TabKey = (typeof TABS)[number]['key'];

function SetupSteps({ page, go }: { page: PageDetail; go: (tab: TabKey) => void }) {
  const steps: { label: string; done: boolean; tab: TabKey }[] = [
    { label: 'Share some posts', done: page.sources.length > 0, tab: 'dna' },
    { label: 'Approve the Page DNA', done: page.dna_status === 'approved', tab: 'dna' },
    {
      label: 'Approve the couple',
      done: page.characters.some((c) => c.status === 'approved'),
      tab: 'cast',
    },
  ];
  if (steps.every((s) => s.done)) return null;
  return (
    <ol className="mb-5 grid gap-2 sm:grid-cols-3">
      {steps.map((s, i) => (
        <li key={s.label}>
          <button
            type="button"
            onClick={() => go(s.tab)}
            className={cn(
              'flex w-full items-center gap-3 rounded-2xl border p-3 text-left text-sm',
              s.done
                ? 'border-signal/30 bg-signal/5 text-fg-muted'
                : 'border-line hover:border-line-strong',
            )}
          >
            <span
              className={cn(
                'flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold',
                s.done ? 'bg-signal text-ink' : 'bg-white/10 text-fg',
              )}
            >
              {s.done ? <Check className="h-3.5 w-3.5" /> : i + 1}
            </span>
            {s.label}
          </button>
        </li>
      ))}
    </ol>
  );
}

export function PageDetailView({ id }: { id: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const notify = useToast();
  const { data, error, reload } = useFactory<PageDetail>(`/pages/${id}`);
  const ready =
    data && data.dna_status === 'approved' && data.characters.some((c) => c.status === 'approved');
  const tab = (params.get('tab') as TabKey | null) ?? (ready ? 'today' : 'dna');
  const go = (next: TabKey) => router.replace(`/pages/${id}?tab=${next}`, { scroll: false });

  if (error && !data) return <Notice tone="danger">{error}</Notice>;
  if (!data) return <Skeleton className="h-96" />;

  const togglePause = async () => {
    const status = data.status === 'paused' ? 'active' : 'paused';
    await sendJson(`/pages/${id}`, 'PATCH', { status });
    notify(
      status === 'paused' ? `${data.handle} paused` : `${data.handle} running again`,
      'success',
    );
    reload();
  };

  return (
    <>
      <Link
        href="/pages"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" /> Pages
      </Link>
      <PageHeader
        title={data.handle}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {data.status === 'paused' ? (
              <Pill tone="rejected">Paused</Pill>
            ) : (
              <Pill tone="approved">Active</Pill>
            )}
            {data.test_page_of ? <Pill tone="neutral">Test page</Pill> : null}
            <span>{data.dna?.niche || 'Instagram'}</span>
          </span>
        }
        actions={
          <Button
            size="sm"
            variant={data.status === 'paused' ? 'accent' : 'glass'}
            onClick={togglePause}
          >
            {data.status === 'paused' ? (
              <Play className="h-4 w-4" />
            ) : (
              <Pause className="h-4 w-4" />
            )}
            {data.status === 'paused' ? 'Resume page' : 'Pause page'}
          </Button>
        }
      />
      {data.status === 'paused' ? (
        <div className="mb-4">
          <Notice tone="accent">
            This page is paused. No new reels are made for it until you resume.
          </Notice>
        </div>
      ) : null}
      {data.test_page_of ? (
        <div className="mb-4">
          <Notice tone="accent">
            Test page. It borrows {data.test_page_of}&apos;s couple, pictures and Page DNA, and
            makes a mix of every template, so you can judge reel quality cheaply. Nothing made here
            is meant for posting.
          </Notice>
        </div>
      ) : null}
      <SetupSteps page={data} go={go} />
      <div role="tablist" className="mb-5 flex gap-1 overflow-x-auto border-b border-line">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            type="button"
            aria-selected={tab === t.key}
            onClick={() => go(t.key)}
            className={cn(
              '-mb-px shrink-0 border-b-2 px-4 py-2.5 text-sm font-semibold',
              tab === t.key
                ? 'border-accent text-fg'
                : 'border-transparent text-fg-muted hover:text-fg',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === 'today' ? <TodayTab page={data} onChange={reload} /> : null}
      {tab === 'dna' ? <DnaTab page={data} onChange={reload} /> : null}
      {tab === 'cast' ? <CastTab page={data} onChange={reload} /> : null}
      {tab === 'results' ? <ResultsTab page={data} /> : null}
    </>
  );
}
