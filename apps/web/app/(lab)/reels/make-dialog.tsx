'use client';

import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Field, Modal, Notice, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory, type Template } from '@/lib/factory';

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
  const [templateId, setTemplateId] = useState('');
  const [count, setCount] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!templateId && data?.templates[0]) setTemplateId(data.templates[0].id);
  }, [data, templateId]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await sendJson('/reels/batch', 'POST', { template_id: templateId, count });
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
            {data?.templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.id})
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
          <Button variant="accent" onClick={submit} disabled={busy || !templateId}>
            {busy ? 'Starting…' : 'Make them'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
