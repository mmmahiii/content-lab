'use client';

import { ArrowRight, Compass, GraduationCap, Target, Wrench } from 'lucide-react';

import { timeAgo } from '@/lib/factory';
import type { HookPlanItem, LearnReport } from '@/lib/studio';

/**
 * "What I learned, and what changes": the card an NPC shows after it learns. Three columns
 * read left to right: what it studied, what it learned, how the next videos change.
 */
export function LearnReportCard({
  report,
  name,
  compact = false,
}: {
  report: LearnReport;
  name?: string;
  compact?: boolean;
}) {
  const s = report.studied;
  const studied = [
    s.new_hooks ? `${s.new_hooks} new hooks` : null,
    s.eyes_new ? `${s.eyes_new} new Eyes screenshots` : null,
    s.videos ? `${s.videos} of ${name ? `${name}'s` : 'my'} videos` : null,
    s.results ? `${s.results} results` : null,
  ].filter(Boolean);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
        <GraduationCap className="h-4 w-4 text-accent" />
        <span>
          Studied {studied.length ? studied.join(', ') : 'nothing new'}
          {s.hooks_total ? ` (${s.hooks_total} hooks in the pile)` : ''} · {timeAgo(report.at)}
        </span>
      </div>
      <div className={compact ? 'space-y-4' : 'grid gap-4 md:grid-cols-3'}>
        <section>
          <h4 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-fg-muted">
            <GraduationCap className="h-3.5 w-3.5" /> What I learned
          </h4>
          <ul className="space-y-1.5 text-sm">
            {report.learned.slice(0, compact ? 4 : 6).map((l, i) => (
              <li key={i} className="rounded-lg bg-white/5 px-2.5 py-1.5 leading-snug">
                {l}
              </li>
            ))}
          </ul>
          {report.hook_moves.length ? (
            <div className="mt-2 space-y-1">
              {report.hook_moves.slice(0, 3).map((m) => (
                <div key={m.label} className="flex items-center gap-2 text-xs text-fg-muted">
                  <span className="w-28 truncate">{m.label}</span>
                  <span className="tabular-nums">{m.before}%</span>
                  <ArrowRight className="h-3 w-3" />
                  <span
                    className={`font-semibold tabular-nums ${m.after > m.before ? 'text-signal' : 'text-danger'}`}
                  >
                    {m.after}%
                  </span>
                </div>
              ))}
            </div>
          ) : null}
        </section>
        <section>
          <h4 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-fg-muted">
            <Target className="h-3.5 w-3.5" /> How my next {report.next_count} videos open
          </h4>
          {report.hook_plan.length ? (
            <HookPlanBar plan={report.hook_plan} />
          ) : (
            <p className="text-xs text-fg-subtle">No hooks yet. Paste some on the Learning page.</p>
          )}
          {report.formats.length ? (
            <div className="mt-3">
              <div className="mb-1 text-[11px] font-semibold text-fg-muted">
                Formats in the next {report.next_count}{' '}
                {report.formats_changed ? '(changed)' : '(no change yet)'}
              </div>
              <div className="space-y-0.5">
                {report.formats.slice(0, compact ? 5 : 8).map((f) => (
                  <div key={f.id} className="flex items-center gap-2 text-xs">
                    <span className="min-w-0 flex-1 truncate text-fg-muted">{f.name}</span>
                    <span className="tabular-nums text-fg-subtle">{f.before}</span>
                    <ArrowRight className="h-3 w-3 text-fg-subtle" />
                    <span
                      className={`w-5 text-right font-semibold tabular-nums ${f.after > f.before ? 'text-signal' : f.after < f.before ? 'text-danger' : ''}`}
                    >
                      {f.after}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </section>
        <section>
          <h4 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-fg-muted">
            <Wrench className="h-3.5 w-3.5" /> How I use it
          </h4>
          <ul className="space-y-1.5 text-xs text-fg-muted">
            {report.how_applied.map((h) => (
              <li key={h} className="flex gap-1.5">
                <ArrowRight className="mt-0.5 h-3 w-3 shrink-0 text-accent" />
                {h}
              </li>
            ))}
          </ul>
          {report.top_shapes[0]?.examples.length ? (
            <div className="mt-3">
              <div className="mb-1 text-[11px] font-semibold text-fg-muted">
                Example hooks the writer sees (shape only, never copied)
              </div>
              {report.top_shapes[0].examples.slice(0, 2).map((e) => (
                <p key={e} className="truncate text-xs italic text-fg-subtle">
                  “{e}”
                </p>
              ))}
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}

const SHAPE_COLORS = [
  '#ffe135',
  '#5ab0ff',
  '#a78bfa',
  '#f5b44a',
  '#4ade80',
  '#f472b6',
  '#67e8f9',
  '#fb923c',
];

export function HookPlanBar({ plan }: { plan: HookPlanItem[] }) {
  const total = plan.reduce((a, p) => a + p.count, 0) || 1;
  const exploring = plan.filter((p) => p.why === 'explore').reduce((a, p) => a + p.count, 0);
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-full bg-white/5">
        {plan.map((p, i) => (
          <div
            key={p.id}
            title={`${p.label}: ${p.count}`}
            style={{
              width: `${(100 * p.count) / total}%`,
              background:
                p.why === 'proven'
                  ? SHAPE_COLORS[i % SHAPE_COLORS.length]
                  : 'repeating-linear-gradient(45deg,#3a3a48 0 4px,#24242e 4px 8px)',
            }}
          />
        ))}
      </div>
      <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1">
        {plan.map((p, i) => (
          <div key={p.id} className="flex items-center gap-1.5 text-xs">
            {p.why === 'proven' ? (
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ background: SHAPE_COLORS[i % SHAPE_COLORS.length] }}
              />
            ) : (
              <Compass className="h-3 w-3 shrink-0 text-fg-subtle" />
            )}
            <span
              className={`min-w-0 flex-1 truncate ${p.why === 'proven' ? '' : 'text-fg-subtle'}`}
            >
              {p.label}
            </span>
            <span className="tabular-nums text-fg-muted">{p.count}</span>
          </div>
        ))}
      </div>
      <p className="mt-1.5 text-[11px] text-fg-subtle">
        Colour shows familiar openings. <Compass className="inline h-3 w-3" /> marks the {exploring}{' '}
        of {total} videos trying new or less common openings.
      </p>
    </div>
  );
}
