'use client';

import {
  Check,
  Clapperboard,
  GraduationCap,
  Loader2,
  Plus,
  Shuffle,
  Sparkles,
  Wand2,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useEffect, useMemo, useRef, useState } from 'react';

import { NpcAvatar } from '@/components/npc/avatar';
import { HookPlanBar } from '@/components/npc/learn-report';
import { TopicBox } from '@/components/lab/topic-box';
import { Card, Notice, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import { gbp, pence, sendJson, useFactory } from '@/lib/factory';
import {
  KIND_STYLE,
  STATUS_BADGE,
  type BatchResult,
  type CopiedStyle,
  type CopiedStylesResponse,
  type CreationKind,
  type KindsResponse,
  type NpcSummary,
  type QualityLevel,
  type HookPlanItem,
  type BatchPreview,
  type TopicIdea,
  type TopicIdeasResponse,
  type VisualStylesResponse,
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
  const [kinds, setKinds] = useState<Set<CreationKind>>(
    // Arriving from a style: it is made as one kind or the other.
    new Set(
      params.get('style')
        ? ['animation']
        : params.get('template')
          ? ['text']
          : ['text', 'animation'],
    ),
  );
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
  const [templateId, setTemplateId] = useState('');
  const looks = useFactory<VisualStylesResponse>(
    pageId ? `/studio/styles?page_id=${pageId}` : '/studio/styles',
  );
  const [lookId, setLookId] = useState('');
  const look = looks.data?.styles.find((s) => s.id === lookId);
  const [qualityId, setQualityId] = useState('standard');
  const [telling, setTelling] = useState<Telling>('informative');
  // Styles made from an uploaded reel say themselves how it is told and drawn.
  const copies = useFactory<CopiedStylesResponse>('/copied-styles').data?.styles;
  const finished = copies?.filter((s) => s.status === 'ready') ?? [];
  const ready = finished.filter((s) => !s.template_id);
  // Uploaded text and picture reels became a text template, whatever the page.
  const textCopies = finished.filter((s) => s.template_id);
  const [textCopyId, setTextCopyId] = useState(params.get('template') ?? '');
  const [copyId, setCopyId] = useState(params.get('style') ?? '');
  const copy = ready.find((s) => s.id === copyId);
  // A 3D reel comes with the quality that is closest to it. You can still pick another.
  useEffect(() => setQualityId(copy?.quality ?? 'standard'), [copy?.id, copy?.quality]);
  // Real clips have a price and time of their own: nothing is drawn.
  const overClips = !copy && telling === 'clips';
  const clips = kindsData.data?.tellings?.clips;
  const needsKey = overClips && clips?.ready === false;
  // Lines have one look of their own, and clips aren't drawn, so there is no style or quality to pick.
  const ownLook = overClips || (copy?.made ?? telling) === 'neon';
  const quality = kindsData.data?.qualities?.find(
    (q) => q.id === (ownLook ? 'standard' : qualityId),
  );
  const [angles, setAngles] = useState<string[]>([]);
  // Suggestions only. A video gets an angle when the user picks one; otherwise the writer
  // finds its own.
  const [angleIdeas, setAngleIdeas] = useState<string[]>([]);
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

  const templates = kindsData.data?.templates.filter((t) => t.kind === 'text') ?? [];
  const textCopy = textCopies.find((s) => s.template_id === textCopyId);
  const chosen = !kinds.has('text')
    ? undefined
    : textCopy
      ? { id: textCopy.template_id!, name: textCopy.name }
      : templates.find((t) => t.id === templateId);
  const chosenId = chosen?.id;
  const textOnly = !kinds.has('animation');
  useEffect(() => {
    setTemplateId('');
    setLookId('');
  }, [pageId]);

  // "Choose for me": the system suggests a topic; it lands in the same box you type in.
  const [idea, setIdea] = useState<TopicIdea | null>(null);
  const [nextIdeas, setNextIdeas] = useState<TopicIdea[]>([]);
  const [seenTopics, setSeenTopics] = useState<string[]>([]);
  const [choosing, setChoosing] = useState(false);
  const topicRequest = useRef(0);
  const chosenForMe = idea !== null && topic === idea.topic;

  function typeTopic(value: string) {
    topicRequest.current++; // your words win over a suggestion still on its way
    setChoosing(false);
    setTopic(value);
  }
  function showIdea(ideas: TopicIdea[]) {
    const [first, ...rest] = ideas;
    if (!first) return;
    setIdea(first);
    setNextIdeas(rest);
    setSeenTopics((t) => [...t, first.topic].slice(-60));
    setTopic(first.topic);
  }
  async function chooseForMe() {
    if (nextIdeas.length) return showIdea(nextIdeas); // already paid for
    if (!pageId) return;
    const request = ++topicRequest.current;
    setChoosing(true);
    try {
      const out = await sendJson<TopicIdeasResponse>('/studio/topic', 'POST', {
        page_id: pageId,
        count,
        kinds: Array.from(kinds),
        themes,
        skipped: seenTopics,
      });
      if (request === topicRequest.current) showIdea(out.ideas);
    } catch (err) {
      if (request === topicRequest.current) notify((err as Error).message, 'danger');
    } finally {
      if (request === topicRequest.current) setChoosing(false);
    }
  }
  // A suggestion belongs to the page it was made for; a topic you typed stays.
  useEffect(() => {
    topicRequest.current++;
    setChoosing(false);
    if (chosenForMe) setTopic('');
    setIdea(null);
    setNextIdeas([]);
    setSeenTopics([]);
  }, [pageId]); // eslint-disable-line react-hooks/exhaustive-deps

  const angleRequest = useRef(0);
  async function suggestAngles() {
    const request = ++angleRequest.current;
    if (!topic.trim()) return;
    try {
      const out = await sendJson<{
        angles: string[];
        by: string;
        hook_plan?: HookPlanItem[];
        npc?: string;
      }>('/studio/angles', 'POST', {
        topic,
        count: Math.min(60, Math.max(count, 12)),
        page_id: pageId,
      });
      if (request !== angleRequest.current) return;
      setAngleIdeas(out.angles);
      setHookPlan(
        out.by === 'learned' && out.hook_plan ? { plan: out.hook_plan, npc: out.npc ?? '' } : null,
      );
    } catch (err) {
      if (request === angleRequest.current) notify((err as Error).message, 'danger');
    }
  }
  useEffect(() => {
    angleRequest.current++;
    setAngles([]);
    setAngleIdeas([]);
    setHookPlan(null);
    if (!textOnly) return;
    const t = setTimeout(() => {
      if (topic.trim().length > 2) suggestAngles();
    }, 600);
    return () => clearTimeout(t);
  }, [topic, textOnly, pageId]); // eslint-disable-line react-hooks/exhaustive-deps

  const kindInfo = kindsData.data?.kinds ?? [];
  const animationCount = textOnly ? 0 : kinds.has('text') ? Math.floor(count / 2) : count;
  const textCount = count - animationCount;
  const typicalCost = (id: CreationKind) => kindInfo.find((k) => k.id === id)?.typical_gbp ?? 0.06;
  const qualityCost = animationCount * (quality?.extra_gbp ?? 0);
  const typicalDrawn =
    animationCount * (overClips && clips ? clips.typical_gbp : typicalCost('animation')) +
    textCount * typicalCost('text');
  // Null until every kind in this batch has a finished reel to go by.
  const minutesFor = (id: CreationKind, n: number) => {
    const each = kindInfo.find((k) => k.id === id)?.minutes_each;
    return n === 0 ? 0 : each ? each * n : null;
  };
  const animationMinutes =
    overClips && clips && animationCount
      ? clips.minutes_each && clips.minutes_each * animationCount
      : quality && animationCount
        ? quality.minutes_each && quality.minutes_each * animationCount
        : minutesFor('animation', animationCount);
  const textMinutes = minutesFor('text', textCount);
  const minutes =
    animationMinutes === null || textMinutes === null ? null : animationMinutes + textMinutes;
  const cap = kindsData.data?.reel_cap_gbp ?? 0.1;
  // Informative animations have a limit of their own; 3D levels and copied styles don't.
  const drawnCap =
    !copy && telling === 'informative' && !/^(filmed|modelled)/.test(quality?.id ?? '')
      ? (kindsData.data?.informative_cap_gbp ?? cap)
      : cap;
  const limit = textCount * cap + animationCount * drawnCap;
  const typical = Math.min(typicalDrawn, limit) + qualityCost;
  const most = limit + animationCount * (quality?.most_extra_gbp ?? 0);
  const spend = kindsData.data?.spend;
  const left = spend ? Math.max(0, spend.cap_gbp - spend.spent_gbp) : null;

  // Send exactly the same choices for the free preview and the actual batch.
  const [preview, setPreview] = useState<BatchPreview | null>(null);
  const brief = useMemo(
    () => ({
      page_id: pageId,
      count,
      topic: topic.trim(),
      themes,
      kinds: Array.from(kinds),
      ...(chosenId ? { template_ids: [chosenId] } : {}),
      ...(textOnly && angles.length ? { angles } : {}),
      ...(!textOnly && copy ? { reel_style: copy.id } : {}),
      ...(!textOnly && !copy && telling !== 'informative' ? { telling } : {}),
      ...(!textOnly && !ownLook && !copy && look ? { style: look.id } : {}),
      ...(!textOnly && !ownLook && (qualityId !== 'standard' || copy?.quality)
        ? { quality: qualityId }
        : {}),
    }),
    [
      pageId,
      count,
      topic,
      themes,
      kinds,
      chosenId,
      textOnly,
      angles,
      telling,
      copy,
      ownLook,
      look,
      qualityId,
    ],
  );

  useEffect(() => {
    setPreview(null);
    if (!brief.page_id || !brief.topic) return;
    let current = true;
    const timer = setTimeout(() => {
      sendJson<BatchPreview>('/studio/preview', 'POST', brief)
        .then((data) => {
          if (current) setPreview(data);
        })
        .catch(() => {
          if (current) setPreview(null);
        });
    }, 500);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [brief]);

  async function make() {
    if (!brief.page_id || !brief.topic) return;
    setBusy(true);
    try {
      const out = await sendJson<BatchResult>('/studio/batch', 'POST', brief);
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
          {npc ? `${npc.name} is` : 'The factory is'} making them, up to two at a time so your
          computer stays responsive. Typical cost {pence(done.estimate_gbp.typical_gbp)}, never more
          than {pence(done.estimate_gbp.most_gbp)}. They land in Reels as each one finishes.
        </p>
        <p className="mt-2 text-xs text-fg-subtle">
          {done.themes.length ? `In every one: ${done.themes.join(', ')}.` : ''}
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
          Choose a page and describe your idea. Animations start from your brief. For text reels,
          you can choose a saved template or let the system choose.
        </p>
      </header>
      {npcs.error && !npcs.data ? <Notice tone="danger">{npcs.error}</Notice> : null}
      {!npcs.data && !npcs.error ? <Skeleton className="h-96" /> : null}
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
              hint="pick one or both: same topic, every style"
            >
              <div className="grid gap-3 sm:grid-cols-3">
                {kindInfo.map((k) => (
                  <button
                    key={k.id}
                    type="button"
                    onClick={() => k.status !== 'not built' && toggleKind(k.id)}
                    disabled={k.status === 'not built'}
                    aria-pressed={kinds.has(k.id)}
                    className={cn(
                      'group relative overflow-hidden rounded-2xl border bg-gradient-to-b p-4 text-left transition-colors',
                      KIND_STYLE[k.id].tint,
                      k.status === 'not built'
                        ? 'cursor-not-allowed border-line opacity-35'
                        : kinds.has(k.id)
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
                    <p className="mt-1 text-[11px] text-fg-subtle">
                      {k.cost}
                      {k.status === 'not built' ? '' : ` About ${pence(k.typical_gbp)} a reel.`}
                    </p>
                  </button>
                ))}
              </div>
              <div className="mt-2 flex items-center gap-3 text-xs text-fg-subtle">
                <div className="shrink-0">
                  <Chip
                    on={kinds.has('text') && kinds.has('animation')}
                    onClick={() => setKinds(new Set(['text', 'animation']))}
                  >
                    <Shuffle className="h-3 w-3" /> Both
                  </Chip>
                </div>
                <span>
                  {npc ? `${npc.name} can make both about the same topic. ` : ''}
                  Real-life video isn&apos;t built yet.
                </span>
              </div>
              {kinds.has('text') && (
                <label className="mt-4 block text-sm font-medium">
                  Text template
                  <select
                    className={cn(inputClass, 'mt-1')}
                    value={chosen?.id ?? ''}
                    onChange={(e) => {
                      const own = textCopies.some((s) => s.template_id === e.target.value);
                      setTextCopyId(own ? e.target.value : '');
                      setTemplateId(own ? '' : e.target.value);
                    }}
                  >
                    <option value="">Let the system choose</option>
                    {templates.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name} · {t.beats === 1 ? 'Single-scene' : 'Multi-scene'}
                      </option>
                    ))}
                    {textCopies.length ? (
                      <optgroup label="Your styles from reels">
                        {textCopies.map((s) => (
                          <option key={s.id} value={s.template_id}>
                            {s.name}
                          </option>
                        ))}
                      </optgroup>
                    ) : null}
                  </select>
                </label>
              )}
              {!textOnly && (
                <TellingPicker
                  value={copy?.id ?? telling}
                  copies={ready}
                  onPick={(id) => {
                    const own = TELLINGS.find((t) => t.id === id);
                    setCopyId(own ? '' : id);
                    if (own) setTelling(own.id);
                  }}
                />
              )}
              {!textOnly && overClips && clips ? (
                <p className="mt-3 rounded-xl border border-line p-3 text-sm text-fg-muted">
                  {clips.ready ? (
                    <>
                      About <b className="text-fg">{pence(clips.typical_gbp)}</b> a reel
                      {clips.minutes_each
                        ? ` and ${duration(clips.minutes_each)}`
                        : ', an estimate until the first ones are made'}
                      . The clips are free ones from Pixabay. Film characters and made-up stories
                      suit the drawn styles better.
                    </>
                  ) : (
                    <>
                      Real clips needs your free Pixabay key first.{' '}
                      <Link href="/settings" className="text-accent hover:underline">
                        Add it in Settings
                      </Link>
                    </>
                  )}
                </p>
              ) : null}
              {!textOnly && !ownLook && !copy && (
                <label className="mt-4 block text-sm font-medium">
                  Animation style
                  <select
                    className={cn(inputClass, 'mt-1')}
                    value={look?.id ?? ''}
                    onChange={(e) => setLookId(e.target.value)}
                  >
                    <option value="">Automatic (made to fit each reel)</option>
                    {looks.data?.styles.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                        {s.id === looks.data?.home?.id ? " · this page's usual look" : ''}
                      </option>
                    ))}
                  </select>
                  <span className="mt-1 block text-xs font-normal text-fg-subtle">
                    {look
                      ? look.look
                      : looks.data?.home
                        ? `Starts from this page's usual look, ${looks.data.home.name}, and adapts it to each reel.`
                        : "This page's first animation will create its usual look."}
                  </span>
                </label>
              )}
              {!textOnly && !ownLook && kindsData.data?.qualities ? (
                <QualityPicker
                  levels={kindsData.data.qualities}
                  value={qualityId}
                  onPick={setQualityId}
                />
              ) : null}
            </Step>

            <Step n={3} title="What's it about?">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
                <TopicBox
                  value={topic}
                  onChange={typeTopic}
                  label="What's it about?"
                  placeholder="Type your own, e.g. crispy chipotle beef tacos"
                  className="text-base"
                />
                <Button onClick={chooseForMe} disabled={choosing || !pageId} className="shrink-0">
                  {choosing ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Wand2 className="h-4 w-4" />
                  )}
                  {choosing ? 'Choosing…' : chosenForMe ? 'Another idea' : 'Choose for me'}
                </Button>
              </div>
              {chosenForMe ? (
                <div className="mt-2 rounded-xl border border-accent/30 bg-accent/5 p-3 text-sm">
                  <p>
                    <b>Could open on:</b> {idea.first_picture}
                  </p>
                  {idea.why ? <p className="mt-1 text-fg-muted">{idea.why}</p> : null}
                  <p className="mt-1 text-xs text-fg-subtle">
                    Nothing is made until you press Make. Edit the words above if you like.
                  </p>
                </div>
              ) : (
                <p className="mt-2 text-xs text-fg-subtle">
                  Choose for me picks a topic that suits this page and that it hasn&apos;t done
                  lately. It costs well under 1p, and you see it before anything is made.
                </p>
              )}
              <div className="mt-2 flex flex-wrap gap-1.5">
                {(
                  TOPIC_IDEAS[page?.niche ?? ''] ?? [
                    'the thing everyone gets wrong',
                    'beginner mistakes',
                    'underrated picks',
                  ]
                ).map((t) => (
                  <Chip key={t} on={topic === t} onClick={() => typeTopic(t)}>
                    {t}
                  </Chip>
                ))}
              </div>
              <Link
                href={pageId ? `/routine?page=${pageId}` : '/routine'}
                className="mt-4 flex items-start justify-between gap-3 rounded-xl border border-line p-3 hover:border-line-strong"
              >
                <span>
                  <span className="block text-sm font-semibold">
                    Or let the page plan its own week
                  </span>
                  <span className="mt-0.5 block text-xs text-fg-muted">
                    Routine posts and storylines it keeps coming back to. You see and change
                    everything first.
                  </span>
                </span>
                <Pill tone={STATUS_BADGE.experimental.tone}>{STATUS_BADGE.experimental.label}</Pill>
              </Link>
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

            {textOnly && (
              <Step
                n={5}
                title="Angles"
                hint="optional: leave empty and the writer finds one for each video"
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
                ) : null}
                {angleIdeas.some((a) => !angles.includes(a)) ? (
                  <div className={cn('flex flex-wrap gap-1.5', angles.length && 'mt-2')}>
                    {angleIdeas
                      .filter((a) => !angles.includes(a))
                      .map((a) => (
                        <Chip key={a} onClick={() => setAngles([...angles, a])}>
                          <Plus className="h-3 w-3" /> {a}
                        </Chip>
                      ))}
                  </div>
                ) : null}
                <form
                  className="mt-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (angles.length >= 60) return;
                    if (angle.trim()) setAngles([...angles, angle.trim()]);
                    setAngle('');
                  }}
                >
                  <input
                    value={angle}
                    onChange={(e) => setAngle(e.target.value)}
                    disabled={angles.length >= 60}
                    placeholder="Add your own angle and press Enter"
                    className={cn(inputClass, 'py-1.5')}
                  />
                </form>
              </Step>
            )}

            <Step n={textOnly ? 6 : 5} title="How many?">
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
                {minutes
                  ? `Going by your last few reels, ${
                      count === 1 ? 'this one' : `a batch of ${count}`
                    } takes roughly ${duration(minutes)}.`
                  : 'Each reel takes several minutes on your computer.'}{' '}
                {animationCount && drawnCap !== cap
                  ? `Each animation is hard-limited to ${pence(drawnCap)}${textCount ? ` and each text reel to ${pence(cap)}` : ''}`
                  : `Each reel is hard-limited to ${pence(cap)}`}
                {quality?.most_extra_gbp && animationCount
                  ? `, plus up to ${gbp(quality.most_extra_gbp)} of filming for each animation`
                  : ''}
                .
              </p>
            </Step>

            {preview?.videos.length ? (
              <Step
                n={textOnly ? 7 : 6}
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
                            {v.kind === 'animation' ? 'Animation from brief' : v.template}
                          </span>
                        </div>
                        <p className="mt-1 line-clamp-2 text-sm leading-snug">
                          {openingShape(v.angle) || v.angle || topic || 'no topic yet'}
                        </p>
                      </div>
                    );
                  })}
                </div>
                <p className="mt-2 text-xs text-fg-subtle">
                  {angles.length
                    ? 'Uses the angles you picked.'
                    : 'The writer finds a different angle for each one.'}
                  {preview.themes.length ? ` In every one: ${preview.themes.join(', ')}.` : ''}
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
                {textOnly ? 'text' : kinds.has('text') ? 'text and animated' : 'animated'} videos
                {topic ? (
                  <>
                    {' '}
                    about <b>{topic.length > 120 ? `${topic.slice(0, 120).trimEnd()}…` : topic}</b>
                  </>
                ) : null}
                .
                {chosen && (
                  <>
                    {' '}
                    Text reels use <b>{chosen.name}</b>.
                  </>
                )}
              </p>
              {themes.length ? (
                <p className="text-xs text-fg-muted">
                  In every one: <span className="text-signal">{themes.join(', ')}</span>
                </p>
              ) : null}
              <div className="rounded-2xl border border-line p-3 text-sm">
                <div className="flex justify-between">
                  <span className="text-fg-muted">Typical cost</span>
                  <b className="tabular-nums">{pence(typical)}</b>
                </div>
                {!textOnly && !ownLook && quality ? (
                  <div className="flex justify-between gap-3 text-xs text-fg-subtle">
                    <span>Animation quality: {quality.name}</span>
                    <span className="shrink-0 tabular-nums">
                      {qualityCost ? `+${pence(qualityCost)}` : 'no extra cost'}
                    </span>
                  </div>
                ) : null}
                <div className="flex justify-between text-xs text-fg-subtle">
                  <span>Never more than</span>
                  <span className="tabular-nums">{pence(most)}</span>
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
                disabled={
                  busy ||
                  choosing ||
                  !pageId ||
                  !topic.trim() ||
                  !kindsData.data ||
                  spend?.paused ||
                  (!textOnly && needsKey)
                }
              >
                {busy ? (
                  <Loader2 className="h-5 w-5 animate-spin" />
                ) : (
                  <Clapperboard className="h-5 w-5" />
                )}
                Make {count} videos
                {qualityCost ? ` for about ${gbp(typical)}` : ''}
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

