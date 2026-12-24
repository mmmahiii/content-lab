/**
 * A place nobody drew beforehand: a courtroom, a harbour at dawn, the inside of a whale. The
 * script says what it is made of (walls, ground, what is beyond, what stands in it) and it is
 * put together here from the same planes, light and furniture as the places in Places.tsx.
 */
import React from 'react';
import type { MadePlace } from '../schema';
import { blend, down, up } from './kit';
import { nameOf, thingFor } from './library';
import type { Plane, Shell } from './Places';
import { SET_SPOTS, surfaceOf } from './rehearse';
import { lum } from './rig';

type N = React.ReactNode;
const GROUND = 1440;
const plane = (depth: number, ...node: N[]): Plane => ({ depth, node: <>{node.map((n, i) => <React.Fragment key={i}>{n}</React.Fragment>)}</> });
const list = <X,>(n: number, f: (i: number) => X): X[] => Array.from({ length: n }, (_, i) => f(i));

/** Usual colour of each wall and ground, when neither the script nor the reel's palette has one. */
const WALL: Record<string, string> = { plain: '#e8d5b7', stripes: '#ecd9c0', panels: '#b98a62', dots: '#e6d3e0', boards: '#b98455', brick: '#b5674c', tiles: '#d6e6e6', stone: '#a59f98', metal: '#8f9aa8', cave: '#6d6170', curtain: '#a8323e', canvas: '#e0523f', glass: '#cfe0e8', ice: '#bfe3f2', flesh: '#d9717a' };
const GROUNDS: Record<string, string> = { boards: '#a9774f', tiles: '#cfd6dc', carpet: '#8d6f8f', stone: '#8f8a86', metal: '#6f7987', concrete: '#a9a9a6', grass: '#7cc26a', sand: '#f0d39a', snow: '#eef4fb', dirt: '#a27a52', mud: '#7a5a40', rock: '#8c8480', road: '#5b5f70', water: '#3f9fcf', ice: '#c4e6f5', lava: '#4a2a2a', cloud: '#f6f8ff', leaves: '#c07a3a', wheat: '#e0c05a', deck: '#a87848', moss: '#6f9a5a', flesh: '#c95f6c' };
/** Grounds with a crisp edge at the wall, drawn like a floor. */
const FLOORS: Record<string, string> = { boards: 'boards', deck: 'boards', tiles: 'tiles', stone: 'tiles', metal: 'tiles', concrete: 'tiles', carpet: 'carpet' };
const NATURAL = new Set(['grass', 'sand', 'snow', 'dirt', 'mud', 'rock', 'water', 'ice', 'lava', 'cloud', 'leaves', 'wheat', 'moss', 'flesh']);

const own = (asked: string | undefined, s: Shell, i: number, usual: string, k: number): string => asked ?? (k > 0.99 ? usual : s.calm(i, usual, k));

