'use client';

import { Eye, Film, Plus } from 'lucide-react';
import Link from 'next/link';
import type { CSSProperties, ReactNode } from 'react';

import { FACTORY_BASE } from '@/lib/factory';
import type { CreationKind, NpcSummary } from '@/lib/studio';

import { NpcAvatar } from './avatar';

/**
 * The NPC picker: a honeycomb of vertical hexagonal prisms, drawn in CSS 3D. Each NPC stands
 * on its own prism, ringed by what it is making now (film-edged prisms showing the reel) and
 * what it is watching now (glassy cyan prisms showing what the Eyes read). Hover lifts a prism.
 */

const R = 52; // hexagon radius (centre to corner)
const W = Math.sqrt(3) * R; // width of a pointy-top hexagon
const KIND_COLOR: Record<CreationKind, string> = {
  text: '#5ab0ff',
  animation: '#a78bfa',
  real: '#f5b44a',
};

// Neighbour positions around a centre hexagon (pointy-top), clockwise from the right.
const RING: [number, number][] = [
  [W, 0],
  [W / 2, 1.5 * R],
  [-W / 2, 1.5 * R],
  [-W, 0],
  [-W / 2, -1.5 * R],
  [W / 2, -1.5 * R],
];

type HexKind = 'npc' | 'making' | 'watching' | 'slot';

function Prism({
  x,
  y,
  kind,
  href,
  color,
  top,
  stand,
  label,
  delay = 0,
  live = false,
}: {
  x: number;
  y: number;
  kind: HexKind;
  href?: string;
  color: string;
  top: ReactNode;
  stand?: ReactNode;
  label: string;
  delay?: number;
  live?: boolean;
}) {
  const sides = Array.from({ length: 6 }, (_, i) => {
    const theta = i * 60; // edge midpoints of a pointy-top hexagon
    const light = 0.5 + 0.38 * Math.cos(((theta - 90) * Math.PI) / 180);
    const style: CSSProperties = {
      width: 'var(--hex-h)',
      height: R,
      marginLeft: 'calc(var(--hex-h) / -2)',
      marginTop: -R / 2,
      transform: `rotateZ(${theta}deg) translateX(${(R * Math.sqrt(3)) / 2 - 0.5}px) translateZ(calc(var(--hex-h) / 2)) rotateY(90deg)`,
      background:
        kind === 'watching'
          ? `linear-gradient(90deg, rgba(103,232,249,${0.25 * light}), rgba(103,232,249,${0.08 * light}))`
          : kind === 'making'
            ? `repeating-linear-gradient(180deg, ${shade(color, light - 1)} 0 6px, #0b0b10 6px 9px)`
            : kind === 'slot'
              ? `rgba(255,255,255,${0.04 * light})`
              : `linear-gradient(90deg, ${shade(color, light - 1.05)}, ${shade(color, light - 0.85)})`,
      borderTop: kind === 'npc' ? '1px solid rgba(255,225,53,0.7)' : undefined,
    };
    return <div key={i} className="hex-side" style={style} />;
  });
  const body = (
    <>
      {sides}
      <div
        className="hex-top"
        style={{ background: kind === 'slot' ? 'rgba(255,255,255,0.03)' : '#111118' }}
      >
        {top}
      </div>
      {stand ? <div className="hex-stand">{stand}</div> : null}
    </>
  );
  const style = {
    left: x - W / 2,
    top: y - R,
    width: W,
    height: 2 * R,
    '--hex-delay': `${delay}ms`,
  } as CSSProperties;
  const cls = `hex-prism is-${kind} ${live ? 'is-making-live' : ''} outline-none`;
  return href ? (
    <Link href={href} className={cls} style={style} aria-label={label} title={label}>
      {body}
    </Link>
  ) : (
    <div className={cls} style={style} aria-label={label} title={label}>
      {body}
    </div>
  );
}

