/**
 * Code-drawn animated worlds: real animation (things move every frame), in any palette,
 * at no cost per reel. Each world is a pure function of time, palette and seed.
 */
import React, { useId } from 'react';
import { FOG, fogBank, grainImage } from './grain';
import { rng } from './motion';
import { ROOMS } from './Rooms';
import { FRAME_H as H, FRAME_W as W } from './schema';
import { softDisc, softDiscStyle, useSoftCanvas } from './soft';

type WorldProps = { t: number; c: string[]; seed: string; speed: number; keep?: number[][]; time?: string; front?: string };

const col = (c: string[], i: number, fallback: string) => c[i] ?? c[c.length - 1] ?? fallback;

function Skyline({ t, c, seed, speed }: WorldProps) {
  const layers = [0, 1, 2].map((li) => {
    const r = rng(`${seed}sky${li}`);
    const bs: Array<{ x: number; w: number; h: number; win: number[] }> = [];
    let x = -100;
    while (x < W * 2.2) {
      const w = 70 + r() * 150;
      const h = 300 + r() * (500 + li * 350);
      const win: number[] = [];
      for (let k = 0; k < 40; k++) win.push(r());
      bs.push({ x, w, h, win });
      x += w + 6 + r() * 20;
    }
    return bs;
  });
  const sky = col(c, 0, '#0b1026');
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id={`g${seed}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={sky} />
          <stop offset="1" stopColor={col(c, 1, '#3a2a6a')} />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill={`url(#g${seed})`} />
      <circle cx={760} cy={520 + Math.sin(t * 0.2) * 10} r={110} fill={col(c, 3, '#ffe9b0')} opacity={0.85} />
      {layers.map((bs, li) => {
        const shift = -((t * speed * (8 + li * 14)) % (W * 1.1));
        const shade = li === 0 ? 0.35 : li === 1 ? 0.6 : 0.95;
        return (
          <g key={li} transform={`translate(${shift},0)`} opacity={1}>
            {bs.map((b, bi) => (
              <g key={bi}>
                <rect x={b.x} y={H - b.h - li * 40} width={b.w} height={b.h + 200} fill={col(c, 2, '#141a33')} opacity={shade} />
                {li === 2 &&
                  b.win.map((v, k) => {
                    const cx = b.x + 12 + (k % 4) * (b.w / 4.4);
                    const cy = H - b.h + 30 + Math.floor(k / 4) * 46;
                    if (cy > H - 60) return null;
                    const on = (Math.floor(t * 1.5 + v * 20) + k) % 7 !== 0 && v > 0.35;
                    return on ? <rect key={k} x={cx} y={cy} width={14} height={22} fill={col(c, 3, '#ffd36b')} opacity={0.6 + 0.4 * v} /> : null;
                  })}
              </g>
            ))}
          </g>
        );
      })}
    </svg>
  );
}

function Waves({ t, c, speed }: WorldProps) {
  const rows = 6;
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={col(c, 0, '#0a2a43')} />
      <circle cx={540} cy={700} r={180} fill={col(c, 3, '#ffd9a0')} opacity={0.9} />
      {Array.from({ length: rows }, (_, i) => {
        const y0 = 900 + i * 170;
        const amp = 26 + i * 8;
        const k = 0.006 - i * 0.0004;
        let d = `M 0 ${H} L 0 ${y0}`;
        for (let x = 0; x <= W; x += 20) {
          d += ` L ${x} ${y0 + amp * Math.sin(x * k + t * speed * (1 + i * 0.35) + i)}`;
        }
        d += ` L ${W} ${H} Z`;
        return <path key={i} d={d} fill={i % 2 ? col(c, 1, '#1d5f8a') : col(c, 2, '#2f86b5')} opacity={0.55 + i * 0.08} />;
      })}
    </svg>
  );
}

function Stars({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}stars`);
  const stars = Array.from({ length: 220 }, () => ({ x: r() * W, y: r() * H, s: 0.6 + r() * 2.6, p: r() * 6 }));
  const shoot = ((t * speed * 0.35) % 1) * 1.8;
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <radialGradient id={`n${seed}`} cx="0.3" cy="0.35" r="0.8">
          <stop offset="0" stopColor={col(c, 1, '#3b1f6b')} />
          <stop offset="1" stopColor={col(c, 0, '#05040f')} />
        </radialGradient>
      </defs>
      <rect width={W} height={H} fill={`url(#n${seed})`} />
      {stars.map((s, i) => (
        <circle key={i} cx={s.x} cy={(s.y + t * 6 * speed) % H} r={s.s} fill={col(c, 3, '#fff')} opacity={0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 3 + s.p))} />
      ))}
      {shoot < 1 && (
        <line x1={900 - shoot * 900} y1={200 + shoot * 500} x2={900 - shoot * 900 + 160} y2={200 + shoot * 500 - 90} stroke={col(c, 3, '#fff')} strokeWidth={4} strokeLinecap="round" opacity={1 - shoot} />
      )}
    </svg>
  );
}

