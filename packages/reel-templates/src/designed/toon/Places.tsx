/**
 * Places with depth: every one is a few planes (far, wall, set, near) the camera slides past
 * at different speeds, built from the same furniture people sit on and drawn in the light of
 * the hour. The seed moves things about, so two offices are never the same office.
 */
import React from 'react';
import { sky } from './Furniture';
import { blend, down, inkOf, Kit, up, type Ink } from './kit';
import { nameOf, thingFor } from './library';
import { DAYLIGHT, inks, lit, lum, type Light } from './rig';
import { anywhere } from './Anywhere';
import { leaning } from '../colours';
import type { Background, MadePlace, VisualStyle } from '../schema';

type N = React.ReactNode;
export const GROUND = 1440; // where the wall meets the floor; people stand a step in front of it

export interface Plane {
  /** 1 moves with the people; less is further away, more is nearer the camera. */
  depth: number;
  node: N;
  /** Only looked past from a distance, in the left (-1) or right (1) corner of the frame: gone
   *  once the camera has moved in on somebody. */
  corner?: -1 | 1;
  /** It goes by on its own, `by` pixels a second to the left, and starts over after `round`. */
  drift?: { by: number; round: number };
}
export interface DrawnPlace {
  planes: Plane[];
  near: Plane[];
  light: Light;
}

interface Put {
  on?: number;
  says?: string;
  colors?: string[];
  flip?: boolean;
  shadow?: boolean;
  seed?: number;
}

/** Everything a place needs to draw itself. */
export class Shell {
  readonly k: Kit;
  readonly soft: Ink;
  constructor(readonly t: number, readonly c: string[], readonly time: string | undefined, readonly light: Light, ink: Ink, readonly keep: number[][] | undefined, readonly seed: number, readonly speed: number, readonly lamps = 1, readonly taken: ReadonlySet<string> = new Set(), readonly mine: number[][] = [], readonly mirrored = false, readonly outside?: 'rain' | 'snow') {
    this.soft = { ...ink, w: ink.w * 0.72 };
    this.k = new Kit({ t, light, ink: this.soft, seed, id: `pl${seed}${mirrored ? 'm' : ''}`, mirrored });
  }
  night() {
    return this.time === 'night';
  }
  /** The place's colour number `i`, or its usual one. The reel picks the hue; how light a wall
   *  or a sky is stays the place's own business, or noon comes out black. */
  col(i: number, usual: string) {
    const own = this.c[i];
    if (!own) return usual;
    const want = lum(usual);
    for (const k of [0, 0.25, 0.45, 0.65, 0.85]) {
      const c = blend(own, usual, k);
      if (Math.abs(lum(c) - want) < 0.2) return c;
    }
    return usual;
  }
  /** Furniture in the reel's colour without shouting over the people. */
  calm(i: number, usual: string, k = 0.35) {
    return blend(this.col(i, usual), usual, k);
  }
  /** What grows outside stays green (or gold, or sand) whatever the palette, warmed or cooled by it. */
  land(usual: string, i = 1) {
    return this.c[i] ? leaning(usual, this.c[i]) : usual;
  }
  r(n: number) {
    return this.k.r(n);
  }
  free(x: number, y: number, w: number, h: number) {
    return !(this.keep ?? []).some(([kx = 0, ky = 0, kw = 0, kh = 0]) => x < kx + kw && kx < x + w && y < ky + kh && ky < y + h);
  }
  put(name: string, x: number, y = GROUND + 26, s = 1, o: Put = {}): N {
    const thing = thingFor(name);
    if (!thing || this.taken.has(name)) return null;
    // Small clutter makes way for what the scene puts there.
    if (this.mine.length && thing.w * s < 380 && thing.h * s < 480 && this.mine.some(([a, b, w, h]) => x + (thing.w * s) / 2 > a! && x - (thing.w * s) / 2 < a! + w! && y > b! && y - thing.h * s < b! + h!)) return null;
    const flip = o.flip ? -1 : 1;
    const light: Light = { ...this.light, from: (this.light.from * flip) as -1 | 1 };
    const kit = new Kit({ t: this.t, light, ink: { ...this.soft, w: this.soft.w / s }, colors: o.colors, on: (o.on ?? 0) * this.lamps, says: o.says, seed: (o.seed ?? 0) + this.seed, id: `p${name}${Math.round(x)}${Math.round(y)}${this.mirrored ? 'm' : ''}`, mirrored: this.mirrored !== flip < 0 });
    const ground = (thing.sits ?? 'stand') === 'stand' && o.shadow !== false;
    return (
      <g key={`${name}${x}`} transform={`translate(${x} ${y})`}>
        {ground ? <ellipse cx={-this.light.from * 14 * s} cy={2} rx={thing.w * 0.54 * s} ry={Math.min(26, 7 + thing.w * 0.03) * s} fill="#0b0620" opacity={0.2} /> : null}
        <g transform={`scale(${flip * s} ${s})`}>{thing.draw(kit)}</g>
      </g>
    );
  }
  /** Only when no words sit there. */
  hang(name: string, x: number, y: number, s = 1, o: Put = {}): N {
    const thing = thingFor(name);
    if (!thing) return null;
    return this.free(x - (thing.w * s) / 2, y - thing.h * s, thing.w * s, thing.h * s) ? this.put(name, x, y, s, { shadow: false, ...o }) : null;
  }