function Flower({ npc }: { npc: NpcSummary }) {
  const cx = 1.5 * W;
  const cy = 2.5 * R;
  const neighbours: { kind: HexKind; node: ReturnType<typeof Prism> }[] = [];
  const making = npc.making ?? [];
  const watching = npc.watching ?? [];
  const slots: (
    | { kind: 'making'; item: NonNullable<NpcSummary['making']>[number] }
    | { kind: 'watching'; item: NonNullable<NpcSummary['watching']>[number] }
    | { kind: 'slot'; item: null }
  )[] = [
    ...making.slice(0, 3).map((item) => ({ kind: 'making' as const, item })),
    ...watching.slice(0, 2).map((item) => ({ kind: 'watching' as const, item })),
  ];
  while (slots.length < 6) slots.push({ kind: 'slot', item: null });
  // Making on the right side, watching on the left, a free slot to make more.
  const order = [0, 1, 5, 3, 4, 2];
  slots.forEach((slot, i) => {
    const [dx, dy] = RING[order[i]];
    const x = cx + dx;
    const y = cy + dy;
    if (slot.kind === 'making') {
      const r = slot.item;
      const c = KIND_COLOR[(r.kind as CreationKind) ?? 'real'] ?? '#f5b44a';
      neighbours.push({
        kind: 'making',
        node: (
          <Prism
            key={`m-${r.id}`}
            x={x}
            y={y}
            kind="making"
            delay={120 + i * 70}
            live={['queued', 'planning', 'rendering'].includes(r.status)}
            color={c}
            href={`/reels/${r.id}`}
            label={`Making: ${r.hook ?? r.id}`}
            top={
              <div className="relative h-full w-full">
                {r.has_video ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={`${FACTORY_BASE}/reels/${r.id}/cover`}
                    alt=""
                    className="h-full w-full object-cover opacity-80"
                  />
                ) : (
                  <div
                    className="h-full w-full"
                    style={{ background: `radial-gradient(circle, ${c}66, #111118)` }}
                  />
                )}
                <div className="absolute inset-0" style={{ boxShadow: `inset 0 0 0 3px ${c}` }} />
              </div>
            }
            stand={
              <span
                className="flex items-center gap-1 whitespace-nowrap rounded-full bg-black/75 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider"
                style={{ color: c }}
              >
                <Film className="h-2.5 w-2.5" />{' '}
                {['queued', 'planning', 'rendering'].includes(r.status) ? 'making' : 'made'}
              </span>
            }
          />
        ),
      });
    } else if (slot.kind === 'watching') {
      const s = slot.item;
      neighbours.push({
        kind: 'watching',
        node: (
          <Prism
            key={`w-${s.id}`}
            x={x}
            y={y}
            kind="watching"
            delay={120 + i * 70}
            color="#67e8f9"
            href="/eyes"
            label={`Watching: ${s.hook || s.id}`}
            top={
              <div className="relative h-full w-full">
                {s.has_file ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={`${FACTORY_BASE}/eyes/sightings/${s.id}/file`}
                    alt=""
                    className="h-full w-full object-cover opacity-50 grayscale"
                  />
                ) : s.hook ? (
                  <div className="flex h-full w-full items-end justify-center px-5 pb-6 text-center text-[8px] font-semibold leading-tight text-cyan-100/90">
                    “{s.hook.length > 48 ? `${s.hook.slice(0, 46)}…` : s.hook}”
                  </div>
                ) : null}
                <div className="absolute inset-0 bg-cyan-300/15" />
                <div
                  className="absolute inset-0 border-2 border-dashed border-cyan-200/60"
                  style={{ clipPath: 'inherit' }}
                />
              </div>
            }
            stand={
              <span className="flex items-center gap-1 whitespace-nowrap rounded-full bg-black/75 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-cyan-200">
                <Eye className="h-2.5 w-2.5" /> watching
              </span>
            }
          />
        ),
      });
    } else {
      neighbours.push({
        kind: 'slot',
        node: (
          <Prism
            key={`s-${i}`}
            x={x}
            y={y}
            kind="slot"
            delay={120 + i * 70}
            color="#ffffff"
            href={`/create?npc=${npc.id}`}
            label={`Make videos with ${npc.name}`}
            top={
              <div className="flex h-full w-full items-center justify-center text-fg-subtle">
                <Plus className="h-4 w-4" />
              </div>
            }
          />
        ),
      });
    }
  });

  // Draw back-to-front so nearer prisms paint over farther ones.
  const all = [
    ...neighbours.map((n, i) => ({ y: cy + RING[order[i]][1], node: n.node })),
    {
      y: cy,
      node: (
        <Prism
          key="npc"
          x={cx}
          y={cy}
          kind="npc"
          color={npc.look.color}
          href={`/npcs/${npc.id}`}
          label={`Talk to ${npc.name}`}
          top={
            <div
              className="h-full w-full"
              style={{
                background: `radial-gradient(circle at 50% 40%, ${npc.look.color}, ${shade(npc.look.color, -0.55)})`,
              }}
            />
          }
          stand={<NpcAvatar look={npc.look} size={64} />}
        />
      ),
    },
  ].sort((a, b) => a.y - b.y);

  return (
    <div className="flex flex-col items-center">
      <div className="hex-scene" style={{ width: 3 * W, height: 5 * R * 0.8 }}>
        <div className="hex-plane" style={{ width: 3 * W, height: 5 * R, marginTop: -R * 0.55 }}>
          {all.map((a) => a.node)}
        </div>
      </div>
      <Link href={`/npcs/${npc.id}`} className="mt-1 text-center">
        <div className="text-base font-bold">{npc.name}</div>
        <div className="text-[11px] text-fg-subtle">
          {npc.pages.map((p) => p.handle).join(' · ')}
        </div>
      </Link>
    </div>
  );
}