function Mountains({ t, c, seed, speed }: WorldProps) {
  const ridge = (li: number) => {
    const r = rng(`${seed}m${li}`);
    let d = `M -200 ${H}`;
    const base = 1000 + li * 220;
    for (let x = -200; x <= W * 2 + 200; x += 120) d += ` L ${x} ${base - r() * (380 - li * 60)}`;
    return `${d} L ${W * 2 + 200} ${H} Z`;
  };
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id={`ms${seed}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={col(c, 0, '#ff9a6b')} />
          <stop offset="0.7" stopColor={col(c, 1, '#ffd2a1')} />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill={`url(#ms${seed})`} />
      <circle cx={540} cy={820 - t * 8 * speed} r={150} fill={col(c, 3, '#fff3d6')} />
      {[0, 1, 2, 3].map((li) => (
        <g key={`c${li}`} transform={`translate(${((t * speed * (10 + li * 6) + li * 300) % (W + 400)) - 300}, ${300 + li * 110})`} opacity={0.75}>
          <ellipse cx={0} cy={0} rx={120} ry={34} fill="#fff" />
          <ellipse cx={60} cy={-20} rx={80} ry={36} fill="#fff" />
        </g>
      ))}
      {[0, 1, 2, 3].map((li) => (
        <path key={li} d={ridge(li)} fill={col(c, 2, '#4a3b6b')} opacity={0.35 + li * 0.2} transform={`translate(${-(t * speed * (3 + li * 5)) % 600},0)`} />
      ))}
    </svg>
  );
}

function Sunburst({ t, c, speed }: WorldProps) {
  const n = 24;
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={col(c, 0, '#ffb000')} />
      <g transform={`translate(540 960) rotate(${t * 12 * speed})`}>
        {Array.from({ length: n }, (_, i) => (
          <path key={i} d="M0 0 L -140 -2200 L 140 -2200 Z" transform={`rotate(${(360 / n) * i})`} fill={col(c, 1, '#ff7a00')} opacity={i % 2 ? 0.9 : 0} />
        ))}
      </g>
      <circle cx={540} cy={960} r={260 + 10 * Math.sin(t * 3)} fill={col(c, 2, '#fff1c2')} opacity={0.35} />
    </svg>
  );
}

