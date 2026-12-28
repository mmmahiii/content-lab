import { Button } from '@/components/ui/button';
import { pence } from '@/lib/factory';

export interface FullTestView {
  /** Pairs of a hit and an ordinary video it will use. */
  pairs: number;
  started: boolean;
  finished: boolean;
  /** 1 noticing, 2 writing ideas, 3 scoring them. */
  step: number;
  error: string | null;
  spent_gbp: number;
  limit_gbp: number;
  result: {
    right: number;
    tried: number;
    channels: number;
    /** How often luck alone does at least as well, 0 to 1. */
    luck: number;
    better: boolean;
    npcs: { id: string; name: string; right: number; tried: number }[];
  } | null;
}

const STEPS = [
  'Getting ready',
  'Step 1 of 3: watching every video again and noticing anything',
  'Step 2 of 3: writing its own ideas',
  'Step 3 of 3: scoring every video on those ideas, without knowing which was the hit',
];

/** The one-off run that says whether the NPCs’ own ideas can tell a hit from an ordinary video. */
export function FullTest({
  view,
  progress,
  blocked,
  onStart,
}: {
  view: FullTestView;
  progress: { done: number; total: number } | null;
  blocked: boolean;
  onStart: () => void;
}) {
  const { result } = view;
  const running = view.started && !view.finished && Boolean(progress);
  return (
    <div className="mt-4 border-t border-line pt-4">
      <b>Test the unlimited learning now</b>
      <p className="mt-1 text-fg-muted">
        Each NPC writes its own ideas from half of the channels, then has to pick the hits on the
        other half, which it hasn’t learned from. It uses the {view.pairs} pairs it already has, so
        it needs no searches. It takes about 30 minutes and only happens once.
      </p>
      {!view.finished && !running ? (
        <Button
          className="mt-3"
          size="sm"
          variant="glass"
          disabled={blocked || !view.pairs}
          onClick={onStart}
        >
          {view.started ? 'Carry on with' : 'Start'} the full test, up to {pence(view.limit_gbp)} in
          total
        </Button>
      ) : null}
      {running ? (
        <p className="mt-2">
          {STEPS[view.step] ?? STEPS[0]}
          {view.step !== 2 && progress?.total ? `, ${progress.done} of ${progress.total}` : ''}.
        </p>
      ) : null}
      {view.error ? <p className="mt-2">{view.error}</p> : null}
      {view.started ? (
        <p className="mt-2 text-xs text-fg-subtle">
          {pence(view.spent_gbp)} spent so far, outside the daily learning limit.
        </p>
      ) : null}
      {result ? <Answer {...result} /> : null}
    </div>
  );
}

function Answer({
  right,
  tried,
  channels,
  luck,
  better,
  npcs,
}: NonNullable<FullTestView['result']>) {
  if (!tried) return <p className="mt-2">It couldn’t score enough pairs to give an answer.</p>;
  return (
    <div className="mt-2">
      <p>
        <b>
          {better
            ? 'Passed: its own ideas pick hits better than luck.'
            : 'Not passed: its own ideas aren’t shown to beat luck.'}
        </b>{' '}
        It picked the hit {right} of {tried} times ({Math.round((100 * right) / tried)}%), on{' '}
        {channels} channels its ideas didn’t come from. Luck alone does at least that well{' '}
        {luck < 0.01 ? 'less than 1' : Math.round(100 * luck)} time
        {Math.round(100 * luck) > 1 ? 's' : ''} in 100.
      </p>
      <p className="mt-1 text-xs text-fg-subtle">
        {npcs.map((n) => `${n.name} ${n.right} of ${n.tried}`).join(', ')}. This is about other
        people’s videos. It doesn’t show yet that your own reels do better.
      </p>
    </div>
  );
}
