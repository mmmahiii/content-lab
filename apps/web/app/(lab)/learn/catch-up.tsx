import { Button } from '@/components/ui/button';
import { pence } from '@/lib/factory';

type Stage = 'first' | 'rest';

export interface CatchUpView {
  /** What the button would start. Null once it is all done. */
  next: Stage | null;
  /** That part began and didn’t finish. */
  started: boolean;
  /** Out of today’s free searches: it carries on by itself tomorrow. */
  waiting: boolean;
  error: string | null;
  spent_gbp: number;
  /** The second limit includes the first. */
  limits_gbp: Record<Stage, number>;
  first_pairs: number;
  pairs: number;
  result: {
    pairs: number;
    right: number;
    tried: number;
    better: boolean;
    /** How often a hit and its ordinary video got different scores, 0 to 1. */
    apart: number | null;
  } | null;
}

/** The one-off run that compares many videos at once, to find out if comparing teaches anything. */
export function CatchUp({
  view,
  pairs,
  running,
  blocked,
  onStart,
}: {
  view: CatchUpView;
  pairs: string;
  running: boolean;
  blocked: boolean;
  onStart: (stage: Stage) => void;
}) {
  const { next, result } = view;
  return (
    <div className="mt-4 border-t border-line pt-4">
      <b>Find out now if this works</b>
      <p className="mt-1 text-fg-muted">
        Compares up to {view.pairs} pairs for each NPC over a few days instead of weeks, then tests
        whether it can guess the hit. It only happens once, and carries on each day by itself while
        the app is open.
      </p>
      {next && !view.waiting ? (
        <Button
          className="mt-3"
          size="sm"
          variant="glass"
          disabled={blocked}
          onClick={() => onStart(next)}
        >
          {view.started ? 'Carry on with ' : 'Start '}
          {next === 'first' ? 'the small test' : 'the rest'}, up to {pence(view.limits_gbp[next])}{' '}
          {next === 'first' ? '' : 'in total'}
        </Button>
      ) : null}
      {running ? <p className="mt-2">Watching videos now. Keep the app open.</p> : null}
      {view.error ? <p className="mt-2">{view.error}</p> : null}
      <p className="mt-2 text-xs text-fg-subtle">
        {pence(view.spent_gbp)} spent so far, outside the daily learning limit. Pairs: {pairs}.
      </p>
      {result && next && !view.started ? (
        <p className="mt-2">
          The small test is done.{' '}
          {result.apart === null
            ? 'It found no pairs to score.'
            : `A hit and its ordinary video got different scores ${Math.round(100 * result.apart)}% of the time.`}{' '}
          It is too early to say whether it guesses well.
        </p>
      ) : null}
      {result && !next ? <Verdict {...result} /> : null}
    </div>
  );
}

function Verdict({ right, tried, better }: NonNullable<CatchUpView['result']>) {
  if (!tried) return <p className="mt-2">It found too few pairs to test.</p>;
  return (
    <p className="mt-2">
      <b>{better ? 'It guesses better than luck.' : 'Not shown to be better than luck.'}</b> It
      picked the hit {right} of {tried} times ({Math.round((100 * right) / tried)}%). Luck alone
      gives about 50%.
    </p>
  );
}