function Blobs({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}blob`);
  const blobs = Array.from({ length: 6 }, (_, i) => ({ x: r() * W, y: r() * H, rad: 380 + r() * 380, p: r() * 6, ci: i % Math.max(1, c.length - 1) + 1 }));
  return (
    <div style={{ position: 'absolute', inset: 0, background: col(c, 0, '#120c2e'), overflow: 'hidden' }}>
      {blobs.map((b, i) => (
        <div
          key={i}
          style={{
            ...softDiscStyle(
              b.x + 180 * Math.sin(t * 0.5 * speed + b.p) - b.rad,
              b.y + 220 * Math.cos(t * 0.4 * speed + b.p) - b.rad,
              b.rad * 2,
              120,
              col(c, b.ci, '#ff4ecd'),
            ),
            opacity: 0.85,
          }}
        />
      ))}
    </div>
  );
}

function Synthwave({ t, c, speed }: WorldProps) {
  const horizon = 1050;
  const lines = [];
  const off = (t * speed * 0.8) % 1;
  for (let i = 0; i < 18; i++) {
    const z = (i + off) / 18;
    const y = horizon + (H - horizon) * z ** 2.2;
    lines.push(<line key={`h${i}`} x1={0} x2={W} y1={y} y2={y} stroke={col(c, 2, '#ff2bd6')} strokeWidth={2 + z * 4} opacity={0.3 + z * 0.7} />);
  }
  for (let i = -12; i <= 12; i++) {
    lines.push(<line key={`v${i}`} x1={540 + i * 40} y1={horizon} x2={540 + i * 260} y2={H} stroke={col(c, 2, '#ff2bd6')} strokeWidth={3} opacity={0.7} />);
  }
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id="sw" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={col(c, 0, '#12002b')} />
          <stop offset="1" stopColor={col(c, 1, '#5b0a6e')} />
        </linearGradient>
        <linearGradient id="sun" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={col(c, 3, '#ffe600')} />
          <stop offset="1" stopColor={col(c, 2, '#ff2bd6')} />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill="url(#sw)" />
      <circle cx={540} cy={horizon - 120} r={260} fill="url(#sun)" />
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <rect key={i} x={260} y={horizon - 200 + i * 32 + ((t * speed * 20) % 32)} width={560} height={6 + i * 2} fill={col(c, 0, '#12002b')} />
      ))}
      <rect y={horizon} width={W} height={H - horizon} fill={col(c, 0, '#12002b')} />
      {lines}
    </svg>
  );
}

function Tunnel({ t, c, speed }: WorldProps) {
  const rings = 16;
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={col(c, 0, '#000')} />
      {Array.from({ length: rings }, (_, i) => {
        const z = ((i / rings + t * speed * 0.25) % 1) ** 2.4;
        const s = 40 + z * 2400;
        return (
          <rect
            key={i}
            x={540 - s / 2}
            y={960 - s * 0.9}
            width={s}
            height={s * 1.8}
            rx={s * 0.1}
            fill="none"
            stroke={col(c, 1 + (i % Math.max(1, c.length - 1)), '#00e5ff')}
            strokeWidth={2 + z * 26}
            opacity={Math.min(1, z * 3)}
            transform={`rotate(${t * 10 * speed + i * 4} 540 960)`}
          />
        );
      })}
    </svg>
  );
}

/** `behindGlass` is the blur of a wet window in front of the lights. */
function Bokeh({ t, c, seed, speed, behindGlass = 0 }: WorldProps & { behindGlass?: number }) {
  const r = rng(`${seed}bk`);
  const dots = Array.from({ length: 40 }, () => ({ x: r() * W, y: r() * H, s: 30 + r() * 140, p: r() * 6, ci: Math.floor(r() * 3) + 1 }));
  return (
    <div style={{ position: 'absolute', inset: 0, background: col(c, 0, '#0d0a14'), overflow: 'hidden' }}>
      {dots.map((d, i) => (
        <div
          key={i}
          style={{
            ...softDiscStyle(
              d.x + 30 * Math.sin(t * 0.6 * speed + d.p),
              (d.y - t * 20 * speed + H * 2) % (H + 200) - 100,
              d.s,
              Math.hypot(d.s / 14, behindGlass),
              col(c, d.ci, '#ffcf7a'),
            ),
            opacity: 0.25 + 0.25 * Math.sin(t * 2 + d.p),
          }}
        />
      ))}
    </div>
  );
}

function Road({ t, c, speed }: WorldProps) {
  const horizon = 900;
  const dashes = [];
  for (let i = 0; i < 14; i++) {
    const z = ((i / 14 + t * speed * 0.6) % 1) ** 2;
    const y = horizon + (H - horizon) * z;
    const w = 4 + z * 40;
    dashes.push(<rect key={i} x={540 - w / 2} y={y} width={w} height={20 + z * 140} fill={col(c, 3, '#ffe27a')} />);
  }
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={horizon} fill={col(c, 0, '#1a1240')} />
      <rect y={horizon} width={W} height={H - horizon} fill={col(c, 1, '#141414')} />
      <path d={`M 500 ${horizon} L 580 ${horizon} L ${W + 300} ${H} L -300 ${H} Z`} fill={col(c, 2, '#2a2a2e')} />
      {dashes}
      {[0, 1, 2, 3, 4, 5, 6].map((i) => {
        const z = ((i / 7 + t * speed * 0.6) % 1) ** 2;
        const y = horizon + (H - horizon) * z;
        return (
          <g key={i}>
            <rect x={540 - 60 - z * 900} y={y - 40 - z * 380} width={6 + z * 30} height={40 + z * 380} fill={col(c, 3, '#ffe27a')} opacity={0.6} />
            <rect x={540 + 60 + z * 870} y={y - 40 - z * 380} width={6 + z * 30} height={40 + z * 380} fill={col(c, 3, '#ffe27a')} opacity={0.6} />
          </g>
        );
      })}
    </svg>
  );
}

function RainWindow({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}rw`);
  const drops = Array.from({ length: 70 }, () => ({ x: r() * W, y: r() * H, s: 6 + r() * 18, v: 40 + r() * 260, p: r() }));
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
      <Bokeh t={t} c={c} seed={seed} speed={speed * 0.4} behindGlass={6} />
      <div style={{ position: 'absolute', inset: 0, background: 'rgba(20,30,50,0.25)' }} />
      {drops.map((d, i) => {
        const y = (d.y + t * d.v * speed * (d.p > 0.6 ? 1 : 0.15)) % (H + 50);
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: d.x,
              top: y,
              width: d.s,
              height: d.s * 1.3,
              borderRadius: '50% 50% 50% 50% / 60% 60% 40% 40%',
              background: 'radial-gradient(circle at 35% 30%, rgba(255,255,255,0.7), rgba(255,255,255,0.08) 60%)',
              boxShadow: '0 2px 4px rgba(0,0,0,0.25)',
            }}
          />
        );
      })}
    </div>
  );
}

