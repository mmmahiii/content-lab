'use client';

import { ArrowLeft, Wand2 } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, CardTitle, Field, Notice, PageHeader, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import { sendJson, useFactory, type Template, type TemplateSpec } from '@/lib/factory';

import { TemplateEditor } from '../editor';

export function NewTemplate() {
  const router = useRouter();
  const notify = useToast();
  const templates = useFactory<{ templates: Template[] }>('/templates');
  const [description, setDescription] = useState('');
  const [name, setName] = useState('');
  const [spec, setSpec] = useState<TemplateSpec | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const draft = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await sendJson<{ spec: TemplateSpec; source: string }>(
        '/templates/draft',
        'POST',
        { description },
      );
      setSpec(res.spec);
      setSource(res.source);
      setName(res.spec.reel_type.slice(0, 60));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const save = async () => {
    if (!spec) return;
    setBusy(true);
    try {
      const t = await sendJson<Template>('/templates', 'POST', { name, description, spec });
      notify(`${t.name} saved`, 'success');
      router.push(`/templates/${t.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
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
        title="New template"
        subtitle="Describe the reel type in your own words. You'll get a full template to check and adjust before saving."
      />
      {!spec ? (
        <Card className="max-w-3xl">
          <Field label="Describe the reel type">
            <textarea
              className={cn(inputClass, 'min-h-36')}
              placeholder="e.g. Soft-luxury couple POV. The first line is a secret she's keeping about him, then two lines that build it, ending on something people tag their partner in. Quiet expensive places, warm film look, slow camera, 10 seconds."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </Field>
          {error ? (
            <div className="mt-3">
              <Notice tone="danger">{error}</Notice>
            </div>
          ) : null}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2 text-sm text-fg-muted">
              Or start from:
              {templates.data?.templates.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className="text-accent hover:underline"
                  onClick={() => {
                    setSpec(t.spec);
                    setName(`${t.name} (copy)`);
                    setSource('copy');
                  }}
                >
                  {t.name}
                </button>
              ))}
            </div>
            <Button
              variant="primary"
              onClick={draft}
              disabled={busy || description.trim().length < 10}
            >
              <Wand2 className="h-4 w-4" /> {busy ? 'Drafting…' : 'Draft the template'}
            </Button>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          {source === 'built-in' ? (
            <Notice tone="accent">
              Drafted without Claude (no key yet), so this is a starting shape. Adjust it below.
            </Notice>
          ) : null}
          <Card>
            <Field label="Template name">
              <input
                className={inputClass}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </Field>
          </Card>
          <TemplateEditor spec={spec} onChange={setSpec} />
          {error ? <Notice tone="danger">{error}</Notice> : null}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setSpec(null)}>
              Start again
            </Button>
            <Button variant="primary" onClick={save} disabled={busy || !name.trim()}>
              Save template
            </Button>
          </div>
        </div>
      )}
    </>
  );
}
