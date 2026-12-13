'use client';

import { AudioLines, FileText, LayoutTemplate } from 'lucide-react';
import Link from 'next/link';

import { Pill, STATUS_LABELS } from '@/components/lab/ui';
import { TagList } from '@/components/lab/tags';
import { FACTORY_BASE, type Asset, type AssetKind } from '@/lib/factory';

export function AssetPreview({
  asset,
  kind,
  large = false,
}: {
  asset: Asset;
  kind?: AssetKind;
  large?: boolean;
}) {
  const media = kind?.media;
  const checker =
    'bg-[conic-gradient(#1b1b22_25%,#25252e_0_50%,#1b1b22_0_75%,#25252e_0)] bg-[length:20px_20px]';
  if (media === 'image' || media === 'video') {
    if (large && media === 'video') {
      return (
        <video
          src={`${FACTORY_BASE}/assets/${asset.id}/file`}
          controls
          className="max-h-[70vh] w-full rounded-2xl bg-black object-contain"
        />
      );
    }
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={`${FACTORY_BASE}/assets/${asset.id}/${large ? 'file' : 'thumb'}?v=${asset.current_version}`}
        alt={asset.title}
        loading="lazy"
        className={`${large ? 'max-h-[70vh] rounded-2xl' : 'aspect-[3/4] h-full'} w-full object-contain ${checker}`}
      />
    );
  }
  if (media === 'audio') {
    return large ? (
      <audio src={`${FACTORY_BASE}/assets/${asset.id}/file`} controls className="w-full" />
    ) : (
      <div className="flex aspect-[3/4] items-center justify-center bg-white/5 text-fg-subtle">
        <AudioLines className="h-10 w-10" />
      </div>
    );
  }
  const Icon = media === 'spec' ? LayoutTemplate : FileText;
  return (
    <div
      className={`flex ${large ? 'min-h-40 rounded-2xl' : 'aspect-[3/4]'} flex-col justify-center gap-3 bg-gradient-to-br from-white/8 to-white/2 p-4`}
    >
      <Icon className="h-5 w-5 text-fg-subtle" />
      <p className={`${large ? 'text-xl' : 'line-clamp-6 text-sm'} font-semibold leading-snug`}>
        {asset.attrs.text ??
          (asset.attrs.spec ? JSON.stringify(asset.attrs.spec, null, 2) : asset.title)}
      </p>
    </div>
  );
}

export function AssetCard({ asset, kind }: { asset: Asset; kind?: AssetKind }) {
  return (
    <Link
      href={`/assets/${asset.id}`}
      className="group overflow-hidden rounded-card border border-line bg-ink-raised transition-colors hover:border-line-strong"
    >
      <div className="relative overflow-hidden">
        <AssetPreview asset={asset} kind={kind} />
        <div className="absolute left-2 top-2 flex flex-wrap gap-1">
          {asset.status !== 'approved' ? (
            <Pill tone={asset.status}>{STATUS_LABELS[asset.status]}</Pill>
          ) : null}
          {asset.flags.includes('placeholder') ? <Pill tone="placeholder">Stand-in</Pill> : null}
        </div>
      </div>
      <div className="space-y-1.5 p-3">
        <div className="flex items-center justify-between gap-2 text-[11px] font-semibold text-fg-subtle">
          <span className="font-mono">{asset.id}</span>
          <span>{asset.uses ? `used ${asset.uses}×` : 'unused'}</span>
        </div>
        <div className="truncate text-sm font-semibold">{asset.title}</div>
        <TagList tags={asset.tags} max={4} />
      </div>
    </Link>
  );
}
