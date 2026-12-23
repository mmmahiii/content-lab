'use client';

import { useRef, useState } from 'react';
import { Card, CardTitle, Notice } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { factoryFetch } from '@/lib/factory';

type Progress = {
  stage: 'scan' | 'ready' | 'read' | 'done';
  found: number;
  seconds?: number;
  done: number;
  learned: number;
  pence: number;
  error?: string;
};

export function Recording({ onLearned }: { onLearned: () => void }) {
  const picker = useRef<HTMLInputElement>(null);
  const [path, setPath] = useState('');
  const [progress, setProgress] = useState<Progress>();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function run(file?: File) {
    if (busy) return;
    setBusy(true);
    setError('');
    setProgress(undefined);
    try {
      let url = path;
      if (file) {
        if (!file.size || !/\.(mp4|mov)$/i.test(file.name))
          throw new Error('Choose a non-empty MP4 or MOV recording.');
        setMessage('Uploading…');
        const job = await factoryFetch<{ id: string }>('/scroll', { method: 'POST' });
        url = '/scroll/' + job.id;
        setPath(url);
        const chunk = 4 * 1024 * 1024;
        for (let i = 0; i < file.size; i += chunk) {
          const body = new FormData();
          body.append('file', file.slice(i, i + chunk), 'part');
          await factoryFetch(url + '/chunk?offset=' + i, { method: 'POST', body });
          setMessage(
            'Uploaded ' + Math.min(100, Math.floor((100 * (i + chunk)) / file.size)) + '%',
          );
        }
      }
      let state = await factoryFetch<Progress>(url + (file ? '/scan' : '/read'), {
        method: 'POST',
      });
      while (state.stage === 'scan' || state.stage === 'read') {
        setMessage(
          state.stage === 'scan'
            ? 'Scanning locally · ' + (state.seconds ?? 0) + 's · ' + state.found + ' reels found'
            : 'Reading ' + state.done + ' of ' + state.found + ' reels…',
        );
        await new Promise((resolve) => setTimeout(resolve, 900));
        state = await factoryFetch<Progress>(url);
      }
      setProgress(state);
      if (state.error) setError(state.error);
      if (state.learned) onLearned();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Connection lost. Check the factory service.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardTitle>Learn from a screen recording</CardTitle>
      <p className="mb-3 text-sm">
        Scanning is free. The recording is deleted after scanning. Unconfirmed frames expire after
        an hour. Only approved frames go to Eyes and are saved. It shares the 3p a day for learning.
      </p>
      <div
        className="rounded-xl border border-dashed border-line p-4 text-sm"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          const file = e.dataTransfer.files[0];
          if (file) void run(file);
        }}
      >
        <input
          hidden
          ref={picker}
          type="file"
          accept=".mov,.mp4,video/mp4,video/quicktime"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = '';
            if (file) void run(file);
          }}
        />
        <Button disabled={busy} onClick={() => picker.current?.click()}>
          Choose recording
        </Button>{' '}
        or drop an MP4 or MOV here
        <div aria-live="polite" className="mt-2">
          {busy && message}
          {progress?.stage === 'ready' && (
            <>
              <p className="mb-2">
                Recording deleted. Found {progress.found} reels. Reading them costs up to{' '}
                {progress.pence.toFixed(1)}p and stops when today&apos;s 3p is used.
              </p>
              <Button variant="accent" onClick={() => void run()}>
                Read these reels
              </Button>
            </>
          )}
          {progress?.stage === 'done' && (
            <p>
              Recording deleted. Learned from {progress.learned} of {progress.found} candidates. See
              readings in Eyes.
            </p>
          )}
          {error && <Notice tone="danger">{error}</Notice>}
        </div>
      </div>
    </Card>
  );
}
