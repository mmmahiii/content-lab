import { cn } from '@/lib/cn';
import type { BeatSpec } from '@/lib/factory';

const COLOURS: Record<string, string> = {
  hook: 'bg-accent text-accent-ink',
  line: 'bg-white/20 text-fg',
  reveal: 'bg-signal/80 text-ink',
  cta: 'bg-signal/50 text-ink',
  none: 'bg-white/8 text-fg-muted',
};

/** The template's beats as a proportional strip: what happens when. */
export function BeatBar({ beats, className }: { beats: BeatSpec[]; className?: string }) {
  const total = beats.reduce((sum, b) => sum + b.seconds, 0) || 1;
  return (
    <div className={cn('flex h-7 overflow-hidden rounded-lg text-[11px] font-semibold', className)}>
      {beats.map((beat, i) => (
        <div
          key={`${beat.role}-${i}`}
          className={cn(
            'flex items-center justify-center truncate px-1.5',
            COLOURS[beat.text] ?? COLOURS.line,
            i && 'border-l border-ink',
          )}
          style={{ width: `${(beat.seconds / total) * 100}%` }}
          title={`${beat.role} · ${beat.seconds}s`}
        >
          {beat.role} · {beat.seconds}s
        </div>
      ))}
    </div>
  );
}
