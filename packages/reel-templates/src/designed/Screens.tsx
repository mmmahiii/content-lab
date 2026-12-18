import React from 'react';
import { cssFamily } from './fonts';
import { clamp01, combine, easeOut, enter, exit, idle, lifecycle, toStyle } from './motion';
import type { CardLayer, ChartLayer } from './schema';

/* Screens people know from their phones (drawn generically, no real brand marks) and charts
 * that build themselves. Every one animates: posts count up likes, searches type, polls fill. */

const fmt = (n: number) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 10_000 ? `${Math.round(n / 1000)}K` : n >= 1000 ? `${(n / 1000).toFixed(1)}K` : `${Math.round(n)}`);

/** Chart numbers read as written: 2.92 stays 2.92, 2799 stays 2,799. */
const plain = (n: number, like: number) => {
  const places = Number.isInteger(like) ? 0 : Math.min(2, (String(like).split('.')[1] ?? '').length);
  return n.toLocaleString('en-US', { minimumFractionDigits: places, maximumFractionDigits: places });
};

function typed(text: string, since: number, cps = 18): string {
  return text.slice(0, Math.max(0, Math.floor(since * cps)));
}

const Avatar: React.FC<{ name: string; color: string; size: number }> = ({ name, color, size }) => (
  <div style={{ width: size, height: size, borderRadius: size, background: color, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: size * 0.45, fontWeight: 800, flexShrink: 0 }}>
    {(name.trim()[0] ?? '?').toUpperCase()}
  </div>
);

/** Cards are laid out on a 720px phone-width design and scaled up to the layer's width, so
 * a card fills the frame the way a screenshot would. */
const CARD_W = 720;

export const CardView: React.FC<{ layer: CardLayer; t: number; sceneSeconds: number; index: number }> = (props) => {
  const { layer } = props;
  return (
    <div style={{ position: 'absolute', left: layer.x, top: layer.y, width: CARD_W, transform: `scale(${layer.w / CARD_W})`, transformOrigin: 'top left' }}>
      <CardBody {...props} />
    </div>
  );
};