function Clouds({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}cl`);
  const cl = Array.from({ length: 12 }, () => ({ x: r() * W * 1.6, y: r() * H, s: 0.6 + r() * 1.6, v: 6 + r() * 20 }));
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id={`cs${seed}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={col(c, 0, '#5ab0ff')} />
          <stop offset="1" stopColor={col(c, 1, '#cfe8ff')} />
        </linearGradient>
        <filter id={`cf${seed}`}>
          <feGaussianBlur stdDeviation="6" />
        </filter>
      </defs>
      <rect width={W} height={H} fill={`url(#cs${seed})`} />
      {cl.map((k, i) => (
        <g key={i} transform={`translate(${((k.x + t * k.v * speed) % (W + 600)) - 400} ${k.y}) scale(${k.s})`} filter={`url(#cf${seed})`} opacity={0.9}>
          <ellipse cx={0} cy={0} rx={160} ry={50} fill={col(c, 3, '#ffffff')} />
          <ellipse cx={-60} cy={-30} rx={80} ry={50} fill={col(c, 3, '#ffffff')} />
          <ellipse cx={50} cy={-45} rx={100} ry={60} fill={col(c, 3, '#ffffff')} />
        </g>
      ))}
    </svg>
  );
}

function Forest({ t, c, seed, speed }: WorldProps) {
  const tree = (x: number, y: number, s: number, fill: string, k: number) => (
    <path key={k} d={`M ${x} ${y - 300 * s} L ${x - 90 * s} ${y} L ${x + 90 * s} ${y} Z`} fill={fill} transform={`rotate(${Math.sin(t * 1.2 * speed + k) * 1.5} ${x} ${y})`} />
  );
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={col(c, 0, '#1b3b36')} />
      <circle cx={760} cy={500} r={120} fill={col(c, 3, '#f6f1d1')} opacity={0.8} />
      {[0, 1, 2].map((li) => {
        const r = rng(`${seed}f${li}`);
        return (
          <g key={li} opacity={0.5 + li * 0.25} transform={`translate(${-((t * speed * (4 + li * 8)) % 300)},0)`}>
            {Array.from({ length: 16 }, (_, i) => tree(i * 90 + r() * 60, 1100 + li * 260, 1 + li * 0.6 + r() * 0.4, col(c, 1 + li, '#0e2420'), i + li * 100))}
            <rect y={1100 + li * 260} width={W + 400} height={H} fill={col(c, 1 + li, '#0e2420')} />
          </g>
        );
      })}
    </svg>
  );
}

function Desert({ t, c, speed }: WorldProps) {
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={col(c, 0, '#ffb36b')} />
      <circle cx={540} cy={760} r={220 + 6 * Math.sin(t * 2)} fill={col(c, 3, '#fff0c9')} />
      {[0, 1, 2, 3].map((i) => {
        const y0 = 1000 + i * 200;
        let d = `M -200 ${H} L -200 ${y0}`;
        for (let x = -200; x <= W + 400; x += 40) d += ` L ${x} ${y0 + 70 * Math.sin(x * 0.004 + i * 1.7)}`;
        d += ` L ${W + 400} ${H} Z`;
        return <path key={i} d={d} fill={col(c, 1 + (i % 2), '#d9783b')} opacity={0.6 + i * 0.12} transform={`translate(${-((t * speed * (2 + i * 3)) % 200)},0)`} />;
      })}
    </svg>
  );
}

function Underwater({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}uw`);
  const bubbles = Array.from({ length: 50 }, () => ({ x: r() * W, s: 6 + r() * 24, v: 60 + r() * 140, p: r() * H }));
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <defs>
        <linearGradient id={`uw${seed}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={col(c, 1, '#1aa3b8')} />
          <stop offset="1" stopColor={col(c, 0, '#032b44')} />
        </linearGradient>
      </defs>
      <rect width={W} height={H} fill={`url(#uw${seed})`} />
      {[0, 1, 2, 3, 4].map((i) => (
        <path key={i} d={`M ${200 + i * 170 + 80 * Math.sin(t * 0.5 + i)} 0 L ${100 + i * 200} ${H} L ${180 + i * 200} ${H} Z`} fill="#fff" opacity={0.06 + 0.04 * Math.sin(t + i)} />
      ))}
      {bubbles.map((b, i) => (
        <circle key={i} cx={b.x + 10 * Math.sin(t * 2 + i)} cy={H - ((b.p + t * b.v * speed) % (H + 60))} r={b.s / 2} fill="none" stroke="#fff" strokeWidth={2} opacity={0.5} />
      ))}
    </svg>
  );
}

