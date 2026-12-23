'use client';

import {
  ArrowLeft,
  Brain,
  CalendarDays,
  Check,
  Ear,
  Eye,
  GraduationCap,
  Loader2,
  Minus,
  Plus,
  Send,
  Sparkles,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';

import { NpcAvatar } from '@/components/npc/avatar';
import { LearnReportCard } from '@/components/npc/learn-report';
import { Card, CardTitle, Notice, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import { FACTORY_BASE, pence, sendJson, timeAgo, useFactory } from '@/lib/factory';
import {
  describeSources,
  type BatchResult,
  type NpcDetail,
  type NpcMessage,
  type NpcQuestion,
  type Proposal,
} from '@/lib/studio';

const STARTERS = [
  'How are my videos doing?',
  'Make 20 videos about ',
  'From now on always include ',
  'Show me your latest videos',
  'Why did you make the last one like that?',
  "What's trending in my niche?",
];

export function NpcRoom({ id }: { id: string }) {
  const npc = useFactory<NpcDetail>(`/npcs/${id}`, 5000);
  const notify = useToast();
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [learning, setLearning] = useState(false);
  const [talking, setTalking] = useState(false);
  const [pending, setPending] = useState<NpcMessage[]>([]);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  const messages = [...(npc.data?.messages ?? []), ...pending];
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' });
  }, [messages.length]);

  const speak = () => {
    setTalking(true);
    setTimeout(() => setTalking(false), 1800);
  };

  async function send(value = text) {
    const body = value.trim();
    if (!body || sending) return;
    setSending(true);
    setText('');
    setPending([
      { id: -1, npc_id: id, role: 'you', text: body, at: new Date().toISOString(), meta: {} },
    ]);
    try {
      await sendJson(`/npcs/${id}/chat`, 'POST', { text: body });
      await npc.reload();
      speak();
    } catch (err) {
      notify((err as Error).message, 'danger');
      setText(body);
    } finally {
      setPending([]);
      setSending(false);
    }
  }

  async function learn() {
    setLearning(true);
    try {
      await sendJson(`/npcs/${id}/learn`, 'POST', {});
      npc.reload();
      speak();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setLearning(false);
    }
  }

  if (npc.error && !npc.data) return <Notice tone="danger">{npc.error}</Notice>;
  if (!npc.data) return <Skeleton className="h-[70vh]" />;
  const n = npc.data;
  const mood = sending || learning ? 'thinking' : talking ? 'talking' : 'idle';

  return (
    <>
      <Link
        href="/"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
      >
        <ArrowLeft className="h-4 w-4" /> All NPCs
      </Link>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        {/* Left: the NPC and the chat */}
        <Card className="flex min-h-[78vh] flex-col overflow-hidden p-0">
          <div
            className="relative flex flex-wrap items-center gap-4 border-b border-line p-5"
            style={{
              background: `radial-gradient(70% 140% at 10% 0%, ${n.look.color}40, transparent)`,
            }}
          >
            <NpcAvatar look={n.look} size={112} mood={mood} />
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <h1 className="text-2xl font-bold tracking-tight">{n.name}</h1>
                {n.demo ? <Pill>Demo</Pill> : null}
              </div>
              <p className="text-sm text-fg-muted">{n.title}</p>
              {n.persona.vibe ? (
                <p className="mt-1 text-xs text-fg-subtle">“{n.persona.vibe}”</p>
              ) : null}
              <div className="mt-2 flex flex-wrap gap-1.5">
                {n.pages.map((p) => (
                  <Link
                    key={p.id}
                    href={`/pages/${p.id}`}
                    className="rounded-full border border-line px-2 py-0.5 text-[11px] font-semibold hover:border-line-strong"
                  >
                    {p.handle}
                  </Link>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="accent" onClick={learn} disabled={learning}>
                {learning ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <GraduationCap className="h-4 w-4" />
                )}
                Learn
              </Button>
              <Button asChild size="sm">
                <Link href={`/create?npc=${n.id}`}>
                  <Sparkles className="h-4 w-4" /> Make videos
                </Link>
              </Button>
              <Button asChild size="sm">
                <Link href={n.pages[0] ? `/routine?page=${n.pages[0].id}` : '/routine'}>
                  <CalendarDays className="h-4 w-4" /> My week
                </Link>
              </Button>
            </div>
          </div>

          <div
            ref={scroller}
            className="flex-1 space-y-3 overflow-y-auto p-5"
            style={{ maxHeight: '58vh' }}
          >
            {messages.map((m) => (
              <Bubble key={`${m.id}-${m.at}`} m={m} npc={n} onMade={() => npc.reload()} />
            ))}
            {sending ? (
              <div className="flex items-center gap-2 text-sm text-fg-subtle">
                <Loader2 className="h-4 w-4 animate-spin" /> {n.name} is thinking…
              </div>
            ) : null}
          </div>

          <div className="border-t border-line p-4">
            <div className="mb-2 flex gap-1.5 overflow-x-auto pb-1">
              {STARTERS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => {
                    if (s.endsWith(' ')) {
                      setText(s);
                      input.current?.focus();
                    } else send(s);
                  }}
                  className="shrink-0 rounded-full border border-line px-3 py-1 text-xs text-fg-muted hover:border-line-strong hover:text-fg"
                >
                  {s.trim()}
                  {s.endsWith(' ') ? '…' : ''}
                </button>
              ))}
            </div>
            <form
              className="flex items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                send();
              }}
            >
              <textarea
                ref={input}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    send();
                  }
                }}
                rows={1}
                placeholder={`Talk to ${n.name}: “make 30 videos about cheap pasta, always end on the price”`}
                className={cn(inputClass, 'min-h-11 resize-none')}
              />
              <Button
                type="submit"
                variant="primary"
                size="icon"
                disabled={!text.trim() || sending}
                aria-label="Send"
              >
                <Send className="h-4 w-4" />
              </Button>
            </form>
          </div>
        </Card>

        {/* Right: questions, brain, videos, senses */}
        <div className="space-y-4">
          <Questions npc={n} onDone={() => npc.reload()} />
          <ReportCard npc={n} onLearned={() => npc.reload()} />
          <BrainCard npc={n} onSaved={() => npc.reload()} />
          <Card>
            <CardTitle
              hint={
                <Link href="/reels" className="hover:text-fg">
                  All reels
                </Link>
              }
            >
              Latest videos
            </CardTitle>
            {n.reels.length ? (
              <div className="grid grid-cols-3 gap-2">
                {n.reels.slice(0, 9).map((r) => (
                  <Link
                    key={r.id}
                    href={`/reels/${r.id}`}
                    className="group relative aspect-[9/16] overflow-hidden rounded-xl bg-white/5"
                    title={r.hook ?? r.id}
                  >
                    {r.has_video ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={`${FACTORY_BASE}/reels/${r.id}/cover`}
                        alt=""
                        className="h-full w-full object-cover transition-transform group-hover:scale-105"
                      />
                    ) : (
                      <div className="flex h-full items-center justify-center p-1 text-center text-[10px] text-fg-subtle">
                        {['queued', 'planning', 'rendering'].includes(r.status)
                          ? (r.error ?? <Loader2 className="h-4 w-4 animate-spin" />)
                          : r.status}
                      </div>
                    )}
                    <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 p-1 text-[9px] leading-tight text-white/90 line-clamp-2">
                      {r.hook ?? r.id}
                    </span>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="text-sm text-fg-muted">Nothing yet. Ask {n.name} to make some.</p>
            )}
            {n.reels[0] && describeSources(n.reels[0].visual_sources) ? (
              <p className="mt-2 text-[11px] text-fg-subtle">
                Latest made from: {describeSources(n.reels[0].visual_sources)}
              </p>
            ) : null}
          </Card>
          <Card>
            <CardTitle>Senses</CardTitle>
            <div className="space-y-2 text-sm">
              <Link
                href="/eyes"
                className="flex items-center gap-2 rounded-xl border border-line p-2.5 hover:border-line-strong"
              >
                <Eye className="h-4 w-4 text-fg-muted" />{' '}
                <span className="flex-1">Eyes: what&apos;s winning in the feed</span>
                <Pill tone="approved">Works</Pill>
              </Link>
              <Link
                href="/ears"
                className="flex items-center gap-2 rounded-xl border border-line p-2.5 hover:border-line-strong"
              >
                <Ear className="h-4 w-4 text-fg-muted" />{' '}
                <span className="flex-1">Ears: sound for each scene</span>
                <Pill tone="draft">Partly built</Pill>
              </Link>
              <div className="flex items-center gap-2 rounded-xl border border-dashed border-line p-2.5 text-fg-subtle">
                <Brain className="h-4 w-4" /> <span className="flex-1">Talk to other NPCs</span>
                <Pill>Not built yet</Pill>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

function Bubble({ m, npc, onMade }: { m: NpcMessage; npc: NpcDetail; onMade: () => void }) {
  const mine = m.role === 'you';
  return (
    <div className={cn('flex gap-2', mine ? 'justify-end' : 'justify-start')}>
      {!mine ? <NpcAvatar look={npc.look} size={30} className="mt-1 shrink-0" /> : null}
      <div className={cn('max-w-[85%] space-y-2', mine && 'items-end')}>
        <div
          className={cn(
            'whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-sm leading-relaxed',
            mine ? 'rounded-br-sm bg-fg text-ink' : 'rounded-bl-sm border border-line bg-white/6',
          )}
        >
          {m.text}
        </div>
        {m.meta.proposal ? (
          <ProposalCard p={m.meta.proposal} npc={npc} messageId={m.id} onMade={onMade} />
        ) : null}
        {m.meta.reels?.length ? (
          <div className="flex gap-1.5 overflow-x-auto">
            {m.meta.reels.map((r) => (
              <Link
                key={r}
                href={`/reels/${r}`}
                className="shrink-0 rounded-lg border border-line px-2 py-1 font-mono text-[11px] text-fg-muted hover:text-fg"
              >
                {r}
              </Link>
            ))}
          </div>
        ) : null}
        {m.meta.lessons?.length ? (
          <ul className="space-y-1 rounded-2xl border border-accent/30 bg-accent/5 p-3 text-xs text-fg-muted">
            {m.meta.lessons.map((l) => (
              <li key={l} className="flex gap-1.5">
                <GraduationCap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" /> {l}
              </li>
            ))}
          </ul>
        ) : null}
        {m.meta.remembered?.length ? (
          <div className="flex flex-wrap gap-1">
            {m.meta.remembered.map((t) => (
              <Pill key={t} tone="approved">
                Every video: {t}
              </Pill>
            ))}
          </div>
        ) : null}
        <div className={cn('text-[10px] text-fg-subtle', mine && 'text-right')}>
          {m.at ? timeAgo(m.at) : ''}
          {m.meta.by === 'built-in' ? ' · built-in reply (no Claude key)' : ''}
        </div>
      </div>
    </div>
  );
}

function ProposalCard({
  p,
  npc,
  messageId,
  onMade,
}: {
  p: Proposal;
  npc: NpcDetail;
  messageId: number;
  onMade: () => void;
}) {
  const notify = useToast();
  const [count, setCount] = useState(p.count);
  const [topic, setTopic] = useState(p.topic);
  const [themes, setThemes] = useState<string[]>(p.themes);
  const [theme, setTheme] = useState('');
  const [pageId, setPageId] = useState(p.page_id ?? npc.pages[0]?.id ?? '');
  const [busy, setBusy] = useState(false);
  const made = p.status === 'made';

  async function make() {
    setBusy(true);
    try {
      const out = await sendJson<BatchResult>(`/npcs/${npc.id}/make`, 'POST', {
        page_id: pageId,
        count,
        topic,
        themes,
        kind: p.kind || null,
        message_id: messageId,
      });
      notify(`${out.reel_ids.length} videos started`, 'success');
      onMade();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-2xl border border-line-strong bg-ink-sunken p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wider text-fg-subtle">
          Batch plan
        </span>
        {made ? (
          <Pill tone="approved">Started · {p.reel_ids?.length ?? count} videos</Pill>
        ) : (
          <Pill tone="draft">Waiting for your OK</Pill>
        )}
      </div>
      <div className="space-y-3 text-sm">
        <div className="flex items-center gap-3">
          <span className="w-16 text-fg-subtle">How many</span>
          <button
            type="button"
            disabled={made}
            onClick={() => setCount(Math.max(1, count - 5))}
            className="rounded-full border border-line p-1"
          >
            <Minus className="h-3 w-3" />
          </button>
          <span className="w-8 text-center text-lg font-bold tabular-nums">{count}</span>
          <button
            type="button"
            disabled={made}
            onClick={() => setCount(Math.min(100, count + 5))}
            className="rounded-full border border-line p-1"
          >
            <Plus className="h-3 w-3" />
          </button>
          <span className="ml-auto text-xs text-fg-subtle">
            about {pence(count * 0.03)}, never more than {pence(count * 0.1)}
          </span>
        </div>
        <label className="flex items-center gap-3">
          <span className="w-16 text-fg-subtle">About</span>
          <input
            disabled={made}
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            className={cn(inputClass, 'py-1.5')}
          />
        </label>
        {npc.pages.length > 1 ? (
          <label className="flex items-center gap-3">
            <span className="w-16 text-fg-subtle">Page</span>
            <select
              disabled={made}
              value={pageId}
              onChange={(e) => setPageId(e.target.value)}
              className={cn(inputClass, 'py-1.5')}
            >
              {npc.pages.map((pg) => (
                <option key={pg.id} value={pg.id}>
                  {pg.handle}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <div className="flex items-start gap-3">
          <span className="w-16 pt-1 text-fg-subtle">In every one</span>
          <div className="flex flex-1 flex-wrap items-center gap-1.5">
            {themes.map((t) => (
              <span
                key={t}
                className="inline-flex items-center gap-1 rounded-full border border-signal/40 bg-signal/10 px-2 py-0.5 text-xs text-signal"
              >
                {t}
                {!made ? (
                  <button
                    type="button"
                    onClick={() => setThemes(themes.filter((x) => x !== t))}
                    aria-label={`Remove ${t}`}
                  >
                    <X className="h-3 w-3" />
                  </button>
                ) : null}
              </span>
            ))}
            {!made ? (
              <input
                value={theme}
                onChange={(e) => setTheme(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && theme.trim()) {
                    e.preventDefault();
                    setThemes([...themes, theme.trim()]);
                    setTheme('');
                  }
                }}
                placeholder="+ add a theme"
                className="min-w-24 flex-1 bg-transparent text-xs outline-none placeholder:text-fg-subtle"
              />
            ) : null}
          </div>
        </div>
        {p.kinds?.length ? (
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="w-16 text-fg-subtle">Kinds</span>
            {p.kinds.map((k) => (
              <span key={k} className="rounded-full border border-line px-2 py-0.5">
                {{ text: 'Text formats', animation: 'Animation', real: 'Real-life video' }[k]}
              </span>
            ))}
          </div>
        ) : null}
        {p.templates.length ? (
          <p className="text-xs text-fg-subtle">
            Spread over {p.templates.length} formats: {p.templates.map((t) => t.name).join(', ')}
          </p>
        ) : null}
        {p.angles.length ? (
          <p className="text-xs text-fg-subtle">Angles like: {p.angles.slice(0, 3).join(' · ')}…</p>
        ) : null}
      </div>
      {!made ? (
        <div className="mt-3 flex gap-2">
          <Button size="sm" variant="accent" onClick={make} disabled={busy || !topic.trim()}>
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}{' '}
            Make them
          </Button>
          <Button asChild size="sm" variant="ghost">
            <Link
              href={`/create?npc=${npc.id}&topic=${encodeURIComponent(topic)}&count=${count}&themes=${encodeURIComponent(themes.join('|'))}`}
            >
              Open in the builder
            </Link>
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function Questions({ npc, onDone }: { npc: NpcDetail; onDone: () => void }) {
  const notify = useToast();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  async function answer(q: NpcQuestion, value: string) {
    try {
      await sendJson(`/npcs/${npc.id}/answer`, 'POST', { question_id: q.id, answer: value });
      notify(value ? 'Thanks, saved to its brain' : 'Skipped', 'success');
      onDone();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  }
  return (
    <Card>
      <CardTitle hint="most useful first">{npc.name} would like to know</CardTitle>
      {npc.questions_list.length ? (
        <div className="space-y-3">
          {npc.questions_list.map((q) => (
            <div key={q.id} className="rounded-2xl border border-line p-3">
              <p className="text-sm font-semibold leading-snug">{q.q}</p>
              <p className="mt-1 text-xs text-fg-subtle">Why it helps: {q.why}</p>
              {q.link ? (
                <Button asChild size="sm" className="mt-2">
                  <Link href={q.link}>Go there</Link>
                </Button>
              ) : (
                <>
                  {q.chips.length ? (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {q.chips.map((c) => (
                        <button
                          key={c}
                          type="button"
                          onClick={() => answer(q, c)}
                          className="rounded-full border border-line px-2.5 py-1 text-xs hover:border-line-strong"
                        >
                          {c}
                        </button>
                      ))}
                    </div>
                  ) : null}
                  <form
                    className="mt-2 flex gap-1.5"
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (drafts[q.id]?.trim()) answer(q, drafts[q.id]);
                    }}
                  >
                    <input
                      value={drafts[q.id] ?? ''}
                      onChange={(e) => setDrafts({ ...drafts, [q.id]: e.target.value })}
                      placeholder="Your answer"
                      className={cn(inputClass, 'py-1.5 text-xs')}
                    />
                    <Button type="submit" size="sm" variant="primary">
                      Save
                    </Button>
                  </form>
                </>
              )}
              <button
                type="button"
                onClick={() => answer(q, '')}
                className="mt-1.5 text-[11px] text-fg-subtle hover:text-fg"
              >
                Skip, you decide
              </button>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-fg-muted">
          No questions right now. It&apos;ll ask when it learns something new.
        </p>
      )}
    </Card>
  );
}

function ReportCard({ npc, onLearned }: { npc: NpcDetail; onLearned: () => void }) {
  const r = npc.brain.last_report;
  const notify = useToast();
  const [open, setOpen] = useState(false);
  const [hooks, setHooks] = useState('');
  const [busy, setBusy] = useState(false);
  async function feed() {
    setBusy(true);
    try {
      const out = await sendJson<{ added: number; duplicates: number }>('/eyes/hooks', 'POST', {
        text: hooks,
        npc_id: npc.id,
      });
      notify(
        out.added ? `${npc.name} learned from ${out.added} hooks` : 'Already had all of those',
        'success',
      );
      setHooks('');
      setOpen(false);
      onLearned();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <CardTitle
        hint={
          <button type="button" onClick={() => setOpen(!open)} className="underline">
            {open ? 'close' : 'feed me hooks'}
          </button>
        }
      >
        What I learned → what changes
      </CardTitle>
      {open ? (
        <div className="mb-4">
          <textarea
            value={hooks}
            onChange={(e) => setHooks(e.target.value)}
            rows={5}
            placeholder={`Paste hooks for ${npc.name}, one per line`}
            className={cn(inputClass, 'text-xs')}
          />
          <div className="mt-2 flex justify-end">
            <Button size="sm" variant="accent" onClick={feed} disabled={busy || !hooks.trim()}>
              {busy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <GraduationCap className="h-4 w-4" />
              )}
              Learn from these
            </Button>
          </div>
        </div>
      ) : null}
      {r ? (
        <LearnReportCard report={r} compact />
      ) : (
        <p className="text-xs text-fg-subtle">
          Nothing yet. Paste a pile of hooks on the Learning page, or approve and kill a few videos,
          then press Learn.
        </p>
      )}
    </Card>
  );
}

function BrainCard({ npc, onSaved }: { npc: NpcDetail; onSaved: () => void }) {
  const notify = useToast();
  const [adding, setAdding] = useState('');
  const b = npc.brain;
  async function saveThemes(themes: string[]) {
    try {
      await sendJson(`/npcs/${npc.id}`, 'PATCH', { themes });
      onSaved();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  }
  return (
    <Card>
      <CardTitle
        hint={b.last_learned_at ? `learned ${timeAgo(b.last_learned_at)}` : 'never learned yet'}
      >
        Brain
      </CardTitle>
      <div className="mb-1 text-xs font-semibold text-fg-muted">In every video</div>
      <div className="mb-3 flex flex-wrap items-center gap-1.5">
        {b.themes.map((t) => (
          <span
            key={t}
            className="inline-flex items-center gap-1 rounded-full border border-signal/40 bg-signal/10 px-2 py-0.5 text-xs text-signal"
          >
            {t}
            <button
              type="button"
              onClick={() => saveThemes(b.themes.filter((x) => x !== t))}
              aria-label={`Remove ${t}`}
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
        <input
          value={adding}
          onChange={(e) => setAdding(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && adding.trim()) {
              e.preventDefault();
              saveThemes([...b.themes, adding.trim()]);
              setAdding('');
            }
          }}
          placeholder="+ add (Enter)"
          className="min-w-24 flex-1 bg-transparent text-xs outline-none placeholder:text-fg-subtle"
        />
      </div>
      {b.never.length ? (
        <>
          <div className="mb-1 text-xs font-semibold text-fg-muted">Never</div>
          <p className="mb-3 text-xs text-fg-subtle">{b.never.join(' · ')}</p>
        </>
      ) : null}
      <div className="mb-1 text-xs font-semibold text-fg-muted">Lessons</div>
      {b.lessons.length ? (
        <ul className="max-h-48 space-y-1.5 overflow-y-auto text-xs text-fg-muted">
          {[...b.lessons]
            .reverse()
            .slice(0, 8)
            .map((l, i) => (
              <li key={`${l.at}-${i}`} className="flex gap-1.5">
                <GraduationCap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
                <span>{l.text}</span>
              </li>
            ))}
        </ul>
      ) : (
        <p className="text-xs text-fg-subtle">
          Press Learn after you approve, kill or add results.
        </p>
      )}
    </Card>
  );
}
