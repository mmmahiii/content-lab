'use client';

import { Check, ClipboardPaste, ImagePlus, Trash2 } from 'lucide-react';
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState, type DragEvent, type ReactNode } from 'react';

import { Button } from '@/components/ui/button';
import {
  Card,
  CardTitle,
  Field,
  Modal,
  Notice,
  PageHeader,
  Pill,
  Skeleton,
  inputClass,
} from '@/components/lab/ui';
import { cn } from '@/lib/cn';
import { uploadScreenshots } from '@/lib/studio';
import {
  FACTORY_BASE,
  factoryFetch,
  sendJson,
  timeAgo,
  useFactory,
  type BoardRow,
  type EyesOverview,
  type Sighting,
} from '@/lib/factory';

const FORMATS: Record<string, string> = {
  notes_app: 'Notes app',
  text_thread: 'Text thread',
  pov_over_footage: 'POV text over footage',
  slideshow: 'Photo slideshow',
  talking_to_camera: 'Talking to camera',
  skit: 'Acted skit',
  list_overlay: 'List over a scene',
  then_vs_now: 'Then vs now',
  vlog_clips: 'Vlog clips',
  tutorial: 'How-to',
  other: 'Other',
};

const HOOK_STYLES: Record<string, string> = {
  pov: 'POV',
  secret: 'Secret',
  confession: 'Confession',
  list: 'List',
  before_after: 'Before and after',
  warning: 'Warning',
  how_to: 'How to',
  question: 'Question',
  relatable: 'Relatable moment',
  hot_take: 'Hot take',
  story: 'Story',
  challenge: 'Challenge or trend',
  dialogue: 'Me / him dialogue',
  other: 'Other',
};

const STATUS: Record<Sighting['status'], { label: string; tone: string }> = {
  reading: { label: 'Reading…', tone: 'draft' },
  read: { label: 'Read', tone: 'approved' },
  waiting: { label: 'Waiting', tone: 'neutral' },
  failed: { label: "Couldn't read", tone: 'rejected' },
  not_a_reel: { label: 'Not a reel', tone: 'retired' },
};

export function EyesBoard() {
  const [poll, setPoll] = useState<number | undefined>(undefined);
  const { data, error, reload } = useFactory<EyesOverview>('/eyes', poll);
  const reading = data?.sightings.some((s) => s.status === 'reading') ?? false;
  useEffect(() => setPoll(reading ? 2500 : undefined), [reading]);

  return (
    <>
      <PageHeader
        title="Eyes"
        subtitle="Paste screenshots here or add professional Instagram pages to your watchlist in Settings. Standout openings feed into Learning."
      />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {data && !data.reader_ready ? (
        <div className="mb-4">
          <Notice tone="accent">
            Screenshots are saved, but Claude can&apos;t read them until a Claude key is added in{' '}
            <Link href="/settings" className="underline">
              Settings
            </Link>
            .
          </Notice>
        </div>
      ) : null}
      {data ? <FirstTest data={data} /> : null}
      <AddShots onAdded={reload} />
      {!data && !error ? <Skeleton className="mt-6 h-64" /> : null}
      {data && data.board.sightings ? <NextReels data={data} /> : null}
      {data ? <Board data={data} /> : null}
      {data?.pasted ? (
        <Notice tone="neutral">
          Plus {data.pasted} pasted hooks, which count on the board too. See and add more on the{' '}
          <Link href="/learn" className="underline">
            Learning
          </Link>{' '}
          page.
        </Notice>
      ) : null}
      {data ? (
        <Sightings
          sightings={data.sightings.filter((s) => s.source !== 'pasted')}
          onChange={reload}
        />
      ) : null}
    </>
  );
}

// ---- the first test: what to collect, and how far along it is ------------------------

const GOAL = 10;