function Space({ t, c, seed, speed }: WorldProps) {
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <Stars t={t} c={c} seed={seed} speed={speed} />
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <radialGradient id={`pl${seed}`} cx="0.35" cy="0.35" r="0.7">
            <stop offset="0" stopColor={col(c, 2, '#ff8a5c')} />
            <stop offset="1" stopColor={col(c, 1, '#3b1f6b')} />
          </radialGradient>
        </defs>
        <g transform={`translate(${540 + 30 * Math.sin(t * 0.3)} ${1250}) rotate(${-18 + t * 2 * speed})`}>
          <circle r={330} fill={`url(#pl${seed})`} />
          <ellipse rx={560} ry={90} fill="none" stroke={col(c, 3, '#ffd9a0')} strokeWidth={22} opacity={0.75} />
        </g>
        <circle cx={250 + 400 * ((t * 0.05 * speed) % 1)} cy={600} r={40} fill={col(c, 3, '#cdd6ff')} />
      </svg>
    </div>
  );
}

const LIQUID = { scale: 8, width: W + 400, height: H + 400 };

function Liquid({ t, c, speed }: WorldProps) {
  const ref = useSoftCanvas((ctx) => {
    const width = LIQUID.width / LIQUID.scale;
    const height = LIQUID.height / LIQUID.scale;
    // CSS angles start at the top, canvas angles at the right.
    const from = ((t * 20 * speed - 90) * Math.PI) / 180;
    const swirl = ctx.createConicGradient(from, width * (0.5 + 0.2 * Math.sin(t * 0.4)), height * (0.5 + 0.15 * Math.cos(t * 0.3)));
    const colors = [...c, c[0] ?? '#000'];
    colors.forEach((color, i) => swirl.addColorStop(i / Math.max(1, colors.length - 1), color));
    ctx.filter = `blur(${80 / LIQUID.scale}px) saturate(1.3)`;
    ctx.fillStyle = swirl;
    ctx.fillRect(0, 0, width, height);
  });
  return (
    <canvas
      ref={ref}
      width={LIQUID.width / LIQUID.scale}
      height={LIQUID.height / LIQUID.scale}
      style={{ position: 'absolute', left: -200, top: -200, width: LIQUID.width, height: LIQUID.height }}
    />
  );
}

function Geometric({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}geo`);
  const shapes = Array.from({ length: 22 }, () => ({ x: r() * W, y: r() * H, s: 40 + r() * 200, k: Math.floor(r() * 4), p: r() * 6, ci: 1 + Math.floor(r() * 3) }));
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
      <rect width={W} height={H} fill={col(c, 0, '#f4efe6')} />
      {shapes.map((s, i) => {
        const x = s.x + 40 * Math.sin(t * 0.7 * speed + s.p);
        const y = s.y + 40 * Math.cos(t * 0.6 * speed + s.p);
        const rot = t * 30 * speed * (i % 2 ? 1 : -1) + s.p * 50;
        const fill = col(c, s.ci, '#ff5a36');
        const tr = `rotate(${rot} ${x} ${y})`;
        if (s.k === 0) return <circle key={i} cx={x} cy={y} r={s.s / 2} fill={fill} />;
        if (s.k === 1) return <rect key={i} x={x - s.s / 2} y={y - s.s / 2} width={s.s} height={s.s} fill={fill} transform={tr} />;
        if (s.k === 2) return <path key={i} d={`M ${x} ${y - s.s / 2} L ${x + s.s / 2} ${y + s.s / 2} L ${x - s.s / 2} ${y + s.s / 2} Z`} fill={fill} transform={tr} />;
        return <circle key={i} cx={x} cy={y} r={s.s / 2} fill="none" stroke={fill} strokeWidth={14} />;
      })}
    </svg>
  );
}

function Fire({ t, c, seed, speed }: WorldProps) {
  const r = rng(`${seed}fire`);
  const fl = Array.from({ length: 60 }, () => ({ x: r() * W, s: 80 + r() * 220, v: 0.6 + r() * 1.2, p: r() }));
  return (
    <div style={{ position: 'absolute', inset: 0, background: col(c, 0, '#1a0500'), overflow: 'hidden' }}>
      {fl.map((f, i) => {
        const life = (f.p + t * f.v * speed * 0.5) % 1;
        const color = life < 0.4 ? col(c, 3, '#ffd23f') : life < 0.7 ? col(c, 2, '#ff7b00') : col(c, 1, '#b31b00');
        return (
          <div
            key={i}
            style={{
              ...softDiscStyle(f.x - f.s / 2 + 30 * Math.sin(t * 3 + i), H - life * 1300 - f.s / 2, f.s * (1 - life * 0.7), 28, color),
              opacity: 1 - life,
            }}
          />
        );
      })}
    </div>
  );
}

function Snowfield({ t, c, seed, speed }: WorldProps) {
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <linearGradient id={`sn${seed}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={col(c, 0, '#2b3a67')} />
            <stop offset="1" stopColor={col(c, 1, '#9fb4d8')} />
          </linearGradient>
        </defs>
        <rect width={W} height={H} fill={`url(#sn${seed})`} />
        <path d={`M 0 1350 Q 300 1250 540 1330 T 1080 1300 L 1080 1920 L 0 1920 Z`} fill={col(c, 3, '#f2f6ff')} />
      </svg>
      <Particles kind="snow" t={t} seed={seed} intensity={0.8} color="#fff" speed={speed} />
    </div>
  );
}

