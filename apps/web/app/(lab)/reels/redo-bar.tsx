'use client';

import { RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { pence, redoReels, sendJson, type RedoPreview } from '@/lib/factory';

const reelsWord = (n: number) => `${n} reel${n === 1 ? '' : 's'}`;

/** Which of these reels can be made again, and for how much (free to ask). */
export function useRedoPreview(ids: string[]) {
  const [preview, setPreview] = useState<RedoPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = ids.join(',');

  useEffect(() => {
    let stale = false;
    setPreview(null);
    setError(null);
    if (!key) return;
    sendJson<RedoPreview>('/reels/redo/preview', 'POST', { reel_ids: key.split(',') })
      .then((value) => {
        if (!stale) setPreview(value);
      })
      .catch((err: Error) => {
        if (!stale) setError(err.message);
      });
    return () => {
      stale = true;
    };
  }, [key]);

  return { preview, error };
}

/** What the ticked reels would cost to make again, and the button that does it. */
export function RedoBar({
  selected,
  onSelectAll,
  onClear,
  onDone,
}: {
  selected: string[];
  onSelectAll?: () => void;
  onClear: () => void;
  onDone: () => void;
}) {
  const notify = useToast();
  const { preview, error: priceError } = useRedoPreview(selected);
  const [failed, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const error = failed ?? priceError;

  const redo = async () => {
    setBusy(true);
    setError(null);
    try {
      const { made } = await redoReels(selected);
      notify(`Making ${reelsWord(made.length)} again`, 'success');
      onDone();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const ready = preview?.ready.length ?? 0;
  const price = preview?.estimate_gbp;
  return (
    <div className="sticky bottom-3 z-30 mt-5 rounded-card border border-line-strong bg-ink-raised p-3 shadow-2xl sm:p-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="min-w-0 flex-1 basis-56 text-sm">
          <p className="font-semibold">{reelsWord(selected.length)} selected</p>
          <p className="text-fg-muted">
            {!preview
              ? error
                ? 'Could not work out the price.'
                : 'Working out the price…'
              : ready && price
                ? `Same page, topic, type and quality, ${
                    !preview.same_script
                      ? 'with a new script'
                      : preview.same_script === ready
                        ? 'drawn again from the script already paid for'
                        : `${preview.same_script} from the script already paid for and the rest with a new one`
                  }. About ${pence(price.typical_gbp)}, ${pence(price.most_gbp)} at most.`
                : 'None of these can be redone.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {onSelectAll ? (
            <Button size="sm" variant="ghost" onClick={onSelectAll}>
              Select all shown
            </Button>
          ) : null}
          <Button size="sm" variant="ghost" onClick={onClear}>
            Clear
          </Button>
          <Button size="sm" variant="accent" onClick={redo} disabled={busy || !ready}>
            <RefreshCw className="h-4 w-4" />
            {busy ? 'Starting…' : ready ? `Redo ${reelsWord(ready)}` : 'Redo'}
          </Button>
        </div>
      </div>
      {preview?.skipped.length ? (
        <ul className="mt-2 space-y-0.5 text-xs text-amber-600">
          {preview.skipped.map((s) => (
            <li key={s.id}>
              {s.id} {s.why}, so it will be left out.
            </li>
          ))}
        </ul>
      ) : null}
      {error ? <p className="mt-2 text-sm text-red-500">{error}</p> : null}
    </div>
  );
}