function wallOf(s: Shell, m: MadePlace): N {
  const kind = m.wall ?? 'plain';
  const base = own(m.wall_color, s, 0, WALL[kind] ?? WALL.plain!, ['stone', 'cave', 'metal', 'ice', 'flesh'].includes(kind) ? 0.8 : 0.4);
  const c = s.k.lit(base);
  const mark = lum(c) > 0.35 ? '#1c1440' : '#ffffff';
  if (kind === 'stone') {
    return (
      <>
        {s.wall(base, 'plain', { skirting: 'none' })}
        {list(20, (r) => list(9, (i) => {
          const w = 150 + 70 * s.r(r * 9 + i + 11);
          const q = s.r(r * 9 + i + 400);
          return q > 0.34 ? <rect key={`${r}-${i}`} x={-400 + i * 212 + (r % 2) * 104} y={-300 + r * 88} width={w} height={74} rx={14} fill={q > 0.72 ? '#ffffff' : mark} opacity={0.05 + 0.07 * s.r(r + i * 31)} /> : null;
        }))}
      </>
    );
  }
  if (kind === 'metal') {
    return (
      <>
        {s.wall(base, 'plain', { skirting: down(base, 0.2) })}
        {list(7, (i) => <g key={i}><path d={`M${-400 + i * 280} -300V${GROUND}`} stroke={mark} strokeWidth={6} opacity={0.16} />{list(12, (r) => <circle key={r} cx={-378 + i * 280} cy={-260 + r * 146} r={7} fill={mark} opacity={0.22} />)}</g>)}
        {[260, 860].map((y) => <path key={y} d={`M-400 ${y}H1480`} stroke={mark} strokeWidth={6} opacity={0.12} />)}
        {s.k.rod(`M-400 150H1480`, '#c98a4a', 30)}
        {s.k.rod(`M-400 210H1480`, down(base, 0.1), 18)}
      </>
    );
  }
  if (kind === 'cave' || kind === 'ice' || kind === 'flesh') {
    // Ribs of rock closing in from both sides, and teeth of it hanging from the roof.
    const edge = (side: -1 | 1, deep: number, salt: number) => {
      const x0 = side < 0 ? -400 : 1480;
      const pts = list(9, (i) => `${540 + side * (590 - deep * (0.55 + 0.75 * s.r(salt + i)))} ${-200 + i * 215}`);
      return kind === 'flesh' ? `M${x0} -300Q${540 + side * (520 - deep)} 200 ${540 + side * (600 - deep)} 700T${540 + side * (520 - deep)} 1560H${x0}Z` : `M${x0} -300L${pts.join('L')}L${x0} 1700Z`;
    };
    const roof = (d: number, salt: number) => `M-400 -300${list(13, (i) => `L${-400 + i * 157} ${i % 2 ? 190 + d * s.r(salt + i) : 40 + 70 * s.r(salt + i)}`).join('')}L1480 -300Z`;
    return (
      <>
        <rect x={-400} y={-300} width={1880} height={GROUND + 320} fill={s.k.lit(down(base, 0.34))} />
        {s.k.glow(540, 820, 700, m.lamp ?? (kind === 'ice' ? '#e6fbff' : '#ffcf9a'), 0.42)}
        {s.k.f(edge(-1, 120, 3), down(base, 0.16))}
        {s.k.f(edge(1, 120, 23), down(base, 0.16))}
        {s.k.f(edge(-1, 10, 43), base)}
        {s.k.f(edge(1, 10, 63), base)}
        {kind === 'flesh' ? list(5, (i) => <path key={i} d={`M-400 ${120 + i * 300}Q540 ${-60 + i * 300} 1480 ${120 + i * 300}`} stroke={s.k.lit(up(base, 0.3))} strokeWidth={46} fill="none" opacity={0.4} />) : <>{s.k.f(roof(300, 80), down(base, 0.08))}{s.k.f(roof(150, 110), up(base, 0.06))}</>}
      </>
    );
  }
  if (kind === 'curtain' || kind === 'canvas') {
    const two = kind === 'canvas' ? '#fff3df' : down(base, 0.16);
    return (
      <>
        {list(16, (i) => {
          // A big top gathers its stripes to one point; a curtain hangs straight.
          const x = (n: number) => -400 + n * 118;
          const top = (n: number) => (kind === 'canvas' ? 540 + (x(n) - 540) * 0.16 : x(n));
          return <path key={i} d={`M${top(i)} -300H${top(i + 1)}L${x(i + 1)} ${GROUND + 4}H${x(i)}Z`} fill={s.k.lit(i % 2 ? base : two)} />;
        })}
        <path d={`M-400 ${GROUND - 150}H1480V${GROUND + 4}H-400Z`} fill="#120a30" opacity={0.12} />
        <path d="M-400 -300H1480V260H-400Z" fill="#120a30" opacity={0.14} />
      </>
    );
  }
  if (kind === 'glass') {
    return (
      <>
        {s.openSky(s.col(1, '#a9dcff'), GROUND)}
        {(m.beyond?.length ? m.beyond : ['city']).slice(0, 2).map((name, i) => <React.Fragment key={i}>{beyond(s, name, 1240 + i * 90, 40 + i * 17)}</React.Fragment>)}
        {list(6, (i) => <React.Fragment key={i}>{s.k.box(-360 + i * 360, -300, 26, GROUND + 296, 2, base)}</React.Fragment>)}
        {s.k.box(-400, 500, 1880, 20, 2, base)}
        {s.k.box(-400, GROUND - 60, 1880, 62, 4, down(base, 0.1))}
        <path d="M-40 -300H200L-240 1440H-400V1000ZM700 -300H800L360 1440H260Z" fill="#fff" opacity={0.1} />
      </>
    );
  }
  return s.wall(base, kind === 'panels' ? 'panels' : WALL[kind] ? kind : 'plain');
}