  // ---- shells ----
  wall(color: string, pattern: string, opts: { skirting?: string; lower?: string; base?: number } = {}): N {
    const { k } = this;
    const c = lit(color, this.light);
    const base = opts.base ?? GROUND;
    const mark = lum(c) > 0.35 ? '#1c1440' : '#ffffff';
    const lx = this.light.from < 0 ? '12%' : '88%';
    const id = `wall${this.seed}`;
    const marks: N[] = [];
    const w = 1880;
    if (pattern === 'stripes') for (let i = 0; i < 24; i++) marks.push(<rect key={i} x={-400 + i * 80} y={-300} width={40} height={base + 300} fill={mark} opacity={0.045} />);
    if (pattern === 'dots') for (let i = 0; i < 150; i++) marks.push(<circle key={i} cx={-380 + (i % 15) * 128 + (Math.floor(i / 15) % 2) * 64} cy={-240 + Math.floor(i / 15) * 172} r={11} fill={mark} opacity={0.06} />);
    if (pattern === 'tiles') {
      for (let i = 0; i < 18; i++) marks.push(<path key={`h${i}`} d={`M-400 ${base - i * 100}H1480`} stroke={mark} strokeWidth={4} opacity={0.09} />);
      for (let i = 0; i < 19; i++) marks.push(<path key={`v${i}`} d={`M${-400 + i * 100} -300V${base}`} stroke={mark} strokeWidth={4} opacity={0.09} />);
    }
    if (pattern === 'brick') {
      for (let r = 0; r < 26; r++) for (let i = 0; i < 9; i++) if (k.r(r * 9 + i) > 0.62) marks.push(<rect key={`${r}${i}`} x={-400 + i * 210 + (r % 2) * 105} y={-300 + r * 68} width={186} height={50} rx={5} fill={mark} opacity={0.04 + 0.05 * k.r(r + i * 31)} />);
      for (let r = 0; r < 26; r++) marks.push(<path key={`l${r}`} d={`M-400 ${-306 + r * 68}H1480`} stroke={mark} strokeWidth={4} opacity={0.05} />);
    }
    if (pattern === 'boards') for (let i = 0; i < 14; i++) marks.push(<path key={i} d={`M${-400 + i * 140} -300V${base}`} stroke={mark} strokeWidth={5} opacity={0.1} />);
    if (pattern === 'panels') {
      marks.push(<rect key="lo" x={-400} y={1020} width={w} height={base - 1020} fill={opts.lower ? lit(opts.lower, this.light) : mark} opacity={opts.lower ? 1 : 0.07} />);
      marks.push(<rect key="rail" x={-400} y={1004} width={w} height={20} fill="#fffaf0" opacity={0.55} />);
      for (let i = 0; i < 8; i++) marks.push(<rect key={i} x={-380 + i * 236} y={1060} width={196} height={base - 1130} rx={6} fill="none" stroke={mark} strokeWidth={6} opacity={0.1} />);
    }
    return (
      <>
        <rect x={-400} y={-300} width={w} height={base + 302} fill={c} />
        {marks}
        <radialGradient id={`${id}l`} gradientUnits="userSpaceOnUse" cx={lx === '12%' ? 60 : 1020} cy={520} r={1350}>
          <stop offset="0" stopColor={this.night() ? '#ffd9a0' : '#ffffff'} stopOpacity={this.night() ? 0.12 : 0.3} />
          <stop offset="0.45" stopColor="#ffffff" stopOpacity={0} />
          <stop offset="1" stopColor="#120a30" stopOpacity={this.night() ? 0.42 : 0.26} />
        </radialGradient>
        <rect x={-400} y={-300} width={w} height={base + 302} fill={`url(#${id}l)`} />
        <linearGradient id={`${id}t`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#120a30" stopOpacity={0.22} />
          <stop offset="1" stopColor="#120a30" stopOpacity={0} />
        </linearGradient>
        <rect x={-400} y={-300} width={w} height={620} fill={`url(#${id}t)`} />
        {opts.skirting === 'none' ? null : (
          <>
            <rect x={-400} y={base - 38} width={w} height={40} fill={lit(opts.skirting ?? up(color, 0.5), this.light)} />
            <rect x={-400} y={base - 38} width={w} height={6} fill="#fff" opacity={0.35} />
            <rect x={-400} y={base - 4} width={w} height={8} fill="#120a30" opacity={0.3} />
          </>
        )}
      </>
    );
  }
  floor(color: string, kind: string, base = GROUND): N {
    const c = lit(color, this.light);
    const mark = lum(c) > 0.35 ? '#2a1636' : '#ffffff';
    const lines: N[] = [];
    if (kind === 'boards' || kind === 'tiles') for (let i = -14; i <= 14; i++) lines.push(<path key={i} d={`M${540 + i * 92} ${base}L${540 + i * 236} 2300`} stroke={mark} strokeWidth={4} opacity={0.13} />);
    if (kind === 'boards') for (let i = 0; i < 26; i++) {
      const row = Math.floor(this.r(i + 400) * 26) - 13;
      const y = base + 24 + this.r(i + 500) * 480;
      const q = (y - base) / (2300 - base);
      const x = (n: number) => 540 + n * (92 + 144 * q);
      lines.push(<path key={`b${i}`} d={`M${x(row)} ${y}L${x(row + 1)} ${y}`} stroke={mark} strokeWidth={4} opacity={0.13} />);
    }
    if (kind === 'tiles') [36, 90, 170, 290, 470].forEach((y) => lines.push(<path key={`t${y}`} d={`M-400 ${base + y}H1480`} stroke={mark} strokeWidth={4} opacity={0.13} />));
    if (kind === 'carpet') for (let i = 0; i < 90; i++) lines.push(<ellipse key={i} cx={-300 + this.r(i) * 1700} cy={base + 16 + this.r(i + 99) * 560} rx={9} ry={3} fill={mark} opacity={0.07} />);
    const id = `floor${this.seed}`;
    return (
      <>
        <rect x={-400} y={base} width={1880} height={900} fill={c} />
        {lines}
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#120a30" stopOpacity={0.3} />
          <stop offset="0.16" stopColor="#120a30" stopOpacity={0.04} />
          <stop offset="1" stopColor="#120a30" stopOpacity={0.34} />
        </linearGradient>
        <rect x={-400} y={base} width={1880} height={900} fill={`url(#${id})`} />
      </>
    );
  }
  /** A window with its view, its curtains and the light it lets in. */
  window(spots: Array<[number, number, number, number]>, o: { frame?: string; curtains?: string; view?: string; blinds?: boolean } = {}): N {
    const at = spots.find(([x, y, w, h]) => this.free(x - 12, y - 12, w + 24, h + 24)) ?? spots[0]!;
    const [x, y, w, h] = at;
    const { k } = this;
    const frame = o.frame ?? (this.night() ? '#6b7090' : '#fffaf0');
    const far = this.night() ? '#1b2352' : this.time === 'dusk' ? '#8a5a86' : '#9fc4b8';
    const view = o.view ?? 'city';
    const drop = GROUND + 170;
    const way = this.light.from < 0 ? 1 : -1;
    return (
      <>
        {k.p(`M${x - 22} ${y - 22}H${x + w + 22}V${y + h + 22}H${x - 22}Z`, frame)}
        {k.within(`M${x} ${y}H${x + w}V${y + h}H${x}Z`, (
          <>
            {sky(k, x, y, w, h, this.time)}
            {view === 'city'
              ? [0, 1, 2, 3, 4, 5].map((i) => {
                  const bw = w / 5;
                  const bh = h * (0.24 + 0.34 * this.r(i + 70));
                  return <g key={i}><rect x={x + i * bw * 0.9 - 8} y={y + h - bh} width={bw} height={bh} fill={blend(far, '#ffffff', 0.1 * (i % 2))} />{[0, 1, 2, 3, 4, 5].map((q) => <rect key={q} x={x + i * bw * 0.9 + 4 + (q % 2) * bw * 0.4} y={y + h - bh + 16 + Math.floor(q / 2) * 40} width={bw * 0.2} height={18} fill="#ffe39a" opacity={this.night() ? 0.3 + 0.6 * this.r(q + i * 7) : 0.25} />)}</g>;
                })
              : [0, 1, 2, 3].map((i) => <ellipse key={i} cx={x + w * (0.1 + i * 0.28)} cy={y + h * 1.02} rx={w * 0.24} ry={h * (0.24 + 0.14 * this.r(i + 40))} fill={this.night() ? '#16264a' : blend('#5cb85c', '#9fd3a8', 0.35 * (i % 2))} />)}
            {this.outside ? this.falling(x, y, w, h) : null}
          </>
        ))}
        <path d={`M${x} ${y}H${x + w}V${y + 16}H${x + 16}V${y + h}H${x}Z`} fill="#120a30" opacity={0.18} />
        {k.p(`M${x + w / 2 - 8} ${y}h16V${y + h}h-16ZM${x} ${y + h * 0.46}H${x + w}v14H${x}Z`, frame, 0.6)}
        {k.box(x - 40, y + h + 18, w + 80, 26, 6, frame)}
        {o.blinds ? Array.from({ length: 7 }, (_, i) => <rect key={i} x={x} y={y + i * 26} width={w} height={17} fill={lit('#fffaf0', this.light)} opacity={0.92} />) : null}
        {o.curtains ? [-1, 1].map((s) => {
          const cx = s < 0 ? x - 70 : x + w + 70;
          const c = o.curtains!;
          const sw = 5 * Math.sin(this.t * 0.9 + s);
          const inner = cx - s * 66;
          return <g key={s}>{k.p(`M${cx + s * 34} ${y - 70}H${inner}Q${inner + s * 18 + sw} ${y + h * 0.5} ${inner + s * 30 + sw} ${y + h + 120}H${cx + s * 34}Z`, c)}{k.s(`M${cx - s * 34} ${y - 66}Q${cx - s * 26 + sw} ${y + h * 0.5} ${cx - s * 18 + sw} ${y + h + 114}M${cx} ${y - 66}V${y + h + 114}`, down(c, 0.18), 8)}</g>;
        }) : null}
        {o.curtains ? k.s(`M${x - 120} ${y - 72}H${x + w + 120}`, '#8a5a3b', 15) : null}
        {/* light through the glass, across the room and onto the floor */}
        <path d={`M${x} ${y}H${x + w}L${x + w + way * 460} ${drop}H${x + way * 380}Z`} fill={this.night() ? '#9fb4ff' : this.time === 'dusk' ? '#ffb27a' : '#fff6d8'} opacity={(this.night() ? 0.05 : 0.13) + 0.012 * Math.sin(this.t * 0.7)} />
        <path d={`M${x + way * 380} ${GROUND + 40}H${x + w + way * 400}L${x + w + way * 480} ${drop}H${x + way * 430}Z`} fill={this.night() ? '#9fb4ff' : '#fff6d8'} opacity={this.night() ? 0.1 : 0.26} />
      </>
    );
  }
  /** Rain or snow seen through the glass. */
  falling(x: number, y: number, w: number, h: number): N {
    const snow = this.outside === 'snow';
    const drops = Array.from({ length: Math.round((w * h) / (snow ? 4200 : 3400)) }, (_, i) => {
      const at = (this.r(i + 300) * 1.2 + this.t * (snow ? 0.12 + 0.14 * this.r(i + 500) : 2 + 1.2 * this.r(i + 500))) % 1.2;
      const px = x + w * this.r(i + 700) + (snow ? 16 * Math.sin(this.t + i) : 14 * at);
      const py = y - 40 + h * at;
      return snow ? <circle key={i} cx={px} cy={py} r={3 + 4 * this.r(i + 900)} fill="#ffffff" opacity={0.85} /> : <path key={i} d={`M${px} ${py}l7 ${34 + 26 * this.r(i + 900)}`} stroke="#e6f1ff" strokeWidth={3} strokeLinecap="round" opacity={0.6} />;
    });
    return <><rect x={x} y={y} width={w} height={h} fill={snow ? '#dfe8f5' : '#4a5a78'} opacity={snow ? 0.22 : 0.34} />{drops}</>;
  }
  /** At dawn and dusk the sky has its own low sun, and one is enough. */
  highSun(): boolean {
    return !['night', 'dawn', 'dusk'].includes(this.time ?? '');
  }
  openSky(day: string, horizon = 1200, asked = false): N {
    // Blue first, then the reel's own colour: a cream sky at noon reads as no sky at all.
    const c = asked || !this.highSun() || lum(day) < 0.45 ? day : blend(day, '#86cbfa', 0.66);
    return sky(this.k, -400, -300, 1880, horizon + 300, this.time, c);
  }
  hills(y: number, h: number, color: string, salt: number): N {
    const pts = Array.from({ length: 8 }, (_, i) => `${-400 + i * 270} ${y - h * (0.3 + 0.7 * this.r(salt + i))}`);
    return <path d={`M-400 2200L${pts[0]}${pts.slice(1).map((p, i) => { const [x, yy] = p.split(' ').map(Number); const [px, py] = pts[i]!.split(' ').map(Number); return `C${px! + 135} ${py} ${x! - 135} ${yy} ${x} ${yy}`; }).join('')}L1500 2200Z`} fill={lit(color, this.light)} />;
  }
  skyline(y: number, color: string, salt: number, tall = 1): N {
    const out: N[] = [];
    for (let i = 0; i < 12; i++) {
      const w = 130 + 90 * this.r(salt + i);
      const x = -400 + i * 160;
      const h = (260 + 460 * this.r(salt + i + 40)) * tall;
      const c = lit(blend(color, '#ffffff', 0.08 * (i % 3)), this.light);
      out.push(
        <g key={i}>
          <rect x={x} y={y - h} width={w} height={h + 40} fill={c} />
          {Array.from({ length: Math.min(18, Math.floor(h / 60) * 3) }, (_, q) => <rect key={q} x={x + 18 + (q % 3) * (w - 44) / 3} y={y - h + 28 + Math.floor(q / 3) * 60} width={(w - 60) / 4} height={30} fill={this.night() || this.time === 'dusk' ? '#ffe08a' : '#ffffff'} opacity={this.r(q + i * 19 + salt) > 0.45 ? (this.night() ? 0.75 : 0.28) : 0.08} />)}
        </g>,
      );
    }
    return <>{out}</>;
  }
  ground(color: string, y = GROUND): N {
    const id = `gr${this.seed}${Math.round(y)}`;
    return (
      <>
        <rect x={-400} y={y} width={1880} height={900} fill={lit(color, this.light)} />
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity={0.12} />
          <stop offset="0.5" stopColor="#120a30" stopOpacity={0} />
          <stop offset="1" stopColor="#120a30" stopOpacity={0.3} />
        </linearGradient>
        <rect x={-400} y={y} width={1880} height={900} fill={`url(#${id})`} />
      </>
    );
  }
}

type Draw = (s: Shell) => { planes: Plane[]; near?: Plane[] };
interface Place {
  indoor: boolean;
  /** Usual time of day when none is given. */
  time?: string;
  /** Lamps in here colour the light at night. */
  lamp?: string;
  draw: Draw;
}

const plane = (depth: number, ...node: N[]): Plane => ({ depth, node: <>{node.map((n, i) => <React.Fragment key={i}>{n}</React.Fragment>)}</> });
/** Something out of focus right by the camera, cut by the edge of the frame. */
const near = (s: Shell, name: string, x: number, y: number, size: number, o: Put = {}): Plane => ({ depth: 1.32, node: <g opacity={0.97}>{s.put(name, x, y, size, { shadow: false, ...o })}<g opacity={0.34} /></g> });
const pick = <X,>(s: Shell, salt: number, list: X[]): X => list[Math.floor(s.r(salt) * list.length)]!;

/** One thing by the camera: its name, how large, how far down its foot is, and what stands on it. */
type Close = [name: string, size: number, foot: number, on?: Array<[name: string, dx: number, size: number]>, color?: string];
/**
 * What the camera looks past: the corner of the table, the back of somebody's chair, a plant.
 * Seen in wide and full shots, where there would only be floor; in a close-up it is out of the picture.
 */
export const CLOSE_BY: Record<string, Close[]> = {
  kitchen: [['table', 1.5, 2330, [['bowl', -60, 1.5], ['apple', -100, 1.1], ['banana', -30, 1.2]]], ['chair', 1.5, 2380], ['table', 1.5, 2330, [['mug', -110, 1.5], ['books', 60, 1.3]]]],
  bedroom: [['bed', 1.35, 2330, undefined, '#6f86c9'], ['laundry-basket', 1.8, 2130], ['nightstand', 1.7, 2240, [['lamp', 0, 1.5]]]],
  'living-room': [['table', 1.5, 2330, [['mug', -120, 1.5], ['remote', 0, 1.3], ['popcorn', 110, 1.4]]], ['armchair', 1.6, 2380], ['plant', 1.8, 2280], ['table', 1.5, 2330, [['vase', -40, 1.4], ['books', -160, 1.3]]]],
  office: [['office-chair', 1.45, 2420], ['desk', 1.4, 2300, [['monitor', 0, 1.3], ['mug', -220, 1.4]]], ['plant', 1.55, 2300], ['desk', 1.4, 2300, [['books', -120, 1.4], ['desk-lamp', 90, 1.4]]]],
  boardroom: [['office-chair', 1.45, 2420], ['office-chair', 1.5, 2440], ['plant', 1.55, 2300], ['water-cooler', 1.5, 2480]],
  cafe: [['round-table', 1.7, 2370, [['coffee', -90, 1.4], ['croissant', 70, 1.4]]], ['chair', 1.5, 2400], ['round-table', 1.7, 2370, [['cake', 0, 1.2]]]],
  restaurant: [['round-table', 1.7, 2370, [['candle', -20, 1.4], ['wine-glass', -150, 1.4]]], ['chair', 1.5, 2400], ['round-table', 1.7, 2370, [['wine-bottle', 0, 1.2], ['wine-glass', 130, 1.4]]]],
  classroom: [['desk', 1.4, 2300, [['globe', -60, 1.3], ['books', -230, 1.4]]], ['chair', 1.5, 2400], ['desk', 1.4, 2300, [['apple', 40, 1.5], ['notebook', -120, 1.3]]], ['backpack', 1.9, 2130]],
  bathroom: [['laundry-basket', 1.8, 2130], ['stool', 1.8, 2330, [['cloth', 0, 1.6]]], ['bin', 1.7, 2160]],
  hallway: [['coat-rack', 1.4, 2560], ['plant', 1.55, 2300], ['boots', 1.8, 2010], ['suitcase', 1.7, 2160]],
  doorstep: [['bush', 1.9, 2130], ['gnome', 1.7, 2170], ['post-box', 1.5, 2360], ['bicycle', 1.5, 2230]],
  shop: [['counter', 1.3, 2330, [['shopping-bag', -120, 1.4], ['gift', 60, 1.3]]], ['coat-rack', 1.4, 2560], ['trolley', 1.5, 2230]],
  library: [['table', 1.5, 2330, [['books', -80, 1.6], ['desk-lamp', 90, 1.4]]], ['chair', 1.5, 2400], ['trolley', 1.5, 2230], ['armchair', 1.6, 2380]],
  hospital: [['chair', 1.5, 2400], ['drip', 1.4, 2500], ['wheelchair', 1.7, 2260]],
  gym: [['kettlebell', 2.1, 2030], ['bench', 1.4, 2140], ['dumbbell', 2, 1980], ['ball', 2.6, 2060]],
  room: [['armchair', 1.6, 2380], ['plant', 1.55, 2300], ['table', 1.5, 2330, [['mug', -90, 1.5]]]],
  workshop: [['desk', 1.4, 2300, [['hammer', -160, 1.4], ['paint-bucket', 40, 1.4]]], ['crate', 1.8, 2140], ['stool', 1.8, 2330], ['barrel', 1.6, 2210]],
  garage: [['tyre', 2, 2110], ['crate', 1.8, 2140], ['toolbox', 1.8, 2090], ['barrel', 1.6, 2210]],
  studio: [['video-camera', 1.8, 2360], ['ring-light', 1.4, 2470], ['speaker', 1.9, 2150], ['stool', 1.8, 2330]],
  airport: [['suitcase', 1.9, 2190], ['backpack', 1.8, 2130], ['bench', 1.5, 2230], ['velvet-rope', 1.5, 2230]],
  alley: [['bin', 1.9, 2170], ['crate', 1.8, 2140], ['tyre', 1.9, 2110], ['barrel', 1.6, 2210]],
  rooftop: [['plant', 1.8, 2280], ['deckchair', 1.6, 2230], ['crate', 1.8, 2140], ['railing', 1.3, 2130]],
  street: [['bollard', 1.9, 2170], ['bicycle', 1.6, 2230], ['traffic-cone', 1.8, 2130], ['post-box', 1.5, 2360]],
  camp: [['log', 2, 2060], ['bush', 1.9, 2130], ['backpack', 1.8, 2130], ['lantern', 1.8, 2110]],
  beach: [['sandcastle', 1.4, 2130], ['rocks', 1.9, 2060], ['deckchair', 1.6, 2230], ['bucket', 1.9, 2070]],
  mountain: [['rocks', 2.2, 2080], ['pine', 1.3, 2560], ['bush', 1.9, 2130]],
  playground: [['ball', 2.4, 2050], ['bush', 1.9, 2130], ['scooter', 1.4, 2280]],
  farm: [['hay-bale', 1.8, 2140], ['fence', 1.5, 2160], ['wheelbarrow', 1.6, 2110], ['bucket', 1.9, 2070]],
  market: [['crate', 1.8, 2160, [['apple', -90, 1.3], ['orange', 20, 1.3], ['lemon', 110, 1.3]]], ['crate', 1.8, 2160, [['cheese', -40, 1.3], ['bread', 60, 1.2]]], ['barrel', 1.6, 2210]],
  space: [['rocks', 2.1, 2070], ['crystal', 1.4, 2170]],
  club: [['speaker', 2.2, 2230], ['round-table', 1.7, 2370, [['cocktail', -60, 1.4], ['cocktail', 90, 1.4]]]],
};
/** In a place put together from words: another of the benches or barrels it is full of. */
const FURNITURE: Record<string, [number, number]> = { bench: [1.5, 2230], chair: [1.5, 2400], stool: [1.8, 2330], table: [1.5, 2330], 'round-table': [1.7, 2370], desk: [1.4, 2300], armchair: [1.6, 2380], crate: [1.8, 2140], barrel: [1.6, 2210], 'velvet-rope': [1.5, 2230], podium: [1.3, 2330], candle: [2, 2060], lantern: [1.8, 2110], rocks: [2, 2070], crystal: [1.4, 2170], plant: [1.55, 2300], bush: [1.8, 2130], cactus: [1.7, 2230], pumpkin: [1.9, 2110], gravestone: [1.6, 2190], 'treasure-chest': [1.7, 2140], trolley: [1.5, 2230], suitcase: [1.8, 2170], books: [2, 2060], speaker: [1.9, 2150], coffin: [1.5, 2060], cauldron: [1.7, 2130], anvil: [1.7, 2110], tyre: [1.9, 2110], 'hay-bale': [1.6, 2140] };
const alsoClose = (made: MadePlace): Close[] => (made.set ?? []).flatMap((it): Close[] => {
  const name = nameOf(it.thing) ?? '';
  const f = FURNITURE[name];
  return f && it.at !== 'wall' && it.on === undefined ? [[name, f[0], f[1]]] : [];
});
/** Two of them, one in each bottom corner, darker than the room: they are between it and us. */
function closeBy(all: Close[] | undefined, s: Shell): Plane[] {
  if (!all?.length) return [];
  const first = Math.floor(s.r(71) * all.length);
  const left = s.r(72) > 0.5;
  return [0, 1].flatMap((i): Plane[] => {
    const [thing, size, low, on, color] = all[(first + i) % all.length]!;
    const foot = low - 200;
    if (i && (all.length < 2 || s.r(73) < 0.35)) return [];
    const drawn = thingFor(thing);
    if (!drawn) return [];
    const side = left === !i ? -1 : 1;
    const wide = drawn.w * size;
    // Cut by the edge of the frame, more of it the wider it is.
    const x = side < 0 ? 50 - Math.max(0, wide / 2 - 190) : 1030 + Math.max(0, wide / 2 - 190);
    const top = foot - drawn.h * size * (['table', 'round-table', 'desk', 'counter', 'nightstand', 'stool', 'crate'].includes(thing) ? 0.985 : 1);
    if (s.mine.some(([mx, my, mw, mh]) => my! + mh! > 1500 && (side < 0 ? mx! < 330 : mx! + mw! > 750))) return [];
    return [{ depth: 1.32, corner: side, node: <>{s.put(thing, x, foot, size, { shadow: false, flip: side > 0, colors: color ? [s.calm(1, color)] : undefined, seed: i })}{(on ?? []).map(([n, dx, k], j) => <React.Fragment key={j}>{s.put(n, x - side * Math.max(0, wide / 2 - 190) * 0.86 - side * (dx < 0 ? -dx : dx) * 0.9, top, k, { shadow: false, seed: j })}</React.Fragment>)}</> }];
  });
}

// Looked at from the bonnet, windscreen gone: two seats, the windows behind and beside them, the
// dashboard in front. Whoever stands is outside, at the window: the doors are in front of them.
const car = (now: 'parked' | 'driving' | 'open') => (s: Shell): { planes: Plane[]; near: Plane[] } => {
  const open = now === 'open';
  const go = now === 'driving' ? (s.t * 260 * s.speed) % 1410 : 0;
  const body = s.col(0, '#c9503f');
  const seat = s.calm(2, '#6b5a4e', 0.3);
  return { planes: [
    plane(0.4, s.openSky('#a9dcff', 1100), s.hills(1020, 200, '#8fb89a', 5)),
    // The trees go by on a plane of their own: the 3D is given the place once, and moves it itself.
    { ...plane(0.42, <g key="g" transform={`translate(${-go} 0)`}>{[0, 1, 2, 3, 4, 5, 6, 7].map((i) => <React.Fragment key={i}>{s.put(i % 3 ? 'tree' : 'pine', -300 + i * 470, 1130, 0.5, { shadow: false })}</React.Fragment>)}</g>), ...(now === 'driving' ? { drift: { by: 260 * s.speed, round: 1410 } } : {}) },
    plane(0.44, open ? s.k.box(-500, 1140, 2100, 900, 0, '#8d929c') : null),
    plane(0.95,
        <path key="c" d={`M-500 -300H1580V2200H-500ZM290 640Q296 600 336 600H670Q710 600 716 640L742 860Q744 892 712 892H284Q252 892 254 860ZM210 560L140 1090H-420V560ZM830 560L870 1090${open ? 'V1660' : ''}H1500V560Z`} fillRule="evenodd" fill={s.k.lit('#d9d2c4')} />,
        // The door swung wide: the road outside it, and the door itself beyond the opening.
        open ? <g key="o">{s.k.p('M1010 1070L1190 1010V1760L1010 1640Z', body)}{s.k.p('M1010 1070L1190 1010V560L1010 620Z', '#bcd7e6', 0.5)}{s.k.s('M1010 1640V620L1190 560', '#4a4650', 18)}{s.k.box(1046, 1150, 90, 26, 12, '#33303a')}</g> : null,
        s.k.s(`M210 560L140 1090H-420M830 560L870 1090${open ? 'V1660' : 'H1500'}`, '#4a4650', 22), s.k.s('M290 640Q296 600 336 600H670Q710 600 716 640L742 860Q744 892 712 892H284Q252 892 254 860Z', '#4a4650', 16),
        s.k.box(150, 1080, 710, 500, 60, down(seat, 0.22)),
        s.k.s('M470 150L540 250', '#4a4650', 14), s.k.box(420, 236, 240, 84, 34, '#33303a'), s.k.box(434, 250, 212, 56, 24, '#bcd7e6'),
        [300, 700].map((x) => <g key={x}>{s.k.box(x - 26, 960, 12, 90, 4, '#8b92a5')}{s.k.box(x + 14, 960, 12, 90, 4, '#8b92a5')}{s.k.box(x - 78, 880, 156, 110, 40, up(seat, 0.1))}{s.k.box(x - 150, 1030, 300, 560, 70, seat)}</g>)),
    ], near: [{ depth: 1, node: <>
      {s.k.p('M-500 1090H120Q150 1090 154 1120L176 1700H-500Z', body)}{open ? null : s.k.p('M1580 1090H916Q886 1090 882 1120L866 1700H1580Z', body)}
      {s.k.box(-500, 1072, 640, 34, 14, '#33303a')}{open ? null : s.k.box(892, 1072, 688, 34, 14, '#33303a')}
      {s.k.p('M-500 1560Q540 1410 1580 1560V2300H-500Z', '#3a3f52')}{s.k.box(470, 1530, 140, 60, 16, '#23262f')}
      {s.k.s('M190 1590a130 116 0 1 1 260 0a130 116 0 1 1 -260 0', '#1b1c26', 30)}{s.k.s('M200 1590H440M320 1596V1700', '#1b1c26', 24)}{s.k.e(320, 1590, 40, 36, '#4a5068')}
    </> }] };
  };

const PLACES: Record<string, Place> = {
  kitchen: { indoor: true, lamp: '#ffd9a0', draw: (s) => {
    const cab = s.calm(0, '#5f9ea0', 0.3);
    const flip = s.r(1) > 0.5;
    const m = (x: number) => (flip ? 1080 - x : x);
    return { planes: [
      plane(0.86, s.wall(s.col(1, '#f3e6d3'), 'tiles'), s.window([[m(540) - 190, 420, 380, 400], [120, 300, 380, 380], [600, 300, 380, 380]], { view: 'garden' }), s.floor(s.calm(3, '#d9b98f', 0.6), 'tiles')),
      plane(0.94, s.hang('cupboards', m(180), 640, 0.8, { colors: [cab] }), s.put('fridge', m(965), undefined, 1.06, { flip }), s.put('counter', m(300), undefined, 1.16, { colors: [cab] }), s.put('pot', m(180), 1062, 0.95, { on: 1 }), s.put('plant', m(560), 1062, 0.5), s.put('kettle', m(400), 1062, 0.8, { flip, colors: [s.col(2, '#ff6b5e')] }), s.hang('clock', m(790), 560, 0.85)),
    ] };
  } },
  bedroom: { indoor: true, time: 'night', lamp: '#ffcf8a', draw: (s) => {
    const flip = s.r(1) > 0.5;
    const m = (x: number) => (flip ? 1080 - x : x);
    const lampOn = s.night() || s.time === 'dusk' ? 1 : 0;
    return { planes: [
      plane(0.86, s.wall(s.col(0, '#3a3f6b'), pick(s, 2, ['stripes', 'dots', 'panels'])), s.window([[m(760) - 180, 360, 360, 480], [m(330) - 180, 360, 360, 480], [360, 700, 360, 380]], { curtains: s.calm(2, '#c96b6b', 0.4) }), s.floor(s.calm(3, '#a9774f', 0.7), 'boards')),
      plane(0.94, s.hang('picture', m(280), 700, 1.1, { colors: [s.col(2, '#ff6b5e'), s.col(1, '#3f6fd8')] }), s.put('rug', 560, 1560, 1.1, { shadow: false, colors: [s.calm(2, '#d9705b', 0.3)] }), s.put('nightstand', m(110), undefined, 1), s.put('lamp', m(110), 1178, 1, { on: lampOn }), s.put('bed', m(700), undefined, 1.04, { flip, colors: [s.calm(2, '#5f7fd9', 0.3)] })),
    ] };
  } },
  'living-room': { indoor: true, lamp: '#ffcf8a', draw: (s) => {
    const flip = s.r(1) > 0.5;
    const m = (x: number) => (flip ? 1080 - x : x);
    const lampOn = s.night() || s.time === 'dusk' ? 1 : 0;
    return { planes: [
      plane(0.86, s.wall(s.col(0, '#e8d5b7'), pick(s, 2, ['plain', 'stripes', 'panels'])), s.window([[m(250) - 170, 380, 340, 460], [m(800) - 170, 380, 340, 460]], { curtains: s.calm(2, '#7fa7a0', 0.4), view: pick(s, 4, ['city', 'garden']) }), s.floor(s.calm(3, '#b98455', 0.7), 'boards')),
      plane(0.94, s.hang('shelf', m(820), 640, 1), s.hang('picture', m(690), 900, 0.8, { seed: 3 }), s.hang('picture', m(900), 920, 0.95, { seed: 9 }), s.put('rug', 540, 1580, 1.24, { shadow: false, colors: [s.calm(2, '#d9705b', 0.35)] }), s.put('floor-lamp', m(1000), undefined, 1.06, { on: lampOn }), s.put('sofa', m(560), undefined, 1.04, { colors: [s.calm(1, '#4f8f8b', 0.35), s.col(2, '#ffc93c')] }), s.put('plant', m(60), 1490, 1.25)),
    ] };
  } },
  office: { indoor: true, lamp: '#ffe2b0', draw: (s) => {
    const flip = s.r(1) > 0.5;
    const m = (x: number) => (flip ? 1080 - x : x);
    return { planes: [
      plane(0.86, s.wall(s.col(1, '#dfe6ee'), pick(s, 2, ['plain', 'brick', 'boards'])), s.window([[m(300) - 200, 380, 400, 480], [m(800) - 180, 380, 360, 480], [60, 700, 340, 400]], { blinds: s.r(6) > 0.5 }), s.floor(s.calm(3, '#9aa3b5', 0.7), pick(s, 5, ['boards', 'carpet']))),
      plane(0.94, s.put('bookshelf', m(900), undefined, 1, { colors: [s.calm(0, '#8a5a3b', 0.6), s.col(2, '#c8453b')] }), s.hang('clock', m(610), 560, 0.8), s.put('desk', m(300), undefined, 1, { colors: [s.calm(0, '#b07a4a', 0.6)] }), s.put('monitor', m(230), 1118, 0.95, { on: 1, colors: ['#2c2b36', s.col(2, '#4fc3f7')] }), s.put('mug', m(440), 1118, 0.8, { colors: [s.col(2, '#ff6b5e')] }), s.put('plant', m(680), 1480, 0.95)),
    ] };
  } },
  boardroom: { indoor: true, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#cfd8e3'), 'panels'), s.window([[60, 380, 420, 560], [600, 380, 420, 560]], {}), s.floor(s.calm(3, '#7d8597', 0.6), 'carpet')),
    plane(0.93, s.hang('whiteboard', 540, 900, 1.1, { colors: ['#fffefa', s.col(2, '#ff5a5f')] }), ...[180, 540, 900].map((x) => s.put('office-chair', x, undefined, 0.92, { colors: [s.calm(1, '#3f4a63', 0.5)] }))),
    plane(0.98, s.put('table', 540, 1530, 1.6, { colors: [s.calm(0, '#8a5a3b', 0.6)] })),
  ] }) },
  cafe: { indoor: true, lamp: '#ffc98a', draw: (s) => {
    const wall = s.col(0, '#7a4a3a');
    return { planes: [
      plane(0.86, s.wall(wall, pick(s, 2, ['brick', 'boards'])), s.window([[660, 420, 360, 470], [60, 420, 360, 470]], {}), s.floor(s.calm(3, '#8a5f42', 0.6), 'boards')),
      plane(0.92, s.hang('blackboard', 270, 800, 0.8, { colors: ['#2f3b35', '#8a5a3b'], says: 'coffee tea cake' }), s.hang('shelf', 270, 1010, 0.9), [120, 420, 720, 1000].map((x, i) => <g key={x}>{s.k.s(`M${x} -300V${230 + 50 * (i % 2)}`, '#24222b', 5)}{s.k.glow(x, 262 + 50 * (i % 2), 150, '#ffd98a', 0.55)}{s.k.p(`M${x - 40} ${270 + 50 * (i % 2)}Q${x} ${190 + 50 * (i % 2)} ${x + 40} ${270 + 50 * (i % 2)}Z`, '#33313c')}</g>), s.put('counter', 260, undefined, 1.2, { colors: [s.calm(1, '#4f7f7a', 0.4), '#e8d3a8'] }), s.put('till', 90, 1046, 0.7), s.put('cake', 330, 1046, 0.7), s.put('coffee', 470, 1046, 0.8, { on: 1 }), s.put('round-table', 880, 1490, 0.92, { colors: ['#a9743f'] }), s.put('tea-cup', 860, 1184, 0.8, { on: 1 })),
    ] };
  } },
  restaurant: { indoor: true, time: 'night', lamp: '#ffc27a', draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#5a2f3a'), 'panels'), s.window([[360, 380, 360, 500], [60, 380, 340, 480]], { curtains: s.calm(2, '#a83a44', 0.4) }), s.floor(s.calm(3, '#6b4634', 0.7), 'boards')),
    plane(0.94, s.hang('picture', 150, 720, 0.9), s.hang('picture', 930, 720, 0.9, { seed: 5 }), s.put('chair', 130, undefined, 0.95), s.put('chair', 950, undefined, 0.95), s.put('round-table', 240, 1500, 0.95, { colors: ['#fffaf0'] }), s.put('candle', 240, 1190, 0.85, { on: 1 }), s.put('round-table', 850, 1500, 0.95, { colors: ['#fffaf0'] }), s.put('wine-glass', 810, 1190, 0.8), s.put('candle', 880, 1190, 0.85, { on: 1 })),
  ] }) },
  bathroom: { indoor: true, draw: (s) => {
    const flip = s.r(1) > 0.5;
    const m = (x: number) => (flip ? 1080 - x : x);
    return { planes: [
      plane(0.86, s.wall(s.col(0, '#bfe0dd'), 'tiles'), s.window([[m(820) - 130, 380, 260, 300]], { view: 'garden' }), s.floor(s.calm(3, '#e9eef0', 0.7), 'tiles')),
      plane(0.94, s.hang('mirror', m(270), 960, 0.9), s.put('counter', m(260), undefined, 0.72, { colors: [s.calm(1, '#8fb0b8', 0.4), '#fffdf6'] }), s.put('sink', m(270), 1218, 0.86, { colors: ['#fff'] }), s.put('toothbrush', m(420), 1218, 0.6), s.put('bath', m(830), 1500, 0.9, { on: 1 }), s.put('plant', m(540), undefined, 0.6)),
    ] };
  } },
  hallway: { indoor: true, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#e6cfae'), 'panels', { lower: s.calm(1, '#8fa79a', 0.5) }), s.floor(s.calm(3, '#a9774f', 0.7), 'boards')),
    plane(0.93, s.put('door', 540, GROUND + 4, 1.12, { colors: [s.calm(2, '#c8674a', 0.3)], shadow: false }), s.put('coat-rack', 140, undefined, 1.05, { colors: [s.col(2, '#3f6fd8'), s.col(1, '#ffc93c')] }), s.hang('mirror', 930, 1000, 0.72), s.put('drawers', 930, undefined, 0.66, {}), s.put('vase', 900, 1216, 0.55), s.put('rug', 540, 1590, 0.9, { shadow: false, colors: [s.calm(2, '#d9705b', 0.4)] })),
  ] }) },
  doorstep: { indoor: false, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#c98a6a'), 'brick', { skirting: '#b9b2a8' }), s.ground(s.calm(3, '#a9a6a0', 0.7))),
    plane(0.94, s.put('door', 540, GROUND + 4, 1.12, { colors: [s.col(2, '#2f6f8f')], shadow: false }), s.put('plant', 230, 1500, 1.1), s.put('plant', 850, 1500, 1.1, { seed: 4 }), s.hang('window', 150, 960, 0.72), s.hang('window', 930, 960, 0.72), s.put('rug', 540, 1500, 0.44, { shadow: false, colors: ['#8a5a3b', '#e8cfa0'] })),
  ] }) },
  supermarket: { indoor: true, draw: (s) => {
    const row = (x0: number, w: number, y: number, salt: number) => <g key={`${x0}${y}`}>{Array.from({ length: Math.floor(w / 46) }, (_, i) => { const names = ['can', 'bottle', 'can', 'bread', 'apple', 'cheese', 'pill-bottle']; const n = names[Math.floor(s.r(salt + Math.floor(i / 3)) * names.length)]!; return <React.Fragment key={i}>{s.put(n, x0 + 26 + i * 46, y, n === 'bottle' ? 0.5 : n === 'bread' ? 0.34 : 0.62, { shadow: false, colors: n === 'can' || n === 'bottle' ? [pick(s, salt + Math.floor(i / 3), [s.col(2, '#ff5a5f'), '#ffc93c', '#3f8fe8', '#5cb85c'])] : undefined })}</React.Fragment>; })}</g>;
    const unit = (x: number, w: number, salt: number) => <g key={x}>{s.k.box(x, 560, w, GROUND - 540, 8, s.calm(1, '#cfd8e3', 0.6))}{[0, 1, 2, 3].map((i) => <React.Fragment key={i}>{s.k.f(`M${x + 14} ${590 + i * 210}H${x + w - 14}V${782 + i * 210}H${x + 14}Z`, '#5b6070', 0.55)}{row(x + 14, w - 28, 776 + i * 210, salt + i * 13)}{s.k.f(`M${x + 6} ${776 + i * 210}H${x + w - 6}v18H${x + 6}Z`, s.col(2, '#ff5a5f'))}</React.Fragment>)}</g>;
    return { planes: [
      plane(0.8, s.wall(s.col(0, '#eef2f6'), 'plain'), [0, 1, 2].map((i) => <rect key={i} x={60 + i * 360} y={60} width={240} height={26} rx={13} fill="#fffef2" opacity={0.9} />), s.floor('#d9dee6', 'tiles')),
      plane(0.93, unit(-140, 520, 10), unit(700, 520, 60)),
    ], near: [near(s, 'trolley', 1010, 2010, 1.5, { flip: true })] };
  } },
  shop: { indoor: true, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#f3e1cf'), 'stripes'), s.window([[620, 400, 400, 520]], {}), s.floor(s.calm(3, '#c9a27a', 0.6), 'boards')),
    plane(0.94, [540, 780].map((y) => <React.Fragment key={y}>{s.hang('shelf', 220, y, 1.05, { seed: y })}</React.Fragment>), s.put('counter', 760, undefined, 1.05, { colors: [s.calm(2, '#c8674a', 0.3)] }), s.put('till', 860, 1108, 0.86), s.put('shopping-bag', 640, 1108, 0.72, { colors: [s.col(2, '#ff8fa3')] }), s.put('coat-rack', 130, undefined, 0.98, { colors: [s.col(1, '#3f6fd8'), s.col(2, '#ffc93c')] }), s.put('plant', 1020, 1500, 1)),
  ] }) },
  classroom: { indoor: true, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(1, '#f0e4c8'), 'plain', { lower: s.calm(0, '#8fa79a', 0.5) }), s.floor(s.calm(3, '#c09a6b', 0.7), 'boards')),
    plane(0.92, <g key="board">{s.k.box(110, 380, 860, 540, 12, '#9a6a3f')}{s.k.f('M134 404H946V896H134Z', s.calm(0, '#2f5f4a', 0.6))}<path d="M200 520q60 -50 120 0t120 0t120 0M200 640h330M200 730h430M700 780l70 -190l70 190zM770 590v190" stroke="#fffdf6" strokeWidth={8} fill="none" strokeLinecap="round" opacity={s.free(110, 380, 860, 540) ? 0.7 : 0} pathLength={1} strokeDasharray={`${Math.min(1, 0.4 + s.t * 0.3)} 1`} />{s.k.box(300, 912, 480, 20, 8, '#b98455')}</g>, s.hang('clock', 960, 330, 0.72), s.put('drawers', 120, undefined, 0.7), s.put('books', 110, 1200, 0.7), s.put('desk', 860, undefined, 0.9), s.put('apple', 760, 1152, 0.66), s.put('books', 960, 1152, 0.8)),
  ], near: [] }) },
  library: { indoor: true, lamp: '#ffcf8a', draw: (s) => ({ planes: [
    plane(0.84, s.wall(s.col(0, '#6b4a3a'), 'panels'), s.window([[420, 340, 240, 560]], { view: 'garden' }), s.floor(s.calm(3, '#8a5a3b', 0.7), 'boards')),
    plane(0.93, s.put('bookshelf', 130, undefined, 1.36, { colors: ['#6b4430', s.col(2, '#c8453b'), s.col(1, '#3f6fd8')] }), s.put('bookshelf', 950, undefined, 1.36, { colors: ['#6b4430', s.col(1, '#3f6fd8'), s.col(2, '#c8453b')], seed: 5 }), s.put('table', 540, 1480, 0.7), s.put('lamp', 480, 1236, 0.7, { on: 1, colors: ['#4aa564'] }), s.put('books', 620, 1236, 0.7)),
  ] }) },
  hospital: { indoor: true, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#dff0ee'), 'plain', { lower: s.calm(1, '#9fd0c8', 0.6) }), s.window([[90, 380, 340, 440], [650, 380, 340, 440]], { blinds: true }), s.floor('#cfdadd', 'tiles')),
    plane(0.94, s.put('hospital-bed', 640, undefined, 1.02, { colors: [s.calm(2, '#8fd0c4', 0.5)] }), <g key="drip">{s.k.s('M1010 1460V760M1010 760H950', '#a9b0c0', 13)}{s.k.box(918, 770, 66, 110, 16, '#dff2ff')}{s.k.s('M950 880C950 1040 900 1080 880 1180', '#a9d7f2', 5)}</g>, s.put('monitor', 150, 1180, 0.72, { on: 1, colors: ['#e6edf2', '#1c3a3a'] }), s.put('drawers', 150, undefined, 0.76, { colors: ['#e6edf2'] })),
  ] }) },
  gym: { indoor: true, draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#2f3547'), 'brick'), s.k.box(80, 420, 920, 560, 10, '#8fa3b8'), s.k.f('M100 440H980V960H100Z', '#b9cbdc', 0.75), s.k.hi('M240 440H420L220 960H100V780ZM620 440H700L500 960H420Z', 0.25), s.floor(s.calm(1, '#4a4d5c', 0.6), 'tiles')),
    plane(0.94, s.put('treadmill', 230, undefined, 1.04), <g key="rack">{s.k.box(640, 1220, 440, 24, 6, '#33313c')}{s.k.box(640, 1370, 440, 24, 6, '#33313c')}{s.k.s('M660 1460V1200M1060 1460V1200', '#33313c', 15)}</g>, [740, 900, 1030].map((x) => <React.Fragment key={x}>{s.put('dumbbell', x, 1222, 0.72, { shadow: false, colors: [s.col(2, '#ff5a5f')] })}{s.put('dumbbell', x - 40, 1372, 0.86, { shadow: false })}</React.Fragment>)),
  ] }) },
  stage: { indoor: true, time: 'night', lamp: '#fff0c0', draw: (s) => {
    const cur = s.calm(1, '#b3263c', 0.45);
    const sw = Math.sin(s.t * 0.9) * 40;
    return { planes: [
      plane(0.84, <rect key="b" x={-400} y={-300} width={1880} height={2000} fill={down(s.col(0, '#241a3a'), 0.3)} />, s.k.glow(540, 760, 760, s.col(2, '#7b5cff'), 0.4)),
      plane(0.92, Array.from({ length: 9 }, (_, i) => <React.Fragment key={i}>{[0, 1].map((side) => { const x = side ? 1130 - i * 32 : -50 + i * 32; return <path key={side} d={`M${x - 22} -200H${x + 22}Q${x + 26 + 5 * Math.sin(s.t + i)} 800 ${x + 20} ${GROUND + 20}H${x - 20}Q${x - 26} 800 ${x - 22} -200Z`} fill={s.k.lit(i % 2 ? cur : down(cur, 0.16))} />; })}</React.Fragment>), <path key="p" d={`M-300 -300H1380V170Q1240 300 1100 180Q960 300 820 180Q680 300 540 180Q400 300 260 180Q120 300 -20 180Q-160 300 -300 170Z`} fill={s.k.lit(cur)} />, <path key="pf" d="M-300 160Q-160 290 -20 172Q120 290 260 172Q400 290 540 172Q680 290 820 172Q960 290 1100 172Q1240 290 1380 160" stroke="#ffc93c" strokeWidth={13} fill="none" />, s.floor('#8a5a3b', 'boards')),
      plane(1, [-1, 1].map((d) => <polygon key={d} points={`${540 + d * 430},-100 ${540 + d * 380},-100 ${540 - d * 60 + sw * d},${GROUND + 180} ${540 + d * 250 + sw * d},${GROUND + 180}`} fill="#fff4cf" opacity={0.15} />), <ellipse key="e" cx={540} cy={GROUND + 150} rx={400} ry={70} fill="#fff4cf" opacity={0.3} />),
    ], near: [{ depth: 1.3, node: <>{Array.from({ length: 9 }, (_, i) => <g key={i}><circle cx={-20 + i * 140} cy={1930 + 18 * s.r(i)} r={62} fill="#100b1f" /><rect x={-90 + i * 140} y={1970} width={140} height={200} rx={50} fill="#100b1f" /></g>)}</> }] };
  } },
  // Any place nobody drew beforehand: `made` says what it is made of (Anywhere.tsx).
  somewhere: { indoor: false, draw: (s) => anywhere(s, {}) },
  studio: { indoor: true, draw: (s) => {
    const c = s.col(0, '#ff8f5a');
    return { planes: [plane(0.7, <rect key="a" x={-400} y={-300} width={1880} height={2600} fill={lit(c, s.light)} />, s.k.glow(540, 760, 980, up(c, 0.6), 0.6), <rect key="f" x={-400} y={GROUND + 10} width={1880} height={900} fill="#120a30" opacity={0.08} />, <ellipse key="s" cx={540} cy={GROUND + 150} rx={520} ry={80} fill="#120a30" opacity={0.08} />)] };
  } },
  room: { indoor: true, lamp: '#ffd9a0', draw: (s) => ({ planes: [plane(0.86, s.wall(s.col(0, '#e8d5b7'), pick(s, 2, ['plain', 'stripes', 'panels', 'dots', 'boards'])), s.floor(s.calm(3, '#a9774f', 0.6), pick(s, 3, ['boards', 'carpet', 'tiles'])))] }) },
  workshop: { indoor: true, lamp: '#ffcf8a', draw: (s) => ({ planes: [
    plane(0.86, s.wall(s.col(0, '#a9805a'), 'boards'), s.window([[640, 400, 340, 360]], { view: 'garden' }), s.floor('#8f8a84', 'tiles')),
    plane(0.93, <g key="peg">{s.k.box(70, 560, 480, 420, 8, '#d9b98f')}{([['hammer', 160, 830], ['spanner', 270, 830], ['drill', 420, 800], ['paintbrush', 200, 960], ['spanner', 330, 960], ['hammer', 460, 962]] as Array<[string, number, number]>).map(([n, x, y], i) => <React.Fragment key={i}>{s.put(n, x, y, n === 'drill' ? 0.72 : 0.62, { shadow: false })}</React.Fragment>)}</g>, s.put('desk', 420, undefined, 1.16), s.put('paint-bucket', 220, 1060, 0.8, { colors: [s.col(2, '#3f8fe8')] }), s.put('box', 560, 1060, 0.7), s.put('ladder', 960, undefined, 1.2)),
  ] }) },
  garage: { indoor: true, draw: (s) => {
    // The bench on one side, what never got unpacked on the other: which is which changes with the reel.
    const far = s.r(4) > 0.5;
    const at = (x: number) => (far ? 1080 - x : x);
    const wood = s.calm(3, '#b98a5a', 0.6);
    return { planes: [
      plane(0.86, s.wall(s.col(0, '#a7adbd'), 'brick'), <g key="d">{s.k.box(at(700) - 330, 560, 660, GROUND - 556, 6, down(s.col(0, '#a7adbd'), 0.1))}{[0, 1, 2, 3, 4].map((i) => <React.Fragment key={i}>{s.k.s(`M${at(700) - 326} ${700 + i * 146}H${at(700) + 326}`, down(s.col(0, '#a7adbd'), 0.24), 6)}</React.Fragment>)}</g>, s.floor('#7d8190', 'tiles')),
      plane(0.93,
        <g key="peg">{s.k.box(at(150) - 190, 640, 380, 340, 6, up(wood, 0.35))}{([['hammer', -130, 850], ['spanner', -50, 850], ['pliers', 30, 850], ['saw', -60, 960], ['spirit-level', 30, 720]] as Array<[string, number, number]>).map(([n, x, y], i) => <React.Fragment key={i}>{s.put(n, at(150) + x + 20, y, 0.6, { shadow: false })}</React.Fragment>)}</g>,
        s.put('counter', at(120), undefined, 0.95, { colors: [wood] }), s.put('toolbox', at(70), 1110, 0.62), s.put('ladder', at(1010), undefined, 1.15), s.put('box', at(960), 1500, 0.95), s.put('box', at(975), 1368, 0.72, { shadow: false })),
    ] };
  } },
  // ---- on the move ----
  bus: { indoor: true, draw: (s) => {
    const go = (s.t * 420 * s.speed) % 1880;
    return { planes: [
      plane(0.5, s.openSky('#a9dcff', 1300), <g key="g" transform={`translate(${-go} 0)`}>{s.skyline(1120, '#8f9fc4', 3)}<g transform="translate(1880 0)">{s.skyline(1120, '#8f9fc4', 3)}</g></g>),
      plane(0.92, <path key="w" d={`M-400 -300H1480V2200H-400ZM60 420V1000Q60 1030 90 1030H480Q510 1030 510 1000V420Q510 390 480 390H90Q60 390 60 420ZM570 420V1000Q570 1030 600 1030H990Q1020 1030 1020 1000V420Q1020 390 990 390H600Q570 390 570 420Z`} fillRule="evenodd" fill={s.k.lit(s.col(0, '#e6d3b0'))} />, s.k.s('M-400 260H1480', '#ffc93c', 21), [120, 330, 540, 750, 960].map((x, i) => <g key={x} transform={`rotate(${4 * Math.sin(s.t * 3 + i)} ${x} 260)`}>{s.k.s(`M${x} 260V340`, '#5b4636', 9)}{s.k.s(`M${x - 28} 392a28 28 0 1 0 56 0a28 28 0 1 0 -56 0`, '#fffdf6', 11)}</g>), s.floor('#5b6070', 'carpet'), [90, 560, 1010].map((x) => <g key={x}>{s.k.box(x - 150, 1060, 300, 260, 40, s.calm(2, '#3f6fd8', 0.3))}{s.k.box(x - 160, 1290, 320, 90, 30, up(s.calm(2, '#3f6fd8', 0.3), 0.12))}{s.k.box(x - 120, 1380, 30, 80, 6, '#5b6070')}{s.k.box(x + 90, 1380, 30, 80, 6, '#5b6070')}</g>)),
    ], near: [{ depth: 1.15, node: <>{s.k.box(910, -300, 44, 2500, 20, '#ffc93c')}</> }] };
  } },
  car: { indoor: true, draw: car('parked') },
  'moving-car': { indoor: true, draw: car('driving') },
  'car-open-door': { indoor: true, draw: car('open') },
  plane: { indoor: true, draw: (s) => ({ planes: [
    plane(0.4, s.openSky('#7cc6ff', 1500), [0, 1, 2, 3].map((i) => <ellipse key={i} cx={((s.t * -40 * s.speed + i * 520) % 2000 + 2000) % 2000 - 400} cy={860 + 80 * (i % 2)} rx={250} ry={60} fill="#fff" opacity={0.9} />)),
    plane(0.9, <path key="w" d="M-400 -300H1480V2200H-400ZM110 560V860A130 150 0 0 0 370 860V560A130 150 0 0 0 110 560ZM710 560V860A130 150 0 0 0 970 860V560A130 150 0 0 0 710 560Z" fillRule="evenodd" fill={s.k.lit(s.col(0, '#eef2f6'))} />, s.k.box(-400, 120, 1880, 150, 30, '#dfe4ea'), s.floor('#5b6070', 'carpet'), [120, 540, 960].map((x) => <g key={x}>{s.k.box(x - 150, 1030, 300, 330, 50, s.calm(2, '#3f6fd8', 0.3))}{s.k.box(x - 90, 1000, 180, 90, 36, '#fffdf6')}{s.k.box(x - 160, 1320, 320, 90, 30, up(s.calm(2, '#3f6fd8', 0.3), 0.12))}</g>)),
  ] }) },
  airport: { indoor: true, draw: (s) => ({ planes: [
    plane(0.5, s.openSky('#a9dcff', 1400), s.put('plane', 300 + s.t * 30 * s.speed, 1000 - s.t * 14, 1.05, { shadow: false, colors: ['#fffdf6', s.col(2, '#3f6fd8')] }), s.ground('#a9b0b8', 1220)),
    plane(0.9, [0, 1, 2, 3, 4].map((i) => <rect key={i} x={-60 + i * 300} y={-300} width={22} height={1800} fill="#5b6070" />), <rect key="h" x={-400} y={360} width={1880} height={22} fill="#5b6070" />, s.k.box(140, 180, 800, 150, 14, '#24222b'), s.k.words('DEPARTURES', 170, 190, 740, 130, { fill: '#ffc93c', max: 92 }), s.floor('#cfd6e0', 'tiles'), [130, 420, 760].map((x) => <g key={x}>{s.k.box(x - 120, 1200, 240, 150, 20, s.calm(1, '#3f4a63', 0.5))}{s.k.box(x - 126, 1340, 252, 40, 14, s.calm(1, '#3f4a63', 0.5))}{s.k.s(`M${x - 90} 1380V1460M${x + 90} 1380V1460`, '#8b92a5', 11)}</g>), s.put('suitcase', 960, 1500, 1, { colors: [s.col(2, '#3fa7a0')] })),
  ] }) },
  // ---- outdoors ----
  street: { indoor: false, draw: (s) => {
    const day = !s.night() && s.time !== 'dusk';
    return { planes: [
      plane(0.3, s.openSky(s.col(0, '#a9dcff'))),
      plane(0.55, s.skyline(1200, blend(s.col(1, '#8f9fc4'), day ? '#c9d6ea' : '#2a2f5c', 0.5), 3)),
      plane(0.86, s.put('shop', 190, GROUND - 4, 1.12, { on: day ? 0 : 1, colors: [s.calm(3, '#f3d9b8', 0.6), s.col(2, '#e8453f')], says: s.taken.has('lettering') ? ' ' : pick(s, 7, ['BAKERY', 'CORNER SHOP', 'FLOWERS', 'BOOKS', 'CAFE']), shadow: false }), s.put('shop', 960, GROUND - 4, 1.02, { on: day ? 0 : 1, colors: [s.calm(1, '#cfe0d3', 0.6), s.col(3, '#3f8f7a')], says: s.taken.has('lettering') ? ' ' : pick(s, 8, ['RECORDS', 'DELI', 'BARBER', 'TOYS', 'PIZZA']), shadow: false }), s.ground('#b9b2a8')),
      plane(0.94, s.put('street-light', 610, 1480, 1.06, { on: day ? 0 : 1 }), s.put('bin', 700, 1484, 0.72), <g key="road"><rect x={-400} y={1640} width={1880} height={700} fill={s.k.lit('#5b5f70')} /><rect x={-400} y={1628} width={1880} height={22} fill={s.k.lit('#d9d3c8')} />{[0, 1, 2, 3, 4, 5].map((i) => <rect key={i} x={-360 + i * 330} y={1800} width={180} height={18} fill="#fff" opacity={0.65} />)}</g>),
    ], near: [] };
  } },
  alley: { indoor: false, time: 'night', lamp: '#ffd98a', draw: (s) => ({ planes: [
    plane(0.4, s.openSky('#a9c6e0', 1500), s.skyline(1440, '#4a4f78', 6, 0.9)),
    plane(0.88, s.k.p('M-400 -300H330L250 1440H-400Z', s.col(0, '#8a5a52')), s.k.p('M1480 -300H770L850 1440H1480Z', s.calm(1, '#6b5a78', 0.4)), Array.from({ length: 22 }, (_, i) => <rect key={i} x={i % 2 ? -200 + s.r(i) * 380 : 880 + s.r(i) * 260} y={60 + i * 62} width={110} height={34} rx={4} fill="#fff" opacity={0.06} />), s.hang('window', 90, 820, 0.62, { on: 1 }), s.hang('window', 1000, 700, 0.62, { on: 1, seed: 3 }), s.ground('#5b5f70')),
    plane(0.95, s.put('street-light', 860, undefined, 1.02, { on: 1, flip: true }), s.put('bin', 170, undefined, 1.06), s.put('bin', 300, 1486, 0.95, { colors: ['#5f7f6a'] }), s.put('box', 60, 1500, 0.9)),
  ] }) },
  rooftop: { indoor: false, time: 'dusk', draw: (s) => ({ planes: [
    plane(0.3, s.openSky(s.col(0, '#a9dcff'), 1300)),
    plane(0.5, s.skyline(1290, blend(s.col(1, '#7f8fb8'), '#5a5f94', 0.5), 3, 0.9)),
    plane(0.7, s.skyline(1380, blend(s.col(1, '#5f6fa0'), '#3a3f6b', 0.6), 21, 0.6)),
    plane(0.92, s.k.box(-400, 1260, 1880, 190, 4, '#a98a78'), s.k.box(-400, 1236, 1880, 34, 6, '#cbb0a0'), s.floor('#8f8480', 'tiles'), s.put('plant', 90, 1480, 1), s.put('chair', 960, 1500, 0.95), <g key="lights">{Array.from({ length: 13 }, (_, i) => { const x = -80 + i * 104; const y = 560 + 70 * Math.sin((i / 12) * Math.PI * 2 + 1.2); return <g key={i}>{s.k.glow(x, y + 18, 62, '#ffd98a', 0.6)}<circle cx={x} cy={y + 16} r={12} fill="#fff1b8" /></g>; })}</g>),
  ] }) },
  park: { indoor: false, draw: (s) => {
    const g = s.land('#7cc26a');
    return { planes: [
      plane(0.25, s.openSky(s.col(0, '#a9dcff'), 1400), s.highSun() ? s.put('sun', 880, 520, 0.8, { shadow: false }) : null),
      plane(0.5, s.hills(1180, 170, blend(g, '#cfe8f2', 0.35), 4)),
      plane(0.72, s.hills(1330, 130, blend(g, '#ffffff', 0.12), 14), s.put('tree', 330, 1330, 0.62, { colors: [blend(s.calm(2, '#4fa65a', 0.7), g, 0.4)] }), s.put('tree', 700, 1310, 0.5, { colors: [blend(s.calm(2, '#4fa65a', 0.7), g, 0.4)], seed: 3 })),
      plane(0.94, s.ground(g, 1420), <path key="path" d="M260 2300C420 1800 640 1660 800 1420H920C800 1700 760 1840 760 2300Z" fill={s.k.lit('#e8d3a8')} />, s.put('tree', 60, 1500, 1.12, { colors: [s.calm(2, '#4fa65a', 0.7)] }), s.put('bench', 860, 1500, 0.94), s.put('bush', 1060, 1470, 0.86, { colors: ['#5cb85c', '#ff7aa8'] })),
    ], near: [near(s, 'grass', 120, 1960, 2.1), near(s, 'grass', 960, 1970, 2.3, { seed: 4 })] };
  } },
  garden: { indoor: false, draw: (s) => {
    const g = s.land('#86c96e');
    return { planes: [
      plane(0.25, s.openSky(s.col(0, '#a9dcff'), 1400)),
      plane(0.7, s.put('house', 270, 1400, 1.1, { shadow: false, colors: [s.calm(3, '#ffe0b0', 0.5), s.calm(2, '#c8453b', 0.5)] }), s.put('tree', 860, 1390, 0.94)),
      plane(0.92, s.put('fence', 160, 1450, 1.06, { shadow: false }), s.put('fence', 800, 1450, 1.06, { shadow: false }), s.ground(g, 1448), s.put('bush', 100, 1510, 1, { colors: ['#5cb85c', s.col(2, '#ff7aa8')] }), s.put('bush', 990, 1510, 1.06, { colors: ['#4fa65a', '#ffc93c'], seed: 4 }), [240, 330, 820].map((x, i) => <React.Fragment key={x}>{s.put('flower', x, 1520, 0.8, { colors: [[s.col(2, '#ff7aa8'), '#ffc93c', '#b46be0'][i]!], seed: i })}</React.Fragment>)),
    ], near: [near(s, 'flower', 90, 1990, 2.1, { colors: [s.col(2, '#ff7aa8')] }), near(s, 'grass', 980, 1970, 2.3)] };
  } },
  forest: { indoor: false, draw: (s) => ({ planes: [
    plane(0.25, s.openSky(s.col(0, '#cfe8d8'), 1500)),
    plane(0.45, [0, 1, 2, 3, 4, 5, 6].map((i) => <React.Fragment key={i}>{s.put('pine', -60 + i * 200, 1330, 1 + 0.4 * s.r(i), { shadow: false, colors: [s.time === 'night' ? '#2a4668' : '#8fbfa8', ''] })}</React.Fragment>)),
    plane(0.68, <rect key="under" x={-400} y={1290} width={1880} height={400} fill={s.k.lit(s.time === 'night' ? '#1b3a4a' : '#7fb08f')} />, [0, 1, 2, 3, 4].map((i) => <React.Fragment key={i}>{s.put(i % 2 ? 'pine' : 'tree', 20 + i * 270, 1400, 1.05 + 0.3 * s.r(i + 9), { shadow: false, colors: [s.time === 'night' ? '#1f4a55' : '#5f9f7a', ''] })}</React.Fragment>)),
    plane(0.93, s.ground(s.land('#6b8f55'), 1420), s.put('pine', 40, 1500, 1.5, { colors: ['#2f7a52', ''] }), s.put('pine', 1050, 1490, 1.6, { colors: ['#2a6f4a', ''] }), s.put('rocks', 850, 1510, 0.8), s.put('bush', 230, 1490, 0.7)),
  ], near: [near(s, 'bush', 60, 2010, 1.7, { colors: ['#23503a', ''] }), near(s, 'grass', 990, 1970, 2.4, { colors: ['#2f6b45'] })] }) },
  camp: { indoor: false, time: 'night', lamp: '#ffb066', draw: (s) => ({ planes: [
    plane(0.2, s.openSky(s.col(0, '#a9dcff'), 1500)),
    plane(0.45, s.hills(1200, 260, '#2a3568', 4)),
    plane(0.66, [0, 1, 2, 3, 4, 5].map((i) => <React.Fragment key={i}>{s.put('pine', -20 + i * 230, 1400, 1 + 0.35 * s.r(i), { shadow: false, colors: ['#1f4a55', ''] })}</React.Fragment>)),
    plane(0.94, s.ground('#4f6b55', 1420), s.put('tent', 270, 1490, 1, { on: 1, colors: [s.col(2, '#ff8f3f')] }), s.put('campfire', 820, 1530, 0.8)),
  ] }) },
  beach: { indoor: false, draw: (s) => ({ planes: [
    plane(0.2, s.openSky(s.col(0, '#8fd3ff'), 1000), s.highSun() ? s.put('sun', 760, 620, 0.9, { shadow: false }) : null),
    plane(0.4, <rect key="sea" x={-400} y={980} width={1880} height={520} fill={s.k.lit(s.land('#3fa9d8'))} />, [0, 1, 2, 3, 4].map((i) => <path key={i} d={`M${-420 + ((s.t * 26 * s.speed + i * 60) % 120)} ${1030 + i * 74}q30 -16 60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0t60 0`} stroke="#fff" strokeWidth={5 + i} fill="none" opacity={0.35} />), s.put('boat', 250, 1040, 0.4, { shadow: false })),
    plane(0.9, <path key="foam" d={`M-400 ${1400 + 16 * Math.sin(s.t * 1.1)}Q100 ${1350 + 20 * Math.sin(s.t * 1.1 + 1)} 560 ${1410 + 14 * Math.sin(s.t * 1.1 + 2)}T1480 ${1390 + 16 * Math.sin(s.t * 1.1)}V2300H-400Z`} fill="#fff" opacity={0.8} />, <path key="sand" d="M-400 1440Q100 1396 560 1450T1480 1430V2300H-400Z" fill={s.k.lit(s.calm(2, '#f6dba6', 0.75))} />, s.put('palm', 960, 1500, 1.16), <g key="u">{s.put('umbrella', 200, 1530, 1.1, { colors: [s.col(2, '#ff5a5f')] })}</g>, <ellipse key="t" cx={260} cy={1556} rx={170} ry={24} fill={s.k.lit(s.col(3, '#3fa7a0'))} />),
  ] }) },
  field: { indoor: false, draw: (s) => ({ planes: [
    plane(0.2, s.openSky(s.col(0, '#a9dcff'), 1400)),
    plane(0.5, s.hills(1200, 170, '#9fc98a', 6), s.put('house', 760, 1210, 0.42, { shadow: false, colors: ['#c8453b', '#8a3a30', '#fffdf6'] })),
    plane(0.9, s.ground(s.land('#e0c05a'), 1380), Array.from({ length: 26 }, (_, i) => <path key={i} d={`M${-380 + i * 74} 1400q${8 * Math.sin(s.t * 1.4 + i)} -40 ${10 * Math.sin(s.t * 1.4 + i)} -86`} stroke={s.k.lit('#d9a93a')} strokeWidth={11} strokeLinecap="round" fill="none" />), s.put('fence', 200, 1490, 0.94, { shadow: false, colors: ['#c98f55'] })),
  ], near: [near(s, 'grass', 100, 1970, 2.4, { colors: ['#c9992f'] }), near(s, 'grass', 980, 1980, 2.4, { colors: ['#c9992f'], seed: 3 })] }) },
  mountain: { indoor: false, draw: (s) => ({ planes: [
    plane(0.2, s.openSky(s.col(0, '#a9dcff'), 1500)),
    plane(0.4, s.put('mountain', 250, 1300, 1.3, { shadow: false, colors: ['#9fb0d3'] }), s.put('mountain', 900, 1300, 1.1, { shadow: false, colors: ['#8f9fc4'] })),
    plane(0.66, s.hills(1360, 180, '#7f9f8a', 9), [0, 1, 2, 3].map((i) => <React.Fragment key={i}>{s.put('pine', 60 + i * 320, 1400, 0.5, { shadow: false, colors: ['#4f7f6a', ''] })}</React.Fragment>)),
    plane(0.93, s.ground(s.land('#8fa86f'), 1420), s.put('rocks', 140, 1510, 1.2), s.put('rocks', 960, 1500, 0.9, { flip: true }), s.put('flag', 860, 1490, 0.96, { colors: [s.col(2, '#ff5a5f')] })),
  ] }) },
  snow: { indoor: false, draw: (s) => ({ planes: [
    plane(0.2, s.openSky(s.col(0, '#bcd9ee'), 1500)),
    plane(0.45, s.hills(1230, 220, '#dbe9f6', 4)),
    plane(0.66, [0, 1, 2, 3, 4].map((i) => <React.Fragment key={i}>{s.put('pine', 10 + i * 270, 1390, 0.86 + 0.4 * s.r(i), { shadow: false, colors: ['#5f8f8a', '#ffffff'] })}</React.Fragment>)),
    plane(0.93, s.ground('#f4f9ff', 1420), s.put('snowman', 900, 1510, 0.94, { colors: [s.col(2, '#e8343f')] }), s.put('pine', 70, 1500, 1.24, { colors: ['#3f7f6a', '#ffffff'] })),
  ], near: [{ depth: 1.4, node: <g data-ink>{Array.from({ length: 26 }, (_, i) => <circle key={i} cx={(s.r(i) * 1500 + 60 * Math.sin(s.t + i)) - 200} cy={((s.r(i + 50) * 2100 + s.t * (150 + 90 * s.r(i + 80))) % 2100) - 100} r={5 + 9 * s.r(i + 20)} fill="#fff" opacity={0.9} />)}</g> }] }) },
  playground: { indoor: false, draw: (s) => ({ planes: [
    plane(0.25, s.openSky(s.col(0, '#a9dcff'), 1400)),
    plane(0.6, s.hills(1300, 120, '#9fd08a', 4), s.put('tree', 160, 1330, 0.6), s.put('tree', 960, 1330, 0.66, { seed: 4 })),
    plane(0.92, s.ground(s.land('#8fce7a'), 1410), <g key="slide">{s.k.s('M820 1470V1000M960 1470V1000', '#5b6070', 17)}{[0, 1, 2, 3, 4].map((i) => <React.Fragment key={i}>{s.k.s(`M820 ${1090 + i * 86}H960`, '#5b6070', 11)}</React.Fragment>)}{s.k.p('M800 1000C700 1100 640 1380 480 1430V1470C680 1450 760 1180 860 1040Z', s.col(2, '#ff5a5f'))}{s.k.box(796, 980, 184, 30, 8, '#ffc93c')}</g>, <g key="swing">{s.k.s('M60 1470L130 860M280 1470L210 860M110 860H230', '#3f8fe8', 19)}<g transform={`rotate(${9 * Math.sin(s.t * 1.8)} 170 866)`}>{s.k.s('M140 866V1290M200 866V1290', '#8b92a5', 7)}{s.k.box(120, 1286, 100, 22, 8, '#ffc93c')}</g></g>),
  ] }) },
  farm: { indoor: false, draw: (s) => ({ planes: [
    plane(0.2, s.openSky(s.col(0, '#a9dcff'), 1400)),
    plane(0.55, s.hills(1240, 150, '#a7d38a', 7)),
    plane(0.8, <g key="barn">{s.k.p('M560 1420V960L640 800L800 720L960 800L1040 960V1420Z', '#c8453b')}{s.k.p('M700 1420V1110H900V1420Z', '#fffdf6')}{s.k.p('M714 1420V1124H886V1420Z', '#8f3029')}{s.k.s('M714 1124L886 1420M886 1124L714 1420', '#fffdf6', 13)}{s.k.box(750, 870, 100, 100, 6, '#fffdf6')}</g>),
    plane(0.93, s.ground(s.land('#8fc46a'), 1410), s.put('fence', 230, 1480, 1, { shadow: false }), s.put('bush', 1010, 1500, 0.8)),
  ] }) },
  market: { indoor: false, draw: (s) => ({ planes: [
    plane(0.3, s.openSky(s.col(0, '#a9dcff'), 1400)),
    plane(0.6, s.skyline(1330, '#d9b99a', 5, 0.7)),
    plane(0.92, s.ground('#c9b79f'), s.put('market-stall', 130, 1480, 1.02, { colors: [s.col(2, '#3fa7a0')], says: 'fresh today' }), s.put('market-stall', 960, 1480, 1.02, { colors: [s.col(1, '#e8453f')], says: '3 for £1', seed: 3 }), <g key="b">{Array.from({ length: 12 }, (_, i) => <path key={i} d={`M${-60 + i * 104} ${470 + 40 * Math.sin(i * 0.6)}h72l-36 70z`} fill={[s.col(2, '#ff5a5f'), '#ffc93c', '#3f8fe8', '#5cb85c'][i % 4]} />)}</g>),
  ] }) },
  outdoors: { indoor: false, draw: (s) => ({ planes: [plane(0.25, s.openSky(s.col(0, '#a9dcff'), 1400)), plane(0.55, s.hills(1240, 150, blend(s.land('#8fce7a'), '#ffffff', 0.25), 4)), plane(0.93, s.ground(s.land('#8fce7a'), 1410))] }) },
  underwater: { indoor: false, draw: (s) => ({ planes: [
    plane(0.3, <rect key="w" x={-400} y={-300} width={1880} height={2600} fill={s.k.lit(s.land('#2b93c4'))} />, <path key="deep" d="M-400 900Q540 760 1480 900V2300H-400Z" fill={s.k.lit(s.land('#1d6f9c'))} opacity={0.55} />, [0, 1, 2].map((i) => <path key={i} d={`M${120 + i * 330 + 40 * Math.sin(s.t * 0.5 + i)} -300L${-160 + i * 380} 1700H${120 + i * 380}L${300 + i * 330 + 40 * Math.sin(s.t * 0.5 + i)} -300Z`} fill="#dff6ff" opacity={0.13} />), s.hills(1500, 260, s.land('#175c84'), 5)),
    plane(0.55, s.put('seaweed', 300, 1430, 1.5, { shadow: false, colors: ['#2a7f78'] }), s.put('coral', 830, 1430, 1.1, { shadow: false, colors: ['#8a5fb0'] })),
    plane(0.93, s.ground(s.land('#e8cf9a'), 1450), s.put('seaweed', 110, 1500, 1.25, { shadow: false }), s.put('coral', 960, 1500, 1.15, { shadow: false, colors: [s.col(2, '#ff7f7a')] }), s.put('seaweed', 800, 1496, 0.8, { shadow: false, seed: 4, colors: ['#5fbf7a'] }), s.put('rocks', 690, 1506, 0.8)),
  ], near: [{ depth: 1.2, node: <>{Array.from({ length: 14 }, (_, i) => <circle key={i} cx={s.r(i) * 1080 + 16 * Math.sin(s.t * 2 + i)} cy={2000 - ((s.t * (120 + 120 * s.r(i + 9)) + s.r(i + 30) * 2000) % 2100)} r={8 + 16 * s.r(i + 3)} fill="#eaffff" opacity={0.4} stroke="#fff" strokeWidth={3} />)}</> }] }) },
  space: { indoor: false, time: 'night', draw: (s) => ({ planes: [
    plane(0.15, <rect key="b" x={-400} y={-300} width={1880} height={2600} fill={s.k.lit(down(s.col(0, '#1a1440'), 0.1))} />, s.k.glow(260, 560, 620, s.col(2, '#7b5cff'), 0.35), Array.from({ length: 80 }, (_, i) => <circle key={i} cx={-200 + s.r(i) * 1500} cy={-100 + s.r(i + 99) * 1600} r={1.6 + 3 * s.r(i + 200)} fill="#fff" opacity={0.4 + 0.5 * Math.abs(Math.sin(s.t + i))} />)),
    plane(0.35, <g key="pl">{s.k.e(800, 620, 150, 150, s.col(1, '#ff9d6b'))}{s.k.dk('M800 470A150 150 0 0 1 800 770A220 220 0 0 0 800 470Z', 0.25)}<ellipse cx={800} cy={620} rx={250} ry={48} fill="none" stroke={s.k.lit('#ffe0a8')} strokeWidth={17} transform="rotate(-16 800 620)" strokeDasharray="560 260" strokeDashoffset={-420} /></g>),
    plane(0.93, <path key="g" d="M-400 1470Q540 1360 1480 1470V2300H-400Z" fill={s.k.lit('#b9b2c9')} />, [[160, 1560, 74], [820, 1520, 54], [500, 1720, 100], [980, 1740, 74]].map(([x, y, r], i) => <g key={i}><ellipse cx={x} cy={y} rx={r} ry={r! * 0.26} fill="#1c1440" opacity={0.24} /><ellipse cx={x} cy={y! + 6} rx={r! * 0.86} ry={r! * 0.18} fill="#fff" opacity={0.16} /></g>), s.put('rocket', 910, 1500, 1.06, { colors: ['#fffdf6', s.col(2, '#ff5a5f')] })),
  ] }) },
  club: { indoor: true, time: 'night', lamp: '#ff7ad9', draw: (s) => ({ planes: [
    plane(0.84, s.wall(down(s.col(0, '#2a1a4a'), 0.2), 'brick'), [0, 1, 2, 3].map((i) => <path key={i} d={`M${180 + i * 240} -200L${180 + i * 240 + 320 * Math.sin(s.t * 1.3 + i)} 1500h170L${200 + i * 240} -200Z`} fill={[s.col(2, '#ff4fa3'), '#4fd6ff', '#ffe15c', '#9d6bff'][i]} opacity={0.2} />), s.floor('#33264f', 'tiles')),
    plane(0.94, <g key="ball">{s.k.s('M540 -300V240', '#8b92a5', 6)}{s.k.e(540, 330, 92, 92, '#c9d3ea')}{Array.from({ length: 24 }, (_, i) => <rect key={i} x={466 + (i % 6) * 26} y={268 + Math.floor(i / 6) * 34} width={20} height={26} rx={3} fill={['#fff', '#ff9de0', '#9de8ff', '#ffe99d'][(i + Math.floor(s.t * 5)) % 4]} opacity={0.75} />)}</g>, s.put('counter', 120, undefined, 0.9, { colors: ['#4a2f7a', '#ff9de0'] }), s.put('wine-bottle', 60, 1158, 0.8), s.put('wine-glass', 170, 1158, 0.8), <g key="deck">{s.k.box(760, 1180, 380, 290, 14, '#24183f')}{s.k.e(860, 1176, 76, 17, '#15161f')}{s.k.e(1030, 1176, 76, 17, '#15161f')}</g>),
  ] }) },
};

