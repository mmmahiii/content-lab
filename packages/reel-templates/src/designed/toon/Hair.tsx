/** Hair, hats and beards, drawn in the head's own space (centre 0,0, about 160 x 172). */
import React from 'react';
import { mix, shade, tintUp } from './rig';

export interface HairLook {
  style: string;
  color: string;
  /** -1..1: which way the head is turned (near side shows more). */
  yaw: number;
  /** px the loose ends trail behind the head's movement. */
  sway: number;
  line: string;
  lw: number;
}

export const HAIR = [
  'short', 'long', 'bun', 'curly', 'bald', 'cap', 'ponytail', 'buzz', 'afro', 'bob',
  'quiff', 'messy', 'wavy', 'braids', 'pixie', 'mohawk', 'beanie', 'hijab', 'side-part', 'locs',
];

const CAP = 'M-81 0 C-94 -72 -60 -113 0 -113 C60 -113 94 -72 81 0';

/** Hair behind the head. */
export function hairBack({ style, color, yaw, sway, line, lw }: HairLook): React.ReactNode {
  const dark = shade(color, 0.22);
  const p = { fill: dark, stroke: line, strokeWidth: lw, strokeLinejoin: 'round' as const };
  const k = -yaw * 9;
  switch (style) {
    case 'long':
      return <path d={`M-90 -20 C-104 -116 104 -116 90 -20 C96 40 ${106 + sway * 0.6} 90 ${92 + sway} 168 C${50 + sway} 190 ${-46 + sway} 190 ${-90 + sway} 168 C${-108 + sway * 0.6} 90 -96 40 -90 -20Z`} transform={`translate(${k} 0)`} {...p} />;
    case 'wavy':
      return <path d={`M-92 -20 C-106 -118 106 -118 92 -20 C118 10 ${92 + sway * 0.4} 44 ${112 + sway * 0.7} 78 C${126 + sway} 112 ${92 + sway} 138 ${70 + sway} 124 C40 150 -34 150 ${-66 + sway} 126 C${-96 + sway} 142 ${-124 + sway} 112 ${-110 + sway * 0.7} 78 C${-92 + sway * 0.4} 44 -118 10 -92 -20Z`} transform={`translate(${k} 0)`} {...p} />;
    case 'bob':
      return <path d={`M-94 -20 C-106 -116 106 -116 94 -20 C102 20 ${102 + sway * 0.5} 44 ${94 + sway * 0.6} 74 C66 92 -66 92 ${-94 + sway * 0.6} 74 C${-102 + sway * 0.5} 44 -102 20 -94 -20Z`} transform={`translate(${k} 0)`} {...p} />;
    case 'afro':
      return (
        <g transform={`translate(${k} -34)`}>
          <path d={bumps(128, 118, 15, 13)} {...p} />
        </g>
      );
    case 'curly':
      return <path d={bumps(98, 100, 13, 14)} transform={`translate(${k} -22)`} {...p} />;
    case 'bun':
      return (
        <g transform={`translate(${-yaw * 26 + sway * 0.25} -128)`}>
          <circle r={36} {...p} fill={color} />
          <path d="M-22 -8 Q0 -26 22 -8 M-18 10 Q2 -4 24 10" stroke={dark} strokeWidth={5} fill="none" strokeLinecap="round" />
        </g>
      );
    case 'ponytail': {
      const x = -yaw * 70;
      const d = yaw >= 0 ? -1 : 1;
      return <path d={`M${x} -92 C${x + d * 60} -112 ${x + d * 92 + sway * 0.6} -60 ${x + d * 78 + sway} 20 C${x + d * 74 + sway * 1.2} 60 ${x + d * 54 + sway * 1.3} 92 ${x + d * 40 + sway * 1.4} 104 C${x + d * 46 + sway} 50 ${x + d * 40 + sway * 0.5} -30 ${x} -52Z`} {...p} fill={color} />;
    }
    case 'braids':
      return (
        <g>
          {[-1, 1].map((sd) => (
            <g key={sd}>
              {[0, 1, 2, 3, 4].map((i) => (
                <ellipse key={i} cx={sd * (80 - i * 2) + (sway * i) / 4 + k} cy={34 + i * 30} rx={20 - i * 1.6} ry={19} {...p} fill={i % 2 ? dark : color} transform={`rotate(${sd * 14} ${sd * 80} ${34 + i * 30})`} />
              ))}
            </g>
          ))}
        </g>
      );
    case 'locs':
      return (
        <g transform={`translate(${k} 0)`} stroke={dark} strokeWidth={17} strokeLinecap="round" fill="none">
          {[-84, -66, -46, -22, 6, 32, 54, 72, 88].map((x, i) => <path key={i} d={`M${x * 0.9} -40 Q${x * 1.14} 30 ${x * 1.05 + sway * (0.6 + (i % 3) * 0.25)} ${86 + (i % 3) * 16}`} />)}
        </g>
      );
    case 'hijab':
      return <path d={`M-98 -10 C-106 -124 106 -124 98 -10 C102 50 96 96 118 150 C70 186 -70 186 -118 150 C-96 96 -102 50 -98 -10Z`} transform={`translate(${k * 0.4} 0)`} {...p} />;
    default:
      return null;
  }
}