export const WORLDS: Record<string, React.FC<WorldProps>> = {
  city: Skyline,
  waves: Waves,
  stars: Stars,
  mountains: Mountains,
  sunburst: Sunburst,
  blobs: Blobs,
  aurora: Blobs,
  synthwave: Synthwave,
  tunnel: Tunnel,
  bokeh: Bokeh,
  road: Road,
  'rain-window': RainWindow,
  clouds: Clouds,
  forest: Forest,
  desert: Desert,
  underwater: Underwater,
  space: Space,
  liquid: Liquid,
  geometric: Geometric,
  fire: Fire,
  snowfield: Snowfield,
  ...ROOMS,
};

/* ---------------------------------------------------------------- particles & atmosphere */

/** A circle under a 22px blur. */
function SoftCircle({ id, r, fill, ...rest }: { id: string; cx: number; cy: number; r: number; fill: string; opacity: number }) {
  const disc = softDisc(r, 22);
  return (
    <>
      <radialGradient id={id}>
        {disc.stops.map((s, i) => (
          <stop key={i} offset={s.offset} stopColor={fill} stopOpacity={s.alpha} />
        ))}
      </radialGradient>
      <circle r={disc.radius} fill={`url(#${id})`} {...rest} />
    </>
  );
}

export function Particles({
  kind,
  t,
  seed,
  intensity,
  color,
  speed = 1,
}: {
  kind: string;
  t: number;
  seed: string;
  intensity: number;
  color?: string;
  speed?: number;
}) {
  const id = useId();
  const r = rng(`${seed}${kind}`);
  const n = Math.round(
    ({ rain: 160, snow: 120, dust: 70, sparks: 60, bubbles: 40, confetti: 90, stars: 80, fireflies: 40, embers: 60, petals: 35, hearts: 26, bokeh: 30, steam: 14, smoke: 12 } as Record<string, number>)[kind] ??
      50 * Math.max(0.15, Math.min(1, intensity)),
  ) * Math.max(0.2, Math.min(1.5, intensity));
  const ps = Array.from({ length: Math.round(n) }, () => ({ x: r() * W, y: r() * H, a: r(), b: r(), c: r() }));
  const sp = speed;
  const out: React.ReactNode[] = [];
  ps.forEach((p, i) => {
    switch (kind) {
      case 'rain': {
        const y = (p.y + t * (1400 + 900 * p.a) * sp) % (H + 200) - 100;
        const x = (p.x + y * 0.12) % W;
        out.push(<line key={i} x1={x} y1={y} x2={x + 8} y2={y + 50 + 40 * p.b} stroke={color ?? '#cfe3ff'} strokeWidth={1.5 + p.c * 2} opacity={0.25 + 0.4 * p.b} />);
        break;
      }
      case 'snow': {
        const y = (p.y + t * (60 + 120 * p.a) * sp) % (H + 40) - 20;
        const x = p.x + 40 * Math.sin(t * (0.6 + p.b) + p.c * 6);
        out.push(<circle key={i} cx={x} cy={y} r={2 + p.c * 6} fill={color ?? '#fff'} opacity={0.5 + 0.5 * p.a} />);
        break;
      }
      case 'dust':
      case 'fireflies': {
        const x = p.x + 60 * Math.sin(t * 0.4 * sp + p.a * 6);
        const y = p.y + 50 * Math.cos(t * 0.3 * sp + p.b * 6);
        const glow = kind === 'fireflies' ? 0.3 + 0.7 * Math.max(0, Math.sin(t * 2 + p.c * 9)) : 0.35;
        out.push(<circle key={i} cx={x} cy={y} r={kind === 'fireflies' ? 5 + p.c * 4 : 1.5 + p.c * 3} fill={color ?? (kind === 'fireflies' ? '#fff27a' : '#fff')} opacity={glow} filter={kind === 'fireflies' ? 'url(#pglow)' : undefined} />);
        break;
      }
      case 'sparks':
      case 'embers': {
        const life = (p.a + t * (0.4 + p.b) * sp) % 1;
        const x = p.x + 80 * Math.sin(life * 6 + p.c * 6);
        const y = H - life * H * (kind === 'sparks' ? 1.1 : 0.8);
        out.push(<circle key={i} cx={x} cy={y} r={2 + p.c * 4} fill={color ?? (kind === 'sparks' ? '#ffe28a' : '#ff7a2b')} opacity={1 - life} filter="url(#pglow)" />);
        break;
      }
      case 'bubbles': {
        const y = H - ((p.y + t * (80 + 160 * p.a) * sp) % (H + 80));
        out.push(<circle key={i} cx={p.x + 18 * Math.sin(t * 2 + i)} cy={y} r={6 + p.c * 22} fill="none" stroke={color ?? '#fff'} strokeWidth={2.5} opacity={0.55} />);
        break;
      }
      case 'confetti': {
        const y = (p.y + t * (200 + 300 * p.a) * sp) % (H + 60) - 30;
        const x = p.x + 50 * Math.sin(t * 2 + p.b * 6);
        const palette = ['#ff4d6d', '#ffd60a', '#4cc9f0', '#80ed99', '#b5179e'];
        out.push(<rect key={i} x={x} y={y} width={14} height={24} fill={color ?? palette[i % palette.length]} transform={`rotate(${t * 300 * (p.c - 0.5) + p.a * 360} ${x + 7} ${y + 12})`} />);
        break;
      }
      case 'stars': {
        const s = 6 + p.c * 14;
        const o = 0.3 + 0.7 * Math.max(0, Math.sin(t * 3 + p.a * 9));
        out.push(<path key={i} d={`M ${p.x} ${p.y - s} L ${p.x + s * 0.25} ${p.y - s * 0.25} L ${p.x + s} ${p.y} L ${p.x + s * 0.25} ${p.y + s * 0.25} L ${p.x} ${p.y + s} L ${p.x - s * 0.25} ${p.y + s * 0.25} L ${p.x - s} ${p.y} L ${p.x - s * 0.25} ${p.y - s * 0.25} Z`} fill={color ?? '#fff'} opacity={o} />);
        break;
      }
      case 'petals':
      case 'hearts': {
        const y = (p.y + t * (90 + 120 * p.a) * sp) % (H + 60) - 30;
        const x = p.x + 80 * Math.sin(t * 0.9 + p.b * 6);
        const rot = t * 90 * (p.c - 0.5) + p.a * 360;
        out.push(
          kind === 'hearts' ? (
            <path key={i} d="M0 6 C -10 -6 -22 4 0 20 C 22 4 10 -6 0 6 Z" transform={`translate(${x} ${y}) scale(${1.4 + p.c * 1.6}) rotate(${rot / 6})`} fill={color ?? '#ff4d8d'} opacity={0.8} />
          ) : (
            <ellipse key={i} cx={x} cy={y} rx={12} ry={7} fill={color ?? '#ffb3c6'} transform={`rotate(${rot} ${x} ${y})`} opacity={0.85} />
          ),
        );
        break;
      }
      case 'bokeh': {
        out.push(<SoftCircle key={i} id={`${id}-${i}`} cx={p.x + 30 * Math.sin(t * 0.5 + i)} cy={p.y} r={30 + p.c * 70} fill={color ?? '#ffd38a'} opacity={0.12 + 0.1 * Math.sin(t * 2 + i)} />);
        break;
      }
      case 'steam':
      case 'smoke': {
        const life = (p.a + t * 0.18 * sp) % 1;
        out.push(<SoftCircle key={i} id={`${id}-${i}`} cx={p.x * 0.5 + 270 + 60 * Math.sin(life * 5 + i)} cy={1250 - life * 900} r={60 + life * 160} fill={color ?? '#fff'} opacity={(kind === 'steam' ? 0.14 : 0.2) * Math.sin(life * Math.PI)} />);
        break;
      }
      default:
        break;
    }
  });
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
      <defs>
        <filter id="pglow">
          <feGaussianBlur stdDeviation="3" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      {out}
    </svg>
  );
}

