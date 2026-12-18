/**
 * Drawn animated places for characters to act in: rooms and streets, flat-illustration
 * style, tinted by the reel's palette. Things in them keep moving (steam, clocks, clouds past
 * the window, lamps, spotlights, swaying trees), and the floor sits low so a character's feet
 * land on it.
 */
import React from 'react';
import { FRAME_H as H, FRAME_W as W } from './schema';

type P = { t: number; c: string[]; seed: string; speed: number };
const col = (c: string[], i: number, f: string) => c[i] ?? c[c.length - 1] ?? f;
const FLOOR = 1500;

function Window({ x, y, w, h, t, sky, frame, night }: { x: number; y: number; w: number; h: number; t: number; sky: string; frame: string; night?: boolean }) {
  const cloud = (k: number) => ((t * 18 + k * 260) % (w + 300)) - 150;
  return (
    <g>
      <clipPath id={`win${x}${y}`}>
        <rect x={x} y={y} width={w} height={h} />
      </clipPath>
      <rect x={x} y={y} width={w} height={h} fill={sky} />
      <g clipPath={`url(#win${x}${y})`}>
        {night ? (
          <>
            <circle cx={x + w * 0.7} cy={y + h * 0.3} r={40} fill="#fff6d5" />
            {Array.from({ length: 14 }, (_, i) => (
              <circle key={i} cx={x + ((i * 97) % w)} cy={y + ((i * 53) % (h * 0.8))} r={2 + (i % 3)} fill="#fff" opacity={0.4 + 0.5 * Math.abs(Math.sin(t * 2 + i))} />
            ))}
          </>
        ) : (
          [0, 1, 2].map((k) => (
            <g key={k} transform={`translate(${x + cloud(k)} ${y + 50 + k * 70})`} fill="#ffffff" opacity={0.9}>
              <ellipse cx={0} cy={0} rx={60} ry={24} />
              <ellipse cx={40} cy={-12} rx={40} ry={22} />
            </g>
          ))
        )}
      </g>
      <rect x={x} y={y} width={w} height={h} fill="none" stroke={frame} strokeWidth={18} />
      <path d={`M${x + w / 2} ${y} V${y + h} M${x} ${y + h / 2} H${x + w}`} stroke={frame} strokeWidth={10} />
    </g>
  );
}

function Clock({ x, y, t, ink }: { x: number; y: number; t: number; ink: string }) {
  const a = t * 36;
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle r={58} fill="#fff" stroke={ink} strokeWidth={8} />
      <line x1={0} y1={0} x2={0} y2={-36} stroke={ink} strokeWidth={7} strokeLinecap="round" transform={`rotate(${a / 12})`} />
      <line x1={0} y1={0} x2={0} y2={-48} stroke={ink} strokeWidth={4} strokeLinecap="round" transform={`rotate(${a})`} />
    </g>
  );
}

function Steam({ x, y, t }: { x: number; y: number; t: number }) {
  return (
    <g>
      {[0, 1, 2].map((k) => {
        const p = ((t * 0.6 + k / 3) % 1);
        return (
          <path
            key={k}
            d={`M${x + (k - 1) * 22} ${y - p * 160} q14 -20 0 -40 q-14 -20 0 -40`}
            stroke="#ffffff"
            strokeWidth={8}
            fill="none"
            strokeLinecap="round"
            opacity={(1 - p) * 0.7}
          />
        );
      })}
    </g>
  );
}

function Kitchen({ t, c }: P) {
  const wall = col(c, 1, '#f3e6d3');
  const ink = '#2a2320';
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      {Array.from({ length: 9 }, (_, i) => (
        <line key={i} x1={0} y1={700 + i * 60} x2={W} y2={700 + i * 60} stroke="#000" opacity={0.05} strokeWidth={3} />
      ))}
      <Window x={120} y={260} w={380} h={360} t={t} sky="#9fd3ff" frame="#ffffff" />
      <Clock x={820} y={360} t={t} ink={ink} />
      <rect x={0} y={1180} width={W} height={60} fill={col(c, 2, '#c0392b')} />
      <rect x={0} y={1240} width={W} height={260} fill={col(c, 0, '#6d4c41')} />
      {[0, 1, 2, 3].map((i) => <rect key={i} x={40 + i * 260} y={1280} width={220} height={180} rx={14} fill="#000" opacity={0.08} />)}
      <rect x={620} y={1060} width={240} height={130} rx={20} fill="#37474f" />
      <rect x={600} y={1050} width={280} height={26} rx={10} fill="#263238" />
      <Steam x={740} y={1040} t={t} />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#d7c4a8" />
      {Array.from({ length: 8 }, (_, i) => <line key={i} x1={i * 150} y1={FLOOR} x2={i * 150 - 120} y2={H} stroke="#000" opacity={0.07} strokeWidth={4} />)}
    </svg>
  );
}

