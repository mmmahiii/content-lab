'use client';

import {
  Brain,
  Ear,
  Eye,
  MessageCircle,
  PauseCircle,
  Plus,
  Sparkles,
  Users,
  Wand2,
  GraduationCap,
} from 'lucide-react';
import Link from 'next/link';

import { NpcAvatar } from '@/components/npc/avatar';
import { NpcHive } from '@/components/npc/hive';
import { Card, Notice, Pill, Skeleton } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { gbp, timeAgo, useFactory, type Overview } from '@/lib/factory';
import { KIND_STYLE, type NpcSummary } from '@/lib/studio';

const KIND_LABEL = {
  text: 'Text formats',
  animation: 'Animation',
  real: 'Real-life video',
} as const;

export function NpcFloor() {
  const npcs = useFactory<{ npcs: NpcSummary[] }>('/npcs', 6000);
  const overview = useFactory<Overview>('/overview', 15000);
  const spend = overview.data?.spend;
  const waiting = (npcs.data?.npcs ?? []).reduce(
    (n, npc) => n + npc.pages.reduce((m, p) => m + p.stats.waiting, 0),
    0,
  );
  const working = (npcs.data?.npcs ?? []).reduce(
    (n, npc) => n + npc.pages.reduce((m, p) => m + p.stats.in_progress, 0),
    0,
  );

  return (
    <>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-accent">
            Experimental layout
          </p>
          <h1 className="text-2xl font-bold tracking-tight md:text-[30px]">Your NPCs</h1>
          <p className="mt-1 max-w-2xl text-sm text-fg-muted">
            Every page is run by an NPC. Talk to them, tell them what to make (a topic, things to
            repeat in every video, how many), and press Learn when there&apos;s something new. They
            make the videos; you approve or kill.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="accent" size="sm">
            <Link href="/create">
              <Wand2 className="h-4 w-4" /> Make a batch
            </Link>
          </Button>
          <Button asChild size="sm">
            <Link href="/npcs/new">
              <Plus className="h-4 w-4" /> New NPC
            </Link>
          </Button>
        </div>
      </header>

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat
          label="Spent this month"
          value={spend ? `${gbp(spend.spent_gbp)} / ${gbp(spend.cap_gbp, 0)}` : '…'}
          href="/control"
        />
        <Stat
          label="Waiting for you"
          value={String(waiting)}
          href="/reels?status=ready"
          tone={waiting ? 'accent' : undefined}
        />
        <Stat label="Being made now" value={String(working)} href="/reels" />
        <Stat
          label="Per-reel limit"
          value={spend ? `${Math.round(spend.reel_cap_gbp * 100)}p` : '…'}
          href="/control"
        />
      </div>
      {spend?.paused ? (
        <div className="mb-6">
          <Notice tone="danger">
            <PauseCircle className="mr-1 inline h-4 w-4" /> Everything is paused. Nothing new is
            made until you resume on the{' '}
            <Link className="underline" href="/control">
              control panel
            </Link>
            .
          </Notice>
        </div>
      ) : null}

      {npcs.error && !npcs.data ? <Notice tone="danger">{npcs.error}</Notice> : null}
      {!npcs.data && !npcs.error ? <Skeleton className="h-80" /> : null}

      {npcs.data?.npcs.length ? (
        <div className="mb-6">
          <NpcHive npcs={npcs.data.npcs} />
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(npcs.data?.npcs ?? []).map((npc) => (
          <NpcCard key={npc.id} npc={npc} />
        ))}
        <Link href="/npcs/new" className="group">
          <Card className="flex h-full min-h-64 flex-col items-center justify-center gap-3 border-dashed text-center transition-colors group-hover:border-line-strong">
            <div className="flex h-16 w-16 items-center justify-center rounded-full border border-dashed border-line-strong">
              <Plus className="h-6 w-6 text-fg-muted" />
            </div>
            <div className="font-semibold">Set up a new NPC</div>
            <p className="max-w-xs text-sm text-fg-muted">
              Pick a look, answer as many questions as you like, and let it decide the rest.
            </p>
          </Card>
        </Link>
      </div>

      <h2 className="mb-3 mt-10 text-sm font-semibold uppercase tracking-wider text-fg-subtle">
        What the NPCs are plugged into
      </h2>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Sense
          icon={Eye}
          title="Eyes"
          href="/eyes"
          status="built"
          text="Read screenshots of winning reels; NPCs copy their shapes, never their words."
        />
        <Sense
          icon={Ear}
          title="Ears"
          href="/ears"
          status="partly"
          text="Pick the sound for what's on screen: sizzles, pings, typing. Music only from your tracks."
        />
        <Sense
          icon={Brain}
          title="Learning"
          href="/learn"
          status="built"
          text="Paste ~100 hooks at a time; each NPC learns at once and shows what changes in its next 20 videos."
        />
        <Sense
          icon={Users}
          title="NPCs working together"
          status="not built"
          text="Collabs, guest spots and NPCs critiquing each other's scripts. Planned for later."
        />
      </div>
    </>
  );
}

function Stat({
  label,
  value,
  href,
  tone,
}: {
  label: string;
  value: string;
  href: string;
  tone?: 'accent';
}) {
  return (
    <Link href={href} className="group">
      <Card className="p-4 transition-colors group-hover:border-line-strong">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-fg-subtle">
          {label}
        </div>
        <div
          className={`mt-1 text-xl font-bold tabular-nums ${tone === 'accent' ? 'text-accent' : ''}`}
        >
          {value}
        </div>
      </Card>
    </Link>
  );
}

function Sense({
  icon: Icon,
  title,
  text,
  href,
  status,
}: {
  icon: typeof Eye;
  title: string;
  text: string;
  href?: string;
  status: 'built' | 'partly' | 'not built';
}) {
  const badge =
    status === 'built' ? (
      <Pill tone="approved">Works</Pill>
    ) : status === 'partly' ? (
      <Pill tone="draft">Partly built</Pill>
    ) : (
      <Pill>Not built yet</Pill>
    );
  const body = (
    <Card
      className={`h-full p-4 ${href ? 'transition-colors hover:border-line-strong' : 'opacity-60'}`}
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-2 font-semibold">
          <Icon className="h-4 w-4 text-fg-muted" /> {title}
        </span>
        {badge}
      </div>
      <p className="text-sm text-fg-muted">{text}</p>
    </Card>
  );
  return href ? <Link href={href}>{body}</Link> : body;
}

function NpcCard({ npc }: { npc: NpcSummary }) {
  const totals = npc.pages.reduce(
    (t, p) => ({
      made: t.made + p.stats.made,
      waiting: t.waiting + p.stats.waiting,
      posted: t.posted + p.stats.posted,
      working: t.working + p.stats.in_progress,
    }),
    { made: 0, waiting: 0, posted: 0, working: 0 },
  );
  const last = npc.last_message;
  return (
    <Card className="relative flex flex-col overflow-hidden p-0">
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-36 opacity-40"
        style={{
          background: `radial-gradient(80% 100% at 30% 0%, ${npc.look.color}55, transparent)`,
        }}
      />
      <div className="relative flex items-start gap-4 p-5 pb-3">
        <Link href={`/npcs/${npc.id}`} aria-label={`Talk to ${npc.name}`}>
          <NpcAvatar look={npc.look} size={88} mood={totals.working ? 'thinking' : 'idle'} />
        </Link>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <Link href={`/npcs/${npc.id}`} className="text-lg font-bold hover:underline">
              {npc.name}
            </Link>
            {npc.demo ? <Pill>Demo</Pill> : null}
          </div>
          <p className="text-sm text-fg-muted">{npc.title}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {npc.pages.map((p) => (
              <Link
                key={p.id}
                href={`/pages/${p.id}`}
                className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 text-[11px] font-semibold hover:border-line-strong"
                title={p.about}
              >
                {p.handle}
              </Link>
            ))}
          </div>
        </div>
      </div>
      <div className="relative mx-5 mb-3 flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="text-fg-subtle">Makes:</span>
        {(['text', 'animation', 'real'] as const).map((k) => {
          const n = npc.pages.reduce((m, p) => m + (p.kinds?.[k] ?? 0), 0);
          return (
            <span
              key={k}
              className={`rounded-full border bg-gradient-to-b px-2 py-0.5 font-semibold ${n ? `${KIND_STYLE[k].ring} ${KIND_STYLE[k].tint}` : 'border-line text-fg-subtle line-through'}`}
              title={`${n} formats`}
            >
              {KIND_LABEL[k]}
            </span>
          );
        })}
      </div>
      {npc.last_lesson ? (
        <Link
          href="/learn"
          className="relative mx-5 mb-2 flex items-start gap-1.5 rounded-xl border border-accent/25 bg-accent/5 px-3 py-1.5 text-xs hover:border-accent/50"
        >
          <GraduationCap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
          <span className="min-w-0">
            <span className="line-clamp-1 text-fg">{npc.last_lesson}</span>
            {npc.next_shapes?.length ? (
              <span className="block text-fg-subtle">
                Next 20 open with: {npc.next_shapes.map((x) => `${x.label} ×${x.count}`).join(', ')}
              </span>
            ) : null}
          </span>
        </Link>
      ) : null}
      {last ? (
        <div className="relative mx-5 mb-3 rounded-2xl rounded-tl-sm border border-line bg-white/5 px-3 py-2 text-sm text-fg-muted">
          <span className="line-clamp-2">
            {last.role === 'you' ? <b className="text-fg">You: </b> : null}
            {last.text}
          </span>
          <span className="mt-1 block text-[10px] text-fg-subtle">{timeAgo(last.at)}</span>
        </div>
      ) : null}
      <div className="grid grid-cols-3 gap-px border-y border-line bg-line text-center">
        {[
          ['Made', totals.made],
          ['Waiting', totals.waiting],
          ['Posted', totals.posted],
        ].map(([label, n]) => (
          <div key={label as string} className="bg-ink-raised py-2.5">
            <div className="text-lg font-bold tabular-nums">{n}</div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-fg-subtle">
              {label}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-auto flex flex-wrap items-center gap-2 p-4">
        <Button asChild size="sm" variant="primary">
          <Link href={`/npcs/${npc.id}`}>
            <MessageCircle className="h-4 w-4" /> Talk
            {npc.questions ? (
              <span className="ml-1 rounded-full bg-accent px-1.5 text-[11px] text-accent-ink">
                {npc.questions}
              </span>
            ) : null}
          </Link>
        </Button>
        <Button asChild size="sm">
          <Link href={`/create?npc=${npc.id}`}>
            <Sparkles className="h-4 w-4" /> Make videos
          </Link>
        </Button>
        {npc.themes.length ? (
          <span
            className="ml-auto truncate text-[11px] text-fg-subtle"
            title={npc.themes.join(', ')}
          >
            Always: {npc.themes.slice(0, 2).join(', ')}
          </span>
        ) : null}
      </div>
    </Card>
  );
}