export function NpcHive({ npcs }: { npcs: NpcSummary[] }) {
  return (
    <div className="overflow-hidden rounded-card border border-line bg-[radial-gradient(120%_80%_at_50%_0%,rgba(255,225,53,0.06),transparent_60%)] p-4 pb-5">
      <div className="flex flex-wrap items-start justify-center gap-x-6 gap-y-4">
        {npcs.map((npc) => (
          <Flower key={npc.id} npc={npc} />
        ))}
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-4 text-[11px] text-fg-muted">
        <Legend
          swatch={<span className="h-3 w-3 rotate-45 border border-accent/80 bg-accent/30" />}
        >
          NPC (tap to talk)
        </Legend>
        <Legend
          swatch={
            <span className="h-3 w-3 bg-[repeating-linear-gradient(90deg,#f5b44a_0_3px,#0b0b10_3px_5px)]" />
          }
        >
          Making now (film edge, colour = kind)
        </Legend>
        <Legend
          swatch={<span className="h-3 w-3 border border-dashed border-cyan-200 bg-cyan-300/20" />}
        >
          Watching now (Eyes)
        </Legend>
        <Legend swatch={<span className="h-3 w-3 border border-line" />}>
          Free slot (make more)
        </Legend>
        <span className="flex items-center gap-2">
          {(['text', 'animation', 'real'] as const).map((k) => (
            <span key={k} className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full" style={{ background: KIND_COLOR[k] }} />
              {k === 'real' ? 'real-life' : k}
            </span>
          ))}
        </span>
      </div>
    </div>
  );
}

function Legend({ swatch, children }: { swatch: ReactNode; children: ReactNode }) {
  return (
    <span className="flex items-center gap-1.5">
      {swatch}
      {children}
    </span>
  );
}

function shade(hex: string, amount: number): string {
  const n = parseInt(hex.slice(1), 16);
  const a = Math.max(-1, Math.min(1, amount));
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) =>
    Math.round(a > 0 ? v + (255 - v) * a : v * (1 + a)),
  );
  return `#${ch.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}