/** A learned opening arrives as "Question hook: gets viewers thinking of an answer". */
function openingShape(angle: string) {
  const [shape, effect] = angle.split(' hook: ');
  return effect ? `Opens with: ${shape.toLowerCase()}` : '';
}

/** "35 minutes" or "4 hours", rounded the way people say it. */
function duration(minutes: number) {
  if (minutes < 1.5) return '1 minute';
  if (minutes < 90) return `${Math.round(minutes)} minutes`;
  const hours = Math.round(minutes / 30) / 2;
  return `${hours} hours`;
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

type Telling = 'informative' | 'clips' | 'neon' | 'acted';
const TELLINGS: { id: Telling; name: string; what: string }[] = [
  {
    id: 'informative',
    name: 'Informative',
    what: 'A narrator tells you something, about anything, while the screen shows it.',
  },
  {
    id: 'clips',
    name: 'Real clips',
    what: 'A narrator over real video clips that change every couple of seconds. Best for everyday topics.',
  },
  {
    id: 'neon',
    name: 'Glowing lines',
    what: 'A narrator tells you something while each word lands on black, over glowing line drawings.',
  },
  {
    id: 'acted',
    name: 'Characters talking',
    what: 'A little story, with characters who act it out and talk to each other.',
  },
];

/** How an animation reel tells its topic. */
function TellingPicker({
  value,
  copies,
  onPick,
}: {
  value: string;
  copies: CopiedStyle[];
  onPick: (id: string) => void;
}) {
  const ways: { id: string; name: string; what: string }[] = [
    ...TELLINGS,
    ...copies.map((s) => ({
      id: s.id,
      name: s.name,
      what: `Your style from a reel. ${s.sees ?? ''}`,
    })),
  ];
  return (
    <fieldset className="mt-4">
      <legend className="mb-2 text-sm font-medium">How the animation tells it</legend>
      <div className="grid gap-2 sm:grid-cols-3">
        {ways.map((t) => (
          <label
            key={t.id}
            className={cn(
              'cursor-pointer rounded-xl border p-3 text-left',
              'focus-within:ring-2 focus-within:ring-white/60',
              value === t.id
                ? 'border-fg bg-white/8 ring-2 ring-white/30'
                : 'border-line hover:border-line-strong',
            )}
          >
            <input
              type="radio"
              name="animation-telling"
              className="sr-only"
              value={t.id}
              aria-label={t.name}
              checked={value === t.id}
              onChange={() => onPick(t.id)}
            />
            <span className="block text-sm font-semibold">{t.name}</span>
            <span className="mt-0.5 line-clamp-3 block text-xs text-fg-muted">{t.what}</span>
          </label>
        ))}
      </div>
      <Link href="/styles" className="mt-2 inline-block text-xs text-accent hover:underline">
        Make a new style from a reel you like
      </Link>
    </fieldset>
  );
}

/** The same moment of the same reel at every level, with what each one adds to the price. */
function QualityPicker({
  levels,
  value,
  onPick,
}: {
  levels: QualityLevel[];
  value: string;
  onPick: (id: string) => void;
}) {
  return (
    <fieldset className="mt-4">
      <legend className="text-sm font-medium">Animation quality</legend>
      <p className="mb-2 mt-1 text-xs text-fg-subtle">
        Only how it looks. The story, script, voice, words, scenes and timing are the same at every
        level.
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
        {levels.map((q) => (
          <label
            key={q.id}
            className={cn(
              'relative flex cursor-pointer flex-col overflow-hidden rounded-xl border text-left',
              'focus-within:ring-2 focus-within:ring-white/60',
              value === q.id
                ? 'border-fg bg-white/8 ring-2 ring-white/30'
                : 'border-line hover:border-line-strong',
            )}
          >
            <input
              type="radio"
              name="animation-quality"
              className="sr-only"
              value={q.id}
              aria-label={q.name}
              checked={value === q.id}
              onChange={() => onPick(q.id)}
            />
            {q.extra_gbp > 0 ? (
              // No picture until a real one has been filmed: a made-up one would promise too much.
              <span className="flex aspect-[4/5] w-full flex-col items-center justify-center gap-1 bg-white/5 text-xs text-fg-subtle">
                <Clapperboard className="h-5 w-5" />
                No sample yet
              </span>
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={`/animation-quality/${q.id}.jpg`}
                alt={`The same scene drawn at ${q.name}`}
                className="aspect-[4/5] w-full object-cover"
              />
            )}
            <span className="flex flex-1 flex-col p-2.5">
              <span className="text-sm font-semibold">{q.name}</span>
              <span className="mt-0.5 text-[11px] leading-snug text-fg-muted">{q.look}</span>
              <span
                className={cn(
                  'mt-auto pt-2 text-xs font-semibold tabular-nums',
                  q.extra_gbp > 0 && 'text-accent',
                )}
              >
                {`About ${q.extra_gbp > 0 ? gbp(q.typical_gbp) : pence(q.typical_gbp)} a reel`}
              </span>
              <span className="text-[11px] text-fg-subtle">
                {q.extra_minutes
                  ? `About ${duration(q.extra_minutes)} longer each`
                  : 'The quickest'}
              </span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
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
