'use client';

import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Modal, Notice } from '@/components/lab/ui';
import { factoryFetch } from '@/lib/factory';

type Added = { title: string; added: boolean; why?: string; used_for?: string };

/** Sound effects for Real clips reels: one, several or a zip. Their names say what they go with. */
export function AddSounds({
  open,
  onClose,
  onDone,
}: {
  open: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [made, setMade] = useState<Added[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setFiles([]);
      setMade(null);
      setError(null);
    }
  }, [open]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    const form = new FormData();
    for (const file of files) form.append('files', file);
    try {
      setMade(
        (await factoryFetch<{ sounds: Added[] }>('/sounds', { method: 'POST', body: form })).sounds,
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const line = (s: Added) =>
    !s.added && s.why !== 'already here'
      ? `Not added: ${s.why}`
      : `${s.added ? 'Added' : 'Already here'}. ${s.used_for ? `Goes with: ${s.used_for}` : 'Kept, but nothing uses it yet'}`;

  return (
    <Modal open={open} title="Add sounds" onClose={onClose}>
      <div className="space-y-4">
        {made ? (
          <ul aria-label="Sounds" className="max-h-80 space-y-2 overflow-y-auto text-sm">
            {made.map((s, i) => (
              <li key={i}>
                <span className="font-semibold">{s.title}</span>{' '}
                <span className="text-fg-muted">{line(s)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <>
            <p className="text-sm text-fg-muted">
              Pick sound files or a zip of them. Real clips reels use each one by its name: “Woosh”
              plays as icons come in, “Dog bark” plays when a dog is shown.
            </p>
            <input
              type="file"
              aria-label="Sound files"
              multiple
              accept="audio/*,.zip"
              onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
              className="block w-full text-sm text-fg-muted file:mr-3 file:rounded-full file:border-0 file:bg-white/12 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-fg"
            />
          </>
        )}
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            {made ? 'Close' : 'Cancel'}
          </Button>
          {made ? (
            <Button
              variant="primary"
              onClick={() => {
                onClose();
                onDone();
              }}
            >
              See all sounds
            </Button>
          ) : (
            <Button variant="primary" onClick={submit} disabled={busy || !files.length}>
              {busy ? 'Adding…' : 'Add'}
            </Button>
          )}
        </div>
      </div>
    </Modal>
  );
}
