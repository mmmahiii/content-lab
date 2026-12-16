'use client';

import {
  Check,
  Clapperboard,
  GraduationCap,
  Loader2,
  Plus,
  RefreshCw,
  Shuffle,
  Sparkles,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';

import { NpcAvatar } from '@/components/npc/avatar';
import { HookPlanBar } from '@/components/npc/learn-report';
import { Card, Notice, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import { gbp, pence, sendJson, useFactory } from '@/lib/factory';
import {
  KIND_STYLE,
  STATUS_BADGE,
  type BatchResult,
  type CreationKind,
  type KindsResponse,
  type NpcSummary,
  type HookPlanItem,
  type BatchPreview,
} from '@/lib/studio';

const TOPIC_IDEAS: Record<string, string[]> = {
  cooking: [
    'crispy chipotle beef tacos',
    'one-pan dinners under £3',
    'creamy sauces that save boring food',
    'things to do with leftover rice',
  ],
  comics: [
    'villain origin stories',
    'the most overpowered heroes',
    'costume changes nobody noticed',
    'the worst movie adaptations',
  ],
  visionary: [
    'the quiet years before success',
    'habits of people who build things',
    'saying no to good ideas',
    'starting with nothing',
  ],
};
const THEME_IDEAS = [
  'same opening line every time',
  'end on a question',
  'a recurring character',
  'one colour in every shot',
  'a running joke',
  'always show the price',
];
const PRESETS = [5, 20, 50, 100];

export function BatchBuilder() {
  const params = useSearchParams();
  const notify = useToast();
  const npcs = useFactory<{ npcs: NpcSummary[] }>('/npcs');
  const [npcId, setNpcId] = useState<string | null>(params.get('npc'));
  const npc = npcs.data?.npcs.find((n) => n.id === npcId) ?? null;
  const [pageId, setPageId] = useState<string | null>(null);
  const kindsData = useFactory<KindsResponse>(
    pageId ? `/studio/kinds?page_id=${pageId}` : '/studio/kinds',
  );
  const [kinds, setKinds] = useState<Set<CreationKind>>(new Set(['text', 'animation', 'real']));
  const toggleKind = (k: CreationKind) => {
    const next = new Set(kinds);
    if (next.has(k) && next.size > 1) next.delete(k);
    else next.add(k);
    setKinds(next);
  };
  const [topic, setTopic] = useState(params.get('topic') ?? '');
  const [themes, setThemes] = useState<string[]>(
    params.get('themes')?.split('|').filter(Boolean) ?? [],
  );
  const [theme, setTheme] = useState('');
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [showAll, setShowAll] = useState(false);
  const [angles, setAngles] = useState<string[]>([]);
  const [hookPlan, setHookPlan] = useState<{ plan: HookPlanItem[]; npc: string } | null>(null);
  const [angle, setAngle] = useState('');
  const [count, setCount] = useState(Number(params.get('count')) || 20);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<BatchResult | null>(null);

  // Default the NPC and page.
  useEffect(() => {
    if (!npcs.data?.npcs.length) return;
    if (!npcId) setNpcId(npcs.data.npcs[0].id);
  }, [npcs.data, npcId]);
  useEffect(() => {
    if (npc && (!pageId || !npc.pages.some((p) => p.id === pageId)))
      setPageId(npc.pages[0]?.id ?? null);
  }, [npc, pageId]);
  const page = npc?.pages.find((p) => p.id === pageId) ?? null;
  // The NPC's standing themes come and go with the NPC; themes you typed stay.
  const [npcDefaults, setNpcDefaults] = useState<string[]>([]);
  useEffect(() => {
    const next = npc?.themes ?? [];
    setThemes((t) => Array.from(new Set([...t.filter((x) => !npcDefaults.includes(x)), ...next])));
    setNpcDefaults(next);
  }, [npc?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const templates = useMemo(() => {
    const all = kindsData.data?.templates ?? [];
    return all.filter((t) => kinds.has(t.kind) && (showAll || t.recommended));
  }, [kindsData.data, kinds, showAll]);
  useEffect(() => {
    setPicked(new Set(templates.filter((t) => t.recommended).map((t) => t.id)));
  }, [templates]);

  async function suggestAngles() {
    if (!topic.trim()) return;
    try {
      const out = await sendJson<{
        angles: string[];
        by: string;
        hook_plan?: HookPlanItem[];
        npc?: string;
      }>('/studio/angles', 'POST', {
        topic,
        count: Math.max(count, 12),
        page_id: pageId,
      });
      setAngles(out.angles);
      setHookPlan(
        out.by === 'learned' && out.hook_plan ? { plan: out.hook_plan, npc: out.npc ?? '' } : null,
      );
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  }
  useEffect(() => {
    const t = setTimeout(() => {
      if (topic.trim().length > 2) suggestAngles();
    }, 600);
    return () => clearTimeout(t);
  }, [topic]); // eslint-disable-line react-hooks/exhaustive-deps

  const chosen = templates.filter((t) => picked.has(t.id));
  const kindInfo = useMemo(() => kindsData.data?.kinds ?? [], [kindsData.data]);
  const typicalEach = useMemo(() => {
    if (!chosen.length) return 0.03;
    const costs = chosen.map((t) => kindInfo.find((k) => k.id === t.kind)?.typical_gbp ?? 0.06);
    return costs.reduce((a, b) => a + b, 0) / costs.length;
  }, [chosen, kindInfo]);
  const cap = kindsData.data?.reel_cap_gbp ?? 0.1;
  const spend = kindsData.data?.spend;
  const left = spend ? Math.max(0, spend.cap_gbp - spend.spent_gbp) : null;

  // A free preview of the batch, video by video, so you can see the spread before making it.
  const [preview, setPreview] = useState<BatchPreview | null>(null);
  const previewKey = JSON.stringify([
    pageId,
    count,
    topic,
    themes,
    chosen.map((t) => t.id),
    angles,
  ]);
  useEffect(() => {
    if (!pageId || !chosen.length) {
      setPreview(null);
      return;
    }
    const t = setTimeout(() => {
      sendJson<BatchPreview>('/studio/preview', 'POST', {
        page_id: pageId,
        count,
        topic,
        themes,
        kinds: Array.from(kinds),
        template_ids: chosen.map((x) => x.id),
        angles,
      })
        .then(setPreview)
        .catch(() => setPreview(null));
    }, 500);
    return () => clearTimeout(t);
  }, [previewKey]); // eslint-disable-line react-hooks/exhaustive-deps

  async function make() {
    if (!pageId) return;
    setBusy(true);
    try {
      const out = await sendJson<BatchResult>('/studio/batch', 'POST', {
        page_id: pageId,
        count,
        topic,
        themes,
        kinds: Array.from(kinds),
        template_ids: chosen.map((t) => t.id),
        angles,
      });
      setDone(out);
      notify(`${out.reel_ids.length} videos started`, 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <Card className="mx-auto max-w-xl text-center">
        {npc ? <NpcAvatar look={npc.look} size={110} mood="happy" className="mx-auto" /> : null}
        <h1 className="mt-3 text-2xl font-bold">{done.reel_ids.length} videos on the way</h1>
        <p className="mt-2 text-sm text-fg-muted">
          {npc ? `${npc.name} is` : 'The factory is'} making them one at a time so your computer
          stays responsive. Typical cost {pence(done.estimate_gbp.typical_gbp)}, never more than{' '}
          {pence(done.estimate_gbp.most_gbp)}. They land in Reels as each one finishes.
        </p>
        <p className="mt-2 text-xs text-fg-subtle">
          Spread over {done.templates.length} format{done.templates.length === 1 ? '' : 's'}
          {done.angles.length ? ` and ${done.angles.length} angles` : ''}.
          {done.themes.length ? ` In every one: ${done.themes.join(', ')}.` : ''}
        </p>
        <div className="mt-5 flex justify-center gap-2">
          <Button asChild variant="accent">
            <Link href="/reels">Watch them arrive</Link>
          </Button>
          {npc ? (
            <Button asChild>
              <Link href={`/npcs/${npc.id}`}>Talk to {npc.name}</Link>
            </Button>
          ) : null}
          <Button variant="ghost" onClick={() => setDone(null)}>
            Make another batch
          </Button>
        </div>
      </Card>
    );
  }

  return (
    <>
      <header className="mb-6">
        <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-accent">Create</p>
        <h1 className="text-2xl font-bold tracking-tight md:text-[30px]">Make a batch of videos</h1>
        <p className="mt-1 max-w-2xl text-sm text-fg-muted">
          Pick who makes it, the kind of video, a topic and anything that must be in every one. The
          factory spreads the batch over different formats and angles, so you get lots of different
          videos on the same topic, cheaply.
        </p>
      </header>
      {npcs.error && !npcs.data ? <Notice tone="danger">{npcs.error}</Notice> : null}
      {!npcs.data ? <Skeleton className="h-96" /> : null}
      {npcs.data ? (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-5">
            <Step n={1} title="Who's making it?">
              <div className="flex flex-wrap gap-2">
                {npcs.data.npcs.map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => setNpcId(n.id)}
                    className={cn(
                      'flex items-center gap-2 rounded-2xl border px-3 py-2 text-left',
                      n.id === npcId
                        ? 'border-fg bg-white/8'
                        : 'border-line hover:border-line-strong',
                    )}
                  >
                    <NpcAvatar look={n.look} size={40} />
                    <span>
                      <span className="block text-sm font-semibold">{n.name}</span>
                      <span className="block text-[11px] text-fg-subtle">
                        {n.pages.map((p) => p.handle).join(', ')}
                      </span>
                    </span>
                  </button>
                ))}
              </div>
              {npc && npc.pages.length > 1 ? (
                <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-fg-subtle">For page:</span>
                  {npc.pages.map((p) => (
                    <Chip key={p.id} on={p.id === pageId} onClick={() => setPageId(p.id)}>
                      {p.handle}
                    </Chip>
                  ))}
                </div>
              ) : null}
            </Step>

            <Step
              n={2}
              title="What kinds of video?"
              hint="pick one, two or all three: same topic, every style"
            >
              <div className="grid gap-3 sm:grid-cols-3">
                {kindInfo.map((k) => (
                  <button
                    key={k.id}
                    type="button"
                    onClick={() => toggleKind(k.id)}
                    aria-pressed={kinds.has(k.id)}
                    className={cn(
                      'group relative overflow-hidden rounded-2xl border bg-gradient-to-b p-4 text-left transition-colors',
                      KIND_STYLE[k.id].tint,
                      kinds.has(k.id)
                        ? `${KIND_STYLE[k.id].ring} ring-2 ring-white/30`
                        : 'border-line opacity-55 hover:opacity-90',
                    )}
                  >
                    <span
                      className={cn(
                        'absolute right-3 top-3 flex h-5 w-5 items-center justify-center rounded-md border',
                        kinds.has(k.id) ? 'border-fg bg-fg text-ink' : 'border-line-strong',
                      )}
                    >
                      {kinds.has(k.id) ? <Check className="h-3.5 w-3.5" /> : null}
                    </span>
                    <KindPreview kind={k.id} />
                    <div className="mt-3 flex items-center justify-between gap-2">
                      <span className="font-bold">{k.label}</span>
                      <Pill tone={STATUS_BADGE[k.status].tone}>{STATUS_BADGE[k.status].label}</Pill>
                    </div>
                    <p className="mt-1 text-xs text-fg-muted">{k.short}</p>
                    <p className="mt-1 text-[11px] text-fg-subtle">{k.cost}</p>
                  </button>
                ))}
              </div>
              <div className="mt-2 flex items-center gap-3 text-xs text-fg-subtle">
                <Chip
                  on={kinds.size === 3}
                  onClick={() => setKinds(new Set(['text', 'animation', 'real']))}
                >
                  <Shuffle className="h-3 w-3" /> All three
                </Chip>
                <span>
                  {npc ? `${npc.name} can make all three about the same topic. ` : ''}
                  {kinds.has('real')
                    ? 'Real-life uses bank clips, free Pixabay footage (add the free key in Settings) or moving pictures. '
                    : ''}
                  {kinds.has('animation')
                    ? 'Animation is cartoon-style pictures with camera moves for now.'
                    : ''}
                </span>
              </div>
            </Step>

            <Step n={3} title="What's it about?">
              <input
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="e.g. crispy chipotle beef tacos"
                className={cn(inputClass, 'text-base')}
              />
              <div className="mt-2 flex flex-wrap gap-1.5">
                {(
                  TOPIC_IDEAS[page?.niche ?? ''] ?? [
                    'the thing everyone gets wrong',
                    'beginner mistakes',
                    'underrated picks',
                  ]
                ).map((t) => (
                  <Chip key={t} on={topic === t} onClick={() => setTopic(t)}>
                    {t}
                  </Chip>
                ))}
              </div>
            </Step>

            <Step
              n={4}
              title="Put these in every video"
              hint="optional: recurring themes, phrases, characters, colours"
            >
              <div className="flex flex-wrap items-center gap-1.5">
                {themes.map((t) => (
                  <span
                    key={t}
                    className="inline-flex items-center gap-1 rounded-full border border-signal/40 bg-signal/10 px-2.5 py-1 text-xs text-signal"
                  >
                    {t}
                    {npc?.themes.includes(t) ? (
                      <span className="text-signal/60">· {npc.name}&apos;s brain</span>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => setThemes(themes.filter((x) => x !== t))}
                      aria-label={`Remove ${t}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
                <form
                  className="flex flex-1"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (theme.trim()) setThemes([...themes, theme.trim()]);
                    setTheme('');
                  }}
                >
                  <input
                    value={theme}
                    onChange={(e) => setTheme(e.target.value)}
                    placeholder="Type one and press Enter"
                    className={cn(inputClass, 'min-w-48 py-1.5')}
                  />
                </form>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {THEME_IDEAS.filter((t) => !themes.includes(t)).map((t) => (
                  <Chip key={t} onClick={() => setThemes([...themes, t])}>
                    <Plus className="h-3 w-3" /> {t}
                  </Chip>
                ))}
              </div>
            </Step>

            <Step
              n={5}
              title="Formats to use"
              hint={
                <button type="button" onClick={() => setShowAll(!showAll)} className="underline">
                  {showAll ? 'Only formats for this page' : 'Show formats made for other pages too'}
                </button>
              }
            >
              {!kindsData.data ? <Skeleton className="h-32" /> : null}
              {kindsData.data && !templates.length ? (
                <Notice>
                  No formats of this kind fit this page yet. Try “Show formats made for other pages
                  too”, or another kind.
                </Notice>
              ) : null}
              {(['text', 'animation', 'real'] as const)
                .filter((k) => templates.some((t) => t.kind === k))
                .map((k) => (
                  <div key={k} className="mb-3">
                    <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-fg-subtle">
                      {{ text: 'Text formats', animation: 'Animation', real: 'Real-life video' }[k]}
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {templates
                        .filter((t) => t.kind === k)
                        .map((t) => {
                          const on = picked.has(t.id);
                          return (
                            <button
                              key={t.id}
                              type="button"
                              onClick={() => {
                                const next = new Set(picked);
                                if (on) next.delete(t.id);
                                else next.add(t.id);
                                setPicked(next);
                              }}
                              className={cn(
                                'rounded-2xl border p-3 text-left transition-colors',
                                on
                                  ? 'border-fg/70 bg-white/6'
                                  : 'border-line opacity-70 hover:opacity-100',
                              )}
                            >
                              <div className="flex items-start justify-between gap-2">
                                <span className="text-sm font-semibold leading-snug">{t.name}</span>
                                <span
                                  className={cn(
                                    'flex h-5 w-5 shrink-0 items-center justify-center rounded-md border',
                                    on ? 'border-fg bg-fg text-ink' : 'border-line-strong',
                                  )}
                                >
                                  {on ? <Check className="h-3.5 w-3.5" /> : null}
                                </span>
                              </div>
                              <p className="mt-1 line-clamp-2 text-xs text-fg-muted">{t.summary}</p>
                              <div className="mt-1.5 flex flex-wrap gap-1 text-[10px] text-fg-subtle">
                                <span
                                  className={cn(
                                    'rounded-full border px-1.5',
                                    KIND_STYLE[t.kind].ring,
                                  )}
                                >
                                  {t.kind === 'real' ? 'real-life' : t.kind}
                                </span>
                                <span>{t.beats} beats</span>
                                <span>
                                  {t.seconds[0]}-{t.seconds[1]}s
                                </span>
                                {t.niche ? <span>for {t.niche} pages</span> : <span>any page</span>}
                              </div>
                            </button>
                          );
                        })}
                    </div>
                  </div>
                ))}
            </Step>

            <Step
              n={6}
              title="Angles, so no two videos feel the same"
              hint={
                <button
                  type="button"
                  onClick={suggestAngles}
                  className="inline-flex items-center gap-1 underline"
                >
                  <RefreshCw className="h-3 w-3" /> new ideas
                </button>
              }
            >
              {hookPlan ? (
                <div className="mb-3 rounded-xl border border-accent/30 bg-accent/5 p-3">
                  <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-accent">
                    <GraduationCap className="h-3.5 w-3.5" /> Learned: how{' '}
                    {hookPlan.npc || 'the NPC'} will open these videos
                  </div>
                  <HookPlanBar plan={hookPlan.plan} />
                </div>
              ) : null}
              {angles.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {angles.map((a, i) => (
                    <span
                      key={`${a}-${i}`}
                      className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-1 text-xs"
                    >
                      {a}
                      <button
                        type="button"
                        onClick={() => setAngles(angles.filter((x) => x !== a))}
                        aria-label={`Remove ${a}`}
                      >
                        <X className="h-3 w-3 text-fg-subtle" />
                      </button>
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-fg-muted">
                  Type a topic and angle ideas appear here. Each video gets a different one.
                </p>
              )}
              <form
                className="mt-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (angle.trim()) setAngles([...angles, angle.trim()]);
                  setAngle('');
                }}
              >
                <input
                  value={angle}
                  onChange={(e) => setAngle(e.target.value)}
                  placeholder="Add your own angle and press Enter"
                  className={cn(inputClass, 'py-1.5')}
                />
              </form>
            </Step>

            <Step n={7} title="How many?">
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="range"
                  min={1}
                  max={100}
                  value={count}
                  onChange={(e) => setCount(Number(e.target.value))}
                  className="w-56 accent-[var(--color-accent)]"
                />
                <span className="w-12 text-2xl font-bold tabular-nums">{count}</span>
                {PRESETS.map((p) => (
                  <Chip key={p} on={count === p} onClick={() => setCount(p)}>
                    {p}
                  </Chip>
                ))}
              </div>
              <p className="mt-2 text-xs text-fg-subtle">
                They&apos;re made one at a time (about a minute each on your computer), so a batch
                of {count} takes roughly{' '}
                {count < 60 ? `${count} minutes` : `${Math.round(count / 60)} hours`}. Each reel is
                hard-limited to {pence(cap)}.
              </p>
            </Step>

            {preview?.videos.length ? (
              <Step
                n={8}
                title="Preview: how the batch will look"
                hint={`first ${Math.min(12, preview.count)} of ${preview.count}, free`}
              >
                <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                  {preview.videos.slice(0, 12).map((v, i) => {
                    const ks = KIND_STYLE[v.kind as CreationKind] ?? KIND_STYLE.real;
                    return (
                      <div
                        key={i}
                        className={cn(
                          'rounded-xl border bg-gradient-to-br p-2.5',
                          ks.ring,
                          ks.tint,
                        )}
                      >
                        <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-fg-muted">
                          <span>{ks.emoji}</span>
                          <span className="tabular-nums">#{i + 1}</span>
                          <span className="min-w-0 flex-1 truncate normal-case tracking-normal">
                            {v.template}
                          </span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-sm leading-snug">
                          {v.angle || topic || 'no topic yet'}
                        </p>
                      </div>
                    );
                  })}
                </div>
                <p className="mt-2 text-xs text-fg-subtle">
                  {new Set(preview.videos.map((v) => v.template)).size} formats ·{' '}
                  {new Set(preview.videos.map((v) => v.angle)).size} different angles
                  {preview.themes.length ? ` · in every one: ${preview.themes.join(', ')}` : ''}
                </p>
              </Step>
            ) : null}
          </div>

          <div className="lg:sticky lg:top-6 lg:self-start">
            <Card className="space-y-4">
              <div className="flex items-center gap-3">
                {npc ? (
                  <NpcAvatar look={npc.look} size={56} mood={busy ? 'thinking' : 'idle'} />
                ) : null}
                <div className="text-sm">
                  <div className="font-semibold">{npc?.name ?? 'The factory'} will make</div>
                  <div className="text-fg-muted">{page?.handle ?? 'pick a page'}</div>
                </div>
              </div>
              <p className="text-sm leading-relaxed">
                <b className="text-lg">{count}</b>{' '}
                {kinds.size === 3
                  ? 'mixed (text, animated and real-life)'
                  : Array.from(kinds)
                      .map(
                        (k) =>
                          ({ text: 'text-format', animation: 'animated', real: 'real-life' })[k],
                      )
                      .join(' + ')}{' '}
                videos
                {topic ? (
                  <>
                    {' '}
                    about <b>{topic}</b>
                  </>
                ) : null}
                , spread over <b>{chosen.length}</b> format{chosen.length === 1 ? '' : 's'}
                {angles.length ? (
                  <>
                    {' '}
                    and <b>{angles.length}</b> angles
                  </>
                ) : null}
                .
              </p>
              {themes.length ? (
                <p className="text-xs text-fg-muted">
                  In every one: <span className="text-signal">{themes.join(', ')}</span>
                </p>
              ) : null}
              <div className="rounded-2xl border border-line p-3 text-sm">
                <div className="flex justify-between">
                  <span className="text-fg-muted">Typical cost</span>
                  <b className="tabular-nums">
                    {pence(Math.min(count * typicalEach, count * cap))}
                  </b>
                </div>
                <div className="flex justify-between text-xs text-fg-subtle">
                  <span>Never more than</span>
                  <span className="tabular-nums">{pence(count * cap)}</span>
                </div>
                {left !== null ? (
                  <div className="mt-1 flex justify-between text-xs text-fg-subtle">
                    <span>Left this month</span>
                    <span className="tabular-nums">{gbp(left)}</span>
                  </div>
                ) : null}
              </div>
              {spend?.paused ? (
                <Notice tone="danger">Everything is paused (control panel).</Notice>
              ) : null}
              <Button
                variant="accent"
                size="lg"
                className="w-full"
                onClick={make}
                disabled={busy || !pageId || !topic.trim() || !chosen.length || spend?.paused}
              >
                {busy ? (
                  <Loader2 className="h-5 w-5 animate-spin" />
                ) : (
                  <Clapperboard className="h-5 w-5" />
                )}
                Make {count} videos
              </Button>
              {!topic.trim() ? (
                <p className="text-center text-xs text-fg-subtle">Add a topic to start.</p>
              ) : null}
              <p className="text-center text-[11px] text-fg-subtle">
                <Sparkles className="mr-1 inline h-3 w-3" />
                Or just tell the NPC in chat: “make 20 videos about…”
              </p>
            </Card>
          </div>
        </div>
      ) : null}
    </>
  );
}

function Step({
  n,
  title,
  hint,
  children,
}: {
  n: number;
  title: string;
  hint?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Card>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="flex items-center gap-2 font-semibold">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white/10 text-xs font-bold">
            {n}
          </span>
          {title}
        </h2>
        {hint ? <span className="text-xs text-fg-subtle">{hint}</span> : null}
      </div>
      {children}
    </Card>
  );
}

function Chip({
  on,
  onClick,
  children,
}: {
  on?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium',
        on
          ? 'border-fg bg-fg text-ink'
          : 'border-line text-fg-muted hover:border-line-strong hover:text-fg',
      )}
    >
      {children}
    </button>
  );
}

/** A tiny drawn preview of each kind of video. */
function KindPreview({ kind }: { kind: CreationKind }) {
  return (
    <div className="relative mx-auto h-28 w-16 overflow-hidden rounded-xl border border-white/15 bg-ink-sunken shadow-lg">
      {kind === 'text' ? (
        <div className="absolute inset-1.5 rounded-md bg-[#fdf6d8] p-1.5">
          <div className="mb-1 h-1.5 w-9 rounded bg-black/70" />
          {[10, 8, 11, 7, 9].map((w, i) => (
            <div key={i} className="mb-1 h-1 rounded bg-black/30" style={{ width: `${w * 4}px` }} />
          ))}
        </div>
      ) : null}
      {kind === 'animation' ? (
        <div className="absolute inset-0 bg-gradient-to-b from-[#2b2540] to-[#5a3e2b]">
          <div className="absolute left-1/2 top-2 h-2 w-2 -translate-x-1/2 rounded-full bg-amber-200 shadow-[0_0_14px_6px_rgba(253,230,138,0.4)]" />
          <div className="absolute left-1/2 top-9 h-7 w-7 -translate-x-1/2 rounded-full border-2 border-black/70 bg-[#f6dcc4]" />
          <div className="absolute left-1/2 top-[3.6rem] h-8 w-5 -translate-x-1/2 rounded-t-lg border-2 border-black/70 bg-blue-600" />
          <div className="absolute inset-x-1 bottom-2 text-center text-[7px] font-black text-white">
            fall asleep
          </div>
        </div>
      ) : null}
      {kind === 'real' ? (
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_60%,#f4e7d3,#cfc4b5)]">
          <div className="absolute left-1/2 top-1/2 h-10 w-10 -translate-x-1/2 -translate-y-1/3 rounded-full border-[3px] border-[#1d2a6b] bg-white">
            <div className="absolute inset-1.5 rounded-full bg-[#c9772f]" />
          </div>
          <div className="absolute inset-x-0 top-3 text-center font-serif text-[7px] italic text-black/70">
            how to make
          </div>
        </div>
      ) : null}
    </div>
  );
}
