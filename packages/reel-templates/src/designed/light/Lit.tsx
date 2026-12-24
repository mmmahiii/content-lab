/** A drawn scene with light on it, at the finish the person picked (quality.ts). */
import React, { createContext, useContext, useLayoutEffect, useRef } from 'react';
import type { Light } from '../toon/rig';
import { lightEngine, type Lamp } from './engine';
import type { Finish } from './quality';

export const FinishContext = createContext<Finish | undefined>(undefined);
export const useFinish = () => useContext(FinishContext);

const rgb = (hex: string | undefined, usual: [number, number, number]): [number, number, number] => {
  const m = /^#([0-9a-f]{6})/i.exec(hex ?? '');
  return m ? ([0, 2, 4].map((i) => parseInt(m[1]!.slice(i, i + 2), 16) / 255) as [number, number, number]) : usual;
};
export const lampOf = (light: Light, night: boolean): Lamp => ({
  from: light.from,
  warm: night ? [0.86, 0.88, 1] : light.rim ? rgb(light.rim, [1, 0.94, 0.82]) : [1, 0.95, 0.85],
  cool: night ? [0.05, 0.04, 0.2] : [0.2, 0.1, 0.27],
  rim: rgb(light.rim, night ? [0.62, 0.72, 1] : [1, 0.93, 0.8]),
  dark: night ? 1 : 0,
});

const sheet: React.CSSProperties = { position: 'absolute', left: 0, top: 0, width: 1080, height: 1920, pointerEvents: 'none' };

/** Lights whatever is drawn inside it. The words are not in here: they stay as they are. */
export const Lit: React.FC<{ light: Light; night: boolean; children: React.ReactNode }> = ({ light, night, children }) => {
  const finish = useFinish();
  const drawing = useRef<HTMLDivElement>(null);
  const dark = useRef<HTMLCanvasElement>(null);
  const bright = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    if (finish && drawing.current && dark.current && bright.current) lightEngine().draw(drawing.current, finish, lampOf(light, night), [dark.current, bright.current]);
  });
  if (!finish) return <>{children}</>;
  return (
    <div style={{ ...sheet, isolation: 'isolate', filter: finish.grade }}>
      {/* Shading drawn by hand makes way for the real thing. */}
      {finish.moulded ? <style>{'[data-shade] { display: none; }'}</style> : null}
      <div ref={drawing} style={sheet}>{children}</div>
      <canvas ref={dark} width={1080} height={1920} style={{ ...sheet, mixBlendMode: 'multiply' }} />
      <canvas ref={bright} width={1080} height={1920} style={{ ...sheet, mixBlendMode: 'screen' }} />
    </div>
  );
};