/** Windows of another shape than a house's: a church's, a ship's, a castle's, a cell's. */
function openings(s: Shell, m: MadePlace, busy: number[]): N {
  const kind = m.windows ?? 'none';
  if (kind === 'none' || m.wall === 'glass') return null;
  const spots = [230, 850, 540].filter((x) => busy.every((b) => Math.abs(b - x) > 230)).slice(0, 2);
  if (kind === 'square') return spots.slice(0, 1).map((x) => <React.Fragment key={x}>{s.window([[x - 180, 380, 360, 440]], { view: m.beyond?.some((b) => /city|street/.test(b)) ? 'city' : 'garden' })}</React.Fragment>);
  const night = s.night();
  const day = night ? '#26306b' : s.time === 'dusk' ? '#ff9f6b' : '#bfe6ff';
  return spots.map((x) => {
    const [w, h, y] = kind === 'round' ? [130, 130, 640] : kind === 'slit' ? [34, 170, 600] : kind === 'bars' ? [120, 110, 560] : [120, 330, 640];
    const d = kind === 'round' ? `M${x - w} ${y}a${w} ${w} 0 1 0 ${2 * w} 0a${w} ${w} 0 1 0 ${-2 * w} 0Z` : kind === 'bars' ? `M${x - w} ${y - h}H${x + w}V${y + h}H${x - w}Z` : `M${x - w} ${y + h}V${y - h * 0.45}Q${x - w} ${y - h} ${x} ${y - h * 1.12}Q${x + w} ${y - h} ${x + w} ${y - h * 0.45}V${y + h}Z`;
    const panes = ['#e8564a', '#f2b93b', '#3f8fe8', '#4fa65a', '#a05bd0', '#f07fa8'];
    return (
      <g key={x}>
        <path d={d} fill={s.k.lit(day)} stroke={s.k.lit(kind === 'round' ? '#c98a4a' : down(m.wall_color ?? '#8f8a86', 0.1))} strokeWidth={kind === 'slit' ? 22 : 34} />
        {s.k.within(d, (
          <>
            {kind === 'round' && m.beyond?.some((b) => /sea|water|ocean/.test(b)) ? <path d={`M${x - w} ${y + 24 + 10 * Math.sin(s.t * 1.2)}q${w / 2} -26 ${w} 0t${w} 0V${y + h}H${x - w}Z`} fill={s.k.lit('#3f9fcf')} /> : null}
            {kind === 'stained' ? list(18, (i) => <rect key={i} x={x - w + (i % 3) * 80} y={y - h * 1.1 + Math.floor(i / 3) * 124} width={80} height={124} fill={panes[Math.floor(s.r(i + x) * panes.length)]} opacity={night ? 0.45 : 0.85} stroke="#2a2430" strokeWidth={8} />) : null}
            <path d={`M${x - w} ${y - h * 1.2}H${x - w * 0.2}L${x - w} ${y + h * 0.4}Z`} fill="#fff" opacity={0.18} />
          </>
        ))}
        {kind === 'bars' ? [-60, 0, 60].map((q) => <React.Fragment key={q}>{s.k.rod(`M${x + q} ${y - h}V${y + h}`, '#4a4d5c', 15)}</React.Fragment>) : null}
        {kind === 'slit' ? null : <path d={`M${x - w} ${y + h * 0.2}L${x + w} ${y + h * 0.2}L${x + w + 330} ${GROUND + 240}H${x + 170}Z`} fill={night ? '#9fb4ff' : '#fff4cf'} opacity={night ? 0.05 : 0.13} />}
      </g>
    );
  });
}