/** Other words for the same places. */
export const PLACE_ALSO: Record<string, string> = {
  'coffee-house': 'cafe', 'coffee-shop': 'cafe', 'tea-room': 'cafe', 'call-centre': 'office', penthouse: 'living-room',
  lounge: 'living-room', livingroom: 'living-room', sofa: 'living-room', home: 'living-room', house: 'living-room', flat: 'living-room', apartment: 'living-room', toilet: 'bathroom', shower: 'bathroom', corridor: 'hallway', hall: 'hallway', stairs: 'hallway', porch: 'doorstep', 'front-door': 'doorstep', doorway: 'hallway', store: 'shop', boutique: 'shop', grocery: 'supermarket', school: 'classroom', lecture: 'classroom', clinic: 'hospital', doctor: 'hospital', ward: 'hospital', theatre: 'stage', theater: 'stage', comedy: 'stage', nightclub: 'club', disco: 'club', party: 'living-room', diner: 'restaurant', meeting: 'boardroom', desk: 'office', studio: 'studio', backdrop: 'studio', plain: 'studio', train: 'bus', tube: 'bus', metro: 'bus', taxi: 'moving-car', driving: 'moving-car', 'parked-car': 'car', city: 'street', town: 'street', road: 'street', pavement: 'street', roof: 'rooftop', balcony: 'rooftop', woods: 'forest', campsite: 'camp', camping: 'camp', seaside: 'beach', island: 'beach', countryside: 'field', meadow: 'field', hills: 'mountain', summit: 'mountain', winter: 'snow', 'ocean-floor': 'underwater', seabed: 'underwater', 'under-the-sea': 'underwater', 'bottom-of-the-sea': 'underwater', 'bottom-of-the-ocean': 'underwater', 'deep-sea': 'underwater', reef: 'underwater', 'coral-reef': 'underwater', 'sea-floor': 'underwater', moon: 'space', planet: 'space', yard: 'garden', backyard: 'garden', shed: 'workshop',
};

