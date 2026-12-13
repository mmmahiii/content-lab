'use client';

import Link from 'next/link';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Field, Modal, Notice, Pill, inputClass } from '@/components/lab/ui';
import { TagEditor } from '@/components/lab/tags';
import { sendJson, type AssetKind, type Resolution, type Tags } from '@/lib/factory';

const DECISIONS: Record<Resolution['decision'], { label: string; tone: string }> = {
  reuse: { label: 'Reuse as is', tone: 'approved' },
  reuse_with_transform: { label: 'Reuse with a change', tone: 'approved' },
  create: { label: 'Make a new one', tone: 'draft' },
  none: { label: 'Nothing usable', tone: 'rejected' },
};

/** Ask "if a reel needed this part now, what would the factory do?" (no money spent). */
export function ReuseCheck({
  open,
  kinds,
  onClose,
}: {
  open: boolean;
  kinds: AssetKind[];
  onClose: () => void;
}) {
  const [kind, setKind] = useState('background');
  const [tags, setTags] = useState<Tags>({});
  const [result, setResult] = useState<Resolution | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setError(null);
    try {
      setResult(await sendJson<Resolution>('/assets/resolve', 'POST', { kind, tags }));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <Modal open={open} title="Reuse check" onClose={onClose} wide>
      <p className="mb-4 text-sm text-fg-muted">
        Describe a part a reel needs. The factory shows what it would do right now: reuse something
        from the bank, reuse it with a change (because it was used recently), or make a new one.
        Nothing is spent.
      </p>
      <div className="grid gap-4 sm:grid-cols-[12rem_1fr]">
        <Field label="Part">
          <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}>
            {kinds.map((k) => (
              <option key={k.name} value={k.name}>
                {k.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="It should be">
          <TagEditor value={tags} onChange={setTags} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end">
        <Button variant="primary" onClick={run}>
          Check
        </Button>
      </div>
      {error ? (
        <div className="mt-4">
          <Notice tone="danger">{error}</Notice>
        </div>
      ) : null}
      {result ? (
        <div className="mt-5 space-y-3 border-t border-line pt-5">
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone={DECISIONS[result.decision].tone}>{DECISIONS[result.decision].label}</Pill>
            {result.asset_id ? (
              <Link
                href={`/assets/${result.asset_id}`}
                className="font-mono text-sm text-accent hover:underline"
              >
                {result.asset_id}
              </Link>
            ) : null}
          </div>
          <p className="text-sm text-fg-muted">{result.reason}</p>
          {Object.keys(result.transform).length ? (
            <p className="text-sm">
              Change applied:{' '}
              {Object.entries(result.transform)
                .map(([k, v]) => (v === true ? k.replace('_', ' ') : `${k.replace('_', ' ')} ${v}`))
                .join(', ')}
            </p>
          ) : null}
          {result.considered.length ? (
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-fg-subtle">
                <tr>
                  <th className="py-1 font-semibold">Considered</th>
                  <th className="py-1 font-semibold">Match</th>
                  <th className="py-1 font-semibold">Why not / note</th>
                </tr>
              </thead>
              <tbody>
                {result.considered.map((c) => (
                  <tr key={c.asset_id} className="border-t border-line">
                    <td className="py-1.5">
                      <span className="font-mono text-xs">{c.asset_id}</span>{' '}
                      <span className="text-fg-muted">{c.title}</span>
                    </td>
                    <td className="py-1.5 tabular-nums">
                      {c.rejected ? '–' : `${Math.round(c.match * 100)}%`}
                    </td>
                    <td className="py-1.5 text-fg-muted">
                      {c.rejected ?? (c.cooling ? 'used recently' : '')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      ) : null}
    </Modal>
  );
}
