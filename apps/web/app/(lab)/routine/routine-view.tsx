'use client';

import {
  ArrowDown,
  ArrowUp,
  CalendarDays,
  Clapperboard,
  Loader2,
  Minus,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
  Undo2,
  Wand2,
} from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useState, type ButtonHTMLAttributes } from 'react';

import { Card, CardTitle, Modal, Notice, PageHeader, Pill, Skeleton } from '@/components/lab/ui';
import { NpcAvatar } from '@/components/npc/avatar';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import {
  REEL_KIND_LABELS,
  REEL_STATUS_LABELS,
  REEL_STATUS_TONES,
  pence,
  sendJson,
  useFactory,
} from '@/lib/factory';
import {
  dayLabel,
  type MadePost,
  type PlannedPost,
  type RoutineMode,
  type RoutineView,
  type Storyline,
} from '@/lib/routine';
import type { NpcSummary } from '@/lib/studio';

import { PostDialog, StorylineDialog } from './dialogs';

/** Sends a change, shows the answer straight away, and says so when it didn't work. */
export type Act = (path: string, method: string, body?: unknown, said?: string) => Promise<boolean>;

export function RoutineScreen() {
  const params = useSearchParams();
  const router = useRouter();
  const npcs = useFactory<{ npcs: NpcSummary[] }>('/npcs');
  const pages = (npcs.data?.npcs ?? []).flatMap((n) => n.pages.map((p) => ({ ...p, npc: n })));
  const asked = params.get('page');
  const page = pages.find((p) => p.id === asked) ?? pages[0];

  return (
    <>
      <PageHeader
        title="Routine"
        subtitle="A page can plan its own next week: what to make, and the storylines it keeps coming back to. Change, replace or remove anything. What you touch stays yours."
      />
      {npcs.error && !npcs.data ? <Notice tone="danger">{npcs.error}</Notice> : null}
      {pages.length > 1 ? (
        <div className="mb-5 flex gap-2 overflow-x-auto pb-1" role="group" aria-label="Page">
          {pages.map((p) => (
            <button
              key={p.id}
              type="button"
              aria-pressed={p.id === page?.id}
              onClick={() => router.replace(`/routine?page=${p.id}`, { scroll: false })}
              className={cn(
                'flex shrink-0 items-center gap-2 rounded-2xl border px-3 py-1.5 text-sm font-semibold',
                p.id === page?.id
                  ? 'border-fg bg-white/8'
                  : 'border-line text-fg-muted hover:border-line-strong',
              )}
            >
              <NpcAvatar look={p.npc.look} size={28} />
              {p.handle}
            </button>
          ))}
        </div>
      ) : null}
      {page ? <PageRoutine key={page.id} pageId={page.id} /> : null}
      {!npcs.data && !npcs.error ? <Skeleton className="h-96" /> : null}
    </>
  );
}

