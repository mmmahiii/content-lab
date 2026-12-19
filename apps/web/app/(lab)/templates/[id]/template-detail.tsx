'use client';

import { ArrowLeft, Clapperboard } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';
import { cn } from '@/lib/cn';
import { Card, Field, Notice, PageHeader, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory, type Template, type TemplateSpec } from '@/lib/factory';

import { Builder } from '../builder/builder';
import { TemplateEditor } from '../editor';
import { sceneLabel } from '../scenes';

export function TemplateDetail({ id }: { id: string }) {
  const router = useRouter();
  const notify = useToast();
  const { data, error, reload } = useFactory<Template>(`/templates/${id}`);
  const [spec, setSpec] = useState<TemplateSpec | null>(null);
  const [name, setName] = useState('');
  const [count, setCount] = useState(3);

  useEffect(() => {
    if (data) {
      setSpec(data.spec);
      setName(data.name);
    }
  }, [data]);

  if (error && !data) return <Notice tone="danger">{error}</Notice>;
  if (!data || !spec) return <Skeleton className="h-96" />;
  if (data.spec.cards) return <Builder initial={data.spec.cards} saved={data} />;
  const dirty = name !== data.name || JSON.stringify(spec) !== JSON.stringify(data.spec);

  const save = async () => {
    try {
      const t = await sendJson<Template>(`/templates/${id}`, 'PATCH', { name, spec });
      notify(`Saved as version ${t.version}`, 'success');
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const setStatus = async (status: string) => {
    await sendJson(`/templates/${id}`, 'PATCH', { status });
    reload();
  };
  const make = async () => {
    try {
      await sendJson('/reels/batch', 'POST', { template_id: id, count });
      notify(`Making ${count} reel${count > 1 ? 's' : ''}`, 'success');
      router.push('/reels');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };

  return (
    <>
      <Link
        href="/templates"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" /> Templates
      </Link>
      <PageHeader
        title={data.name}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono">{data.id}</span> · version {data.version}
            <Pill>{sceneLabel(spec.beats.length)}</Pill>
            {data.status !== 'active' ? <Pill>{data.status}</Pill> : null}
          </span>
        }
        actions={
          <>
            {data.status === 'active' ? (
              <Button size="sm" variant="ghost" onClick={() => setStatus('archived')}>
                Archive
              </Button>
            ) : (
              <Button size="sm" variant="ghost" onClick={() => setStatus('active')}>
                Use again
              </Button>
            )}
            <select
              aria-label="How many reels"
              className={cn(inputClass, 'w-20')}
              value={count}
              onChange={(e) => setCount(Number(e.target.value))}
            >
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
            <Button
              size="sm"
              variant="accent"
              onClick={make}
              disabled={data.status !== 'active' || dirty}
            >
              <Clapperboard className="h-4 w-4" /> Make reels
            </Button>
          </>
        }
      />
      {dirty ? (
        <div className="sticky top-2 z-10 mb-4">
          <Notice tone="accent">
            <span className="flex flex-wrap items-center justify-between gap-3">
              Unsaved changes. Saving makes a new version; reels already made keep the version they
              used.
              <Button size="sm" variant="primary" onClick={save}>
                Save
              </Button>
            </span>
          </Notice>
        </div>
      ) : null}
      <Card className="mb-4">
        <Field label="Template name">
          <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
      </Card>
      <TemplateEditor spec={spec} onChange={setSpec} />
    </>
  );
}
