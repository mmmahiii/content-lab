import type { ReelReport } from '@/lib/factory';

function price(gbp: number) {
  if (gbp === 0) return '£0';
  if (gbp < 0.0001) return '<0.01p';
  return `${Number((gbp * 100).toFixed(2))}p`;
}

const FACT = {
  confirmed: 'Backed by a source',
  known: 'Well known, no source found',
  fixed: 'Was wrong or doubtful, so the script was changed',
  unsure: 'No source found, check it yourself',
  wrong: 'Wrong',
  not_read: 'Wikipedia couldn’t be reached, check it yourself',
};

export function ReelChecks({ report }: { report?: ReelReport }) {
  if (!report) return <p className="text-sm text-fg-muted">No check results recorded.</p>;
  return (
    <div className="mb-3 space-y-3 text-sm">
      <dl className="space-y-1.5">
        {Object.entries(report.checks).map(([name, result]) => (
          <div key={name} className="flex justify-between gap-2">
            <dt>{name}</dt>
            <dd
              className={
                result === 'Failed'
                  ? 'font-semibold text-danger'
                  : result === 'Weak' || result === 'Unconfirmed'
                    ? 'font-semibold'
                    : 'text-fg-muted'
              }
            >
              {result}
            </dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-fg-muted">
        Opening and pacing come from script review. Contrast uses sampled video frames.
      </p>
      {report.facts?.length ? (
        <details className="border-t border-line pt-2">
          <summary className="cursor-pointer font-medium">
            Facts looked up ({report.facts.length})
          </summary>
          <ul className="my-2 space-y-2 text-xs">
            {report.facts.map((fact, i) => (
              <li key={i}>
                <p>{fact.claim}</p>
                <p className="text-fg-muted">
                  {FACT[fact.status]}
                  {fact.actually && (fact.status === 'fixed' || fact.status === 'wrong')
                    ? `. Really: ${fact.actually}`
                    : ''}
                  {fact.url ? (
                    <>
                      {' · '}
                      <a href={fact.url} target="_blank" rel="noreferrer" className="underline">
                        {fact.source}
                      </a>
                    </>
                  ) : null}
                </p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      {report.steps.length ? (
        <details className="border-t border-line pt-2">
          <summary className="cursor-pointer font-medium">Time and cost by step</summary>
          <table className="my-2 w-full text-left text-xs tabular-nums">
            <thead className="text-fg-muted">
              <tr>
                <th>Step</th>
                <th className="text-right">Time</th>
                <th className="text-right">Cost</th>
              </tr>
            </thead>
            <tbody>
              {report.steps.map(({ name, seconds, cost_gbp, interrupted }) => (
                <tr key={name}>
                  <td className="py-1">
                    {name}
                    {interrupted ? ' (interrupted)' : ''}
                  </td>
                  <td className="text-right">
                    {seconds === null ? '—' : seconds < 0.1 ? '<0.1s' : `${seconds.toFixed(1)}s`}
                  </td>
                  <td className="text-right">{price(cost_gbp)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-xs text-fg-muted">
            Estimates include retries. Some steps run together. A dash means the time wasn’t
            recorded.
          </p>
        </details>
      ) : null}
    </div>
  );
}