function PageRoutine({ pageId }: { pageId: string }) {
  const notify = useToast();
  const loaded = useFactory<RoutineView>(`/routine/${pageId}`, 10_000);
  const [view, setView] = useState<RoutineView | null>(null);
  const [busy, setBusy] = useState('');
  const [editing, setEditing] = useState<PlannedPost | 'new' | null>(null);
  const [story, setStory] = useState<Storyline | 'new' | null>(null);
  const [replacing, setReplacing] = useState(false);
  useEffect(() => {
    if (loaded.data) setView(loaded.data);
  }, [loaded.data]);

  const act: Act = async (path, method, body = {}, said) => {
    setBusy(path);
    try {
      setView(await sendJson<RoutineView>(path, method, body));
      if (said) notify(said, 'success');
      return true;
    } catch (err) {
      notify((err as Error).message, 'danger');
      loaded.reload();
      return false;
    } finally {
      setBusy('');
    }
  };

  if (!view)
    return loaded.error ? (
      <Notice tone="danger">{loaded.error}</Notice>
    ) : (
      <Skeleton className="h-96" />
    );

  const planPath = `/routine/${pageId}/plan`;
  const planning = busy === planPath || view.planning;
  const plan = (replace: boolean) =>
    act(planPath, 'POST', { replace }, 'Planned. Have a look and change what you like.');
  const days = Array.from(new Set(view.posts.map((p) => p.day as string)));
  const queue = view.posts.filter((p) => !p.only_on);
  const untouched = view.posts.filter((p) => !p.yours).length;
  const live = view.storylines.filter((s) => s.status !== 'ended');
  const ended = view.storylines.filter((s) => s.status === 'ended');

  const postCard = (post: PlannedPost, missed = false) => (
    <PostCard
      key={post.id}
      post={post}
      missed={missed}
      busy={Boolean(busy)}
      most={view.cost.day_most_gbp / view.settings.per_day}
      first={queue[0]?.id === post.id}
      last={queue.at(-1)?.id === post.id}
      onEdit={() => setEditing(post)}
      act={act}
    />
  );

  return (
    <div className="space-y-5">
      <Switch view={view} busy={Boolean(busy)} act={act} />
      {view.note ? <Notice tone="accent">{view.note}</Notice> : null}
      {view.page.status === 'paused' ? (
        <Notice>
          {view.page.handle} is paused, so nothing is made for it until you resume the page.
        </Notice>
      ) : null}
      {view.paused ? (
        <Notice>Everything is paused on the control panel, so no paid planning runs.</Notice>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section aria-label="The plan">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="mr-auto text-lg font-bold">Coming up</h2>
            <Button size="sm" onClick={() => setEditing('new')}>
              <Plus className="h-4 w-4" /> Add my own
            </Button>
            {untouched ? (
              <Button size="sm" onClick={() => setReplacing(true)} disabled={planning}>
                <RefreshCw className="h-4 w-4" /> Plan again
              </Button>
            ) : null}
            {view.open_slots ? (
              <Button
                size="sm"
                variant="accent"
                onClick={() => plan(false)}
                disabled={planning || Boolean(busy)}
              >
                {planning ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Wand2 className="h-4 w-4" />
                )}
                {planning ? 'Planning…' : view.posts.length ? 'Fill the week' : 'Plan the week'}
              </Button>
            ) : null}
          </div>
          <p className="mb-4 text-xs text-fg-subtle">
            {view.can_think
              ? `Planning costs about ${pence(view.cost.plan_gbp)} each time and makes no videos.`
              : 'Add a Claude key in Settings for real planning. Without one you get a few ready-made single ideas.'}{' '}
            Make now starts one video, up to {pence(view.cost.day_most_gbp / view.settings.per_day)}
            .
          </p>

          {view.missed.length ? (
            <div className="mb-5">
              <h3 className="mb-2 text-sm font-semibold text-fg-muted">
                Its date went by. Change the date or remove it.
              </h3>
              <div className="space-y-2">{view.missed.map((p) => postCard(p, true))}</div>
            </div>
          ) : null}
          {days.map((day) => (
            <div key={day} className="mb-5">
              <h3 className="mb-2 text-sm font-semibold text-fg-muted">
                {dayLabel(day, view.today)}
              </h3>
              <div className="space-y-2">
                {view.posts.filter((p) => p.day === day).map((p) => postCard(p))}
              </div>
            </div>
          ))}
          {!view.posts.length && !view.missed.length ? (
            <Card className="py-12 text-center">
              <CalendarDays className="mx-auto h-8 w-8 text-fg-subtle" aria-hidden />
              <p className="mt-3 font-semibold">Nothing planned yet</p>
              <p className="mx-auto mt-1 max-w-sm text-sm text-fg-muted">
                Press Plan the week to see what {view.page.handle} would make, or add your own post.
                No video is made until you say so.
              </p>
            </Card>
          ) : null}
        </section>

        <aside className="space-y-5">
          <Card>
            <CardTitle
              hint={
                <button type="button" className="underline" onClick={() => setStory('new')}>
                  add my own
                </button>
              }
            >
              Storylines
            </CardTitle>
            <p className="mb-3 text-xs text-fg-subtle">
              Things the page keeps coming back to. They never fix how a reel is told, and every
              reel still works for someone who has never seen the page.
            </p>
            {live.length ? (
              <ul className="space-y-3">
                {live.map((s) => (
                  <StoryCard key={s.id} story={s} onEdit={() => setStory(s)} act={act} />
                ))}
              </ul>
            ) : (
              <p className="text-sm text-fg-muted">
                None yet. The page suggests some when it plans its week.
              </p>
            )}
            {ended.length ? (
              <details className="mt-3 text-sm">
                <summary className="cursor-pointer text-fg-subtle">Ended ({ended.length})</summary>
                <ul className="mt-2 space-y-3">
                  {ended.map((s) => (
                    <StoryCard key={s.id} story={s} onEdit={() => setStory(s)} act={act} />
                  ))}
                </ul>
              </details>
            ) : null}
          </Card>
          {view.made.length ? (
            <Card>
              <CardTitle>Made from the plan</CardTitle>
              <ul className="space-y-3">
                {view.made.map((p) => (
                  <MadeRow key={p.id} post={p} act={act} />
                ))}
              </ul>
            </Card>
          ) : null}
        </aside>
      </div>

      {editing ? (
        <PostDialog
          post={editing === 'new' ? null : editing}
          view={view}
          act={act}
          onClose={() => setEditing(null)}
        />
      ) : null}
      {story ? (
        <StorylineDialog
          story={story === 'new' ? null : story}
          pageId={pageId}
          act={act}
          onClose={() => setStory(null)}
        />
      ) : null}
      <Modal open={replacing} title="Plan again?" onClose={() => setReplacing(false)}>
        <p className="text-sm text-fg-muted">
          This swaps the {untouched} {untouched === 1 ? 'post' : 'posts'} you haven&apos;t touched
          for new ideas. Posts marked Yours stay where they are. It costs about{' '}
          {pence(view.cost.plan_gbp)}.
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={() => setReplacing(false)}>
            Keep this plan
          </Button>
          <Button
            size="sm"
            variant="accent"
            onClick={() => {
              setReplacing(false);
              void plan(true);
            }}
          >
            Plan again
          </Button>
        </div>
      </Modal>
    </div>
  );
}

function Switch({ view, busy, act }: { view: RoutineView; busy: boolean; act: Act }) {
  const { mode, per_day, kinds } = view.settings;
  const [confirm, setConfirm] = useState(false);
  const path = `/routine/${view.page.id}`;
  const most = pence(view.cost.day_most_gbp);
  const choices: { id: RoutineMode; label: string; what: string }[] = [
    {
      id: 'off',
      label: 'Off',
      what: 'Nothing happens by itself. You can still plan a week or make a post when you like.',
    },
    {
      id: 'plan',
      label: 'Plan only',
      what: `Keeps the week ahead planned for you to look over, about ${pence(view.cost.plan_gbp)} each time. Makes no videos.`,
    },
    {
      id: 'make',
      label: 'Plan and make',
      what: `Also makes each day's posts, up to ${most} a day. They wait in Reels for you.`,
    },
  ];
  const choose = (id: RoutineMode) => {
    if (id === mode) return;
    if (id === 'make') setConfirm(true);
    else void act(path, 'PUT', { mode: id });
  };

  return (
    <Card>
      <CardTitle hint="nothing is ever posted for you">
        What {view.page.handle} does by itself
      </CardTitle>
      <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="By itself">
        {choices.map((c) => (
          <button
            key={c.id}
            type="button"
            role="radio"
            aria-checked={mode === c.id}
            disabled={busy}
            onClick={() => choose(c.id)}
            className={cn(
              'rounded-2xl border p-3 text-left',
              mode === c.id ? 'border-fg bg-white/8' : 'border-line hover:border-line-strong',
            )}
          >
            <span className="block text-sm font-bold">{c.label}</span>
            <span className="mt-1 block text-xs text-fg-muted">{c.what}</span>
          </button>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
        <div className="flex items-center gap-2">
          <span className="text-fg-muted">Posts a day</span>
          <button
            type="button"
            aria-label="Fewer posts a day"
            disabled={busy || per_day <= 1}
            onClick={() => act(path, 'PUT', { per_day: per_day - 1 })}
            className="rounded-full border border-line p-1.5 disabled:opacity-40"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <b className="w-5 text-center tabular-nums">{per_day}</b>
          <button
            type="button"
            aria-label="More posts a day"
            disabled={busy || per_day >= 6}
            onClick={() => act(path, 'PUT', { per_day: per_day + 1 })}
            className="rounded-full border border-line p-1.5 disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-fg-muted">Kinds it plans</span>
          {view.kinds_allowed.map((k) => {
            const on = kinds.includes(k);
            return (
              <button
                key={k}
                type="button"
                aria-pressed={on}
                disabled={busy || (on && kinds.length === 1)}
                onClick={() =>
                  act(path, 'PUT', { kinds: on ? kinds.filter((x) => x !== k) : [...kinds, k] })
                }
                className={cn(
                  'rounded-full border px-3 py-1 text-xs font-semibold',
                  on ? 'border-fg bg-fg text-ink' : 'border-line text-fg-muted',
                )}
              >
                {REEL_KIND_LABELS[k]}
              </button>
            );
          })}
        </div>
      </div>
      <Modal open={confirm} title="Let it make videos by itself?" onClose={() => setConfirm(false)}>
        <p className="text-sm text-fg-muted">
          {view.page.handle} will start{' '}
          {per_day === 1 ? "today's video" : `today's ${per_day} videos`} within a few minutes, then
          make {per_day} a day while the app is running. That usually costs about{' '}
          {pence(view.cost.day_typical_gbp)} a day and never more than {most}, inside your monthly
          cap.
        </p>
        <p className="mt-3 text-sm text-fg-muted">
          It stops by itself when {Math.max(3, 2 * per_day)} videos are waiting for you, or when 3
          in a row fail. Nothing is posted.
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>
            Not now
          </Button>
          <Button
            size="sm"
            variant="accent"
            onClick={() => {
              setConfirm(false);
              void act(path, 'PUT', { mode: 'make' }, 'It plans and makes by itself now');
            }}
          >
            Turn it on
          </Button>
        </div>
      </Modal>
    </Card>
  );
}

function PostCard({
  post,
  missed,
  busy,
  most,
  first,
  last,
  onEdit,
  act,
}: {
  post: PlannedPost;
  missed: boolean;
  busy: boolean;
  most: number;
  first: boolean;
  last: boolean;
  onEdit: () => void;
  act: Act;
}) {
  const path = `/routine/posts/${post.id}`;
  return (
    <Card className="p-4">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="line-clamp-3 font-semibold leading-snug">{post.topic}</p>
          {post.first_picture ? (
            <p className="mt-1 text-sm text-fg-muted">Could open on: {post.first_picture}</p>
          ) : null}
          {post.storyline ? (
            <p className="mt-1 text-sm text-fg-muted">
              <span className="font-semibold text-signal">{post.storyline}</span>
              {post.this_time ? `: ${post.this_time}` : ''}
            </p>
          ) : null}
          {post.why ? <p className="mt-1 text-xs text-fg-subtle">{post.why}</p> : null}
        </div>
        {!post.only_on ? (
          <div className="flex shrink-0 flex-col">
            <IconButton
              label={`Move earlier: ${post.topic}`}
              disabled={busy || first}
              onClick={() => act(`${path}/move`, 'POST', { step: -1 })}
            >
              <ArrowUp className="h-4 w-4" />
            </IconButton>
            <IconButton
              label={`Move later: ${post.topic}`}
              disabled={busy || last}
              onClick={() => act(`${path}/move`, 'POST', { step: 1 })}
            >
              <ArrowDown className="h-4 w-4" />
            </IconButton>
          </div>
        ) : null}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <Pill>
          {REEL_KIND_LABELS[post.kind]}
          {post.template ? ` · ${post.template}` : ''}
        </Pill>
        {post.only_on ? <Pill>Only on this date</Pill> : null}
        {post.yours ? <Pill tone="approved">Yours</Pill> : null}
        <span className="ml-auto flex items-center gap-1">
          <IconButton
            label={`Remove: ${post.topic}`}
            disabled={busy}
            onClick={() => act(path, 'DELETE', {}, 'Removed from the plan')}
          >
            <Trash2 className="h-4 w-4" />
          </IconButton>
          <Button size="sm" variant="ghost" onClick={onEdit}>
            <Pencil className="h-3.5 w-3.5" /> Change
          </Button>
          {!missed ? (
            <Button
              size="sm"
              disabled={busy}
              title={`Never more than ${pence(most)}`}
              onClick={() => act(`${path}/make`, 'POST', {}, 'Started. It will appear in Reels.')}
            >
              <Clapperboard className="h-3.5 w-3.5" /> Make now
            </Button>
          ) : null}
        </span>
      </div>
    </Card>
  );
}

function IconButton({
  label,
  ...props
}: { label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label.split(':')[0]}
      className="rounded-full p-2 text-fg-subtle hover:bg-white/8 hover:text-fg disabled:opacity-30"
      {...props}
    />
  );
}

function StoryCard({ story, onEdit, act }: { story: Storyline; onEdit: () => void; act: Act }) {
  const path = `/routine/storylines/${story.id}`;
  const seen = story.so_far.filter((r) => r.counts);
  return (
    <li className="rounded-2xl border border-line p-3">
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-bold leading-snug">{story.name}</p>
        {story.status === 'resting' ? <Pill tone="retired">Resting</Pill> : null}
        {story.yours ? <Pill tone="approved">Yours</Pill> : null}
      </div>
      {story.premise ? <p className="mt-1 text-xs text-fg-muted">{story.premise}</p> : null}
      {story.who ? (
        <p className="mt-1.5 text-xs text-fg-subtle">Always the same: {story.who}</p>
      ) : null}
      {story.direction ? (
        <p className="mt-1.5 text-xs text-fg-subtle">Could go next: {story.direction}</p>
      ) : null}
      {seen.length ? (
        <ul className="mt-2 space-y-1 border-l border-line pl-2.5 text-xs text-fg-muted">
          {seen.slice(-4).map((r) => (
            <li key={r.reel_id}>
              <Link href={`/reels/${r.reel_id}`} className="line-clamp-2 hover:text-fg">
                {r.what}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="mt-2 flex flex-wrap items-center gap-3 text-xs">
        <span className="mr-auto text-fg-subtle">
          {seen.length} made, {story.planned} planned
        </span>
        <button type="button" className="font-semibold hover:underline" onClick={onEdit}>
          Change
        </button>
        {story.status === 'active' ? (
          <button
            type="button"
            className="hover:underline"
            onClick={() => act(path, 'PATCH', { status: 'resting' }, 'Resting for now')}
          >
            Rest
          </button>
        ) : (
          <button
            type="button"
            className="hover:underline"
            onClick={() => act(path, 'PATCH', { status: 'active' }, 'Back in the plan')}
          >
            Bring back
          </button>
        )}
        {story.status !== 'ended' ? (
          <button
            type="button"
            className="hover:underline"
            onClick={() => act(path, 'PATCH', { status: 'ended' }, 'Ended')}
          >
            End
          </button>
        ) : null}
      </div>
    </li>
  );
}

function MadeRow({ post, act }: { post: MadePost; act: Act }) {
  return (
    <li className="text-sm">
      <Link
        href={`/reels/${post.reel_id}`}
        className="line-clamp-2 font-semibold leading-snug hover:underline"
      >
        {post.hook || post.topic}
      </Link>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <Pill tone={REEL_STATUS_TONES[post.reel_status]}>
          {REEL_STATUS_LABELS[post.reel_status]}
        </Pill>
        {post.can_retry ? (
          <button
            type="button"
            className="inline-flex items-center gap-1 text-xs text-fg-muted hover:text-fg"
            onClick={() =>
              act(`/routine/posts/${post.id}/again`, 'POST', {}, 'Back at the front of the plan')
            }
          >
            <Undo2 className="h-3.5 w-3.5" /> Put back in the plan
          </button>
        ) : null}
      </div>
    </li>
  );
}
