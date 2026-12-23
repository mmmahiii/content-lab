'use client';

import { BarChart3, ExternalLink } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { ResultsDialog } from '@/components/lab/pilot-dialogs';
import { Button } from '@/components/ui/button';
import { Card, CardTitle, Notice, Skeleton } from '@/components/lab/ui';
import {
  formatNumber,
  formatWhen,
  useFactory,
  type PageDetail,
  type ResultsTable,
} from '@/lib/factory';

export function ResultsTab({ page }: { page: PageDetail }) {
  const { data, error, reload } = useFactory<ResultsTable & { ideas: string[] }>(
    `/pages/${page.id}/results`,
  );
  const [numbers, setNumbers] = useState<string | null>(null);
  if (error && !data) return <Notice tone="danger">{error}</Notice>;
  if (!data) return <Skeleton className="h-60" />;
  const avg = data.averages;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {(
          [
            ['Average views', formatNumber(avg.views)],
            [
              'Average watched',
              avg.retention_pct === null ? '–' : `${formatNumber(avg.retention_pct)}%`,
            ],
            ['Average shares', formatNumber(avg.shares)],
            ['Average follows', formatNumber(avg.follows)],
          ] as const
        ).map(([label, value]) => (
          <Card key={label}>
            <div className="text-2xl font-bold tabular-nums">{value}</div>
            <div className="text-xs text-fg-muted">{label}</div>
          </Card>
        ))}
      </div>
      <Card>
        <CardTitle>What&apos;s working</CardTitle>
        {data.measured < 10 ? (
          <p>Needs ~10 posted reels with results ({data.measured} so far).</p>
        ) : data.ideas?.length ? (
          <>
            <p>Clues to explore, not proof of cause. Based on the latest numbers for each post.</p>
            {data.ideas.map((line) => (
              <p key={line}>{line}</p>
            ))}
          </>
        ) : (
          <p>No clear differences yet. Each comparison needs three posts on each side.</p>
        )}
      </Card>
      <Card className="overflow-x-auto">
        <CardTitle hint={`${data.measured} of ${data.reels.length} measured`}>
          Posted reels
        </CardTitle>
        {data.reels.length ? (
          <table className="results-table w-full min-w-[720px] text-sm">
            <thead className="text-left text-xs text-fg-subtle">
              <tr>
                <th className="pb-2 font-semibold">Reel</th>
                <th className="pb-2 font-semibold">Posted</th>
                <th className="pb-2 text-right font-semibold">Views</th>
                <th className="pb-2 text-right font-semibold">Watched</th>
                <th className="pb-2 text-right font-semibold">Shares</th>
                <th className="pb-2 text-right font-semibold">Saves</th>
                <th className="pb-2 text-right font-semibold">Follows</th>
                <th className="pb-2" />
              </tr>
            </thead>
            <tbody>
              {data.reels.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="max-w-xs py-2 pr-3">
                    <Link
                      href={`/reels/${r.id}`}
                      className="block truncate font-semibold hover:underline"
                    >
                      {r.hook ?? r.id}
                    </Link>
                    <span className="font-mono text-xs text-fg-subtle">{r.id}</span>
                    {r.post_url ? (
                      <a
                        href={r.post_url}
                        target="_blank"
                        rel="noreferrer"
                        className="ml-2 inline-flex items-center gap-0.5 text-xs text-fg-subtle hover:text-fg"
                      >
                        post <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : null}
                  </td>
                  <td data-label="Posted" className="py-2 pr-3 text-xs text-fg-muted">
                    {r.posted_at ? formatWhen(r.posted_at) : '–'}
                  </td>
                  <td data-label="Views" className="py-2 text-right tabular-nums">
                    {formatNumber(r.result?.views)}
                  </td>
                  <td data-label="Watched" className="py-2 text-right tabular-nums">
                    {r.result?.retention_pct === null || r.result?.retention_pct === undefined
                      ? '–'
                      : `${formatNumber(r.result.retention_pct)}%`}
                  </td>
                  <td data-label="Shares" className="py-2 text-right tabular-nums">
                    {formatNumber(r.result?.shares)}
                  </td>
                  <td data-label="Saves" className="py-2 text-right tabular-nums">
                    {formatNumber(r.result?.saves)}
                  </td>
                  <td data-label="Follows" className="py-2 text-right tabular-nums">
                    {formatNumber(r.result?.follows)}
                  </td>
                  <td className="py-2 pl-3 text-right">
                    <Button
                      size="sm"
                      variant={r.result ? 'ghost' : 'accent'}
                      onClick={() => setNumbers(r.id)}
                    >
                      <BarChart3 className="h-4 w-4" /> {r.result ? 'Update' : 'Add'}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="text-sm text-fg-muted">Nothing posted yet.</p>
        )}
      </Card>
      <ResultsDialog reelId={numbers} onClose={() => setNumbers(null)} onDone={reload} />
    </div>
  );
}