function bumps(rx: number, ry: number, n: number, size: number): string {
  let d = '';
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * Math.PI * 2 - Math.PI / 2;
    const x = Math.cos(a) * rx;
    const y = Math.sin(a) * ry;
    if (!i) d += `M${x.toFixed(1)} ${y.toFixed(1)}`;
    else {
      const b = ((i - 0.5) / n) * Math.PI * 2 - Math.PI / 2;
      d += `Q${(Math.cos(b) * (rx + size * 2)).toFixed(1)} ${(Math.sin(b) * (ry + size * 2)).toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}`;
    }
  }
  return `${d}Z`;
}

/** Hair over the head: hairline, fringe, hats. */
export function hairFront({ style, color, yaw, sway, line, lw }: HairLook): React.ReactNode {
  const hi = tintUp(color, 0.26);
  const p = { fill: color, stroke: line, strokeWidth: lw, strokeLinejoin: 'round' as const };
  const y = yaw * 16; // the parting follows the face round
  const shine = (d: string, w = 9) => <path d={d} stroke={hi} strokeWidth={w} strokeLinecap="round" fill="none" opacity={0.55} />;
  switch (style) {
    case 'bald':
      return shine('M-34 -72 Q-10 -84 14 -80', 7);
    case 'buzz':
      return <path d={`${CAP} C78 -34 ${64 + y} -58 ${20 + y} -60 C${-24 + y} -62 -66 -50 -81 0Z`} fill={color} opacity={0.82} />;
    case 'long':
    case 'wavy':
      return (
        <g>
          <path d={`M${8 + y} -104 C${-20 + y} -78 -58 -56 -70 ${30 + sway * 0.3} C-84 26 -100 -14 -88 -50 C-76 -100 -30 -120 ${8 + y} -104Z`} {...p} />
          <path d={`M${2 + y} -106 C${34 + y} -80 62 -54 72 ${28 + sway * 0.3} C88 22 100 -16 88 -52 C74 -102 34 -120 ${2 + y} -106Z`} {...p} />
          {shine(`M-66 -52 Q-50 -84 -20 -94`)}
          {shine(`M38 -90 Q60 -76 68 -52`, 7)}
        </g>
      );
    case 'bob':
      return (
        <g>
          <path d={`M-84 34 C-98 -20 -98 -114 0 -114 C98 -114 98 -20 84 34 C80 6 78 -14 70 -28 C${40 + y} -40 ${-30 + y} -40 -66 -26 C-76 -10 -80 8 -84 34Z`} {...p} />
          {shine('M-56 -66 Q-20 -98 36 -88', 10)}
        </g>
      );
    case 'bun':
    case 'ponytail':
      return (
        <g>
          <path d={`${CAP} C74 -34 ${52 + y} -66 ${4 + y} -70 C${-46 + y} -68 -72 -36 -81 0Z`} {...p} />
          {shine('M-54 -72 Q-24 -98 24 -94')}
          <path d={`M${30 + y} -96 Q58 -70 70 -36 M${-20 + y} -98 Q-56 -76 -70 -38`} stroke={shade(color, 0.16)} strokeWidth={4} fill="none" strokeLinecap="round" />
        </g>
      );
    case 'braids':
      return (
        <g>
          <path d={`${CAP} C76 -30 ${46 + y} -58 ${4 + y} -92 C${-40 + y} -58 -74 -32 -81 0Z`} {...p} />
          <path d={`M${4 + y} -112 V-92`} stroke={shade(color, 0.3)} strokeWidth={4} />
          {shine('M-60 -58 Q-44 -86 -18 -96', 7)}
        </g>
      );
    case 'afro':
      return (
        <g>
          <path d={`M-84 -8 C-86 -40 -70 -60 -58 -62 Q-40 -78 -22 -70 Q-4 -84 14 -72 Q36 -82 50 -64 Q74 -58 84 -8 C100 -70 60 -120 0 -120 C-60 -120 -100 -70 -84 -8Z`} fill={color} transform={`translate(${y * 0.4} 0)`} />
          {[[-70, -100], [-30, -132], [22, -134], [66, -104]].map(([x, yy], i) => <path key={i} d={`M${x! - 14} ${yy! + 6} q14 -16 28 0`} stroke={hi} strokeWidth={7} strokeLinecap="round" fill="none" opacity={0.4} />)}
        </g>
      );
    case 'curly':
      return (
        <g>
          <path d={`M-84 -6 C-104 -30 -92 -62 -76 -66 C-84 -96 -50 -112 -36 -102 C-22 -126 16 -124 26 -106 C48 -120 82 -98 76 -70 C98 -58 100 -26 84 -6 C80 -20 ${72 + y * 0.4} -30 ${58 + y * 0.4} -30 C${52 + y} -52 ${26 + y} -54 ${18 + y} -42 C${4 + y} -58 ${-24 + y} -56 ${-28 + y} -40 C${-46 + y} -52 -70 -38 -66 -26 C-76 -26 -82 -16 -84 -6Z`} {...p} />
          {[[-58, -66], [-18, -90], [30, -88], [62, -58]].map(([x, yy], i) => <path key={i} d={`M${x! - 12} ${yy! + 8} q4 -20 22 -14`} stroke={hi} strokeWidth={7} strokeLinecap="round" fill="none" opacity={0.5} />)}
        </g>
      );
    case 'quiff':
      return (
        <g>
          <path d={`M-81 6 C-96 -64 -72 -104 -40 -104 C-30 -138 34 -156 78 -118 C104 -92 92 -40 81 4 C78 -24 72 -40 ${58 + y} -48 C${20 + y} -44 ${-20 + y} -52 -52 -64 C-60 -44 -76 -26 -81 6Z`} {...p} />
          <path d="M-28 -96 C-8 -122 36 -130 66 -106" stroke={shade(color, 0.18)} strokeWidth={5} fill="none" strokeLinecap="round" />
          {shine('M-14 -118 Q22 -138 56 -124', 8)}
        </g>
      );
    case 'messy':
      return (
        <g>
          <path d={`M-82 4 L-100 -34 L-84 -40 L-104 -78 L-72 -76 L-76 -112 L-42 -98 L-28 -132 L4 -106 L34 -130 L46 -100 L80 -108 L76 -74 L104 -70 L88 -38 L98 -26 L82 4 C78 -20 ${70 + y * 0.3} -34 ${60 + y * 0.4} -34 L${42 + y} -56 L${30 + y} -32 L${8 + y} -58 L${-8 + y} -30 L${-30 + y} -56 L${-42 + y} -28 L-60 -46 C-72 -30 -80 -16 -82 4Z`} {...p} />
          {shine('M-56 -74 L-34 -92 M8 -92 L30 -104', 7)}
        </g>
      );
    case 'pixie':
      return (
        <g>
          <path d={`M-82 14 C-100 -64 -66 -114 0 -114 C66 -114 96 -70 82 0 C78 -26 72 -44 ${54 + y} -58 C${40 + y} -30 ${-10 + y} -14 -58 -20 C-72 -12 -76 0 -82 14Z`} {...p} />
          {shine('M-48 -78 Q-14 -100 30 -92')}
          <path d={`M${40 + y} -62 C${20 + y} -40 -20 -30 -52 -32`} stroke={shade(color, 0.16)} strokeWidth={4} fill="none" strokeLinecap="round" />
        </g>
      );
    case 'side-part':
      return (
        <g>
          <path d={`M-81 4 C-96 -66 -64 -112 -12 -114 C62 -122 98 -76 81 2 C78 -22 74 -34 66 -44 C${44 + y} -42 ${0 + y} -54 ${-34 + y} -88 C-46 -60 -74 -36 -81 4Z`} {...p} />
          {shine('M-6 -100 Q36 -104 60 -80')}
          <path d={`M${-34 + y} -88 Q-28 -100 -20 -110`} stroke={shade(color, 0.3)} strokeWidth={4} fill="none" strokeLinecap="round" />
        </g>
      );
    case 'mohawk':
      return (
        <g>
          <path d={`${CAP} C78 -34 60 -62 20 -66 C-24 -68 -66 -50 -81 0Z`} fill={color} opacity={0.4} />
          <path d={`M${-34 + y} -78 C-44 -120 -26 -164 6 -170 C44 -160 50 -118 ${36 + y} -76 Q0 -64 ${-34 + y} -78Z`} {...p} />
          {shine(`M-10 -104 Q-10 -136 8 -150`)}
        </g>
      );
    case 'locs':
      return (
        <g>
          <path d={`${CAP} C76 -30 ${50 + y} -54 ${6 + y} -58 C${-40 + y} -56 -72 -32 -81 0Z`} {...p} />
          {[-52, -28, -2, 24, 50].map((x) => <path key={x} d={`M${x * 0.7} -108 Q${x + y * 0.5} -84 ${x * 1.2 + y} -56`} stroke={shade(color, 0.2)} strokeWidth={4} fill="none" strokeLinecap="round" />)}
          {shine('M-50 -80 Q-30 -96 -8 -100', 6)}
        </g>
      );
    case 'cap': {
      const d = yaw >= 0 ? 1 : -1;
      return (
        <g>
          <path d={`M-81 14 C-80 -4 -76 -20 -74 -30 L-60 -30 L-66 10Z M81 14 C80 -4 76 -20 74 -30 L60 -30 L66 10Z`} fill={mix('#2b1d14', color, 0.15)} />
          <path d="M-86 -28 C-94 -98 -46 -124 0 -124 C46 -124 94 -98 86 -28 Q0 -46 -86 -28Z" {...p} />
          <path d={`M${d * -20} -42 C${d * 40} -52 ${d * 118} -40 ${d * 136} -22 C${d * 96} -14 ${d * 30} -20 ${d * -20} -26Z`} {...p} fill={shade(color, 0.16)} />
          <circle cx={0} cy={-124} r={7} fill={shade(color, 0.2)} />
          {shine('M-60 -76 Q-40 -108 0 -110', 8)}
        </g>
      );
    }
    case 'beanie':
      return (
        <g>
          <path d="M-84 -30 C-92 -104 -44 -134 0 -134 C44 -134 92 -104 84 -30Z" {...p} />
          <rect x={-92} y={-58} width={184} height={38} rx={16} {...p} fill={shade(color, 0.14)} />
          {[-66, -40, -14, 12, 38, 64].map((x) => <path key={x} d={`M${x} -52 V-28`} stroke={shade(color, 0.28)} strokeWidth={5} strokeLinecap="round" />)}
          <circle cx={0} cy={-140} r={20} {...p} fill={hi} />
        </g>
      );
    case 'hijab':
      return (
        <g>
          <path fillRule="evenodd" d={`M-96 0 C-104 -122 104 -122 96 0 C96 56 72 108 0 118 C-72 108 -96 56 -96 0Z M${-66 + y * 0.6} 4 C${-66 + y * 0.6} 52 ${-34 + y * 0.6} 80 ${2 + y * 0.6} 80 C${38 + y * 0.6} 80 ${68 + y * 0.6} 52 ${68 + y * 0.6} 4 C${68 + y * 0.6} -44 ${40 + y * 0.6} -64 ${2 + y * 0.6} -64 C${-38 + y * 0.6} -64 ${-66 + y * 0.6} -44 ${-66 + y * 0.6} 4Z`} {...p} />
          <path d="M-70 78 Q0 128 86 86 M-54 100 Q10 140 80 108" stroke={shade(color, 0.2)} strokeWidth={5} fill="none" strokeLinecap="round" />
          {shine('M-70 -52 Q-44 -92 0 -98')}
        </g>
      );
    case 'short':
    default:
      return (
        <g>
          <path d={`M-82 8 C-98 -66 -62 -116 2 -116 C64 -116 98 -72 82 6 C80 -16 74 -34 ${64 + y * 0.4} -46 C${34 + y} -34 ${-8 + y} -42 ${-32 + y} -62 C-46 -40 -68 -32 -72 -12 C-76 -4 -80 0 -82 8Z`} {...p} />
          {shine('M-50 -76 Q-16 -102 34 -92')}
        </g>
      );
  }
}