const CardBody: React.FC<{ layer: CardLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.effect ?? 'rise', life.p, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  look.rot += layer.rotate ?? 0;
  const s = life.since;
  const accent = layer.accent ?? '#1d9bf0';
  const dark = layer.theme === 'dark';
  const paper = dark ? '#15181c' : '#ffffff';
  const ink = dark ? '#f2f4f6' : '#0f1419';
  const soft = dark ? '#8b98a5' : '#536471';
  const font = cssFamily(layer.font ?? 'inter');
  const lines = layer.lines ?? [];
  const values = layer.values ?? [];
  const box: React.CSSProperties = {
    position: 'relative',
    width: CARD_W,
    fontFamily: font,
    color: ink,
    ...toStyle(look),
  };
  const panel: React.CSSProperties = { background: paper, borderRadius: 36, boxShadow: '0 30px 80px rgba(0,0,0,0.35)', padding: '44px 48px', border: dark ? '2px solid rgba(255,255,255,0.14)' : undefined };
  const skin = layer.skin ?? 'post';

  if (skin === 'search') {
    const query = layer.title ?? lines[0] ?? '';
    const q = typed(query, s - 0.2, 16);
    const done = q.length >= query.length;
    const after = s - 0.2 - query.length / 16;
    const sugg = layer.title ? lines : lines.slice(1);
    return (
      <div style={box}>
        <div style={{ ...panel, borderRadius: 80, padding: '34px 48px', display: 'flex', alignItems: 'center', gap: 28, fontSize: 52 }}>
          <svg width={52} height={52} viewBox="0 0 24 24"><circle cx={10} cy={10} r={7} stroke={soft} strokeWidth={2.6} fill="none" /><path d="M15 15 L21 21" stroke={soft} strokeWidth={2.6} strokeLinecap="round" /></svg>
          <span style={{ flex: 1 }}>
            {q}
            {(!done || Math.floor(s * 2.4) % 2 === 0) && <span style={{ display: 'inline-block', width: 4, height: 54, background: accent, marginLeft: 4, verticalAlign: 'middle' }} />}
          </span>
        </div>
        {done && sugg.length > 0 && (
          <div style={{ ...panel, marginTop: 18, padding: '18px 0' }}>
            {sugg.map((line, i) => {
              const p = easeOut(clamp01((after - i * 0.18) / 0.3));
              if (p <= 0) return null;
              return (
                <div key={i} style={{ padding: '20px 48px', fontSize: 44, display: 'flex', gap: 26, alignItems: 'center', opacity: p, transform: `translateY(${(1 - p) * -20}px)` }}>
                  <span style={{ color: soft }}>↗</span>
                  <span>
                    {line.toLowerCase().startsWith(query.toLowerCase()) ? (
                      <>
                        {line.slice(0, query.length)}
                        <b>{line.slice(query.length)}</b>
                      </>
                    ) : (
                      line
                    )}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  if (skin === 'notify') {
    return (
      <div style={box}>
        {lines.map((line, i) => {
          const at = (layer.stagger ?? 0.7) * i;
          const p = easeOut(clamp01((s - at) / 0.35));
          if (p <= 0) return null;
          const [who, ...rest] = line.includes(':') ? line.split(':') : [layer.title ?? 'Messages', line];
          return (
            <div key={i} style={{ background: dark ? 'rgba(40,40,46,0.92)' : 'rgba(245,245,247,0.94)', borderRadius: 40, padding: '30px 36px', marginBottom: 20, display: 'flex', gap: 26, alignItems: 'center', boxShadow: '0 18px 40px rgba(0,0,0,0.3)', transform: `translateY(${(1 - p) * -140}px) scale(${0.92 + 0.08 * p})`, opacity: p }}>
              <div style={{ width: 84, height: 84, borderRadius: 22, background: accent, flexShrink: 0 }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 34, color: soft }}>
                  <b style={{ color: ink }}>{who!.trim()}</b>
                  <span>{i === lines.length - 1 ? 'now' : `${(lines.length - 1 - i) * 2}m ago`}</span>
                </div>
                <div style={{ fontSize: 40, marginTop: 6, lineHeight: 1.25 }}>{rest.join(':').trim()}</div>
              </div>
            </div>
          );
        })}
      </div>
    );
  }

  if (skin === 'headline') {
    return (
      <div style={{ ...box, ...panel, borderRadius: 8, padding: 0, overflow: 'hidden', fontFamily: cssFamily(layer.font ?? 'playfair') }}>
        <div style={{ background: accent, color: '#fff', fontFamily: cssFamily('inter'), fontWeight: 800, fontSize: 30, letterSpacing: '0.12em', padding: '18px 44px', textTransform: 'uppercase' }}>{layer.label ?? 'Breaking'}</div>
        <div style={{ padding: '36px 44px 44px' }}>
          <div style={{ fontSize: 70, lineHeight: 1.08, fontWeight: 800 }}>{typed(layer.title ?? lines[0] ?? '', s, 40)}</div>
          {(layer.title ? lines : lines.slice(1)).map((line, i) => (
            <div key={i} style={{ fontFamily: cssFamily('inter'), fontSize: 38, color: soft, marginTop: 22, lineHeight: 1.35, opacity: clamp01((s - 0.8 - i * 0.4) / 0.4) }}>
              {line}
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (skin === 'poll') {
    const total = values.reduce((a, b) => a + b, 0) || 1;
    const fill = easeOut(clamp01((s - 0.6) / 1.4));
    const top = values.length ? values.indexOf(Math.max(...values)) : -1;
    return (
      <div style={{ ...box, ...panel }}>
        {layer.title && <div style={{ fontSize: 50, fontWeight: 800, marginBottom: 30, lineHeight: 1.2 }}>{layer.title}</div>}
        {lines.map((line, i) => {
          const pct = Math.round(((values[i] ?? 0) / total) * 100);
          return (
            <div key={i} style={{ position: 'relative', borderRadius: 22, overflow: 'hidden', border: `3px solid ${dark ? '#333' : '#e6e9ec'}`, marginBottom: 18, fontSize: 44, padding: '24px 30px', display: 'flex', justifyContent: 'space-between' }}>
              <div style={{ position: 'absolute', inset: 0, width: `${pct * fill}%`, background: i === top ? accent : dark ? '#2a2f36' : '#e8edf2', opacity: i === top ? 0.35 : 1 }} />
              <span style={{ position: 'relative', fontWeight: i === top && fill > 0.95 ? 800 : 500 }}>{line}</span>
              <span style={{ position: 'relative', fontWeight: 800 }}>{Math.round(pct * fill)}%</span>
            </div>
          );
        })}
        <div style={{ color: soft, fontSize: 32 }}>{fmt(total * fill)} votes</div>
      </div>
    );
  }

  if (skin === 'review') {
    const stars = Math.max(0, Math.min(5, values[0] ?? 5));
    return (
      <div style={{ ...box, ...panel }}>
        <div style={{ display: 'flex', gap: 8, marginBottom: 22 }}>
          {[0, 1, 2, 3, 4].map((i) => {
            const p = backPop(clamp01((s - 0.2 - i * 0.12) / 0.3));
            return (
              <svg key={i} width={64} height={64} viewBox="0 0 24 24" style={{ transform: `scale(${p})` }}>
                <path d="M12 2l2.9 6.6 7.1.6-5.4 4.7 1.6 7L12 17.3 5.8 20.9l1.6-7L2 9.2l7.1-.6z" fill={i < stars ? '#f5b301' : dark ? '#333' : '#dde1e5'} />
              </svg>
            );
          })}
        </div>
        {lines.map((line, i) => (
          <div key={i} style={{ fontSize: i ? 36 : 50, color: i ? soft : ink, lineHeight: 1.3, marginTop: i ? 16 : 0, fontWeight: i ? 500 : 700 }}>
            {i === 0 ? `“${typed(line, s - 0.6, 30)}”` : line}
          </div>
        ))}
        {layer.title && <div style={{ marginTop: 24, fontSize: 32, color: soft }}>— {layer.title}</div>}
      </div>
    );
  }

  if (skin === 'comments') {
    return (
      <div style={box}>
        {lines.map((line, i) => {
          const p = easeOut(clamp01((s - (layer.stagger ?? 0.8) * i) / 0.35));
          if (p <= 0) return null;
          const [who, ...rest] = line.includes(':') ? line.split(':') : [`user${(i * 37) % 900}`, line];
          const likes = values[i] ?? 0;
          return (
            <div key={i} style={{ ...panel, padding: '28px 34px', marginBottom: 18, marginLeft: i > 0 && i % 2 === 0 ? 70 : 0, display: 'flex', gap: 22, opacity: p, transform: `translateX(${(1 - p) * 60}px)` }}>
              <Avatar name={who!} color={['#e64980', '#4c6ef5', '#12b886', '#fab005', '#7950f2'][i % 5]!} size={72} />
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 32, color: soft, fontWeight: 700 }}>{who!.trim()}</div>
                <div style={{ fontSize: 42, lineHeight: 1.28, marginTop: 4 }}>{rest.join(':').trim()}</div>
              </div>
              {likes > 0 && (
                <div style={{ fontSize: 30, color: soft, textAlign: 'center', alignSelf: 'center' }}>
                  ♥<br />
                  {fmt(likes * clamp01((s - (layer.stagger ?? 0.8) * i) / 1.5))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  }

  // post: a generic social post that racks up likes while you read it
  const name = layer.title ?? 'someone';
  const handle = layer.label ?? `@${name.toLowerCase().replace(/[^a-z0-9]+/g, '')}`;
  const grow = easeOut(clamp01((s - 0.8) / Math.max(1, sceneSeconds - 1.2)));
  const [likes = 12400, shares = 2100, replies = 640] = values;
  return (
    <div style={{ ...box, ...panel }}>
      <div style={{ display: 'flex', gap: 24, alignItems: 'center', marginBottom: 24 }}>
        <Avatar name={name} color={accent} size={96} />
        <div>
          <div style={{ fontSize: 42, fontWeight: 800 }}>{name}</div>
          <div style={{ fontSize: 34, color: soft }}>{handle}</div>
        </div>
      </div>
      {lines.map((line, i) => (
        <div key={i} style={{ fontSize: 50, lineHeight: 1.3, marginBottom: 14 }}>
          {line}
        </div>
      ))}
      <div style={{ display: 'flex', gap: 54, marginTop: 26, fontSize: 34, color: soft }}>
        <span>{fmt(replies * grow)} replies</span>
        <span>{fmt(shares * grow)} shares</span>
        <span style={{ color: grow > 0.05 ? '#f91880' : soft }}>♥ {fmt(likes * grow)}</span>
      </div>
    </div>
  );
};

function backPop(x: number): number {
  const c = 1.9;
  return x <= 0 ? 0 : 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2;
}

/* ------------------------------------------------------------------------------ charts */

export const ChartView: React.FC<{ layer: ChartLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.effect ?? 'fade', life.p, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  const s = life.since;
  const labels = layer.items ?? [];
  const values = layer.values ?? [];
  const n = Math.min(labels.length, values.length);
  const max = Math.max(...values.slice(0, n), 1);
  const colors = layer.colors?.length ? layer.colors : ['#ffd43b', '#ff6b6b', '#4dabf7', '#69db7c', '#da77f2'];
  const ink = layer.color ?? '#ffffff';
  const font = cssFamily(layer.font ?? 'archivo-black');
  const unit = layer.suffix ?? '';
  const pre = layer.prefix ?? '';
  const grow = (i: number) => easeOut(clamp01((s - 0.3 - i * (layer.stagger ?? 0.25)) / 1.1));
  const { x, y, w, h = 900 } = layer;
  const title = layer.title ? <div style={{ fontFamily: font, fontSize: 56, color: ink, marginBottom: 30, lineHeight: 1.1 }}>{layer.title}</div> : null;
  const skin = layer.skin ?? 'bar';

  if (skin === 'pie') {
    const total = values.slice(0, n).reduce((a, b) => a + b, 0) || 1;
    const r = Math.min(w, h) * 0.32;
    const sweep = easeOut(clamp01((s - 0.3) / 1.6));
    let acc = 0;
    return (
      <div style={{ position: 'absolute', left: x, top: y, width: w, ...toStyle(look) }}>
        {title}
        <svg width={w} height={r * 2 + 20} viewBox={`${-w / 2} ${-r - 10} ${w} ${r * 2 + 20}`}>
          {values.slice(0, n).map((v, i) => {
            const a0 = (acc / total) * Math.PI * 2 * sweep - Math.PI / 2;
            acc += v;
            const a1 = (acc / total) * Math.PI * 2 * sweep - Math.PI / 2;
            const big = a1 - a0 > Math.PI ? 1 : 0;
            const d = `M0 0 L${r * Math.cos(a0)} ${r * Math.sin(a0)} A${r} ${r} 0 ${big} 1 ${r * Math.cos(a1)} ${r * Math.sin(a1)} Z`;
            return <path key={i} d={d} fill={colors[i % colors.length]} stroke="rgba(0,0,0,0.25)" strokeWidth={3} />;
          })}
        </svg>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '14px 34px', justifyContent: 'center', marginTop: 20 }}>
          {labels.slice(0, n).map((l, i) => (
            <span key={i} style={{ fontFamily: cssFamily('inter'), fontWeight: 700, fontSize: 38, color: ink, opacity: clamp01((s - 0.6 - i * 0.2) / 0.3) }}>
              <span style={{ display: 'inline-block', width: 26, height: 26, borderRadius: 6, background: colors[i % colors.length], marginRight: 12 }} />
              {l} {Math.round((values[i]! / total) * 100)}%
            </span>
          ))}
        </div>
      </div>
    );
  }

  if (skin === 'line') {
    const ph = h - 220;
    const pts = values.slice(0, n).map((v, i) => [n > 1 ? (i / (n - 1)) * (w - 80) + 40 : w / 2, ph - (v / max) * (ph - 60) + 20] as const);
    const draw = easeOut(clamp01((s - 0.3) / 1.8));
    let len = 0;
    for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i]![0] - pts[i - 1]![0], pts[i]![1] - pts[i - 1]![1]);
    const col = colors[0]!;
    return (
      <div style={{ position: 'absolute', left: x, top: y, width: w, ...toStyle(look) }}>
        {title}
        <svg width={w} height={ph + 40}>
          {[0.25, 0.5, 0.75, 1].map((g) => (
            <line key={g} x1={0} x2={w} y1={ph - g * (ph - 60) + 20} y2={ph - g * (ph - 60) + 20} stroke={ink} strokeOpacity={0.15} strokeWidth={2} />
          ))}
          <polyline points={pts.map((p) => p.join(',')).join(' ')} fill="none" stroke={col} strokeWidth={12} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={len} strokeDashoffset={len * (1 - draw)} />
          {pts.map((p, i) => {
            const on = draw * (n - 1) >= i - 0.01;
            return on ? (
              <g key={i}>
                <circle cx={p[0]} cy={p[1]} r={16} fill={col} stroke={ink} strokeWidth={4} />
                <text x={p[0]} y={p[1] - 34} fill={ink} fontSize={36} fontFamily={font} textAnchor="middle">
                  {pre}
                  {plain(values[i]!, values[i]!)}
                  {unit}
                </text>
              </g>
            ) : null;
          })}
        </svg>
        <div style={{ display: 'flex', justifyContent: 'space-between', padding: '0 10px', fontFamily: cssFamily('inter'), fontWeight: 700, fontSize: 32, color: ink, opacity: 0.85 }}>
          {labels.slice(0, n).map((l, i) => (
            <span key={i}>{l}</span>
          ))}
        </div>
      </div>
    );
  }

  // bar (horizontal) or race (re-sorts as values grow from a shared start)
  const race = skin === 'race';
  const rowH = Math.min(130, (h - (layer.title ? 110 : 0)) / Math.max(1, n));
  const now = values.slice(0, n).map((v, i) => v * (race ? easeOut(clamp01((s - 0.3) / Math.max(1.5, sceneSeconds - 1))) : grow(i)));
  const order = race ? [...now.keys()].sort((a, b) => now[b]! - now[a]!) : [...now.keys()];
  return (
    <div style={{ position: 'absolute', left: x, top: y, width: w, ...toStyle(look) }}>
      {title}
      <div style={{ position: 'relative', height: rowH * n }}>
        {labels.slice(0, n).map((l, i) => {
          const rank = order.indexOf(i);
          const frac = now[i]! / max;
          return (
            <div key={i} style={{ position: 'absolute', left: 0, top: rank * rowH, width: w, height: rowH - 18, display: 'flex', alignItems: 'center', gap: 20 }}>
              <div style={{ height: '100%', width: Math.max(8, (w - 220) * frac), background: colors[i % colors.length], borderRadius: 14, display: 'flex', alignItems: 'center', paddingLeft: 24, boxSizing: 'border-box', overflow: 'visible', whiteSpace: 'nowrap' }}>
                <span style={{ fontFamily: cssFamily('inter'), fontWeight: 800, fontSize: Math.min(44, rowH * 0.42), color: '#111', textShadow: '0 0 6px rgba(255,255,255,0.5)' }}>{l}</span>
              </div>
              <span style={{ fontFamily: font, fontSize: Math.min(52, rowH * 0.5), color: ink }}>
                {pre}
                {plain(now[i]!, values[i]!)}
                {unit}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
