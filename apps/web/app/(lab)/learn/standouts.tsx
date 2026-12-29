import { Button } from '@/components/ui/button';
import { pence } from '@/lib/factory';

export interface StandoutsView {
  started: boolean;
  finished: boolean;
  /** 1 finding standouts, 2 writing ideas, 3 checking them, 4 watching examples. */
  step: number;
  error: string | null;
  spent_gbp: number;
  limit_gbp: number;
  result: {
    standouts: number;
    ordinary: number;
    /** The share of each, 0 to 1, that used one of the ideas. */
    standouts_using: number;
    ordinary_using: number;
    channels: number;
    /** How often luck alone does at least as well, 0 to 1. */
    luck: number;
    better: boolean;
  } | null;
  npcs: {
    id: string;
    name: string;
    ideas: { idea: string; format: string; own_version: string; pages: number }[];
  }[];
}

const STEPS = [
  'Getting ready',
  'Step 1 of 4: finding the standouts on each page',
  'Step 2 of 4: finding the ideas they share',
  'Step 3 of 4: checking the ideas on other pages',
  'Step 4 of 4: watching how they are built',
];

const percent = (share: number) => `${Math.round(100 * share)}%`;

/** Learning from the few videos that did far better than the rest of their own page. */
export function Standouts({
  view,
  progress,
  blocked,
  onStart,
}: {
  view: StandoutsView;
  progress: { done: number; total: number } | null;
  blocked: boolean;
  onStart: () => void;
}) {
  const { result } = view;
  const running = view.started && !view.finished && Boolean(progress);
  return (
    <div className="mt-4 border-t border-line pt-4">
      <b>Learn from standout videos</b>
      <p className="mt-1 text-fg-muted">
        Goes through the pages your NPCs know, keeps only the videos that did many times better than
        the rest of their page, and learns the ideas that worked on several pages. Your NPCs then
        make their own original versions.
      </p>
      {!view.finished && !running ? (
        <>
          <Button className="mt-3" size="sm" variant="glass" disabled={blocked} onClick={onStart}>
            {view.started ? 'Carry on' : 'Start'}, up to {pence(view.limit_gbp)} in total
          </Button>
          <p className="mt-1 text-xs text-fg-subtle">
            Takes about 10 minutes. After that it renews the ideas every week, within the daily
            learning limit.
          </p>
        </>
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
          {pence(view.spent_gbp)} spent on the first run.
        </p>
      ) : null}
      {result && !result.channels ? (
        <p className="mt-2">It couldn’t check enough videos to give an answer.</p>
      ) : null}
      {result?.channels ? (
        <p className="mt-2">
          <b>
            {result.better
              ? 'The ideas carry over to other pages.'
              : 'The ideas aren’t shown to carry over to other pages.'}
          </b>{' '}
          On {result.channels} pages they weren’t learned from, {percent(result.standouts_using)} of{' '}
          {result.standouts} standouts used one, and {percent(result.ordinary_using)} of{' '}
          {result.ordinary} ordinary videos did. Luck alone gives a gap like that{' '}
          {result.luck < 0.01 ? 'less than 1' : Math.round(100 * result.luck)} time
          {Math.round(100 * result.luck) > 1 ? 's' : ''} in 100.{' '}
          {result.better
            ? 'At least half of the topics your NPCs suggest are now built on them.'
            : 'So your NPCs only get the ones seen on 3 or more pages, as optional ideas.'}{' '}
          This doesn’t show yet that your own reels do better.
        </p>
      ) : null}
      {view.npcs.map((npc) => (
        <details key={npc.id} className="mt-2">
          <summary className="cursor-pointer">
            {npc.name} learned {npc.ideas.length} {npc.ideas.length === 1 ? 'idea' : 'ideas'}
          </summary>
          <ul className="ml-4 mt-1 list-disc space-y-1 text-fg-muted">
            {npc.ideas.map((i) => (
              <li key={i.idea}>
                {i.idea} {i.format} <i>For example: {i.own_version}.</i>{' '}
                <span className="text-xs text-fg-subtle">Stood out on {i.pages} pages.</span>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}