const PARTICLE_KINDS = new Set(['rain', 'snow', 'dust', 'sparks', 'bubbles', 'confetti', 'stars', 'fireflies', 'embers', 'petals', 'hearts', 'bokeh', 'steam', 'smoke']);

const RAYS = { scale: 4, inset: 300, width: W + 600, height: H + 600 };

function LightRays({ t, strength, color }: { t: number; strength: number; color?: string }) {
  const ref = useSoftCanvas((ctx) => {
    const width = RAYS.width / RAYS.scale;
    const height = RAYS.height / RAYS.scale;
    // CSS angles start at the top, canvas angles at the right.
    const rays = ctx.createConicGradient(((t * 6 - 90) * Math.PI) / 180, width * 0.2, height * -0.1);
    for (let k = 0; k < 40; k++) {
      rays.addColorStop(k / 40, color ?? 'rgba(255,240,200,0)');
      rays.addColorStop((k + 4 / 9) / 40, `rgba(255,240,200,${0.18 * strength})`);
      rays.addColorStop((k + 1) / 40, 'rgba(255,240,200,0)');
    }
    ctx.filter = `blur(${8 / RAYS.scale}px)`;
    ctx.fillStyle = rays;
    ctx.fillRect(0, 0, width, height);
  });
  return (
    <canvas
      ref={ref}
      width={RAYS.width / RAYS.scale}
      height={RAYS.height / RAYS.scale}
      style={{ position: 'absolute', left: -RAYS.inset, top: -RAYS.inset, width: RAYS.width, height: RAYS.height, mixBlendMode: 'screen' }}
    />
  );
}