/** Something far off behind the scene, with its feet at `y`. */
export function beyond(s: Shell, name: string, y: number, salt: number, land?: string): N {
  const far = distance(s, name, y, salt);
  // Trees and houses stand on something: without it the sky shows under their feet.
  return STANDS_ON_LAND.has(name) || thingFor(name) ? <>{s.hills(y + 34, 60, blend(land ?? s.land('#8fce7a'), s.night() ? '#26306b' : '#d6ecf8', 0.22), salt + 5)}{far}</> : far;
}
const STANDS_ON_LAND = new Set(['mountains', 'volcano', 'trees', 'pines', 'palms', 'houses', 'cliffs']);

function distance(s: Shell, name: string, y: number, salt: number): N {
  const g = s.land('#8fce7a');
  const haze = (c: string, k = 0.3) => blend(c, s.night() ? '#26306b' : '#d6ecf8', k);
  const row = (thing: string, n: number, size: number, colors?: string[]) => list(n, (i) => <React.Fragment key={`${thing}${i}`}>{s.put(thing, -140 + ((i + 0.3 + 0.4 * s.r(salt + i)) * 1400) / n, y + 14 * s.r(salt + i + 9), size * (0.85 + 0.35 * s.r(salt + i + 20)), { shadow: false, seed: i, colors })}</React.Fragment>);
  switch (name) {
    case 'hills': return s.hills(y, 190, haze(g), salt);
    case 'dunes': return <>{s.hills(y - 40, 190, haze('#f0cf8f', 0.25), salt)}{s.hills(y + 60, 130, '#f0cf8f', salt + 9)}</>;
    case 'mountains': return row('mountain', 3, 1.05, [haze('#8f9fc4', 0.25)]);
    case 'volcano': return <>{s.put('volcano', 600, y, 1.5, { shadow: false, on: 1 })}</>;
    case 'city': return s.skyline(y + 20, haze(s.calm(1, '#8f9fc4', 0.5)), salt);
    case 'trees': return row('tree', 5, 0.8, [haze(s.land('#5cae62'), 0.22)]);
    case 'pines': return row('pine', 7, 1, [haze('#3f8060', 0.25), '']);
    case 'palms': return row('palm', 4, 0.9);
    case 'jungle': return <>{row('palm', 4, 1.1)}<g>{s.hills(y + 20, 240, '#3f8a56', salt)}</g>{row('bush', 6, 1.3, ['#2f7a4a', ''])}</>;
    case 'houses': return row('house', 4, 0.6, undefined);
    case 'crowd': {
      const c = ['#e8564a', '#f2b93b', '#3f8fe8', '#4fa65a', '#a05bd0', '#fff3df', '#f0a37a'];
      return <>{list(4, (r) => <g key={r}><rect x={-400} y={y - 330 + r * 92} width={1880} height={120} fill={s.k.lit(blend('#6b7290', '#2a2f5c', r * 0.1))} />{list(20, (i) => { const x = -380 + i * 96 + (r % 2) * 46; const hop = 9 * Math.abs(Math.sin(s.t * 5 + i * 1.7 + r)); return <g key={i} transform={`translate(${x} ${y - 330 + r * 92 - hop})`}><rect x={-32} y={-14} width={64} height={80} rx={26} fill={s.k.lit(c[Math.floor(s.r(i + r * 31 + salt) * c.length)]!)} /><circle cx={0} cy={-34} r={24} fill={s.k.lit(['#f3c9a2', '#c98a5a', '#8d5a3a'][Math.floor(s.r(i * 3 + r) * 3)]!)} /></g>; })}</g>)}</>;
    }
    case 'cliffs': {
      const top = (i: number) => y - 420 * (0.35 + 0.65 * s.r(salt + i));
      const c = haze(s.calm(1, '#b98a6a', 0.7), 0.15);
      return <>{list(5, (i) => { const x = -420 + i * 400; const w = 330 + 130 * s.r(salt + i + 30); return <g key={i}>{s.k.p(`M${x} ${y + 60}L${x + 26} ${top(i) + 40}L${x + 70} ${top(i)}H${x + w - 60}L${x + w - 20} ${top(i) + 70}L${x + w} ${y + 60}Z`, c, 0.6)}{s.k.dk(`M${x + w * 0.62} ${y + 60}L${x + w * 0.56} ${top(i)}H${x + w - 60}L${x + w - 20} ${top(i) + 70}L${x + w} ${y + 60}Z`, 0.16)}</g>; })}</>;
    }
    case 'icebergs': return <>{list(3, (i) => { const x = 60 + i * 460; const h = 260 + 160 * s.r(salt + i); return <g key={i}>{s.k.p(`M${x - 200} ${y + 40}L${x - 90} ${y - h * 0.6}L${x} ${y - h}L${x + 80} ${y - h * 0.5}L${x + 190} ${y + 40}Z`, '#e8f6fd', 0.6)}{s.k.f(`M${x} ${y - h}L${x + 80} ${y - h * 0.5}L${x + 190} ${y + 40}H${x + 30}Z`, '#a9d5ea', 0.8)}</g>; })}</>;
    case 'sea': return <>{<rect x={-400} y={y - 60} width={1880} height={900} fill={s.k.lit(s.land('#3fa9d8'))} />}{list(4, (i) => <path key={i} d={`M${-460 + ((s.t * 24 * s.speed + i * 60) % 120)} ${y - 14 + i * 62}${'q30 -15 60 0t60 0'.repeat(16)}`} stroke="#fff" strokeWidth={5 + i} fill="none" opacity={0.35} />)}</>;
    case 'clouds': return <>{list(7, (i) => { const x = ((s.t * 16 * (0.6 + s.r(i)) + i * 300 + salt * 20) % 2100) - 500; const cy = y - 330 + 380 * s.r(salt + i); return <g key={i} fill={s.night() ? '#56609a' : '#fff'} opacity={s.night() ? 0.6 : 0.86}><ellipse cx={x} cy={cy} rx={190} ry={62} /><ellipse cx={x - 60} cy={cy - 46} rx={90} ry={66} /><ellipse cx={x + 62} cy={cy - 34} rx={76} ry={54} /></g>; })}</>;
    case 'fence': return <>{s.put('fence', 160, y + 40, 1.06, { shadow: false })}{s.put('fence', 800, y + 40, 1.06, { shadow: false })}</>;
    case 'wall': return <>{s.k.box(-400, y - 330, 1880, 460, 6, s.calm(1, '#b5674c', 0.6))}{list(28, (i) => <rect key={i} x={-380 + (i % 7) * 270 + (Math.floor(i / 7) % 2) * 120} y={y - 300 + Math.floor(i / 7) * 96} width={170} height={52} rx={6} fill="#1c1440" opacity={0.08} />)}</>;
    default: {
      const thing = thingFor(name);
      if (!thing) return null;
      const size = Math.min(1.5, 860 / thing.h, 900 / thing.w);
      return s.put(name, 280 + 520 * s.r(salt), y + 20, size, { shadow: false });
    }
  }
}

