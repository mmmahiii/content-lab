'use client';

import {
  Compass,
  Eye,
  FlaskConical,
  GraduationCap,
  ImagePlus,
  Loader2,
  Shuffle,
  Sparkles,
  Target,
  Zap,
} from 'lucide-react';
import Link from 'next/link';
import { useMemo, useRef, useState } from 'react';

import { LearnReportCard } from '@/components/npc/learn-report';
import { NpcAvatar } from '@/components/npc/avatar';
import {
  Card,
  CardTitle,
  Notice,
  PageHeader,
  Pill,
  Skeleton,
  inputClass,
} from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { pence, sendJson, useFactory } from '@/lib/factory';
import { uploadScreenshots, type HookDropResult, type LearningResponse } from '@/lib/studio';

const MODE_ICON: Record<string, typeof Target> = {
  exploit: Target,
  explore: Compass,
  mutation: FlaskConical,
  chaos: Zap,
  remix: Shuffle,
};

const EXAMPLE = `nobody tells you this about crispy tacos
POV: you finally made restaurant rice at home
stop doing this with your cast iron pan
3 sauces ranked worst to best
why does nobody salt pasta water properly?`;

export function LearnView() {
  const data = useFactory<LearningResponse>('/studio/learning', 15000);
  const notify = useToast();
  const [text, setText] = useState('');
  const [who, setWho] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<HookDropResult | null>(null);
  const lines = useMemo(
    () =>
      text
        .split('\n')
        .map((l) => l.trim())
        .filter((l) => l.length > 3).length,
    [text],
  );

  async function feed() {
    setBusy(true);
    try {
      const out = await sendJson<HookDropResult>('/eyes/hooks', 'POST', {
        text,
        npc_id: who && !who.startsWith('niche:') ? who : null,
        niche: who.startsWith('niche:') ? who.slice(6) : '',
      });
      setResult(out);
      if (out.added) setText('');
      data.reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  }

  const d = data.data;
  return (
    <>
      <PageHeader
        title="Learning"
        subtitle="Feed the NPCs in bulk: paste 100 hooks at a time, as many times a day as you like. They're sorted in about a second for free, the NPCs learn straight away, and each one tells you what it learned and how its next videos change."
        actions={<Pill tone="approved">Works</Pill>}
      />
      {data.error && !d ? <Notice tone="danger">{data.error}</Notice> : null}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-5">
          <Card>
            <CardTitle
              hint={lines ? `${lines} line${lines === 1 ? '' : 's'}` : 'one hook per line'}
            >
              Hook drop
            </CardTitle>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={9}
              placeholder={`Paste hooks here, one per line. Numbers, bullets, @handles and like counts are cleaned up for you.\n\n${EXAMPLE}`}
              className={`${inputClass} font-mono text-[13px] leading-relaxed`}
            />
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <label className="text-xs text-fg-muted" htmlFor="who">
                For
              </label>
              <select
                id="who"
                value={who}
                onChange={(e) => setWho(e.target.value)}
                className={`${inputClass} w-auto py-1.5`}
              >
                <option value="">Every NPC (any topic)</option>
                {d?.npcs.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name} ({n.niches.join(', ') || 'any'})
                  </option>
                ))}
              </select>
              <div className="flex-1" />
              {!text ? (
                <Button size="sm" variant="ghost" onClick={() => setText(EXAMPLE)}>
                  Try an example
                </Button>
              ) : null}
              <Button variant="accent" onClick={feed} disabled={busy || !lines}>
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <GraduationCap className="h-4 w-4" />
                )}
                Feed {lines || ''} hook{lines === 1 ? '' : 's'} and learn
              </Button>
            </div>
            <p className="mt-3 text-xs text-fg-subtle">
              Got screenshots instead? Drop them in the box below, or on the{' '}
              <Link href="/eyes" className="underline">
                Eyes
              </Link>{' '}
              page: it reads the hook, likes and views off each one (about 0.05p each with a key).
              Snapshots of whole reels (several frames) are planned, not built yet.
            </p>
          </Card>

          <ScreenshotDrop npcIds={d?.npcs.map((n) => n.id) ?? []} onDone={() => data.reload()} />

          {result ? (
            <Card>
              <CardTitle
                hint={result.read_by === 'ai' ? 'sorted by AI (under 1p)' : 'sorted by free rules'}
              >
                Just learned
              </CardTitle>
              <p className="mb-3 text-sm">
                Added <b>{result.added}</b> hooks
                {result.duplicates ? ` (${result.duplicates} were already in the pile)` : ''}
                {result.niche ? ` for ${result.niche}` : ''}.
              </p>
              <div className="mb-4 flex flex-wrap gap-1.5">
                {result.shapes.map((s) => (
                  <span key={s.id} className="rounded-full border border-line px-2 py-0.5 text-xs">
                    {s.label} <b className="tabular-nums">{s.count}</b>
                  </span>
                ))}
              </div>
              {result.reports.length ? (
                <div className="space-y-5">
                  {result.reports.map((r) => {
                    const npc = d?.npcs.find((n) => n.id === r.npc_id);
                    return (
                      <div key={r.npc_id} className="rounded-xl border border-line p-4">
                        <div className="mb-3 flex items-center gap-3">
                          {npc ? <NpcAvatar look={npc.look} size={44} /> : null}
                          <Link href={`/npcs/${r.npc_id}`} className="font-bold hover:underline">
                            {r.name}
                          </Link>
                        </div>
                        <LearnReportCard report={r.report} name={r.name} />
                      </div>
                    );
                  })}
                </div>
              ) : result.added ? (
                <p className="text-xs text-fg-subtle">
                  No NPC matches that topic yet, so the hooks wait in the pile for the next Learn.
                </p>
              ) : null}
            </Card>
          ) : null}

          {!result && d ? (
            <Card>
              <CardTitle>Each NPC&apos;s latest lesson</CardTitle>
              <div className="space-y-5">
                {d.npcs.map((n) => (
                  <div key={n.id} className="rounded-xl border border-line p-4">
                    <div className="mb-3 flex items-center gap-3">
                      <NpcAvatar look={n.look} size={44} />
                      <Link href={`/npcs/${n.id}`} className="font-bold hover:underline">
                        {n.name}
                      </Link>
                      <span className="text-xs text-fg-subtle">learned {n.learn_count}×</span>
                    </div>
                    {n.report ? (
                      <LearnReportCard report={n.report} name={n.name} />
                    ) : (
                      <p className="text-xs text-fg-subtle">
                        Hasn&apos;t learned yet. Feed some hooks above, or press Learn in its room.
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
          {!d && !data.error ? <Skeleton className="h-72" /> : null}
        </div>

        <div className="space-y-5">
          {d ? (
            <Card>
              <CardTitle hint={`${d.hooks.pasted} pasted · ${d.hooks.screenshots} screenshots`}>
                The hook pile
              </CardTitle>
              <div className="mb-3 flex items-baseline gap-2">
                <span className="text-3xl font-bold tabular-nums">{d.hooks.total}</span>
                <span className="text-xs text-fg-subtle">
                  hooks studied{d.hooks.new ? `, ${d.hooks.new} in the last day` : ''}
                </span>
              </div>
              {d.hooks.top_shapes.length ? (
                <div className="space-y-2">
                  {d.hooks.top_shapes.map((s) => (
                    <div key={s.id}>
                      <div className="flex justify-between text-xs">
                        <span>{s.label}</span>
                        <span className="tabular-nums text-fg-muted">{s.pct}%</span>
                      </div>
                      <div className="mt-0.5 h-1.5 overflow-hidden rounded-full bg-white/5">
                        <div
                          className="h-full rounded-full bg-accent"
                          style={{ width: `${s.pct}%` }}
                        />
                      </div>
                      {s.examples[0] ? (
                        <p className="mt-0.5 truncate text-[11px] italic text-fg-subtle">
                          “{s.examples[0]}”
                        </p>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-fg-subtle">Empty. Paste your first pile of hooks.</p>
              )}
              {d.hooks.findings.length ? (
                <ul className="mt-3 space-y-1 border-t border-line pt-3 text-xs text-fg-muted">
                  {d.hooks.findings.map((f) => (
                    <li key={f}>• {f}</li>
                  ))}
                </ul>
              ) : null}
            </Card>
          ) : null}

          <Card>
            <CardTitle>How fast</CardTitle>
            <ul className="space-y-2 text-xs text-fg-muted">
              <li className="flex gap-2">
                <Zap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                100 pasted hooks: sorted by shape in about a second, free. With a ChatGPT or Claude
                key, one extra read of the whole pile costs well under 1p.
              </li>
              <li className="flex gap-2">
                <Eye className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                100 screenshots on the Eyes page: read in the background, about 5p for all 100.
              </li>
              <li className="flex gap-2">
                <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                The NPCs learn the moment a pile lands. Their very next batch uses it: you can see
                the hook plan in Create, step 6.
              </li>
            </ul>
            {d?.cost ? (
              <p className="mt-3 border-t border-line pt-3 text-xs text-fg-muted">
                Watching and learning cost{' '}
                <span className="font-medium text-fg">{pence(d.cost.total_gbp)}</span> this month
                (Eyes {pence(d.cost.eyes)}, hook piles {pence(d.cost.hooks)}, NPC chat and Learn{' '}
                {pence(d.cost.npcs)}). It counts toward the monthly cap, never toward a reel&apos;s
                10p limit.
              </p>
            ) : null}
          </Card>

          {d ? (
            <Card>
              <CardTitle hint="how the NPCs pick what to make">Modes</CardTitle>
              <div className="space-y-2">
                {d.modes.map((m) => {
                  const Icon = MODE_ICON[m.id] ?? Target;
                  const later = m.status !== 'works';
                  return (
                    <div
                      key={m.id}
                      className={`rounded-lg border p-2.5 ${later ? 'border-dashed border-line opacity-70' : 'border-line'}`}
                    >
                      <div className="flex items-center gap-2">
                        <Icon className={`h-4 w-4 ${later ? 'text-fg-subtle' : 'text-accent'}`} />
                        <span className="text-sm font-semibold">{m.label}</span>
                        <span className="flex-1" />
                        <Pill tone={later ? 'neutral' : 'approved'}>
                          {later ? 'Later' : 'Works'}
                        </Pill>
                      </div>
                      <p className="mt-1 text-xs text-fg-muted">{m.what}</p>
                    </div>
                  );
                })}
              </div>
            </Card>
          ) : null}
        </div>
      </div>
    </>
  );
}

function ScreenshotDrop({ npcIds, onDone }: { npcIds: string[]; onDone: () => void }) {
  const notify = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const [added, setAdded] = useState(0);
  const [teaching, setTeaching] = useState(false);

  async function send(files: File[]) {
    const images = files.filter((f) => f.type.startsWith('image/'));
    if (!images.length) return;
    setProgress([0, images.length]);
    try {
      const n = await uploadScreenshots(images, 'bulk drop', (d, t) => setProgress([d, t]));
      setAdded((a) => a + n);
      onDone();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setProgress(null);
    }
  }

  async function teach() {
    setTeaching(true);
    try {
      for (const id of npcIds) await sendJson(`/npcs/${id}/learn`, 'POST', {});
      notify('The NPCs learned from everything new', 'success');
      onDone();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setTeaching(false);
    }
  }

  return (
    <Card>
      <CardTitle hint="reads hook, likes and views off each one">Screenshot drop</CardTitle>
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          send(Array.from(e.dataTransfer.files));
        }}
        className={`flex w-full flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed px-4 py-6 text-sm ${over ? 'border-accent bg-accent/5' : 'border-line hover:border-line-strong'}`}
      >
        <ImagePlus className="h-5 w-5 text-fg-muted" />
        {progress ? (
          <span>
            Uploading {progress[0]} of {progress[1]}…
          </span>
        ) : (
          <span>Drop up to 100 screenshots of reels here, or click to choose</span>
        )}
        <span className="text-xs text-fg-subtle">
          About 0.05p each to read with your Claude key. They&apos;re read in the background.
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(e) => {
          send(Array.from(e.target.files ?? []));
          e.target.value = '';
        }}
      />
      {added ? (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <span>
            {added} screenshot{added === 1 ? '' : 's'} added. When the Eyes have read them (see{' '}
            <Link href="/eyes" className="underline">
              Eyes
            </Link>
            ), teach the NPCs:
          </span>
          <Button size="sm" variant="accent" onClick={teach} disabled={teaching}>
            {teaching ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <GraduationCap className="h-4 w-4" />
            )}
            Learn now
          </Button>
        </div>
      ) : null}
    </Card>
  );
}