export const PLACE_NAMES = Object.keys(PLACES);
export const placeFor = (name: string | undefined): string | undefined => {
  if (!name) return undefined;
  const key = name.trim().toLowerCase().replace(/[\s_]+/g, '-');
  return PLACES[key] ? key : PLACE_ALSO[key];
};

/** Under a roof, where rain and snow are only seen through a window. */
export const roofed = (world: string | undefined, made?: MadePlace): boolean => Boolean(placeFor(world) === 'somewhere' ? made?.indoor : PLACES[placeFor(world) ?? '']?.indoor);

/** The light a place throws on people standing in it. */
export function lightIn(name: string, time: string | undefined, made?: MadePlace): Light {
  const p = name === 'somewhere' && made ? { indoor: !!made.indoor, time: undefined, lamp: made.lamp } : PLACES[name];
  const hour = time ?? p?.time;
  // Out there the sun is hard and clean: suits stay white, skin stays skin.
  if (name === 'space') return { from: -1, ambient: '#3a3f86', amount: 0.09, rim: '#cfe0ff' };
  if (hour === 'night') return p?.indoor ? { from: -1, ambient: '#3a2f6b', amount: 0.13, rim: p.lamp ?? '#ffd9a0' } : { from: -1, ambient: '#2a3278', amount: 0.24, rim: p?.lamp ?? '#a9c0ff' };
  if (hour === 'dusk') return { from: 1, ambient: '#ff8a5c', amount: 0.12, rim: '#ffd0a0' };
  if (hour === 'dawn') return { from: -1, ambient: '#ffc39a', amount: 0.1, rim: '#fff0d8' };
  return DAYLIGHT;
}