function groundOf(s: Shell, m: MadePlace): { node: N; near: Plane[]; color: string } {
  const kind = m.ground ?? (m.indoor ? 'boards' : 'grass');
  const natural = NATURAL.has(kind);
  const c = own(m.ground_color, s, 3, natural && !m.ground_color ? s.land(GROUNDS[kind] ?? '#7cc26a') : GROUNDS[kind] ?? '#a9774f', natural ? 1 : 0.65);
  if (FLOORS[kind]) return { node: s.floor(c, FLOORS[kind]!), near: [], color: c };
  const L = (d: string, w = 6, k = 0.2, color = '#1c1440') => <path d={d} stroke={color} strokeWidth={w} opacity={k} fill="none" strokeLinecap="round" />;
  const spot = (i: number): [number, number] => [-300 + 1700 * s.r(i + 600), GROUND + 50 + 520 * s.r(i + 700)];
  const marks: N[] = [];
  const near: Plane[] = [];
  const by = (name: string, x: number, size: number, colors?: string[], seed = 0): Plane => ({ depth: 1.32, node: s.put(name, x, 1970, size, { shadow: false, colors, seed }) });
  if (kind === 'grass' || kind === 'moss' || kind === 'wheat') {
    const tuft = kind === 'wheat' ? 86 : 26;
    list(kind === 'wheat' ? 26 : 34, (i) => { const [x, y] = kind === 'wheat' ? [-380 + i * 74, GROUND + 6] : spot(i); marks.push(<React.Fragment key={i}>{L(`M${x} ${y}q${5 * Math.sin(s.t * 1.5 + i)} ${-tuft * 0.5} ${9 * Math.sin(s.t * 1.5 + i)} ${-tuft}`, kind === 'wheat' ? 11 : 6, kind === 'wheat' ? 1 : 0.5, s.k.lit(down(c, kind === 'wheat' ? 0.05 : 0.14)))}</React.Fragment>); });
    near.push(by('grass', 100, 2.2, [down(c, 0.12)]), by('grass', 980, 2.3, [down(c, 0.12)], 4));
  } else if (kind === 'sand' || kind === 'snow') {
    list(12, (i) => { const [x, y] = spot(i); marks.push(<React.Fragment key={i}>{L(`M${x} ${y}q60 -16 130 0`, 6, kind === 'snow' ? 0.1 : 0.16)}</React.Fragment>); });
  } else if (kind === 'dirt' || kind === 'mud' || kind === 'rock' || kind === 'leaves') {
    const bits = kind === 'leaves' ? ['#d9822b', '#b3492d', '#e0b03a'] : [down(c, 0.16), up(c, 0.12)];
    list(40, (i) => { const [x, y] = spot(i); marks.push(<ellipse key={i} cx={x} cy={y} rx={kind === 'mud' ? 60 : 14 + 14 * s.r(i)} ry={kind === 'mud' ? 13 : 6 + 4 * s.r(i)} fill={s.k.lit(bits[i % bits.length]!)} opacity={kind === 'mud' ? 0.3 : 0.7} transform={`rotate(${kind === 'leaves' ? 80 * s.r(i + 3) - 40 : 0} ${x} ${y})`} />); });
    if (kind === 'rock') near.push(by('rocks', 60, 1.7), by('rocks', 1040, 1.9, undefined, 3));
  } else if (kind === 'road') {
    marks.push(<rect key="edge" x={-400} y={1500} width={1880} height={16} fill="#fff" opacity={0.7} />, ...list(6, (i) => <rect key={i} x={-360 + i * 330} y={1770} width={180} height={18} fill="#fff" opacity={0.65} />));
  } else if (kind === 'water') {
    list(7, (i) => marks.push(<path key={i} d={`M${-460 + ((s.t * (24 + i * 6) * s.speed + i * 60) % 120)} ${GROUND + 24 + i * 74}${'q30 -16 60 0t60 0'.repeat(16)}`} stroke="#fff" strokeWidth={5 + i} fill="none" opacity={0.3} />));
    // The water comes up round whoever is in it.
    near.push({ depth: 1.04, node: <g opacity={0.82}><path d={`M${-520 + ((s.t * 60 * s.speed) % 240)} ${1560 + 9 * Math.sin(s.t * 1.7)}${'q60 -34 120 0t120 0'.repeat(9)}V2400H-600Z`} fill={s.k.lit(down(c, 0.06))} /><path d={`M${-520 + ((s.t * 60 * s.speed) % 240)} ${1560 + 9 * Math.sin(s.t * 1.7)}${'q60 -34 120 0t120 0'.repeat(9)}`} stroke="#fff" strokeWidth={9} fill="none" opacity={0.7} /></g> });
  } else if (kind === 'ice') {
    list(9, (i) => { const [x, y] = spot(i); marks.push(<React.Fragment key={i}>{L(`M${x} ${y}l90 ${24 * s.r(i)}l60 ${-30 * s.r(i + 5)}l70 20`, 5, 0.6, '#ffffff')}</React.Fragment>); });
  } else if (kind === 'lava') {
    list(9, (i) => { const [x, y] = spot(i); marks.push(<React.Fragment key={i}>{L(`M${x} ${y}l70 26l60 -22l90 30`, 17, 0.75 + 0.25 * Math.sin(s.t * 2 + i), '#ff8a2a')}{L(`M${x} ${y}l70 26l60 -22l90 30`, 7, 1, '#ffe08a')}</React.Fragment>); });
  } else if (kind === 'cloud') {
    list(18, (i) => marks.push(<ellipse key={i} cx={-380 + i * 110} cy={GROUND + 20 + 40 * (i % 3)} rx={130} ry={74} fill={s.k.lit(i % 2 ? '#ffffff' : c)} />));
    near.push({ depth: 1.2, node: <>{list(8, (i) => <ellipse key={i} cx={-200 + i * 210 + 14 * Math.sin(s.t + i)} cy={1960} rx={190} ry={120} fill="#fff" opacity={0.92} />)}</> });
  }
  return { node: <>{s.ground(c)}{marks}</>, near, color: c };
}