function Bedroom({ t, c }: P) {
  const wall = col(c, 0, '#1e2140');
  const lamp = 0.75 + 0.08 * Math.sin(t * 3);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      <Window x={560} y={300} w={380} h={460} t={t} sky="#0b1030" frame={col(c, 1, '#3a3f6b')} night />
      <radialGradient id="lampglow">
        <stop offset="0" stopColor="#ffd88a" stopOpacity={lamp} />
        <stop offset="1" stopColor="#ffd88a" stopOpacity={0} />
      </radialGradient>
      <circle cx={220} cy={1000} r={420} fill="url(#lampglow)" />
      <path d="M170 940 L270 940 L245 860 L195 860Z" fill="#ffe0a0" />
      <rect x={214} y={940} width={12} height={160} fill="#333" />
      <rect x={120} y={1100} width={200} height={260} rx={10} fill={col(c, 1, '#3a3f6b')} />
      <rect x={380} y={1180} width={640} height={200} rx={24} fill={col(c, 2, '#e57373')} />
      <rect x={380} y={1120} width={180} height={100} rx={30} fill="#f5f5f5" />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#2a2440" />
    </svg>
  );
}

function Office({ t, c }: P) {
  const wall = col(c, 1, '#dfe6ee');
  const glow = 0.5 + 0.2 * Math.sin(t * 5);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      <rect x={0} y={0} width={W} height={160} fill="#000" opacity={0.06} />
      <Window x={80} y={260} w={420} h={520} t={t} sky="#bfe3ff" frame="#ffffff" />
      <Clock x={820} y={380} t={t * 4} ink="#263238" />
      <rect x={560} y={980} width={420} height={260} rx={16} fill="#263238" />
      <rect x={580} y={1000} width={380} height={220} rx={8} fill={col(c, 2, '#4fc3f7')} opacity={glow + 0.3} />
      {Array.from({ length: 6 }, (_, i) => (
        <rect key={i} x={600} y={1020 + i * 32} width={80 + ((i * 97 + Math.floor(t * 4) * 31) % 240)} height={12} rx={6} fill="#fff" opacity={0.7} />
      ))}
      <rect x={740} y={1240} width={40} height={80} fill="#263238" />
      <rect x={480} y={1320} width={600} height={34} rx={8} fill={col(c, 0, '#795548')} />
      <path d="M180 1320 q-40 -120 20 -200 q20 80 -20 200z M180 1320 q60 -100 0 -220" fill="#43a047" transform={`rotate(${2 * Math.sin(t)} 180 1320)`} />
      <rect x={140} y={1320} width={80} height={90} rx={10} fill="#8d6e63" />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#9e9e9e" />
    </svg>
  );
}

function Cafe({ t, c }: P) {
  const wall = col(c, 0, '#4e342e');
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      {Array.from({ length: 6 }, (_, i) => (
        <g key={i}>
          <line x1={90 + i * 180} y1={0} x2={90 + i * 180} y2={220 + (i % 2) * 60} stroke="#222" strokeWidth={4} />
          <circle cx={90 + i * 180} cy={240 + (i % 2) * 60} r={26} fill="#ffe082" opacity={0.75 + 0.25 * Math.sin(t * 2 + i)} />
          <circle cx={90 + i * 180} cy={240 + (i % 2) * 60} r={70} fill="#ffe082" opacity={0.12} />
        </g>
      ))}
      <rect x={80} y={480} width={920} height={440} rx={20} fill="#000" opacity={0.25} />
      <text x={540} y={600} textAnchor="middle" fontFamily="cl-caveat, cursive" fontSize={90} fill="#fff" opacity={0.9}>menu</text>
      {['flat white', 'oat latte', 'cake of the day'].map((m, i) => (
        <text key={m} x={540} y={700 + i * 70} textAnchor="middle" fontFamily="cl-caveat, cursive" fontSize={54} fill="#fff" opacity={0.75}>{m}</text>
      ))}
      <rect x={0} y={1200} width={W} height={300} fill={col(c, 1, '#8d6e63')} />
      <rect x={0} y={1180} width={W} height={30} fill={col(c, 2, '#d7ccc8')} />
      <path d="M760 1140 h90 v50 q0 30 -45 30 q-45 0 -45 -30z" fill="#fff" />
      <Steam x={805} y={1130} t={t} />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#3e2723" />
    </svg>
  );
}

