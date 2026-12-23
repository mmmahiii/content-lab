'use client';

import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Field, Modal, Notice, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { factoryFetch, sendJson } from '@/lib/factory';

function localNow() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

export function PostedDialog({
  reelId,
  onClose,
  onDone,
}: {
  reelId: string | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const notify = useToast();
  const [url, setUrl] = useState('');
  const [when, setWhen] = useState(localNow);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (!reelId) return;
    setBusy(true);
    setError(null);
    try {
      await sendJson(`/reels/${reelId}/posted`, 'POST', {
        post_url: url,
        posted_at: new Date(when).toISOString(),
      });
      notify('Marked as posted. Add its numbers after 48 hours.', 'success');
      setUrl('');
      onDone();
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={Boolean(reelId)} title={`Mark ${reelId ?? ''} as posted`} onClose={onClose}>
      <div className="space-y-4">
        <Field label="Link to the post" hint="Optional, but it makes the 48-hour check quicker.">
          <input
            className={inputClass}
            placeholder="https://www.instagram.com/reel/…"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </Field>
        <Field label="When it went up">
          <input
            type="datetime-local"
            className={inputClass}
            value={when}
            max={localNow()}
            onChange={(e) => setWhen(e.target.value)}
          />
        </Field>
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="accent" onClick={submit} disabled={busy}>
            Mark posted
          </Button>
        </div>
      </div>
    </Modal>
  );
}

const RESULT_FIELDS: { key: string; label: string; hint?: string; step?: string }[] = [
  { key: 'views', label: 'Views' },
  { key: 'reach', label: 'Accounts reached' },
  { key: 'likes', label: 'Likes' },
  { key: 'comments', label: 'Comments' },
  { key: 'shares', label: 'Shares / sends' },
  { key: 'saves', label: 'Saves' },
  { key: 'follows', label: 'Follows' },
  { key: 'avg_watch_seconds', label: 'Average watch time (s)', step: '0.1' },
  {
    key: 'retention_pct',
    label: 'Watched (%)',
    hint: 'Leave empty and it is worked out from the average watch time.',
    step: '0.1',
  },
  { key: 'skip_pct', label: 'Skipped in 3 s (%)', step: '0.1' },
];

export function ResultsDialog(props: {
  reelId: string | null;
  onClose: () => void;
  onDone: () => void;
}) {
  return <ResultsForm key={props.reelId} {...props} />;
}

function ResultsForm({
  reelId,
  onClose,
  onDone,
}: {
  reelId: string | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const notify = useToast();
  const [values, setValues] = useState<Record<string, string>>({});
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const read = async (file: File) => {
    if (!reelId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const body = new FormData();
      body.append('file', file);
      const result = await factoryFetch<Record<string, unknown>>(`/reels/${reelId}/insights`, {
        method: 'POST',
        body,
      });
      const parsed: Record<string, string> = {};
      for (const { key } of RESULT_FIELDS) {
        if (typeof result[key] === 'number') parsed[key] = String(result[key]);
      }
      if (!Object.keys(parsed).length)
        throw new Error('No numbers found. Try entering them by hand.');
      setValues((v) => ({ ...v, ...parsed }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const submit = async () => {
    if (!reelId) return;
    setBusy(true);
    setError(null);
    const body: Record<string, unknown> = { note };
    for (const f of RESULT_FIELDS) {
      const raw = values[f.key]?.replaceAll(',', '').trim();
      if (raw && !/^\d+(?:\.\d+)?%?$/.test(raw)) {
        setError('Check ' + f.label);
        setBusy(false);
        return;
      }
      if (raw) body[f.key] = Number(raw.replace(/%$/, ''));
    }
    try {
      await sendJson(`/reels/${reelId}/results`, 'POST', body);
      notify('Numbers saved', 'success');
      setValues({});
      setNote('');
      onDone();
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={Boolean(reelId)} title="How it did" onClose={onClose}>
      <p className="mb-4 text-sm text-fg-muted">
        Open the reel on Instagram, tap <strong>View insights</strong>, and copy the numbers in.
        Include views. Or paste a screenshot into any number field for a paid AI read. Check the
        numbers before saving.
      </p>
      <div className="grid grid-cols-2 gap-3">
        {RESULT_FIELDS.map((f) => (
          <Field key={f.key} label={f.label} hint={f.hint}>
            <input
              disabled={busy}
              onPaste={(e) => {
                const file = e.clipboardData.files[0];
                if (file?.type.startsWith('image/')) {
                  e.preventDefault();
                  void read(file);
                }
              }}
              inputMode="decimal"
              className={inputClass}
              value={values[f.key] ?? ''}
              onChange={(e) => setValues((v) => ({ ...v, [f.key]: e.target.value }))}
            />
          </Field>
        ))}
      </div>
      <div className="mt-3">
        <Field label="Note (optional)">
          <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
      </div>
      {error ? (
        <div className="mt-3">
          <Notice tone="danger">{error}</Notice>
        </div>
      ) : null}
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="accent" onClick={submit} disabled={busy}>
          Save numbers
        </Button>
      </div>
    </Modal>
  );
}