const hash = (s: string) => {
  let h = 7;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h % 9973;
};

/** How far a medium boils a place down to the reel's few inks. The people keep all their colours, so they stand out. */
const PRINTED: Record<string, number> = { riso: 0.86, hatch: 0.75, chalk: 0.62, halftone: 0.55, paper: 0.36, watercolour: 0.32, gradient: 0.3 };

export function drawPlace(name: string, o: { t: number; colors: string[]; palette?: string[]; lead?: string; time?: string; style: VisualStyle; keep?: number[][]; seed: string; speed?: number; lamps?: number; decor?: Background['decor']; taken?: ReadonlySet<string>; mine?: number[][]; mirrored?: boolean; outside?: 'rain' | 'snow'; made?: MadePlace; bare?: boolean }): DrawnPlace {
  const made = name === 'somewhere' ? o.made ?? {} : undefined;
  const p: Place = made ? { indoor: !!made.indoor, lamp: made.lamp, draw: (s) => anywhere(s, made) } : PLACES[name] ?? PLACES.room!;
  const time = o.time && o.time !== 'day' ? o.time : o.time === 'day' ? undefined : p.time;
  const hour = lightIn(name, o.time ?? p.time, made);
  const light: Light = { ...hour, grade: { ramp: inks(o.style.palette ?? o.palette ?? o.colors, o.lead), k: PRINTED[o.style.fill ?? ''] ?? 0.26 } };
  const set = new Shell(o.t, o.colors, time, light, inkOf(o.style), o.keep, hash(o.seed + name), o.speed ?? 1, o.lamps ?? 1, o.taken, o.mine, o.mirrored, o.outside);
  const out = p.draw(set);
  const shade: Light = { ...light, ambient: light.ambient && light.amount ? blend('#1b1238', light.ambient, 0.3) : '#1b1238', amount: Math.max(0.3, (light.amount ?? 0) + 0.14), rim: undefined };
  const inFront = out.near?.length || o.bare ? out.near ?? [] : closeBy(made ? alsoClose(made) : CLOSE_BY[name], new Shell(o.t, o.colors, time, shade, inkOf(o.style), undefined, hash(o.seed + name), o.speed ?? 1, o.lamps ?? 1, o.taken, o.mine, o.mirrored, o.outside));
  const own = (o.decor ?? []).map((d, i): Plane => ({
    depth: d.depth ?? 0.96,
    node: <React.Fragment key={i}>{set.put(d.thing, d.x, d.y ?? GROUND + 30, d.size ?? 1, { colors: d.colors, says: d.says, on: d.on === false ? 0 : d.on ? 1 : thingFor(d.thing)?.lit ? 1 : 0, flip: d.flip, seed: i })}</React.Fragment>,
  }));
  const back = own.filter((d) => d.depth <= 1).sort((a, b) => a.depth - b.depth);
  return { planes: [...out.planes, ...back], near: [...own.filter((d) => d.depth > 1), ...inFront], light: hour };
}
