'use client';

import {
  Compass,
  Eye,
  FlaskConical,
  ClipboardPaste,
  GraduationCap,
  Loader2,
  Shuffle,
  Sparkles,
  Target,
  X,
  Zap,
} from 'lucide-react';
import Link from 'next/link';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { Recording } from './recording';
import { PatternLibrary } from '@/components/lab/patterns';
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
import { factoryFetch, pence, sendJson, useFactory, type Sighting } from '@/lib/factory';
import {
  uploadScreenshots,
  type HookDropResult,
  type LearnReport,
  type LearningResponse,
  type UploadedShot,
} from '@/lib/studio';

import { ScrollCard } from './scroll-card';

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
  const [result, setResult] = useState<HookDropResult | null>(null);

  const d = data.data;
  return (
    <>
      <PageHeader
        title="Learning"
        subtitle="Feed the NPCs in bulk: paste hooks or screenshots of reels straight into the box (Ctrl+V), as many as you like, as often as you like. The NPCs learn straight away, and each one tells you what it learned and how its next videos change."
        actions={<Pill tone="approved">Works</Pill>}
      />
      {data.error && !d ? <Notice tone="danger">{data.error}</Notice> : null}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-5">
          <ScrollCard />
          <DropBox
            npcs={d?.npcs ?? []}
            onLearned={(out) => {
              setResult(out);
              data.reload();
            }}
          />
          <Recording onLearned={data.reload} />

          {result ? (
            <Card>
              <CardTitle
                hint={result.read_by === 'ai' ? 'sorted by AI (under 1p)' : 'sorted by free rules'}
              >
                Just learned
              </CardTitle>
              <p className="mb-3 text-sm">
                {result.added || !result.screenshots ? (
                  <>
                    Added <b>{result.added}</b> hooks
                    {result.duplicates ? ` (${result.duplicates} were already in the pile)` : ''}
                    {result.niche ? ` for ${result.niche}` : ''}.{' '}
                  </>
                ) : null}
                {result.screenshots ? (
                  <>
                    Read <b>{result.screenshots}</b> screenshot
                    {result.screenshots === 1 ? '' : 's'} (see each reading on{' '}
                    <Link href="/eyes" className="underline">
                      Eyes
                    </Link>
                    ).
                  </>
                ) : null}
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
              ) : result.added || result.screenshots ? (
                <p className="text-xs text-fg-subtle">
                  No NPC matches that topic yet, so the hooks wait in the pile for the next Learn.
                </p>
              ) : null}
            </Card>
          ) : null}

          <PatternLibrary refresh={d} />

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
              <CardTitle
                hint={`${d.hooks.pasted} pasted · ${d.hooks.screenshots} screenshots · ${d.hooks.watchlist ?? 0} watchlist · ${d.hooks.feed ?? 0} scrolled`}
              >
                The hook pile
              </CardTitle>
              <div className="mb-3 flex items-baseline gap-2">
                <span className="text-3xl font-bold tabular-nums">{d.hooks.total}</span>
                <span className="text-xs text-fg-subtle">
                  hooks studied{d.hooks.new ? `, ${d.hooks.new} in the last day` : ''}
                </span>
              </div>
              <p className="mb-3 text-xs text-fg-muted">
                These percentages show what you shared. In the next 20 videos, no opening style gets
                more than 8 spots. At least 6 try something new or less common, even if every
                screenshot shows a list.
              </p>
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
                100 pasted screenshots: read in the background, about 5p for all 100. The NPCs learn
                as soon as the last one is read.
              </li>
              <li className="flex gap-2">
                <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                The NPCs learn the moment a pile lands. Their very next batch uses it: you can see
                the hook plan in Create, under Angles, when making text reels.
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

interface Shot {
  key: string;
  file: File;
  url: string;
}

type Stage =
  | { kind: 'idle' }
  | { kind: 'hooks' }
  | { kind: 'upload'; done: number; total: number }
  | { kind: 'reading'; done: number; total: number }
  | { kind: 'learning' };

const MAX_SHOTS = 100;

/* One box for everything: type or paste hooks as text, and paste screenshots straight in
   with Ctrl+V (or drag them on). Screenshots show as thumbnails inside the box. One press
   sorts the hooks, sends the screenshots to be read, waits for the reading, and has the
   NPCs learn from all of it. */