export const AtmosphereView: React.FC<{ kind: string; t: number; seed: string; intensity: number; color?: string; sceneSeconds: number }> = ({
  kind,
  t,
  seed,
  intensity,
  color,
}) => {
  if (PARTICLE_KINDS.has(kind)) return <Particles kind={kind} t={t} seed={seed} intensity={intensity} color={color} />;
  const i = Math.max(0.1, Math.min(1, intensity));
  switch (kind) {
    case 'light-rays':
      return <LightRays t={t} strength={i} color={color} />;
    case 'fog':
      return (
        <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
          {[0, 1, 2].map((k) => (
            <div
              key={k}
              style={{
                position: 'absolute',
                left: -600 + ((t * (20 + k * 12)) % 600) - FOG.reach,
                top: 900 + k * 260 - FOG.reach,
                width: FOG.width + 2 * FOG.reach,
                height: FOG.height + 2 * FOG.reach,
                backgroundImage: grainImage(fogBank(color)),
                backgroundSize: '100% 100%',
                opacity: 0.6 * i,
              }}
            />
          ))}
        </div>
      );
    case 'lightning': {
      const cycle = t % 3.2;
      const flash = cycle > 2.1 && cycle < 2.18 ? 0.85 : cycle > 2.26 && cycle < 2.32 ? 0.55 : 0;
      return <div style={{ position: 'absolute', inset: 0, background: color ?? '#eef3ff', opacity: flash * i, mixBlendMode: 'screen' }} />;
    }
    case 'scanlines':
      return (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage: 'repeating-linear-gradient(0deg, rgba(0,0,0,0.25) 0 2px, transparent 2px 5px)',
            transform: `translateY(${(t * 30) % 5}px)`,
            opacity: i,
          }}
        />
      );
    case 'glitch': {
      const r = rng(Math.floor(t * 10) + seed);
      if (r() > 0.25 * i + 0.1) return null;
      return (
        <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
          {[0, 1, 2].map((k) => (
            <div key={k} style={{ position: 'absolute', left: 0, right: 0, top: r() * H, height: 10 + r() * 60, background: ['#ff004c', '#00e5ff', '#fff'][k], opacity: 0.35, mixBlendMode: 'screen', transform: `translateX(${(r() - 0.5) * 120}px)` }} />
          ))}
        </div>
      );
    }
    case 'light-leak':
      return (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: `radial-gradient(circle at ${10 + 70 * ((t * 0.08) % 1)}% ${30 + 20 * Math.sin(t * 0.5)}%, ${color ?? 'rgba(255,140,60,0.55)'}, transparent 55%)`,
            mixBlendMode: 'screen',
            opacity: i,
          }}
        />
      );
    case 'flicker-lights': {
      const r = rng(Math.floor(t * 9) + seed)();
      return <div style={{ position: 'absolute', inset: 0, background: '#000', opacity: r > 0.85 ? 0.35 * i : 0 }} />;
    }
    case 'sun-flare':
      return (
        <div style={{ position: 'absolute', inset: 0, mixBlendMode: 'screen', pointerEvents: 'none' }}>
          <div style={{ position: 'absolute', left: 700 + 40 * Math.sin(t * 0.4), top: 180, width: 500, height: 500, borderRadius: '50%', background: `radial-gradient(circle, ${color ?? 'rgba(255,230,170,0.8)'}, transparent 60%)`, opacity: i }} />
          {[0.3, 0.5, 0.7].map((k) => (
            <div key={k} style={{ position: 'absolute', left: 950 - k * 900, top: 430 + k * 900, width: 80 + k * 140, height: 80 + k * 140, borderRadius: '50%', background: 'rgba(255,200,150,0.12)', opacity: i }} />
          ))}
        </div>
      );
    case 'lens-dirt':
      return <div style={{ position: 'absolute', inset: 0, background: 'radial-gradient(circle at 30% 40%, rgba(255,255,255,0.06), transparent 30%), radial-gradient(circle at 70% 70%, rgba(255,255,255,0.05), transparent 25%)', opacity: i }} />;
    default:
      return null;
  }
};
