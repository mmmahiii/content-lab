'use client';

import { cn } from '@/lib/cn';
import { Music2, Search, Sparkles, Upload, Wand2 } from 'lucide-react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useMemo, useState } from 'react';

import { Chip } from '@/components/ui/chip';
import { Button } from '@/components/ui/button';
import { Card, Notice, PageHeader, Skeleton, inputClass } from '@/components/lab/ui';
import { useFactory, type Asset, type AssetKind } from '@/lib/factory';

import { AssetCard } from './asset-card';
import { GenerateDialog, UploadDialog } from './dialogs';
import { ReuseCheck } from './reuse-check';
import { AddSounds } from './add-sounds';

const STATUS_FILTERS = [
  { value: 'approved', label: 'Approved' },
  { value: 'draft', label: 'Needs review' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'retired', label: 'Retired' },
  { value: 'all', label: 'All' },
];

export function AssetBankView() {
  const router = useRouter();
  const params = useSearchParams();
  const kind = params.get('kind') ?? '';
  const status = params.get('status') ?? 'approved';
  const [query, setQuery] = useState(params.get('q') ?? '');
  const [dialog, setDialog] = useState<'upload' | 'generate' | 'check' | 'sounds' | null>(null);

  const kinds = useFactory<{ kinds: AssetKind[]; tag_groups: string[] }>('/asset-kinds');
  const qs = new URLSearchParams();
  if (kind) qs.set('kind', kind);
  if (status !== 'all') qs.set('status', status);
  if (params.get('q')) qs.set('q', params.get('q') ?? '');
  const assets = useFactory<{ assets: Asset[] }>(`/assets?${qs.toString()}`);
  const kindMap = useMemo(
    () => Object.fromEntries((kinds.data?.kinds ?? []).map((k) => [k.name, k])),
    [kinds.data],
  );

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    if (key === 'status' && value === 'approved') next.delete('status');
    router.replace(`/assets${next.toString() ? `?${next.toString()}` : ''}`);
  };

  return (
    <>
      <PageHeader
        title="Asset bank"
        subtitle="Every reusable part reels are built from: places, scene stills, characters, objects, hooks, sounds and formats. Each has a permanent id, tags and a full history, so nothing is paid for twice."
        actions={
          <>
            <Button size="sm" variant="ghost" onClick={() => setDialog('check')}>
              <Sparkles className="h-4 w-4" /> Reuse check
            </Button>
            <Button size="sm" onClick={() => setDialog('sounds')}>
              <Music2 className="h-4 w-4" /> Add sounds
            </Button>
            <Button size="sm" onClick={() => setDialog('generate')}>
              <Wand2 className="h-4 w-4" /> Make with AI
            </Button>
            <Button size="sm" variant="primary" onClick={() => setDialog('upload')}>
              <Upload className="h-4 w-4" /> Add
            </Button>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <form
          className="relative w-full sm:w-64"
          onSubmit={(e) => {
            e.preventDefault();
            setParam('q', query.trim());
          }}
        >
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fg-subtle" />
          <input
            aria-label="Search assets"
            className={cn(inputClass, 'pl-9')}
            placeholder="Search id, title or tag"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </form>
        <select
          aria-label="Status"
          className={cn(inputClass, 'w-40')}
          value={status}
          onChange={(e) => setParam('status', e.target.value)}
        >
          {STATUS_FILTERS.map((s) => (
            <option key={s.label} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </div>
      <div className="-mx-4 mb-6 flex gap-2 overflow-x-auto px-4 pb-1 md:mx-0 md:flex-wrap md:px-0">
        <Chip selected={!kind} onClick={() => setParam('kind', '')}>
          Everything
        </Chip>
        {(kinds.data?.kinds ?? []).map((k) => (
          <Chip key={k.name} selected={kind === k.name} onClick={() => setParam('kind', k.name)}>
            {k.label}
          </Chip>
        ))}
      </div>

      {assets.error ? <Notice tone="danger">{assets.error}</Notice> : null}
      {assets.loading && !assets.data ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {Array.from({ length: 10 }, (_, i) => (
            <Skeleton key={i} className="aspect-[3/5]" />
          ))}
        </div>
      ) : null}
      {assets.data && !assets.data.assets.length ? (
        <Card className="py-12 text-center">
          <p className="font-semibold">Nothing here yet</p>
          <p className="mx-auto mt-1 max-w-md text-sm text-fg-muted">
            Add backgrounds, cut-outs, hooks or music you already have, or make new ones with AI.
            Everything you add can be reused across reels.
          </p>
          <div className="mt-5 flex justify-center gap-2">
            <Button size="sm" onClick={() => setDialog('generate')}>
              <Wand2 className="h-4 w-4" /> Make with AI
            </Button>
            <Button size="sm" variant="primary" onClick={() => setDialog('upload')}>
              <Upload className="h-4 w-4" /> Add
            </Button>
          </div>
        </Card>
      ) : null}
      {assets.data?.assets.length ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {assets.data.assets.map((asset) => (
            <AssetCard key={asset.id} asset={asset} kind={kindMap[asset.kind]} />
          ))}
        </div>
      ) : null}

      <UploadDialog
        open={dialog === 'upload'}
        kinds={kinds.data?.kinds ?? []}
        initialKind={kind}
        onClose={() => setDialog(null)}
        onDone={(asset) => {
          setDialog(null);
          router.push(`/assets/${asset.id}`);
        }}
      />
      <GenerateDialog
        open={dialog === 'generate'}
        kinds={(kinds.data?.kinds ?? []).filter((k) => k.makeable)}
        initialKind={kind}
        onClose={() => setDialog(null)}
        onDone={(asset) => {
          setDialog(null);
          router.push(`/assets/${asset.id}`);
        }}
      />
      <AddSounds
        open={dialog === 'sounds'}
        onClose={() => setDialog(null)}
        onDone={() => {
          setParam('kind', 'sound');
          assets.reload();
        }}
      />
      <ReuseCheck
        open={dialog === 'check'}
        kinds={kinds.data?.kinds ?? []}
        onClose={() => setDialog(null)}
      />
    </>
  );
}
