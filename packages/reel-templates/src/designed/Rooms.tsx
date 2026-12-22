/**
 * Drawn animated places for characters to act in: rooms and streets, flat-illustration
 * style, tinted by the reel's palette. Things in them keep moving (steam, clocks, clouds past
 * the window, lamps, spotlights, swaying trees), and the floor sits low so a character's feet
 * land on it.
 */
import React from 'react';
import { FRAME_H as H, FRAME_W as W } from './schema';

type P = { t: number; c: string[]; seed: string; speed: number; keep?: number[][]; time?: string; front?: string };

/** True when a piece of wall decor at this box would sit behind words. */
function blocked(keep: number[][] | undefined, x: number, y: number, w: number, h: number): boolean {
  return (keep ?? []).some(([kx = 0, ky = 0, kw = 0, kh = 0]) => x < kx + kw && kx < x + w && y < ky + kh && ky < y + h);
}
const col = (c: string[], i: number, f: string) => c[i] ?? c[c.length - 1] ?? f;
const FLOOR = 1500;

/** A window (or other decor) in the first of these places that no words cover. */
function spot(keep: number[][] | undefined, places: Array<[number, number, number, number]>): [number, number, number, number] | null {
  return places.find(([x, y, w, h]) => !blocked(keep, x - 9, y - 9, w + 18, h + 18)) ?? null;
}

/** The sky outside at each time of day. */
const SKIES: Record<string, string> = { dawn: '#ffc9a3', dusk: '#e8805c', night: '#0b1030' };

function WallWindow({ keep, places, t, sky, frame, time }: { keep?: number[][]; places: Array<[number, number, number, number]>; t: number; sky: string; frame: string; time?: string }) {
  const at = spot(keep, places);
  if (!at) return null;
  const [x, y, w, h] = at;
  return (
    <g>
      {time === 'dawn' || time === 'dusk' ? (
        <polygon points={`${x},${y} ${x + w},${y} ${x + w + 420},${FLOOR + 200} ${x + 200},${FLOOR + 200}`} fill={SKIES[time]} opacity={0.16 + 0.02 * Math.sin(t)} />
      ) : null}
      <Window x={x} y={y} w={w} h={h} t={t} sky={SKIES[time ?? ''] ?? sky} frame={frame} night={time === 'night'} low={time === 'dawn' || time === 'dusk'} />
    </g>
  );
}

/** A sky's colour outdoors at a time of day (the scene's own colour by day). */
const skyAt = (time: string | undefined, day: string) => SKIES[time ?? ''] ?? day;