function Step({ done, title, children }: { done: boolean; title: string; children?: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span
        className={cn(
          'mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px]',
          done ? 'border-signal bg-signal/15 text-signal' : 'border-line-strong text-fg-subtle',
        )}
        aria-hidden
      >
        {done ? <Check className="h-3 w-3" /> : null}
      </span>
      <div className="min-w-0">
        <p className={cn('text-sm font-semibold', done && 'text-fg-muted')}>
          {title}
          {done ? <span className="sr-only"> (done)</span> : null}
        </p>
        {children ? <div className="mt-0.5 text-sm text-fg-muted">{children}</div> : null}
      </div>
    </li>
  );
}

function FirstTest({ data }: { data: EyesOverview }) {
  const total = data.sightings.length;
  const read = data.sightings.filter((s) => s.status === 'read').length;
  const { matched, needed, steering } = data.board;
  const [open, setOpen] = useState(!steering);
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mb-4 text-sm text-fg-subtle underline-offset-2 hover:text-fg hover:underline"
      >
        Show the first-test guide
      </button>
    );
  }
  return (
    <Card className="mb-4">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="font-bold">First test: 10 screenshots</h2>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="text-xs text-fg-subtle hover:text-fg"
        >
          Hide
        </button>
      </div>
      <ol className="space-y-3">
        <Step
          done={total >= GOAL}
          title={`Collect ${GOAL} screenshots (${Math.min(total, GOAL)} of ${GOAL})`}
        >
          Couples and relationship reels that are clearly doing well, with the hook text, likes and
          comments in the shot. Aim for 3 or 4 in looks we already make (a notes-app list, text
          messages, POV text over a scene, green flags rated), and the rest whatever stops you.
        </Step>
        <Step
          done={total > 0 && read === total}
          title={`Claude reads them (${read} of ${total} read)`}
        >
          Takes a few seconds each. Anything it got wrong, press Fix.
        </Step>
        <Step
          done={steering}
          title={`3 that look like our templates (${Math.min(matched, needed)} of ${needed})`}
        >
          {steering
            ? 'Done: the reel maker now leans towards what is winning.'
            : 'Once 3 match a template, the reel maker starts leaning towards them.'}
        </Step>
        <Step done={false} title="Make a reel and check it">
          Below, “Next reels will use” shows the likeliest template and the real hooks it learns
          from. Then make one in{' '}
          <Link href="/reels" className="underline">
            Reels
          </Link>{' '}
          and check its hook has the same feel but new words.
        </Step>
      </ol>
    </Card>
  );
}