function Stage({ t, c }: P) {
  const curtain = col(c, 1, '#8e1b2b');
  const sweep = Math.sin(t * 0.9) * 26;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill="#0d0d12" />
      {[-1, 1].map((sd) => (
        <polygon
          key={sd}
          points={`${540 + sd * 420},0 ${540 + sd * 380},0 ${540 + sd * 40 + sweep * sd},${FLOOR + 80} ${540 + sd * 340 + sweep * sd},${FLOOR + 80}`}
          fill="#fff7d6"
          opacity={0.13}
        />
      ))}
      <ellipse cx={540 + sweep} cy={FLOOR + 60} rx={360} ry={70} fill="#fff7d6" opacity={0.22} />
      {Array.from({ length: 10 }, (_, i) => (
        <rect key={i} x={i * 24 - 10} y={0} width={30} height={H} fill={curtain} opacity={i % 2 ? 1 : 0.8} transform={`skewX(${Math.sin(t + i) * 0.6})`} />
      ))}
      {Array.from({ length: 10 }, (_, i) => (
        <rect key={i} x={W - 230 + i * 24} y={0} width={30} height={H} fill={curtain} opacity={i % 2 ? 1 : 0.8} />
      ))}
      <path d={`M0 0 H${W} V170 Q${W / 2} 260 0 170Z`} fill={curtain} />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#3b2a1a" />
      {Array.from({ length: 12 }, (_, i) => (
        <circle key={i} cx={40 + i * 92} cy={H - 40} r={50} fill="#000" opacity={0.85} />
      ))}
    </svg>
  );
}

function Park({ t, c, speed }: P) {
  const sky = col(c, 0, '#87ceeb');
  const grass = col(c, 1, '#7cb342');
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={sky} />
      <circle cx={820} cy={380} r={90} fill={col(c, 3, '#fff59d')} />
      {[0, 1, 2].map((k) => (
        <g key={k} transform={`translate(${((t * speed * 20 + k * 420) % (W + 400)) - 200} ${260 + k * 120})`} fill="#fff" opacity={0.9}>
          <ellipse rx={90} ry={34} />
          <ellipse cx={60} cy={-18} rx={60} ry={30} />
        </g>
      ))}
      <path d={`M0 1200 Q270 1080 540 1180 T1080 1150 V${H} H0Z`} fill={grass} opacity={0.7} />
      {[160, 900].map((x, i) => (
        <g key={x} transform={`rotate(${2.5 * Math.sin(t * 1.3 + i)} ${x} 1420)`}>
          <rect x={x - 18} y={1100} width={36} height={330} fill="#6d4c41" />
          <circle cx={x} cy={1040} r={150} fill={col(c, 2, '#388e3c')} />
          <circle cx={x - 90} cy={1100} r={100} fill={col(c, 2, '#388e3c')} />
          <circle cx={x + 90} cy={1100} r={100} fill={col(c, 2, '#388e3c')} />
        </g>
      ))}
      <rect x={0} y={FLOOR - 40} width={W} height={H - FLOOR + 40} fill={grass} />
      <path d={`M300 ${H} Q520 ${FLOOR + 60} 760 ${FLOOR - 40}`} stroke="#d7ccc8" strokeWidth={120} fill="none" opacity={0.8} />
    </svg>
  );
}

export const ROOMS: Record<string, React.FC<P>> = {
  kitchen: Kitchen,
  bedroom: Bedroom,
  office: Office,
  cafe: Cafe,
  stage: Stage,
  park: Park,
};
