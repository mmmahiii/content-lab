import { Button } from '@/components/ui/button';
import { pence } from '@/lib/factory';

export interface TitleTestView {
  started: boolean;
  finished: boolean;
  /** 1 collecting titles, 2 writing rules, 3 picking hits. */
  step: number;
  error: string | null;
  spent_gbp: number;
  limit_gbp: number;
  /** What each NPC learned, by its id. */
  rules: Record<string, string[]>;
  result: {
    right: number;
    tried: number;
    channels: number;
    /** How often luck alone does at least as well, 0 to 1. */
    luck: number;
    better: boolean;
    /** The same pairs picked without the rules. */
    without: number;
    npcs: { id: string; name: string; right: number; tried: number }[];
  } | null;
}

const STEPS = [
  'Getting ready',
  'Step 1 of 3: reading the titles of each channel',
  'Step 2 of 3: writing rules about topics and titles',
  'Step 3 of 3: picking the hits on other channels',
];

const percent = (part: number, whole: number) => `${Math.round((100 * part) / whole)}%`;

/** The one-off run that says whether what a video is about, and its title, can tell a hit. */
export function TitleTest({
  view,
  progress,
  blocked,
  onStart,
}: {
  view: TitleTestView;
  progress: { done: number; total: number } | null;
  blocked: boolean;
  onStart: () => void;
}) {
  const { result } = view;
  const running = view.started && !view.finished && Boolean(progress);
  return (
    <div className="mt-4 border-t border-line pt-4">
      <b>Test topics and titles</b>
      <p className="mt-1 text-fg-muted">
        Each NPC learns from some channels which topics and titles spread, then has to pick the hits
        on other channels. It only reads titles, so nothing is watched and no searches are used. It
        takes about 10 minutes and only happens once.
      </p>
      {!view.finished && !running ? (
        <Button className="mt-3" size="sm" variant="glass" disabled={blocked} onClick={onStart}>
          {view.started ? 'Carry on with' : 'Start'} the title test, up to {pence(view.limit_gbp)}{' '}
          in total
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
      {result && !result.tried ? (
        <p className="mt-2">It couldn’t test enough pairs to give an answer.</p>
      ) : null}
      {result?.tried ? (
        <div className="mt-2">
          <p>
            <b>
              {result.better
                ? 'Passed: topics and titles pick hits better than luck.'
                : 'Not passed: topics and titles aren’t shown to beat luck.'}
            </b>{' '}
            It picked the hit {result.right} of {result.tried} times (
            {percent(result.right, result.tried)}), on {result.channels} channels it hadn’t learned
            from. Luck alone does at least that well{' '}
            {result.luck < 0.01 ? 'less than 1' : Math.round(100 * result.luck)} time
            {Math.round(100 * result.luck) > 1 ? 's' : ''} in 100. Without its rules it got{' '}
            {percent(result.without, result.tried)}.
          </p>
          <p className="mt-1 text-xs text-fg-subtle">
            {result.npcs.map((n) => `${n.name} ${n.right} of ${n.tried}`).join(', ')}. This is about
            other people’s videos. It doesn’t show yet that your own reels do better.
          </p>
          {result.better
            ? result.npcs
                .filter((n) => n.right > n.tried / 2)
                .map((n) => (
                  <div key={n.id} className="mt-2">
                    <p>{n.name} now uses these when it chooses topics:</p>
                    <ul className="ml-4 list-disc text-fg-muted">
                      {(view.rules[n.id] ?? []).map((rule) => (
                        <li key={rule}>{rule}</li>
                      ))}
                    </ul>
                  </div>
                ))
            : null}
        </div>
      ) : null}
    </div>
  );
}
