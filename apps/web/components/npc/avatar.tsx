'use client';

import { useEffect, useState } from 'react';

import { cn } from '@/lib/cn';
import type { NpcLook } from '@/lib/studio';

/**
 * A small animated character drawn in SVG: it breathes, blinks, looks around, and its mouth
 * moves while it "talks". No images to load, so it costs nothing and works offline.
 */
export function NpcAvatar({
  look,
  size = 96,
  mood = 'idle',
  className,
}: {
  look: NpcLook;
  size?: number;
  mood?: 'idle' | 'talking' | 'thinking' | 'happy';
  className?: string;
}) {
  const [blink, setBlink] = useState(false);
  const [glance, setGlance] = useState(0);
  const [mouth, setMouth] = useState(0);

  useEffect(() => {
    let alive = true;
    const loop = () => {
      if (!alive) return;
      setBlink(true);
      setTimeout(() => alive && setBlink(false), 140);
      setGlance((Math.random() - 0.5) * 6);
      setTimeout(loop, 2200 + Math.random() * 2600);
    };
    const t = setTimeout(loop, 800 + Math.random() * 1500);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, []);

  useEffect(() => {
    if (mood !== 'talking') {
      setMouth(0);
      return;
    }
    const id = setInterval(() => setMouth(Math.random()), 110);
    return () => clearInterval(id);
  }, [mood]);

  const c = look.color || '#7cf2c4';
  const dark = shade(c, -0.35);
  const light = shade(c, 0.35);
  const eyeY = look.shape === 'block' ? 52 : 50;

  const body = (() => {
    switch (look.shape) {
      case 'orb':
        return <circle cx="50" cy="56" r="34" />;
      case 'block':
        return <rect x="18" y="24" width="64" height="66" rx="16" />;
      case 'ghost':
        return (
          <path d="M18 56 C18 30 34 20 50 20 C66 20 82 30 82 56 L82 88 L74 82 L66 88 L58 82 L50 88 L42 82 L34 88 L26 82 L18 88 Z" />
        );
      default:
        return (
          <path d="M50 18 C72 18 84 34 84 56 C84 78 70 92 50 92 C30 92 16 78 16 56 C16 34 28 18 50 18 Z" />
        );
    }
  })();

  const eye = (x: number) => {
    const open = blink ? 0.12 : 1;
    if (look.eyes === 'sleepy')
      return (
        <path
          d={`M${x - 6} ${eyeY} Q${x} ${eyeY + 5 * open} ${x + 6} ${eyeY}`}
          stroke="#16121f"
          strokeWidth="3.2"
          fill="none"
          strokeLinecap="round"
        />
      );
    if (look.eyes === 'happy' && !blink)
      return (
        <path
          d={`M${x - 6} ${eyeY + 2} Q${x} ${eyeY - 6} ${x + 6} ${eyeY + 2}`}
          stroke="#16121f"
          strokeWidth="3.4"
          fill="none"
          strokeLinecap="round"
        />
      );
    const r = look.eyes === 'wide' ? 7 : 5.5;
    return (
      <g transform={`translate(${glance} 0)`}>
        <ellipse cx={x} cy={eyeY} rx={r} ry={r * open} fill="#fff" />
        <ellipse
          cx={x + glance * 0.25}
          cy={eyeY + 0.5}
          rx={r * 0.55}
          ry={r * 0.55 * open}
          fill="#16121f"
        />
      </g>
    );
  };

  const mouthH = mood === 'talking' ? 2 + mouth * 7 : mood === 'happy' ? 5 : 0;

  return (
    <div
      className={cn('relative inline-block select-none', className)}
      style={{ width: size, height: size }}
      aria-hidden
    >
      <svg
        viewBox="0 0 100 110"
        width={size}
        height={size}
        className={cn('overflow-visible', mood === 'thinking' ? 'npc-think' : 'npc-breathe')}
      >
        <ellipse cx="50" cy="104" rx="26" ry="4" fill="rgba(0,0,0,0.35)" className="npc-shadow" />
        <defs>
          <linearGradient id={`g-${c.slice(1)}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={light} />
            <stop offset="1" stopColor={c} />
          </linearGradient>
        </defs>
        <g fill={`url(#g-${c.slice(1)})`} stroke={dark} strokeWidth="2.5">
          {body}
        </g>
        <ellipse cx="34" cy="38" rx="7" ry="4" fill="rgba(255,255,255,0.35)" />
        {look.accessory === 'mask' ? (
          <path d="M22 44 Q50 36 78 44 L76 58 Q50 52 24 58 Z" fill="#16121f" opacity="0.92" />
        ) : null}
        {eye(39)}
        {eye(61)}
        {look.accessory === 'glasses' ? (
          <g stroke="#16121f" strokeWidth="2.4" fill="rgba(255,255,255,0.12)">
            <circle cx="39" cy={eyeY} r="9" />
            <circle cx="61" cy={eyeY} r="9" />
            <path d="M48 50 L52 50" />
          </g>
        ) : null}
        <circle cx="30" cy="62" r="4" fill="rgba(255,120,140,0.35)" />
        <circle cx="70" cy="62" r="4" fill="rgba(255,120,140,0.35)" />
        {mouthH > 0 ? (
          <ellipse cx="50" cy="66" rx="6" ry={mouthH / 2} fill="#16121f" />
        ) : (
          <path
            d="M44 65 Q50 70 56 65"
            stroke="#16121f"
            strokeWidth="2.6"
            fill="none"
            strokeLinecap="round"
          />
        )}
        <Accessory kind={look.accessory} dark={dark} />
      </svg>
      {mood === 'thinking' ? (
        <span className="absolute -right-1 top-0 flex gap-0.5">
          {[0, 1, 2].map((i) => (
            <span
              key={i}
              className="h-1.5 w-1.5 animate-bounce rounded-full bg-fg/70"
              style={{ animationDelay: `${i * 120}ms` }}
            />
          ))}
        </span>
      ) : null}
    </div>
  );
}

function Accessory({ kind, dark }: { kind: NpcLook['accessory']; dark: string }) {
  switch (kind) {
    case 'chef_hat':
      return (
        <g fill="#fff" stroke="#d9d4cc" strokeWidth="2">
          <rect x="34" y="12" width="32" height="12" rx="3" />
          <circle cx="38" cy="10" r="8" />
          <circle cx="50" cy="6" r="9" />
          <circle cx="62" cy="10" r="8" />
        </g>
      );
    case 'headphones':
      return (
        <g fill="none" stroke="#16121f" strokeWidth="4">
          <path d="M20 54 Q20 16 50 16 Q80 16 80 54" />
          <rect x="13" y="48" width="10" height="16" rx="4" fill="#16121f" />
          <rect x="77" y="48" width="10" height="16" rx="4" fill="#16121f" />
        </g>
      );
    case 'cap':
      return (
        <g fill={dark}>
          <path d="M24 32 Q50 8 76 32 Z" />
          <path d="M60 30 Q84 28 92 34 L64 36 Z" />
        </g>
      );
    case 'halo':
      return (
        <ellipse
          cx="50"
          cy="10"
          rx="18"
          ry="5"
          fill="none"
          stroke="#ffe135"
          strokeWidth="3"
          className="npc-halo"
        />
      );
    case 'beanie':
      return (
        <g fill="#ff6b6b">
          <path d="M22 34 Q50 4 78 34 Z" />
          <rect x="21" y="30" width="58" height="8" rx="4" fill="#d94f4f" />
          <circle cx="50" cy="10" r="5" />
        </g>
      );
    default:
      return null;
  }
}

function shade(hex: string, amount: number): string {
  const n = parseInt(hex.slice(1), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) =>
    Math.round(amount > 0 ? v + (255 - v) * amount : v * (1 + amount)),
  );
  return `#${ch.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
}