function NextReels({ data }: { data: EyesOverview }) {
  const { preview, board } = data;
  if (!preview.chances.length) return null;
  const top = preview.chances[0];
  return (
    <Card className="mb-6">
      <CardTitle
        hint={
          board.steering ? 'Following the evidence' : 'Not steering yet: templates taken in turn'
        }
      >
        Next reels will use
      </CardTitle>
      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <p className="mb-2 text-sm text-fg-muted">Chance each template is picked</p>
          <ul className="space-y-1.5 text-sm">
            {preview.chances.slice(0, 5).map((c) => (
              <li key={c.id} className="flex items-baseline justify-between gap-3">
                <Link href={`/templates/${c.id}`} className="truncate hover:underline">
                  {c.name}
                </Link>
                <span className="shrink-0 font-semibold">{c.pct}%</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <p className="mb-2 text-sm text-fg-muted">
            Hooks the writer studies for {top.name} (shape only, never copied)
          </p>
          {preview.hooks.length ? (
            <ul className="space-y-1.5 text-sm">
              {preview.hooks.map((h) => (
                <li key={h} className="truncate">
                  “{h}”
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-fg-subtle">None yet.</p>
          )}
        </div>
      </div>
    </Card>
  );
}

// ---- adding screenshots ---------------------------------------------------------------

function AddShots({ onAdded }: { onAdded: () => void }) {
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const upload = useCallback(
    async (files: File[]) => {
      const images = files.filter((f) => f.type.startsWith('image/'));
      if (!images.length) {
        setProblem('That wasn’t a picture. Paste or drop a screenshot.');
        return;
      }
      setBusy(true);
      setProblem(null);
      try {
        await uploadScreenshots(images, note);
        setNote('');
        onAdded();
      } catch (err) {
        setProblem((err as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [note, onAdded],
  );

  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      const files = Array.from(e.clipboardData?.files ?? []);
      if (!files.length) return;
      if (target && target.tagName === 'TEXTAREA') return;
      e.preventDefault();
      void upload(files);
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [upload]);

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    void upload(Array.from(e.dataTransfer.files));
  };

  return (
    <Card
      className={cn('mb-6 border-dashed', over && 'border-accent bg-accent/5')}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
    >
      <div className="flex flex-wrap items-center gap-4">
        <ClipboardPaste className="h-6 w-6 shrink-0 text-accent" aria-hidden />
        <div className="min-w-0 grow basis-56">
          <h2 className="font-bold">Paste a reel screenshot</h2>
          <p className="text-sm text-fg-muted">
            Press Ctrl+V (or ⌘V) anywhere on this page, drop screenshots here, or choose them. Best
            with the likes and comments showing. Each one costs well under a penny to read.
          </p>
        </div>
        <Button size="sm" variant="primary" disabled={busy} onClick={() => input.current?.click()}>
          <ImagePlus className="h-4 w-4" /> {busy ? 'Adding…' : 'Choose screenshots'}
        </Button>
        <input
          ref={input}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => {
            void upload(Array.from(e.target.files ?? []));
            e.target.value = '';
          }}
        />
      </div>
      <div className="mt-4">
        <input
          className={inputClass}
          placeholder="Optional note for the next ones, e.g. “3 days old, 2M views on the profile”"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </div>
      {problem ? (
        <div className="mt-3">
          <Notice tone="danger">{problem}</Notice>
        </div>
      ) : null}
    </Card>
  );
}

// ---- the trend board ------------------------------------------------------------------

function Bars({ rows }: { rows: BoardRow[] }) {
  if (!rows.length) return <p className="text-sm text-fg-subtle">Nothing yet.</p>;
  const top = Math.max(...rows.map((r) => r.score), 0.001);
  return (
    <ul className="space-y-3">
      {rows.slice(0, 6).map((r) => (
        <li key={r.id}>
          <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
            <span className="font-semibold">{r.label}</span>
            <span className="text-xs text-fg-subtle">
              {r.count} {r.count === 1 ? 'reel' : 'reels'} · score {r.score.toFixed(1)}
            </span>
          </div>
          <div className="h-2 rounded-full bg-white/6">
            <div
              className="h-2 rounded-full bg-accent"
              style={{ width: `${Math.max(4, (r.score / top) * 100)}%` }}
            />
          </div>
          {r.examples[0] ? (
            <p className="mt-1 truncate text-xs text-fg-muted">“{r.examples[0].hook}”</p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function Board({ data }: { data: EyesOverview }) {
  const { board } = data;
  if (!board.sightings) {
    return (
      <Card className="mb-6">
        <CardTitle>Trend board</CardTitle>
        <p className="text-sm text-fg-muted">
          Once a few screenshots are read, this shows which formats and hook styles are winning, and
          the reel maker starts leaning towards them.
        </p>
      </Card>
    );
  }
  const matched = board.templates.reduce((n, t) => n + t.count, 0);
  return (
    <div className="mb-6 grid gap-4 lg:grid-cols-2">
      <Card>
        <CardTitle hint={`${board.sightings} reels read`}>Winning formats</CardTitle>
        <Bars rows={board.formats} />
      </Card>
      <Card>
        <CardTitle>Winning hook styles</CardTitle>
        <Bars rows={board.hook_styles} />
      </Card>
      <Card>
        <CardTitle>What the reel maker picks</CardTitle>
        {board.steering ? (
          <p className="mb-3 text-sm text-fg-muted">
            About {Math.round(board.exploit_share * 100)}% of new reels follow this evidence; the
            rest keep trying every template.
          </p>
        ) : (
          <p className="mb-3 text-sm text-fg-muted">
            Not steering yet: {matched} of the 3 reels needed look like one of our templates. Until
            then templates are taken in turn. Hooks already learn from what you&apos;ve pasted.
          </p>
        )}
        {board.templates.length ? (
          <ul className="space-y-2 text-sm">
            {board.templates.map((t) => (
              <li key={t.id} className="flex items-baseline justify-between gap-3">
                <Link href={`/templates/${t.id}`} className="font-semibold hover:underline">
                  {t.name}
                </Link>
                <span className="shrink-0 text-xs text-fg-subtle">
                  {t.count} {t.count === 1 ? 'match' : 'matches'} · score {t.score.toFixed(1)}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-subtle">No reel matches a template yet.</p>
        )}
      </Card>
      <Card>
        <CardTitle>Winning looks we can&apos;t make yet</CardTitle>
        {board.gaps.length ? (
          <ul className="space-y-3 text-sm">
            {board.gaps.map((g) => (
              <li key={g.id}>
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-semibold">{g.label}</span>
                  <span className="shrink-0 text-xs text-fg-subtle">{g.count} reels</span>
                </div>
                {g.examples[0] ? (
                  <p className="truncate text-xs text-fg-muted">“{g.examples[0]}”</p>
                ) : null}
              </li>
            ))}
            <li className="text-xs text-fg-subtle">
              Ideas for new templates. Nothing gets built without your OK.
            </li>
          </ul>
        ) : (
          <p className="text-sm text-fg-subtle">
            When two or more winning reels share a look none of our templates makes, it shows up
            here as an idea for a new template.
          </p>
        )}
      </Card>
    </div>
  );
}

// ---- the sightings ----------------------------------------------------------------------

function Sightings({ sightings, onChange }: { sightings: Sighting[]; onChange: () => void }) {
  const [fixing, setFixing] = useState<Sighting | null>(null);
  if (!sightings.length) return null;
  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
    } finally {
      onChange();
    }
  };
  return (
    <>
      <CardTitle hint="Strongest count most; they fade over a few weeks">Spotted reels</CardTitle>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {sightings.map((s) => {
          const r = s.reading;
          const status = STATUS[s.status];
          const numbers = [
            r.likes && `${r.likes} likes`,
            r.comments && `${r.comments} comments`,
            r.shares && `${r.shares} shares`,
            r.views && `${r.views} views`,
          ].filter(Boolean);
          return (
            <Card key={s.id} className="flex gap-4 p-4">
              {!s.file ? (
                <span className="w-[90px] shrink-0 text-xs text-fg-subtle">
                  {s.source === 'feed' ? 'Found by scrolling' : 'Watchlist'}
                  {s.link ? (
                    <a
                      href={s.link}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 block underline"
                    >
                      Watch on YouTube
                    </a>
                  ) : null}
                </span>
              ) : (
                <a
                  href={`${FACTORY_BASE}/eyes/sightings/${s.id}/file`}
                  target="_blank"
                  rel="noreferrer"
                  className="shrink-0"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`${FACTORY_BASE}/eyes/sightings/${s.id}/file`}
                    alt={r.hook_text ? `Screenshot: ${r.hook_text}` : 'Reel opening'}
                    className="h-40 w-[90px] rounded-xl border border-line object-cover"
                  />
                </a>
              )}
              <div className="min-w-0 flex-1">
                <div className="mb-1 flex items-center justify-between gap-2 text-xs text-fg-subtle">
                  <span>
                    {r.page_handle ? `${r.page_handle} · ` : ''}
                    {timeAgo(s.created_at)}
                  </span>
                  <Pill tone={status.tone}>{status.label}</Pill>
                </div>
                {s.status === 'read' ? (
                  <>
                    <p className="line-clamp-3 text-sm font-semibold">
                      {r.hook_text ? `“${r.hook_text}”` : 'No hook text on screen'}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {r.format ? <Pill>{FORMATS[r.format] ?? r.format}</Pill> : null}
                      {r.hook_style ? (
                        <Pill>{HOOK_STYLES[r.hook_style] ?? r.hook_style}</Pill>
                      ) : null}
                    </div>
                    {numbers.length ? (
                      <p className="mt-2 text-xs text-fg-muted">{numbers.join(' · ')}</p>
                    ) : null}
                    {r.why_it_works ? (
                      <p className="mt-1 line-clamp-2 text-xs text-fg-subtle">{r.why_it_works}</p>
                    ) : null}
                  </>
                ) : s.error ? (
                  <p className="text-sm text-fg-muted">{s.error}</p>
                ) : s.status === 'not_a_reel' ? (
                  <p className="text-sm text-fg-muted">
                    This doesn&apos;t look like a reel, so it isn&apos;t counted.
                  </p>
                ) : null}
                <div className="mt-2 flex gap-1">
                  {s.status === 'read' ? (
                    <Button size="sm" variant="ghost" onClick={() => setFixing(s)} aria-label="Fix">
                      Fix
                    </Button>
                  ) : null}
                  {s.status !== 'reading' && s.file ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        act(() => factoryFetch(`/eyes/sightings/${s.id}/read`, { method: 'POST' }))
                      }
                    >
                      Read again
                    </Button>
                  ) : null}
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label="Remove"
                    onClick={() =>
                      act(() => factoryFetch(`/eyes/sightings/${s.id}`, { method: 'DELETE' }))
                    }
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            </Card>
          );
        })}
      </div>
      {fixing ? (
        <FixDialog
          sighting={fixing}
          onClose={() => setFixing(null)}
          onSaved={() => {
            setFixing(null);
            onChange();
          }}
        />
      ) : null}
    </>
  );
}

function FixDialog({
  sighting,
  onClose,
  onSaved,
}: {
  sighting: Sighting;
  onClose: () => void;
  onSaved: () => void;
}) {
  const r = sighting.reading;
  const [values, setValues] = useState({
    hook_text: r.hook_text ?? '',
    format: r.format ?? 'other',
    hook_style: r.hook_style ?? 'other',
    likes: r.likes ?? '',
    comments: r.comments ?? '',
    shares: r.shares ?? '',
  });
  const [problem, setProblem] = useState<string | null>(null);
  const set = (key: keyof typeof values) => (value: string) =>
    setValues((v) => ({ ...v, [key]: value }));
  const save = async () => {
    try {
      await sendJson(`/eyes/sightings/${sighting.id}`, 'PATCH', values);
      onSaved();
    } catch (err) {
      setProblem((err as Error).message);
    }
  };
  return (
    <Modal open title="Fix what Claude read" onClose={onClose}>
      <div className="space-y-4">
        <Field label="Hook text">
          <textarea
            className={inputClass}
            rows={2}
            value={values.hook_text}
            onChange={(e) => set('hook_text')(e.target.value)}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Format">
            <select
              className={inputClass}
              value={values.format}
              onChange={(e) => set('format')(e.target.value)}
            >
              {Object.entries(FORMATS).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Hook style">
            <select
              className={inputClass}
              value={values.hook_style}
              onChange={(e) => set('hook_style')(e.target.value)}
            >
              {Object.entries(HOOK_STYLES).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="grid grid-cols-3 gap-3">
          {(['likes', 'comments', 'shares'] as const).map((key) => (
            <Field key={key} label={key[0].toUpperCase() + key.slice(1)}>
              <input
                className={inputClass}
                placeholder="e.g. 12.4K"
                value={values[key]}
                onChange={(e) => set(key)(e.target.value)}
              />
            </Field>
          ))}
        </div>
        {problem ? <Notice tone="danger">{problem}</Notice> : null}
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" variant="primary" onClick={save}>
            Save
          </Button>
        </div>
      </div>
    </Modal>
  );
}