function DropBox({
  npcs,
  onLearned,
}: {
  npcs: LearningResponse['npcs'];
  onLearned: (out: HookDropResult) => void;
}) {
  const notify = useToast();
  const box = useRef<HTMLDivElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [text, setText] = useState('');
  const [who, setWho] = useState('');
  const [shots, setShots] = useState<Shot[]>([]);
  const [over, setOver] = useState(false);
  const [stage, setStage] = useState<Stage>({ kind: 'idle' });
  const busy = stage.kind !== 'idle';
  const lines = useMemo(
    () =>
      text
        .split('\n')
        .map((l) => l.trim())
        .filter((l) => l.length > 3).length,
    [text],
  );

  const busyRef = useRef(false);
  busyRef.current = busy;
  const addImages = useCallback(
    (files: File[]) => {
      // While a batch is being sent, new screenshots would be lost when it finishes.
      if (busyRef.current) return false;
      const images = files.filter((f) => f.type.startsWith('image/'));
      if (!images.length) return false;
      setShots((prev) => {
        const room = MAX_SHOTS - prev.length;
        if (images.length > room) notify(`Up to ${MAX_SHOTS} screenshots at a time`, 'danger');
        const fresh = images.slice(0, Math.max(0, room)).map((file, i) => ({
          key: `${Date.now()}-${prev.length + i}`,
          file,
          url: URL.createObjectURL(file),
        }));
        return [...prev, ...fresh];
      });
      return true;
    },
    [notify],
  );

  // Ctrl+V anywhere on the page drops pasted screenshots into the box, unless you're
  // typing in some other field.
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && box.current?.contains(target)) return; // the box handles its own paste
      if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
      const files = Array.from(e.clipboardData?.files ?? []);
      if (addImages(files)) {
        e.preventDefault();
        box.current?.querySelector('textarea')?.focus();
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [addImages]);

  // Free the thumbnails' memory when the page closes.
  const shotsRef = useRef(shots);
  shotsRef.current = shots;
  useEffect(() => () => shotsRef.current.forEach((s) => URL.revokeObjectURL(s.url)), []);

  const removeShot = (key: string) =>
    setShots((prev) => {
      const gone = prev.find((s) => s.key === key);
      if (gone) URL.revokeObjectURL(gone.url);
      return prev.filter((s) => s.key !== key);
    });

  /* Waits until every screenshot has finished reading. A repeat of an old screenshot comes
     back from the upload already read, so only the ones still reading are polled. Returns how
     many were read, and the first problem with any that couldn't be (no key, cap reached…). */
  async function waitForReading(shots: UploadedShot[]) {
    const final = new Map(shots.filter((s) => s.status !== 'reading').map((s) => [s.id, s]));
    const started = Date.now();
    // About a second or two per screenshot; give up waiting after 10 minutes (they keep
    // being read in the background, and the NPCs pick them up on their next Learn).
    while (final.size < shots.length && Date.now() - started < 10 * 60 * 1000) {
      setStage({ kind: 'reading', done: final.size, total: shots.length });
      await new Promise((r) => setTimeout(r, 2000));
      const eyes = await factoryFetch<{ sightings: Sighting[] }>('/eyes');
      for (const s of eyes.sightings)
        if (s.status !== 'reading' && shots.some((x) => x.id === s.id)) final.set(s.id, s);
    }
    const done = [...final.values()];
    return {
      read: done.filter((s) => s.status === 'read' || s.status === 'not_a_reel').length,
      stillReading: shots.length - done.length,
      problem: done.find((s) => s.status === 'waiting' || s.status === 'failed')?.error ?? null,
    };
  }

  async function feed() {
    const npcId = who || null;
    let screenshotsRead = 0;
    let out: HookDropResult = {
      drop_id: '',
      added: 0,
      duplicates: 0,
      niche: '',
      shapes: [],
      read_by: 'rules',
      reports: [],
    };
    try {
      if (lines) {
        setStage({ kind: 'hooks' });
        out = await sendJson<HookDropResult>('/eyes/hooks', 'POST', {
          text,
          npc_id: npcId,
          niche: '',
          // If screenshots are coming too, learn once at the end from everything.
          learn: !shots.length,
        });
        setText('');
      }
      if (shots.length) {
        const files = shots.map((s) => s.file);
        setStage({ kind: 'upload', done: 0, total: files.length });
        const sent = shots;
        const uploaded = await uploadScreenshots(files, 'pasted on Learning', (d, t) =>
          setStage({ kind: 'upload', done: d, total: t }),
        );
        sent.forEach((s) => URL.revokeObjectURL(s.url));
        setShots((prev) => prev.filter((s) => !sent.includes(s)));
        const { read, stillReading, problem } = await waitForReading(uploaded);
        if (problem) {
          const skipped = uploaded.length - read - stillReading;
          notify(
            `${skipped} screenshot${skipped === 1 ? '' : 's'} couldn't be read: ${problem} You can read ${skipped === 1 ? 'it' : 'them'} again on the Eyes page.`,
            'danger',
          );
        }
        if (stillReading)
          notify(
            'Some screenshots are still being read; the NPCs will pick them up on their next Learn.',
          );
        screenshotsRead = read;
        setStage({ kind: 'learning' });
        const targets = npcId ? npcs.filter((n) => n.id === npcId) : npcs;
        const reports: HookDropResult['reports'] = [];
        for (const n of targets) {
          const learned = await sendJson<{ report: LearnReport }>(
            `/npcs/${n.id}/learn`,
            'POST',
            {},
          );
          reports.push({ npc_id: n.id, name: n.name, report: learned.report });
        }
        out = { ...out, screenshots: screenshotsRead, reports };
      }
      onLearned(out);
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setStage({ kind: 'idle' });
    }
  }

  const what = [
    lines ? `${lines} hook${lines === 1 ? '' : 's'}` : '',
    shots.length ? `${shots.length} screenshot${shots.length === 1 ? '' : 's'}` : '',
  ]
    .filter(Boolean)
    .join(' + ');
  const status =
    stage.kind === 'hooks'
      ? 'Sorting the hooks…'
      : stage.kind === 'upload'
        ? `Sending screenshots ${stage.done} of ${stage.total}…`
        : stage.kind === 'reading'
          ? `Reading screenshots ${stage.done} of ${stage.total}…`
          : stage.kind === 'learning'
            ? 'The NPCs are learning…'
            : '';

  return (
    <Card>
      <CardTitle hint={what || 'paste hooks or screenshots'}>Drop box</CardTitle>
      <div
        ref={box}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          addImages(Array.from(e.dataTransfer.files));
        }}
        className={`overflow-hidden rounded-xl border bg-ink transition-colors focus-within:border-line-strong ${over ? 'border-accent bg-accent/5' : 'border-line'}`}
      >
        <textarea
          value={text}
          disabled={busy}
          onChange={(e) => setText(e.target.value)}
          onPaste={(e) => {
            const hadImages = addImages(Array.from(e.clipboardData.files));
            // Keep any text that came with the picture; only stop the paste of a bare image.
            if (hadImages && !e.clipboardData.getData('text/plain')) e.preventDefault();
          }}
          rows={shots.length ? 5 : 8}
          placeholder={`Paste here with Ctrl+V: screenshots of reels, or hooks as text (one per line). Mix both if you like.\n\n${EXAMPLE}`}
          className="block w-full resize-y bg-transparent px-4 py-3 font-mono text-[13px] leading-relaxed text-fg outline-none placeholder:text-fg-subtle"
        />
        {shots.length ? (
          <div className="border-t border-line p-3">
            <div className="grid grid-cols-[repeat(auto-fill,minmax(72px,1fr))] gap-2">
              {shots.map((s) => (
                <div
                  key={s.key}
                  className="group relative aspect-[9/16] overflow-hidden rounded-lg border border-line bg-black"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={s.url} alt="Pasted screenshot" className="h-full w-full object-cover" />
                  {busy ? null : (
                    <button
                      type="button"
                      aria-label="Remove this screenshot"
                      onClick={() => removeShot(s.key)}
                      className="absolute right-1 top-1 rounded-full bg-black/70 p-1 text-white opacity-80 hover:opacity-100"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>
        ) : null}
        <div className="flex items-center gap-2 border-t border-line px-3 py-2 text-xs text-fg-subtle">
          <ClipboardPaste className="h-3.5 w-3.5 shrink-0" />
          <span className="flex-1">
            Screenshots: about 0.05p each to read. Hooks as text: free. You can also drag files in,
            or{' '}
            <button
              type="button"
              className="underline hover:text-fg"
              onClick={() => picker.current?.click()}
              disabled={busy}
            >
              choose files
            </button>
            .
          </span>
          {shots.length && !busy ? (
            <button
              type="button"
              className="underline hover:text-fg"
              onClick={() => {
                shots.forEach((s) => URL.revokeObjectURL(s.url));
                setShots([]);
              }}
            >
              Clear screenshots
            </button>
          ) : null}
        </div>
      </div>
      <input
        ref={picker}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(e) => {
          addImages(Array.from(e.target.files ?? []));
          e.target.value = '';
        }}
      />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label className="text-xs text-fg-muted" htmlFor="who">
          For
        </label>
        <select
          id="who"
          value={who}
          disabled={busy}
          onChange={(e) => setWho(e.target.value)}
          className={`${inputClass} w-auto py-1.5`}
        >
          <option value="">Every NPC (any topic)</option>
          {npcs.map((n) => (
            <option key={n.id} value={n.id}>
              {n.name} ({n.niches.join(', ') || 'any'})
            </option>
          ))}
        </select>
        <div className="flex-1" />
        {status ? <span className="text-xs text-fg-muted">{status}</span> : null}
        {!text && !shots.length && !busy ? (
          <Button size="sm" variant="ghost" onClick={() => setText(EXAMPLE)}>
            Try an example
          </Button>
        ) : null}
        <Button variant="accent" onClick={feed} disabled={busy || (!lines && !shots.length)}>
          {busy ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <GraduationCap className="h-4 w-4" />
          )}
          {what ? `Learn from ${what}` : 'Learn'}
        </Button>
      </div>
    </Card>
  );
}