const HANGS = new Set(['chandelier', 'ceiling-lamp', 'lantern', 'disco-ball', 'bunting']);

/** Everything that stands, hangs or lies about in the place. */
function dressing(s: Shell, m: MadePlace): { far: N[]; set: N[]; walls: number[]; tall: number[] } {
  const far: N[] = [];
  const set: N[] = [];
  const walls: number[] = [];
  const tall: number[] = [];
  const free = [860, 220, 1040, 40, 540];
  const tops: Array<{ x: number; y: number; w: number }> = [];
  const items = (m.set ?? []).slice(0, 9).flatMap((it, i) => {
    const thing = thingFor(it.thing);
    return thing ? [{ it, i, thing, name: nameOf(it.thing) ?? it.thing }] : [];
  });
  const place = (it: (typeof items)[number]['it']): number => {
    const asked = typeof it.at === 'number' ? it.at : SET_SPOTS[it.at ?? ''];
    const x = asked ?? free[0] ?? 540;
    const k = free.findIndex((f) => Math.abs(f - x) < 90);
    if (k >= 0) free.splice(k, 1);
    return x;
  };
  // Big things first: the small ones go on them.
  for (const { it, i, thing, name } of [...items].sort((a, b) => b.thing.w * b.thing.h - a.thing.w * a.thing.h)) {
    const o = { colors: it.colors, says: it.says, seed: i, on: thing.lit || HANGS.has(name) ? 1 : 0 };
    const size = it.size ?? 1;
    const n = Math.min(7, Math.max(1, it.many ?? 1));
    const put = (x: number, y: number, k: number, q: number, more = {}) => <React.Fragment key={`${i}-${q}`}>{s.put(name, x, y, k, { ...o, seed: i * 7 + q, ...more })}</React.Fragment>;
    if (it.on === 'ceiling' || (HANGS.has(name) && !it.on)) {
      const x = place(it);
      list(n, (q) => { const at = n === 1 ? x : 540 + (q - (n - 1) / 2) * (1000 / n); const y = 250 + thing.h * size + 40 * (q % 2); if (s.free(at - 60, 100, 120, y)) set.push(<g key={`${i}-${q}`}>{s.k.s(`M${at} -300V${y - thing.h * size + 8}`, '#3a3540', 7)}{put(at, y, size, q, { shadow: false })}</g>); });
      continue;
    }
    if (it.on === 'wall' || (thing.sits === 'wall' && !it.on)) {
      const x = place(it);
      const k = Math.min(size, 620 / thing.h, 700 / thing.w);
      list(n, (q) => { const at = n === 1 ? x : 540 + (q - (n - 1) / 2) * Math.max(thing.w * k * 1.1, 1000 / n); walls.push(at); set.push(<React.Fragment key={`${i}-${q}`}>{s.hang(name, at, 660 + (thing.h * k) / 2, k, { ...o, seed: i * 7 + q })}</React.Fragment>); });
      continue;
    }
    if (!m.indoor && (it.on === 'far' || (thing.h > 760 && n === 1))) {
      const x = place(it);
      const k = size * Math.min(1.6, 1000 / thing.h, 940 / thing.w);
      tall.push(x);
      far.push(put(x, 1412, k, 0, { shadow: false }));
      continue;
    }
    if (it.on === 'air' || thing.sits === 'float') {
      const x = place(it);
      set.push(put(x, 760 + 14 * Math.sin(s.t * 1.1 + i), size, 0, { shadow: false }));
      continue;
    }
    const small = thing.h * size < 250 && thing.w * size < 260;
    const asked = SET_SPOTS[String(it.at ?? '')];
    const top = small && it.on !== 'floor' ? tops.find((q) => asked === undefined || Math.abs(q.x - asked) < q.w / 2 + 60) : undefined;
    if (top) {
      const x = top.x - top.w * 0.32 + (tops.length > 1 ? 0 : 0) + ((i * 37) % 5) * top.w * 0.15;
      set.push(put(x, top.y, size, 0, { shadow: false }));
      continue;
    }
    // Rows go back: benches, desks and graves, smaller and higher the further they are.
    const x = n === 1 ? place(it) : 540;
    const k = size * Math.min(1.15, 900 / thing.h, (n === 1 ? 900 : 1500 / n) / thing.w > 1.15 ? 1.15 : (n === 1 ? 900 : 1500 / n) / thing.w);
    list(n, (q) => { const at = n === 1 ? x : 540 + (q - (n - 1) / 2) * (1180 / n); const y = GROUND + 34 + (n > 1 ? 14 * (q % 2) : 0); set.push(put(at, y, k, q)); if (surfaceOf(name) !== undefined && thing.w > 200) tops.push({ x: at, y: y - thing.h * k * surfaceOf(name)!, w: thing.w * k }); });
  }
  return { far, set, walls, tall };
}