/** What grows on a chin. The cheeks and the mouth stay clear of it, or a beard reads as a mask. */
export function beardShape(kind: string | undefined, color: string, yaw: number, pitch = 0, line = color, lw = 0): React.ReactNode {
  const x = yaw * 30;
  const y = pitch * 22;
  switch (kind) {
    case 'stubble':
      return <path d={`M-76 14 C-66 90 -34 90 4 90 C44 90 70 86 78 14 C66 34 ${40 + x} ${30 + y} ${x} ${30 + y} C${-40 + x} ${30 + y} -64 34 -76 14Z`} fill={color} opacity={0.2} />;
    case 'beard':
      return (
        <path
          fillRule="evenodd"
          d={`M-80 -6 C-84 44 -66 ${108 + y * 0.4} ${4 + x * 0.4} ${110 + y * 0.4} C${68 + x * 0.2} ${108 + y * 0.4} 84 44 80 -6 C75 6 73 22 ${66 + x * 0.12} ${40 + y * 0.6} C${58 + x * 0.4} ${52 + y} ${48 + x * 0.8} ${46 + y} ${40 + x} ${37 + y} C${28 + x} ${26 + y} ${12 + x} ${27 + y} ${x} ${32 + y} C${-12 + x} ${27 + y} ${-28 + x} ${26 + y} ${-40 + x} ${37 + y} C${-48 + x * 0.8} ${46 + y} ${-58 + x * 0.4} ${52 + y} ${-66 + x * 0.12} ${40 + y * 0.6} C-73 22 -75 6 -80 -6Z M${-27 + x} ${45 + y} C${-14 + x} ${37 + y} ${14 + x} ${37 + y} ${27 + x} ${45 + y} C${25 + x} ${61 + y} ${-25 + x} ${61 + y} ${-27 + x} ${45 + y}Z`}
          fill={color}
          stroke={lw ? line : 'none'}
          strokeWidth={lw}
          strokeLinejoin="round"
        />
      );
    case 'moustache':
      return <path transform={`translate(${x} ${y})`} d="M0 26 C14 16 36 24 44 40 C26 42 10 40 0 34 C-10 40 -26 42 -44 40 C-36 24 -14 16 0 26Z" fill={color} />;
    case 'goatee':
      return <path transform={`translate(${x * 0.7} ${y * 0.5})`} d="M-20 62 Q0 56 20 62 Q18 104 0 108 Q-18 104 -20 62Z" fill={color} />;
    default:
      return null;
  }
}
