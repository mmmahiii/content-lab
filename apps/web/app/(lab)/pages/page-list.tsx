'use client';

import { Plus } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import {
  Card,
  Field,
  Modal,
  Notice,
  PageHeader,
  Pill,
  Skeleton,
  inputClass,
} from '@/components/lab/ui';
import { sendJson, useFactory, type Page } from '@/lib/factory';

const DNA_LABELS = {
  none: 'No Page DNA yet',
  draft: 'Page DNA to approve',
  approved: 'Page DNA approved',
};

export function PageList() {
  const router = useRouter();
  const { data, error } = useFactory<{ pages: Page[] }>('/pages');
  const [adding, setAdding] = useState(false);
  const [handle, setHandle] = useState('@lovedripworld');
  const [problem, setProblem] = useState<string | null>(null);

  const add = async () => {
    setProblem(null);
    try {
      const page = await sendJson<Page>('/pages', 'POST', { handle });
      router.push(`/pages/${page.id}`);
    } catch (err) {
      setProblem((err as Error).message);
    }
  };

  return (
    <>
      <PageHeader
        title="Pages"
        subtitle="Each page has its own identity (Page DNA) and recurring cast. The pilot is one page, @lovedripworld: 3 reels a day for 7 days, posted by you, with the numbers typed in after 48 hours."
        actions={
          <Button size="sm" variant="primary" onClick={() => setAdding(true)}>
            <Plus className="h-4 w-4" /> Add page
          </Button>
        }
      />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {!data && !error ? <Skeleton className="h-32" /> : null}
      {data && !data.pages.length ? (
        <Card>
          <h2 className="text-lg font-bold">Start the pilot</h2>
          <p className="mb-4 mt-1 max-w-xl text-sm text-fg-muted">
            Add @lovedripworld, share a few screenshots and captions from it, and the factory writes
            its Page DNA for you to check.
          </p>
          <Button variant="accent" onClick={() => setAdding(true)}>
            <Plus className="h-4 w-4" /> Add @lovedripworld
          </Button>
        </Card>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
        {data?.pages.map((p) => (
          <Link key={p.id} href={`/pages/${p.id}`}>
            <Card className="h-full transition-colors hover:border-line-strong">
              <div className="mb-1 flex items-center justify-between text-xs text-fg-subtle">
                <span className="font-mono">{p.id}</span>
                <span className="flex gap-1.5">
                  {p.status === 'paused' ? <Pill tone="rejected">Paused</Pill> : null}
                  <Pill tone={p.dna_status === 'approved' ? 'approved' : 'draft'}>
                    {DNA_LABELS[p.dna_status]}
                  </Pill>
                </span>
              </div>
              <h2 className="text-xl font-bold">{p.handle}</h2>
              <p className="mt-1 line-clamp-2 text-sm text-fg-muted">
                {p.dna?.niche || 'Instagram'}
              </p>
              <p className="mt-3 text-xs text-fg-subtle">
                {p.daily_target} reels a day · {p.characters ?? 0} cast
                {p.pilot_start ? ` · pilot started ${p.pilot_start}` : ''}
              </p>
            </Card>
          </Link>
        ))}
      </div>
      <Modal open={adding} title="Add a page" onClose={() => setAdding(false)}>
        <div className="space-y-4">
          <Field label="Instagram handle">
            <input
              className={inputClass}
              value={handle}
              onChange={(e) => setHandle(e.target.value)}
            />
          </Field>
          {problem ? <Notice tone="danger">{problem}</Notice> : null}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAdding(false)}>
              Cancel
            </Button>
            <Button variant="accent" onClick={add}>
              Add
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