export function anywhere(s: Shell, m: MadePlace): { planes: Plane[]; near: Plane[] } {
  const g = groundOf(s, m);
  const d = dressing(s, m);
  if (m.indoor) {
    const watched = m.wall !== 'glass' && m.beyond?.includes('crowd');
    return { planes: [plane(0.86, wallOf(s, m), openings(s, m, d.walls), watched ? beyond(s, 'crowd', 1390, 30) : null, g.node), plane(0.94, ...d.set)], near: g.near.filter((n) => n.depth < 1.1) };
  }
  const back = (m.beyond ?? []).slice(0, 3);
  const depths = [[0.55, 1330], [0.42, 1250], [0.32, 1190]] as const;
  const wet = m.ground === 'water';
  // Not the same corner of the sky every time, and never behind what stands far off.
  const spots = [170, 300, 790, 900].filter((x) => !d.tall.some((q) => Math.abs(q - x) < 330));
  const at = spots[Math.floor(s.r(51) * spots.length)];
  const sun = s.highSun() && !back.includes('clouds') && at !== undefined ? s.put('sun', at, 430 + 170 * s.r(52), 0.6 + 0.25 * s.r(53), { shadow: false }) : null;
  return {
    planes: [
      plane(0.2, s.openSky(m.sky ?? s.col(0, '#a9dcff'), 1400, Boolean(m.sky)), sun),
      ...back.map((name, i) => plane(depths[i]![0], beyond(s, name, wet && i === 0 ? 1400 : depths[i]![1], 30 + i * 41, NATURAL.has(m.ground ?? 'grass') && !wet ? g.color : undefined))).reverse(),
      ...(d.far.length ? [plane(0.74, wet ? null : s.hills(1400, 60, s.k.lit(blend(m.ground_color ?? GROUNDS[m.ground ?? 'grass'] ?? '#7cc26a', '#ffffff', 0.1)), 77), ...d.far)] : []),
      plane(0.93, g.node, ...d.set),
    ],
    near: g.near,
  };
}

