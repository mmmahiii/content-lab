'use client';

import { cn } from '@/lib/cn';
import { ArrowLeft, Check, Upload } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useMemo, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import {
  Card,
  CardTitle,
  Field,
  Notice,
  Pill,
  Skeleton,
  STATUS_LABELS,
  inputClass,
} from '@/components/lab/ui';
import { TagEditor } from '@/components/lab/tags';
import { useToast } from '@/components/ui/toast';
import {
  factoryFetch,
  gbp,
  sendJson,
  timeAgo,
  useFactory,
  type ActivityEvent,
  type Asset,
  type AssetKind,
  type Tags,
} from '@/lib/factory';

import { AssetPreview } from '../asset-card';
import { describeEvent } from '../../control-panel';

interface AssetWithHistory extends Asset {
  history: {
    versions: { version: number; note: string; created_at: string; bytes: number | null }[];
    usage: {
      reel_id: string;
      role: string;
      decision: string;
      transform: Record<string, unknown>;
      used_at: string;
    }[];
    events: ActivityEvent[];
    compatibility: Record<string, number>;
  };
}

const DECISION_WORDS: Record<string, string> = {
  reuse: 'reused as is',
  reuse_with_transform: 'reused with a change',
  create: 'made for this reel',
};

export function AssetDetail({ id }: { id: string }) {
  const notify = useToast();
  const { data: asset, error, reload } = useFactory<AssetWithHistory>(`/assets/${id}`);
  const kinds = useFactory<{ kinds: AssetKind[] }>('/asset-kinds');
  const kind = useMemo(
    () => kinds.data?.kinds.find((k) => k.name === asset?.kind),
    [kinds.data, asset?.kind],
  );
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [tags, setTags] = useState<Tags>({});
  const [rights, setRights] = useState<Asset['rights']>({});
  const [pairId, setPairId] = useState('');
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!asset) return;
    setTitle(asset.title);
    setText(asset.attrs.text ?? '');
    setTags(asset.tags);
    setRights(asset.rights);
  }, [asset]);

  if (error && !asset) return <Notice tone="danger">{error}</Notice>;
  if (!asset) return <Skeleton className="h-[70vh]" />;

  const patch = async (body: Record<string, unknown>, message = 'Saved') => {
    try {
      await sendJson(`/assets/${id}`, 'PATCH', body);
      notify(message, 'success');
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const dirty =
    title !== asset.title ||
    JSON.stringify(tags) !== JSON.stringify(asset.tags) ||
    JSON.stringify(rights) !== JSON.stringify(asset.rights) ||
    (kind?.media === 'text' && text !== (asset.attrs.text ?? ''));
  const looksFake = asset.flags.includes('looks_fake');

  const uploadVersion = async (file: File) => {
    const form = new FormData();
    form.set('file', file);
    form.set('note', 'replaced by hand');
    try {
      await factoryFetch(`/assets/${id}/versions`, { method: 'POST', body: form });
      notify('New version saved', 'success');
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const pair = async (score: number) => {
    try {
      await sendJson(`/assets/${id}/compatibility`, 'POST', {
        other_id: pairId.trim().toUpperCase(),
        score,
        reason: score > 0 ? 'go well together' : 'do not suit each other',
      });
      setPairId('');
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };

  return (
    <>
      <Link
        href="/assets"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" /> Asset bank
      </Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm text-fg-subtle">{asset.id}</span>
            <Pill tone={asset.status}>{STATUS_LABELS[asset.status]}</Pill>
            {asset.flags.includes('placeholder') ? (
              <Pill tone="placeholder">Stand-in image</Pill>
            ) : null}
            {looksFake ? <Pill tone="rejected">Looks fake</Pill> : null}
            {asset.flags.includes('no_transparency') ? (
              <Pill tone="rejected">No transparent background</Pill>
            ) : null}
          </div>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">{asset.title}</h1>
          <p className="text-sm text-fg-muted">
            {kind?.label ?? asset.kind} · version {asset.current_version} · added{' '}
            {timeAgo(asset.created_at)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {asset.status !== 'approved' ? (
            <Button
              size="sm"
              variant="accent"
              onClick={() => patch({ status: 'approved' }, 'Approved')}
            >
              <Check className="h-4 w-4" /> Approve
            </Button>
          ) : null}
          {asset.status !== 'rejected' ? (
            <Button size="sm" onClick={() => patch({ status: 'rejected' }, 'Rejected')}>
              Reject
            </Button>
          ) : null}
          {asset.status === 'approved' ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => patch({ status: 'retired' }, 'Retired')}
            >
              Retire
            </Button>
          ) : null}
          {kind?.family === 'visual' ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={() =>
                patch(
                  {
                    flags: looksFake
                      ? asset.flags.filter((f) => f !== 'looks_fake')
                      : [...asset.flags, 'looks_fake'],
                  },
                  looksFake ? 'Flag removed' : 'Marked as looking fake: it will not be used',
                )
              }
            >
              {looksFake ? 'Looks fine' : 'Looks fake'}
            </Button>
          ) : null}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <div className="space-y-4">
          <AssetPreview asset={asset} kind={kind} large />
          {asset.has_file ? (
            <div className="flex gap-2">
              <input
                ref={fileRef}
                type="file"
                className="hidden"
                onChange={(e) => e.target.files?.[0] && uploadVersion(e.target.files[0])}
              />
              <Button size="sm" variant="ghost" onClick={() => fileRef.current?.click()}>
                <Upload className="h-4 w-4" /> Replace with a new version
              </Button>
            </div>
          ) : null}
        </div>

        <div className="space-y-4">
          <Card>
            <CardTitle>Details</CardTitle>
            <div className="space-y-4">
              <Field label="Name">
                <input
                  className={inputClass}
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </Field>
              {kind?.media === 'text' ? (
                <Field label="Text">
                  <textarea
                    className={cn(inputClass, 'min-h-20')}
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                </Field>
              ) : null}
              <Field label="Tags">
                <TagEditor value={tags} onChange={setTags} />
              </Field>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Where it's from">
                  <input
                    className={inputClass}
                    value={rights.source ?? ''}
                    onChange={(e) => setRights({ ...rights, source: e.target.value })}
                  />
                </Field>
                <Field label="Licence">
                  <input
                    className={inputClass}
                    value={rights.licence ?? ''}
                    onChange={(e) => setRights({ ...rights, licence: e.target.value })}
                  />
                </Field>
                <Field label="Rights end">
                  <input
                    type="date"
                    className={inputClass}
                    value={rights.expires ?? ''}
                    onChange={(e) => setRights({ ...rights, expires: e.target.value })}
                  />
                </Field>
              </div>
              <div className="flex justify-end">
                <Button
                  size="sm"
                  variant="primary"
                  disabled={!dirty}
                  onClick={() =>
                    patch({
                      title,
                      tags,
                      rights,
                      ...(kind?.media === 'text' ? { text } : {}),
                    })
                  }
                >
                  Save changes
                </Button>
              </div>
            </div>
          </Card>

          <Card>
            <CardTitle>How it was made</CardTitle>
            <dl className="grid grid-cols-[8rem_1fr] gap-y-1.5 text-sm">
              <dt className="text-fg-subtle">Made by</dt>
              <dd>
                {asset.provenance.provider ?? 'unknown'}
                {asset.provenance.model ? ` · ${asset.provenance.model}` : ''}
              </dd>
              {asset.provenance.cost_gbp !== undefined ? (
                <>
                  <dt className="text-fg-subtle">Cost</dt>
                  <dd>{gbp(asset.provenance.cost_gbp, 3)}</dd>
                </>
              ) : null}
              {asset.provenance.source_asset_ids?.length ? (
                <>
                  <dt className="text-fg-subtle">Built from</dt>
                  <dd className="flex flex-wrap gap-2">
                    {asset.provenance.source_asset_ids.map((sid) => (
                      <Link
                        key={sid}
                        href={`/assets/${sid}`}
                        className="font-mono text-accent hover:underline"
                      >
                        {sid}
                      </Link>
                    ))}
                  </dd>
                </>
              ) : null}
              {asset.cast_ids.length ? (
                <>
                  <dt className="text-fg-subtle">Characters</dt>
                  <dd className="font-mono">{asset.cast_ids.join(', ')}</dd>
                </>
              ) : null}
            </dl>
            {asset.provenance.prompt ? (
              <details className="mt-3 text-sm">
                <summary className="cursor-pointer text-fg-muted">Prompt</summary>
                <p className="mt-2 whitespace-pre-wrap rounded-xl bg-ink-sunken p-3 text-xs text-fg-muted">
                  {asset.provenance.prompt}
                </p>
              </details>
            ) : null}
          </Card>

          <Card>
            <CardTitle hint={`${asset.history.usage.length} uses`}>Used in reels</CardTitle>
            {asset.history.usage.length ? (
              <ul className="space-y-1.5 text-sm">
                {asset.history.usage.map((u, i) => (
                  <li key={`${u.reel_id}-${i}`} className="flex justify-between gap-3">
                    <span>
                      <span className="font-mono">{u.reel_id}</span>{' '}
                      <span className="text-fg-muted">
                        as {u.role}, {DECISION_WORDS[u.decision] ?? u.decision}
                        {Object.keys(u.transform).length
                          ? ` (${Object.keys(u.transform).join(', ')})`
                          : ''}
                      </span>
                    </span>
                    <span className="shrink-0 text-xs text-fg-subtle">{timeAgo(u.used_at)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-fg-muted">Not used in a reel yet.</p>
            )}
          </Card>

          <Card>
            <CardTitle>Goes well with</CardTitle>
            {Object.keys(asset.history.compatibility).length ? (
              <ul className="mb-3 flex flex-wrap gap-2 text-sm">
                {Object.entries(asset.history.compatibility).map(([other, score]) => (
                  <li key={other}>
                    <Link href={`/assets/${other}`} className="hover:underline">
                      <Pill tone={score > 0 ? 'approved' : 'rejected'}>
                        {other} {score > 0 ? '✓' : '✕'}
                      </Pill>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mb-3 text-sm text-fg-muted">
                Pair parts that look right together (or clash) so the factory combines them well.
              </p>
            )}
            <div className="flex gap-2">
              <input
                aria-label="Other asset id"
                className={inputClass}
                placeholder="Other id, e.g. BG_0003"
                value={pairId}
                onChange={(e) => setPairId(e.target.value)}
              />
              <Button size="sm" disabled={!pairId.trim()} onClick={() => pair(1)}>
                Goes well
              </Button>
              <Button size="sm" variant="ghost" disabled={!pairId.trim()} onClick={() => pair(-1)}>
                Clashes
              </Button>
            </div>
          </Card>

          <Card>
            <CardTitle>History</CardTitle>
            <ul className="space-y-1.5 text-sm">
              {asset.history.events.map((event, i) => (
                <li key={`${event.at}-${i}`} className="flex justify-between gap-3">
                  <span className="text-fg-muted">
                    {describeEvent({ ...event, subject: asset.id })}
                  </span>
                  <span className="shrink-0 text-xs text-fg-subtle">{timeAgo(event.at)}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
