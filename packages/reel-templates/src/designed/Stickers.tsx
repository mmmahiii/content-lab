import React from 'react';
import { subjectIcons, customIcon } from './SubjectIcons';
import { clamp01, combine, enter, exit, lifecycle, toStyle } from './motion';
import type { StickerLayer } from './schema';

/* A drawn sticker set (all original, 200x200 viewBox) the art director can drop anywhere.
 * Each one has its own little loop (a flame flickers, a clock ticks, a rocket shakes). */

type Draw = (c: string[], t: number) => React.ReactNode;
const col = (c: string[], i: number, d: string) => c[i] ?? d;
const INK = '#1b1b1b';

const STICKERS: Record<string, Draw> = {
  ...subjectIcons,
  potato: () => (
    <g transform="rotate(-25 100 100)">
      <path d="M15 101 Q13 48 75 45 C120 42 181 26 186 96 Q190 155 126 157 C61 165 19 155 15 101Z" fill="#e9ad52" stroke={INK} strokeWidth={8} />
      <path d="M40 87 Q48 65 77 66" stroke="#ffdc91" strokeWidth={12} strokeLinecap="round" fill="none" />
      {[[61, 116], [104, 78], [135, 126], [156, 83]].map(([x, y]) => <circle key={x} cx={x} cy={y} r={6} fill="#975224" />)}
    </g>
  ),
  apple: () => (
    <g stroke={INK} strokeWidth={8}>
      <path d="M100 69 Q98 30 80 14" fill="none" />
      <path d="M100 49 Q108 7 159 18 Q145 56 100 49Z" fill="#83bd56" />
      <path d="M100 65 C16 20 5 139 66 179 Q77 185 100 177 Q123 185 134 179 C195 139 184 20 100 65Z" fill="#ee5041" />
      <path d="M55 109 Q55 90 70 85" stroke="white" strokeLinecap="round" fill="none" />
    </g>
  ),
  heart: (c, t) => {
    const s = 1 + 0.08 * Math.max(0, Math.sin(t * 7)) ** 8;
    return (
      <g transform={`translate(100 104) scale(${s}) translate(-100 -104)`}>
        <path d="M100 172 C40 130 18 96 30 64 C42 34 82 30 100 62 C118 30 158 34 170 64 C182 96 160 130 100 172 Z" fill={col(c, 0, '#ff4d6d')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
        <path d="M58 70 C62 58 74 54 82 60" stroke="#fff" strokeWidth={9} strokeLinecap="round" fill="none" opacity={0.8} />
      </g>
    );
  },
  star: (c, t) => (
    <g transform={`rotate(${Math.sin(t * 2) * 8} 100 104)`}>
      <path d="M100 18 L123 74 L184 78 L137 117 L152 177 L100 144 L48 177 L63 117 L16 78 L77 74 Z" fill={col(c, 0, '#ffd43b')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <circle cx={84} cy={100} r={7} fill={INK} />
      <circle cx={116} cy={100} r={7} fill={INK} />
      <path d="M86 122 Q100 134 114 122" stroke={INK} strokeWidth={6} fill="none" strokeLinecap="round" />
    </g>
  ),
  fire: (c, t) => {
    const f = (k: number) => Math.sin(t * 9 + k) * 6;
    return (
      <g>
        <path d={`M100 186 C52 186 36 150 44 118 C50 92 70 84 68 52 C92 66 98 84 96 100 C110 88 112 60 104 ${24 + f(0)} C146 52 166 92 160 130 C156 164 134 186 100 186 Z`} fill={col(c, 0, '#ff6b1a')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
        <path d={`M100 180 C76 180 66 160 72 142 C78 126 92 122 92 ${104 + f(1)} C112 116 124 132 124 150 C124 168 114 180 100 180 Z`} fill={col(c, 1, '#ffd43b')} />
      </g>
    );
  },
  bolt: (c, t) => (
    <g opacity={0.85 + 0.15 * Math.sign(Math.sin(t * 13))}>
      <path d="M118 14 L46 112 L94 112 L78 188 L156 84 L106 84 Z" fill={col(c, 0, '#ffd43b')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
    </g>
  ),
  rocket: (c, t) => {
    const j = Math.sin(t * 40) * 1.5;
    const flame = 22 + Math.sin(t * 25) * 8;
    return (
      <g transform={`translate(${j} 0) rotate(35 100 100)`}>
        <path d={`M86 150 L100 ${150 + flame} L114 150 Z`} fill={col(c, 2, '#ff922b')} />
        <path d="M100 18 C130 40 136 90 128 150 L72 150 C64 90 70 40 100 18 Z" fill={col(c, 0, '#f1f3f5')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
        <circle cx={100} cy={78} r={16} fill={col(c, 1, '#4dabf7')} stroke={INK} strokeWidth={7} />
        <path d="M72 116 L48 150 L72 150 Z M128 116 L152 150 L128 150 Z" fill={col(c, 1, '#ff4d6d')} stroke={INK} strokeWidth={7} strokeLinejoin="round" />
      </g>
    );
  },
  coin: (c, t) => {
    const sx = Math.cos(t * 4);
    return (
      <g transform={`translate(100 100) scale(${Math.max(0.12, Math.abs(sx))} 1) translate(-100 -100)`}>
        <circle cx={100} cy={100} r={74} fill={col(c, 0, '#fcc419')} stroke={INK} strokeWidth={8} />
        <circle cx={100} cy={100} r={52} fill="none" stroke={INK} strokeWidth={5} opacity={0.5} />
        <text x={100} y={124} textAnchor="middle" fontSize={68} fontWeight={900} fill={INK} fontFamily="cl-anton, sans-serif">
          {sx > 0 ? '$' : '£'}
        </text>
      </g>
    );
  },
  cash: (c, t) => (
    <g transform={`rotate(${-10 + Math.sin(t * 3) * 6} 100 100)`}>
      <rect x={22} y={56} width={156} height={88} rx={10} fill={col(c, 0, '#69db7c')} stroke={INK} strokeWidth={8} />
      <circle cx={100} cy={100} r={24} fill="none" stroke={INK} strokeWidth={6} />
      <text x={100} y={112} textAnchor="middle" fontSize={34} fontWeight={900} fill={INK} fontFamily="cl-anton, sans-serif">$</text>
      <circle cx={46} cy={100} r={6} fill={INK} />
      <circle cx={154} cy={100} r={6} fill={INK} />
    </g>
  ),
  clock: (c, t) => {
    const a = Math.floor(t * 2) * 30;
    return (
      <g>
        <circle cx={100} cy={104} r={74} fill={col(c, 0, '#f8f9fa')} stroke={INK} strokeWidth={8} />
        {[0, 90, 180, 270].map((d) => (
          <line key={d} x1={100} y1={42} x2={100} y2={54} stroke={INK} strokeWidth={7} strokeLinecap="round" transform={`rotate(${d} 100 104)`} />
        ))}
        <line x1={100} y1={104} x2={100} y2={62} stroke={col(c, 1, '#ff4d6d')} strokeWidth={8} strokeLinecap="round" transform={`rotate(${a} 100 104)`} />
        <line x1={100} y1={104} x2={130} y2={104} stroke={INK} strokeWidth={9} strokeLinecap="round" transform={`rotate(${a / 12} 100 104)`} />
        <circle cx={100} cy={104} r={8} fill={INK} />
      </g>
    );
  },
  phone: (c, t) => {
    const buzz = Math.sin(t * 6) > 0.6 ? Math.sin(t * 90) * 4 : 0;
    return (
      <g transform={`rotate(${buzz} 100 100)`}>
        <rect x={56} y={18} width={88} height={164} rx={18} fill={col(c, 0, '#343a40')} stroke={INK} strokeWidth={8} />
        <rect x={66} y={36} width={68} height={124} rx={6} fill={col(c, 1, '#74c0fc')} />
        <rect x={74} y={50} width={52} height={20} rx={8} fill="#fff" opacity={buzz ? 1 : 0.6} />
      </g>
    );
  },
  bubble: (c, t) => (
    <g transform={`translate(0 ${Math.sin(t * 2.5) * 4})`}>
      <path d="M40 40 H160 A20 20 0 0 1 180 60 V122 A20 20 0 0 1 160 142 H92 L58 176 L64 142 H40 A20 20 0 0 1 20 122 V60 A20 20 0 0 1 40 40 Z" fill={col(c, 0, '#ffffff')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      {[70, 100, 130].map((x, i) => (
        <circle key={x} cx={x} cy={92} r={10} fill={INK} opacity={0.3 + 0.7 * clamp01(Math.sin(t * 6 - i * 0.8))} />
      ))}
    </g>
  ),
  crown: (c, t) => (
    <g transform={`rotate(${Math.sin(t * 2) * 6} 100 140)`}>
      <path d="M30 150 L22 62 L66 100 L100 42 L134 100 L178 62 L170 150 Z" fill={col(c, 0, '#fcc419')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <rect x={30} y={150} width={140} height={22} rx={6} fill={col(c, 0, '#fcc419')} stroke={INK} strokeWidth={8} />
      <circle cx={100} cy={120} r={12} fill={col(c, 1, '#ff4d6d')} stroke={INK} strokeWidth={5} />
      <circle cx={60} cy={128} r={8} fill={col(c, 2, '#4dabf7')} stroke={INK} strokeWidth={4} />
      <circle cx={140} cy={128} r={8} fill={col(c, 2, '#4dabf7')} stroke={INK} strokeWidth={4} />
    </g>
  ),
  trophy: (c, t) => (
    <g>
      <path d="M58 30 H142 V80 C142 112 124 128 100 128 C76 128 58 112 58 80 Z" fill={col(c, 0, '#fcc419')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <path d="M58 46 H30 C30 80 46 94 64 96 M142 46 H170 C170 80 154 94 136 96" fill="none" stroke={INK} strokeWidth={8} strokeLinecap="round" />
      <rect x={90} y={128} width={20} height={26} fill={col(c, 0, '#fcc419')} stroke={INK} strokeWidth={6} />
      <rect x={60} y={154} width={80} height={24} rx={6} fill={col(c, 1, '#495057')} stroke={INK} strokeWidth={8} />
      <path d={`M${80 + ((t * 40) % 40)} 40 L${70 + ((t * 40) % 40)} 110`} stroke="#fff" strokeWidth={8} strokeLinecap="round" opacity={0.6} />
    </g>
  ),
  bulb: (c, t) => {
    const on = 0.5 + 0.5 * Math.sin(t * 3);
    return (
      <g>
        {[0, 45, 90, 135, 180].map((d) => (
          <line key={d} x1={100} y1={16} x2={100} y2={4} stroke={col(c, 0, '#ffd43b')} strokeWidth={8} strokeLinecap="round" opacity={on} transform={`rotate(${d - 90} 100 84)`} />
        ))}
        <path d="M100 26 C62 26 44 56 50 86 C54 106 72 116 74 138 H126 C128 116 146 106 150 86 C156 56 138 26 100 26 Z" fill={col(c, 0, '#ffd43b')} fillOpacity={0.6 + 0.4 * on} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
        <rect x={74} y={138} width={52} height={34} rx={8} fill={col(c, 1, '#adb5bd')} stroke={INK} strokeWidth={8} />
      </g>
    );
  },
  check: (c, t) => (
    <g>
      <circle cx={100} cy={100} r={78} fill={col(c, 0, '#40c057')} stroke={INK} strokeWidth={8} />
      <path d="M58 102 L88 132 L144 72" fill="none" stroke="#fff" strokeWidth={18} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={140} strokeDashoffset={140 * (1 - clamp01(t / 0.6))} />
    </g>
  ),
  cross: (c, t) => (
    <g transform={`rotate(${Math.sin(t * 20) * (t < 0.6 ? 10 : 0)} 100 100)`}>
      <circle cx={100} cy={100} r={78} fill={col(c, 0, '#fa5252')} stroke={INK} strokeWidth={8} />
      <path d="M68 68 L132 132 M132 68 L68 132" stroke="#fff" strokeWidth={18} strokeLinecap="round" />
    </g>
  ),
  arrow: (c, t) => (
    <g transform={`translate(${Math.sin(t * 5) * 10} 0)`}>
      <path d="M20 82 H118 V44 L182 100 L118 156 V118 H20 Z" fill={col(c, 0, '#ff4d6d')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
    </g>
  ),
  sparkle: (c, t) => {
    const s = 0.7 + 0.3 * Math.abs(Math.sin(t * 4));
    return (
      <g transform={`translate(100 100) rotate(${t * 40}) scale(${s}) translate(-100 -100)`}>
        <path d="M100 10 C108 70 130 92 190 100 C130 108 108 130 100 190 C92 130 70 108 10 100 C70 92 92 70 100 10 Z" fill={col(c, 0, '#ffd43b')} stroke={INK} strokeWidth={7} strokeLinejoin="round" />
      </g>
    );
  },
  eyes: (c, t) => {
    const look = Math.sin(t * 1.6) * 10;
    const blink = (t % 3.2) < 0.12 ? 0.1 : 1;
    return (
      <g>
        {[60, 140].map((x) => (
          <g key={x}>
            <ellipse cx={x} cy={100} rx={36} ry={48 * blink} fill="#fff" stroke={INK} strokeWidth={8} />
            <circle cx={x + look} cy={108} r={16 * blink} fill={INK} />
          </g>
        ))}
      </g>
    );
  },
  coffee: (c, t) => (
    <g>
      {[78, 104].map((x, i) => (
        <path key={x} d={`M${x} 60 C${x - 10} 44 ${x + 10} 36 ${x} 20`} stroke={INK} strokeWidth={6} fill="none" strokeLinecap="round" opacity={0.3 + 0.4 * (0.5 + 0.5 * Math.sin(t * 3 + i * 2))} transform={`translate(0 ${-((t * 12 + i * 8) % 12)})`} />
      ))}
      <path d="M40 72 H150 L140 170 C138 180 130 186 120 186 H70 C60 186 52 180 50 170 Z" fill={col(c, 0, '#f8f9fa')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <path d="M148 92 C176 92 180 136 144 140" fill="none" stroke={INK} strokeWidth={8} />
      <rect x={52} y={102} width={92} height={36} fill={col(c, 1, '#a0522d')} opacity={0.9} />
    </g>
  ),
  pizza: (c) => (
    <g>
      <path d="M100 186 L28 40 C76 18 124 18 172 40 Z" fill={col(c, 0, '#ffd43b')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <path d="M28 40 C76 18 124 18 172 40 L164 56 C120 36 80 36 36 56 Z" fill={col(c, 1, '#e8a35a')} stroke={INK} strokeWidth={6} strokeLinejoin="round" />
      {[[80, 80], [118, 92], [96, 130], [70, 108]].map(([x, y]) => (
        <circle key={`${x}${y}`} cx={x} cy={y} r={12} fill={col(c, 2, '#e03131')} stroke={INK} strokeWidth={4} />
      ))}
    </g>
  ),
  egg: (c, t) => (
    <g transform={`rotate(${Math.sin(t * 3) * 3} 100 100)`}>
      <path d="M100 30 C150 30 186 70 172 112 C164 140 186 166 150 176 C112 188 96 168 64 172 C24 176 14 132 32 104 C46 80 44 30 100 30 Z" fill={col(c, 0, '#ffffff')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <circle cx={102} cy={106} r={34} fill={col(c, 1, '#fcc419')} stroke={INK} strokeWidth={6} />
      <ellipse cx={90} cy={94} rx={9} ry={6} fill="#fff" opacity={0.8} />
    </g>
  ),
  chili: (c, t) => (
    <g transform={`rotate(${Math.sin(t * 8) * 5} 100 100)`}>
      <path d="M150 50 C170 90 150 150 90 172 C60 182 30 176 40 166 C90 150 110 110 116 60 Z" fill={col(c, 0, '#e03131')} stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      <path d="M116 60 C124 40 140 40 150 50 C150 34 160 24 172 22" fill={col(c, 1, '#40c057')} stroke={INK} strokeWidth={8} strokeLinecap="round" strokeLinejoin="round" />
    </g>
  ),
  mic: (c, t) => (
    <g transform={`rotate(${-12 + Math.sin(t * 4) * 4} 100 100)`}>
      <rect x={72} y={20} width={56} height={92} rx={28} fill={col(c, 0, '#adb5bd')} stroke={INK} strokeWidth={8} />
      <path d="M52 86 C52 140 148 140 148 86" fill="none" stroke={INK} strokeWidth={8} strokeLinecap="round" />
      <path d="M100 136 V176 M72 178 H128" stroke={INK} strokeWidth={8} strokeLinecap="round" />
      {[40, 60].map((y) => (
        <line key={y} x1={82} x2={118} y1={y} y2={y} stroke={INK} strokeWidth={4} opacity={0.5} />
      ))}
    </g>
  ),
  camera: (c, t) => {
    const flash = (t % 2.4) < 0.15;
    return (
      <g>
        {flash && <circle cx={100} cy={104} r={96} fill="#fff" opacity={0.7} />}
        <rect x={22} y={60} width={156} height={108} rx={16} fill={col(c, 0, '#343a40')} stroke={INK} strokeWidth={8} />
        <rect x={66} y={42} width={50} height={24} rx={6} fill={col(c, 0, '#343a40')} stroke={INK} strokeWidth={8} />
        <circle cx={100} cy={114} r={36} fill={col(c, 1, '#74c0fc')} stroke="#fff" strokeWidth={8} />
        <circle cx={150} cy={80} r={8} fill={flash ? '#fff' : '#ffd43b'} />
      </g>
    );
  },
  popcorn: (c, t) => (
    <g>
      {[[66, 44], [100, 30], [134, 44], [84, 52], [118, 54]].map(([x, y], i) => (
        <circle key={i} cx={x} cy={y! - Math.max(0, Math.sin(t * 5 + i * 1.7)) * 10} r={18} fill="#fff8e1" stroke={INK} strokeWidth={6} />
      ))}
      <path d="M44 62 H156 L140 182 H60 Z" fill="#fff" stroke={INK} strokeWidth={8} strokeLinejoin="round" />
      {[62, 92, 122].map((x) => (
        <path key={x} d={`M${x} 62 L${x + 6} 182 L${x + 20} 182 L${x + 18} 62 Z`} fill={col(c, 0, '#e03131')} />
      ))}
    </g>
  ),
  film: (c, t) => (
    <g transform={`rotate(${t * 60} 100 100)`}>
      <circle cx={100} cy={100} r={80} fill={col(c, 0, '#343a40')} stroke={INK} strokeWidth={8} />
      {[0, 72, 144, 216, 288].map((d) => (
        <circle key={d} cx={100} cy={52} r={18} fill={col(c, 1, '#f1f3f5')} transform={`rotate(${d} 100 100)`} />
      ))}
      <circle cx={100} cy={100} r={12} fill={col(c, 1, '#f1f3f5')} />
    </g>
  ),
  planet: (c, t) => (
    <g transform={`rotate(-18 100 100)`}>
      <ellipse cx={100} cy={100} rx={92} ry={22} fill="none" stroke={col(c, 1, '#ffd43b')} strokeWidth={10} />
      <circle cx={100} cy={100} r={56} fill={col(c, 0, '#9775fa')} stroke={INK} strokeWidth={8} />
      <path d="M8 100 C30 124 170 124 192 100" fill="none" stroke={col(c, 1, '#ffd43b')} strokeWidth={10} />
      <circle cx={100 + Math.cos(t * 2) * 80} cy={100 + Math.sin(t * 2) * 20} r={8} fill="#fff" />
    </g>
  ),
};

export const STICKER_NAMES = Object.keys(STICKERS);

const LOOPS: Record<string, (t: number, k: number) => string> = {
  none: () => '',
  bob: (t, k) => `translateY(${Math.sin(t * 2.4 + k) * 12}px)`,
  spin: (t) => `rotate(${t * 70}deg)`,
  pulse: (t, k) => `scale(${1 + 0.07 * Math.sin(t * 4 + k)})`,
  wiggle: (t, k) => `rotate(${Math.sin(t * 7 + k) * 9}deg)`,
  float: (t, k) => `translate(${Math.sin(t * 0.9 + k) * 14}px, ${Math.cos(t * 1.2 + k) * 18}px) rotate(${Math.sin(t + k) * 5}deg)`,
};
export const STICKER_LOOPS = Object.keys(LOOPS);

export const StickerView: React.FC<{ layer: StickerLayer; t: number; sceneSeconds: number; index: number; seed: string }> = ({ layer, t, sceneSeconds, index, seed }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const draw = layer.sticker.startsWith('outline:') ? () => customIcon(layer.sticker.slice(8)) : STICKERS[layer.sticker] ?? STICKERS.star!;
  const look = combine(enter(layer.effect ?? 'pop', life.p, 0, index), exit(layer.exit, life.exitP));
  look.rot += layer.rotate ?? 0;
  const loop = (LOOPS[layer.loop ?? 'bob'] ?? LOOPS.bob!)(life.since, index);
  const size = layer.size ?? 240;
  const style = layer.style ?? 'diecut';
  const fid = `stk-${seed}-${index}`;
  return (
    <div style={{ position: 'absolute', left: layer.x - size / 2, top: layer.y - size / 2, width: size, height: size, ...toStyle(look) }}>
      <svg width={size} height={size} viewBox="-12 -12 224 224" style={{ transform: loop, overflow: 'visible' }}>
        {style === 'diecut' && (
          <defs>
            <filter id={fid} x="-20%" y="-20%" width="140%" height="140%">
              <feMorphology in="SourceAlpha" operator="dilate" radius={9} result="grow" />
              <feFlood floodColor="#ffffff" />
              <feComposite in2="grow" operator="in" result="border" />
              <feDropShadow in="border" dx={0} dy={8} stdDeviation={6} floodOpacity={0.35} result="shadowed" />
              <feMerge>
                <feMergeNode in="shadowed" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>
        )}
        <g filter={style === 'diecut' ? `url(#${fid})` : undefined} style={style === 'shadow' ? { filter: 'drop-shadow(0 10px 12px rgba(0,0,0,0.35))' } : undefined}>{draw(layer.colors ?? [], life.since)}</g>
      </svg>
    </div>
  );
};