function Window({ x, y, w, h, t, sky, frame, night, low }: { x: number; y: number; w: number; h: number; t: number; sky: string; frame: string; night?: boolean; low?: boolean }) {
  const cloud = (k: number) => ((t * 18 + k * 260) % (w + 300)) - 150;
  return (
    <g>
      <clipPath id={`win${x}${y}`}>
        <rect x={x} y={y} width={w} height={h} />
      </clipPath>
      <rect x={x} y={y} width={w} height={h} fill={sky} />
      <g clipPath={`url(#win${x}${y})`}>
        {low ? <circle cx={x + w * 0.62} cy={y + h * 0.82 - Math.min(h * 0.16, t * 7)} r={w * 0.17} fill="#fff1c9" /> : null}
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

function Kitchen({ t, c, keep, time }: P) {
  const wall = col(c, 1, '#f3e6d3');
  const ink = '#2a2320';
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      {Array.from({ length: 9 }, (_, i) => (
        <line key={i} x1={0} y1={700 + i * 60} x2={W} y2={700 + i * 60} stroke="#000" opacity={0.05} strokeWidth={3} />
      ))}
      <WallWindow keep={keep} places={[[120, 260, 380, 360], [580, 260, 380, 360], [70, 700, 330, 330], [680, 640, 320, 340], [280, 830, 330, 330], [700, 830, 330, 330]]} t={t} sky="#9fd3ff" frame="#ffffff" time={time} />
      {!blocked(keep, 730, 270, 180, 180) && <Clock x={820} y={360} t={t} ink={ink} />}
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

function Bedroom({ t, c, keep, time }: P) {
  const wall = col(c, 0, '#1e2140');
  const lamp = 0.75 + 0.08 * Math.sin(t * 3);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      <WallWindow keep={keep} places={[[560, 300, 380, 460], [90, 300, 380, 460], [640, 660, 340, 380], [280, 830, 330, 330], [700, 830, 330, 330]]} t={t} sky="#9fd3ff" frame={col(c, 1, '#3a3f6b')} time={time ?? 'night'} />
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

const OFFICE_WINDOWS: Array<[number, number, number, number]> = [[80, 260, 420, 520], [560, 260, 420, 520], [620, 600, 360, 360], [60, 700, 340, 400], [280, 830, 330, 330], [700, 830, 330, 330]];

function Office({ t, c, keep, time, front }: P) {
  const wall = col(c, 1, '#dfe6ee');
  const glow = 0.5 + 0.2 * Math.sin(t * 5);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      <rect x={0} y={0} width={W} height={160} fill="#000" opacity={0.06} />
      <WallWindow keep={keep} places={OFFICE_WINDOWS} t={t} sky="#bfe3ff" frame={time === 'night' ? '#5a6078' : '#ffffff'} time={time} />
      {!blocked(keep, 730, 290, 180, 180) && <Clock x={820} y={380} t={t * 4} ink="#263238" />}
      {front && front !== 'none' ? (
        <g>
          {/* A bookshelf on whichever side the window isn't. */}
          <g transform={`translate(${(spot(keep, OFFICE_WINDOWS)?.[0] ?? 0) < 400 ? 590 : 0} 0)`}>
            <rect x={90} y={1010} width={300} height={16} fill={col(c, 0, '#795548')} />
            <rect x={90} y={1010} width={300} height={16} fill="#fff" opacity={0.18} />
            {[0, 1, 2, 3, 4, 5].map((i) => <rect key={i} x={104 + i * 42} y={1010 - 90 - (i % 3) * 16} width={34} height={90 + (i % 3) * 16} fill={col(c, i % 2 ? 2 : 3, '#90a4ae')} opacity={0.7} />)}
          </g>
        </g>
      ) : (
        <g>
      <rect x={560} y={980} width={420} height={260} rx={16} fill="#263238" />
      <rect x={580} y={1000} width={380} height={220} rx={8} fill={col(c, 2, '#4fc3f7')} opacity={glow + 0.3} />
      {Array.from({ length: 6 }, (_, i) => (
        <rect key={i} x={600} y={1020 + i * 32} width={80 + ((i * 97 + Math.floor(t * 4) * 31) % 240)} height={12} rx={6} fill="#fff" opacity={0.7} />
      ))}
      <rect x={740} y={1240} width={40} height={80} fill="#263238" />
      <rect x={480} y={1320} width={600} height={34} rx={8} fill={col(c, 0, '#795548')} />
        </g>
      )}
      <path d="M180 1320 q-40 -120 20 -200 q20 80 -20 200z M180 1320 q60 -100 0 -220" fill="#43a047" transform={`rotate(${2 * Math.sin(t)} 180 1320)`} />
      <rect x={140} y={1320} width={80} height={90} rx={10} fill="#8d6e63" />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill={wall} />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#000" opacity={0.22} />
      <rect x={0} y={FLOOR - 16} width={W} height={16} fill="#000" opacity={0.14} />
    </svg>
  );
}

function Cafe({ t, c, keep }: P) {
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
      {!blocked(keep, 80, 480, 920, 440) && (
        <>
      <text x={540} y={600} textAnchor="middle" fontFamily="cl-caveat, cursive" fontSize={90} fill="#fff" opacity={0.9}>menu</text>
      {['flat white', 'oat latte', 'cake of the day'].map((m, i) => (
        <text key={m} x={540} y={700 + i * 70} textAnchor="middle" fontFamily="cl-caveat, cursive" fontSize={54} fill="#fff" opacity={0.75}>{m}</text>
      ))}
        </>
      )}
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

/** How much of a box (0..1) is covered by the boxes kept clear for words. */
function covered(keep: number[][] | undefined, x: number, y: number, w: number, h: number): number {
  let most = 0;
  for (const [kx = 0, ky = 0, kw = 0, kh = 0] of keep ?? []) {
    const ox = Math.max(0, Math.min(x + w, kx + kw) - Math.max(x, kx));
    const oy = Math.max(0, Math.min(y + h, ky + kh) - Math.max(y, ky));
    most = Math.max(most, (ox * oy) / (w * h));
  }
  return most;
}

function Park({ t, c, speed, keep, time }: P) {
  const sky = skyAt(time, col(c, 0, '#87ceeb'));
  const grass = col(c, 1, '#7cb342');
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={sky} />
      <circle cx={820} cy={380} r={90} fill={col(c, 3, '#fff59d')} />
      {[0, 1, 2].map((k) => {
        const cx = ((t * speed * 20 + k * 420) % (W + 400)) - 200;
        const cy = 260 + k * 120;
        // Clouds drifting behind words fade out of the way so the words stay readable.
        const fade = 1 - Math.min(1, covered(keep, cx - 90 - 30, cy - 48 - 30, 240, 112) * 2.5);
        return (
          <g key={k} transform={`translate(${cx} ${cy})`} fill="#fff" opacity={0.9 * fade}>
            <ellipse rx={90} ry={34} />
            <ellipse cx={60} cy={-18} rx={60} ry={30} />
          </g>
        );
      })}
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


function Street({ t, c, speed, time }: P) {
  const sky = skyAt(time, col(c, 0, '#141a33'));
  const car = ((t * speed * 420) % (W + 700)) - 400;
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={sky} />
      {[[0, 520, 300], [320, 420, 260], [600, 560, 240], [860, 460, 260]].map(([x, top, w], i) => (
        <g key={i}>
          <rect x={x} y={top} width={w} height={FLOOR - top} fill={col(c, 1, '#2b2f55')} opacity={0.9 - i * 0.08} />
          {Array.from({ length: 12 }, (_, k) => (
            <rect key={k} x={x! + 24 + (k % 3) * 80} y={top! + 40 + Math.floor(k / 3) * 110} width={44} height={60} fill="#ffd77a" opacity={(k * 7 + i) % 5 === 0 ? 0.15 : 0.75} />
          ))}
        </g>
      ))}
      {[180, 760].map((x, i) => (
        <g key={x}>
          <rect x={x - 8} y={1060} width={16} height={FLOOR - 1060} fill="#2a2a2a" />
          <path d={`M${x - 8} 1060 q40 -40 80 0`} stroke="#2a2a2a" strokeWidth={14} fill="none" />
          <circle cx={x + 72} cy={1074} r={16} fill="#fff3bf" />
          <polygon points={`${x + 56},1080 ${x + 88},1080 ${x + 170},${FLOOR} ${x - 26},${FLOOR}`} fill="#fff3bf" opacity={0.1 + 0.03 * Math.sin(t * 7 + i)} />
        </g>
      ))}
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#3a3a44" />
      <rect x={0} y={FLOOR + 160} width={W} height={260} fill="#26262e" />
      {Array.from({ length: 8 }, (_, i) => <rect key={i} x={(i * 160 - (t * speed * 420) % 160)} y={FLOOR + 280} width={90} height={12} fill="#e9ecef" opacity={0.6} />)}
      <g transform={`translate(${car} ${FLOOR + 150})`}>
        <rect x={0} y={0} width={300} height={70} rx={20} fill={col(c, 2, '#e03131')} />
        <path d="M60 0 L100 -50 H210 L250 0Z" fill={col(c, 2, '#e03131')} />
        <path d="M110 -40 H200 L230 0 H90Z" fill="#a5d8ff" opacity={0.7} />
        <circle cx={70} cy={70} r={28} fill="#111" />
        <circle cx={240} cy={70} r={28} fill="#111" />
        <circle cx={298} cy={26} r={10} fill="#fff3bf" />
      </g>
    </svg>
  );
}

function Classroom({ t, c, keep }: P) {
  const wall = col(c, 1, '#e6f2e6');
  const drawn = Math.min(1, (t % 6) / 4);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      <rect x={70} y={300} width={940} height={620} rx={10} fill="#7a5230" />
      <rect x={90} y={320} width={900} height={580} fill={col(c, 0, '#2f4f3a')} />
      <path d="M160 460 q120 -80 240 0 t240 0 t240 0 M180 620 h520 M180 720 h360" stroke="#f8f9fa" strokeWidth={8} fill="none" strokeLinecap="round" pathLength={1} strokeDasharray={`${drawn} 1`} opacity={0.85} />
      {!blocked(keep, 790, 120, 180, 180) && <Clock x={880} y={210} t={t} ink="#333" />}
      <rect x={0} y={1180} width={W} height={18} fill="#b08968" />
      {[120, 600].map((x) => (
        <g key={x}>
          <rect x={x} y={1300} width={360} height={26} rx={6} fill="#c08552" />
          <rect x={x + 20} y={1326} width={14} height={FLOOR - 1326} fill="#6f4e37" />
          <rect x={x + 326} y={1326} width={14} height={FLOOR - 1326} fill="#6f4e37" />
        </g>
      ))}
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#c9b79c" />
    </svg>
  );
}

function Gym({ t, c, keep }: P) {
  const wall = col(c, 0, '#22262e');
  const neon = 0.7 + 0.3 * Math.abs(Math.sin(t * 2.3));
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={wall} />
      <rect x={80} y={300} width={920} height={700} rx={10} fill="#9fb3c8" opacity={0.18} stroke="#adb5bd" strokeWidth={10} />
      {!blocked(keep, 80, 140, 920, 140) && <text x={540} y={250} textAnchor="middle" fontFamily="cl-bungee, sans-serif" fontSize={110} fill={col(c, 2, '#ff2e63')} opacity={neon} style={{ filter: `drop-shadow(0 0 18px ${col(c, 2, '#ff2e63')})` }}>NO DAYS OFF</text>}
      {[0, 1, 2].map((k) => (
        <g key={k} transform={`translate(${170 + k * 300} 1200)`}>
          <rect x={-90} y={-8} width={180} height={16} fill="#adb5bd" />
          <rect x={-110} y={-50} width={26} height={100} rx={6} fill="#343a40" />
          <rect x={84} y={-50} width={26} height={100} rx={6} fill="#343a40" />
        </g>
      ))}
      <rect x={0} y={1290} width={W} height={20} fill="#495057" />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill="#343a40" />
      {Array.from({ length: 6 }, (_, i) => <rect key={i} x={i * 200} y={FLOOR} width={190} height={H - FLOOR} fill="#000" opacity={i % 2 ? 0.12 : 0} />)}
    </svg>
  );
}

function Beach({ t, c, speed, time }: P) {
  const sky = skyAt(time, col(c, 0, '#ffd8a8'));
  const sea = col(c, 1, '#4dabf7');
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={sky} />
      <circle cx={540} cy={760 + Math.sin(t * 0.3) * 6} r={150} fill={col(c, 3, '#ffe066')} />
      {[0, 1].map((k) => {
        const x = ((t * speed * 60 + k * 500) % (W + 200)) - 100;
        return <path key={k} d={`M${x} ${420 + k * 90} q20 -20 40 0 q20 -20 40 0`} stroke="#495057" strokeWidth={6} fill="none" />;
      })}
      <rect x={0} y={900} width={W} height={FLOOR - 900} fill={sea} />
      {Array.from({ length: 5 }, (_, i) => (
        <path key={i} d={`M${-200 + ((t * 40 * speed + i * 37) % 200)} ${960 + i * 110} ${Array.from({ length: 8 }, () => 'q50 -24 100 0 t100 0').join(' ')}`} stroke="#fff" strokeWidth={6} fill="none" opacity={0.5} />
      ))}
      <path d={`M0 ${FLOOR - 30 + 14 * Math.sin(t * 1.2)} Q540 ${FLOOR - 70 + 14 * Math.sin(t * 1.2 + 1)} ${W} ${FLOOR - 30} V${H} H0Z`} fill="#fff" opacity={0.6} />
      <rect x={0} y={FLOOR} width={W} height={H - FLOOR} fill={col(c, 2, '#f4d6a0')} />
      <g transform={`rotate(${2 * Math.sin(t)} 900 ${FLOOR})`}>
        <rect x={892} y={1080} width={16} height={FLOOR - 1080} fill="#795548" />
        <path d="M760 1100 Q900 960 1040 1100Z" fill={col(c, 2, '#ff6b6b')} />
      </g>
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
  street: Street,
  classroom: Classroom,
  gym: Gym,
  beach: Beach,
};
