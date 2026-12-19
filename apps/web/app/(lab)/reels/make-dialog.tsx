'use client';

import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Field, Modal, Notice, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory, type Page, type Template } from '@/lib/factory';

const MIX = 'mix';

export function MakeReelsDialog({
  open,
  onClose,
  onQueued,
}: {
  open: boolean;
  onClose: () => void;
  onQueued: () => void;
}) {
  const notify = useToast();
  const { data } = useFactory<{ templates: Template[] }>(open ? '/templates?status=active' : null);
  const pages = useFactory<{ pages: Page[] }>(open ? '/pages' : null);
  const [templateId, setTemplateId] = useState(MIX);
  const [pageId, setPageId] = useState<string | null>(null);
  const [topic, setTopic] = useState('');
  const needsTopic = !!data?.templates.find((t) => t.id === templateId)?.spec.cards;
  const [count, setCount] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const usable = (pages.data?.pages ?? []).filter(
    (p) => p.status === 'active' && p.dna_status === 'approved',
  );
  useEffect(() => {
    // Default to the test page when there is one.
    if (pageId === null && pages.data) {
      const test = usable.find((p) => p.test_page);
      setPageId(test ? test.id : '');
    }
  }, [pages.data, pageId, usable]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await sendJson('/reels/batch', 'POST', {
        template_id: templateId,
        count,
        ...(needsTopic ? { brief: { topic: topic.trim(), kind: 'text' } } : {}),
        page_id: pageId || null,
      });
      notify(`Making ${count} reel${count > 1 ? 's' : ''}`, 'success');
      onQueued();
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title="Make reels" onClose={onClose}>
      <div className="space-y-4">
        <Field label="Template">
          <select
            className={inputClass}
            value={templateId}
            onChange={(e) => setTemplateId(e.target.value)}
          >
            <option value={MIX}>Let the system choose a text template</option>
            {data?.templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.id})
              </option>
            ))}
          </select>
        </Field>
        {needsTopic && (
          <Field label="Topic">
            <input
              className={inputClass}
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              maxLength={300}
            />
          </Field>
        )}
        <Field label="For" hint="A page's reels use its couple, places and voice.">
          <select
            className={inputClass}
            value={pageId ?? ''}
            onChange={(e) => setPageId(e.target.value)}
          >
            <option value="">No page (generic)</option>
            {usable.map((p) => (
              <option key={p.id} value={p.id}>
                {p.handle}
                {p.test_page ? ' (test page)' : ''}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label="How many"
          hint="Each reel gets its own hook and plan, and reuses parts from the asset bank where it can."
        >
          <select
            className={inputClass}
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
          >
            {[1, 2, 3, 4, 5, 6, 9, 12].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </Field>
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="accent"
            onClick={submit}
            disabled={busy || !templateId || (needsTopic && !topic.trim())}
          >
            {busy ? 'Starting…' : 'Make them'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
