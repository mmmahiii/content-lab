'use client';

import { Loader2, Trash2, Upload } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';

import { Card, CardTitle, Field, Notice, PageHeader, Pill, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { FACTORY_BASE, factoryFetch, pence, sendJson, useFactory } from '@/lib/factory';
import type { CopiedStyle, CopiedStylesResponse } from '@/lib/studio';

const CHUNK = 4 * 1024 * 1024;
const MATCH = {
  close: 'Close match',
  partly: 'Partly matches',
  far: 'Only loosely matches',
};
const MADE = {
  neon: 'Moving words and line drawings, with a narrator',
  informative: 'Drawn scenes, with a narrator',
  acted: 'Characters who talk to each other',
  text: 'Text on a screen, without a narrator',
  pictures: 'Still pictures with words over them, with a narrator',
};
const KINDS: Record<string, string> = {
  lines: 'Moving words and line drawings',
  drawn: 'Cartoon, cut-out or other flat drawing',
  modelled: '3D cartoon',
  screen: 'Text on a screen: chat, notes, quiz, ranking',
  pictures: 'Still pictures with words',
};
const LEVEL: Record<string, string> = {
  'modelled-rough': 'terrible 3D',
  'modelled-quick': 'blocky 3D',
  'modelled-good': 'plastic 3D',
  modelled: 'best 3D',
  '3d': '3D look',
};
const SAMPLE = {
  neon: 'Every style like this draws the same coffee example.',
  informative: 'Every drawn style gets the same two example scenes.',
  acted: 'Every drawn style gets the same two example scenes.',
  text: 'The words are an example from the app, not from the reel.',
  pictures: '',
};

/** Upload a reel, get its style to use again and again. */
export function StylesView() {
  const [every, setEvery] = useState<number | undefined>();
  const list = useFactory<CopiedStylesResponse>('/copied-styles', every);
  const styles = list.data?.styles ?? [];
  const busy = styles.some((s) => s.status === 'studying' || s.drawing);
  useEffect(() => setEvery(busy ? 2500 : undefined), [busy]);

  return (
    <>
      <PageHeader
        title="Styles from reels"
        subtitle="Upload a reel you like. The app looks at it, listens to it and keeps its style, so you can make reels like it about anything. What the reel says, its music and its speaker's own voice are not copied."
      />
      {list.data ? <Uploader info={list.data} onStarted={list.reload} /> : null}
      {list.error ? <Notice tone="danger">{list.error}</Notice> : null}
      <div className="mt-6 space-y-5">
        {styles.map((s) => (
          <StyleCard key={s.id} style={s} info={list.data!} onChange={list.reload} />
        ))}
      </div>
      {list.data && !styles.length ? (
        <p className="mt-6 text-sm text-fg-subtle">No styles yet. The first one shows up here.</p>
      ) : null}
    </>
  );
}

function Uploader({ info, onStarted }: { info: CopiedStylesResponse; onStarted: () => void }) {
  const picker = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const [kind, setKind] = useState('');
  const [copy, setCopy] = useState<'cheap' | 'good' | ''>('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  function choose(picked?: File) {
    setError('');
    if (!picked) return;
    if (!picked.size || !/\.(mp4|mov|m4v)$/i.test(picked.name)) {
      setError('Choose an MP4 or MOV video.');
      return;
    }
    setFile(picked);
  }

  async function study() {
    if (!file || !copy || message) return;
    setError('');
    setMessage('Uploading…');
    try {
      const { id } = await factoryFetch<{ id: string }>('/scroll', { method: 'POST' });
      for (let i = 0; i < file.size; i += CHUNK) {
        const body = new FormData();
        body.append('file', file.slice(i, i + CHUNK), 'part');
        await factoryFetch(`/scroll/${id}/chunk?offset=${i}`, { method: 'POST', body });
        setMessage(`Uploading… ${Math.min(100, Math.floor((100 * (i + CHUNK)) / file.size))}%`);
      }
      await sendJson('/copied-styles', 'POST', {
        upload: id,
        name: name.trim(),
        way: copy,
        ...(kind ? { kind } : {}),
      });
      setFile(null);
      setName('');
      setKind('');
      setCopy('');
      onStarted();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The upload was interrupted. Try again.');
    } finally {
      setMessage('');
    }
  }

  const { price, good } = info;
  const ways = [
    {
      id: 'cheap',
      title: 'Cheap copy',
      price: `about ${pence(price.typical_gbp)}, ${price.minutes} minutes`,
      most: price.most_gbp,
      gives:
        'Picks the nearest colours, letters and drawings from what the app already has. You get the mood of the reel, not its details.',
    },
    {
      id: 'good',
      title: 'Good copy',
      price: `about ${pence(good.from_gbp)} to ${pence(good.most_gbp)}, ${good.minutes} minutes or so`,
      most: good.most_gbp,
      gives:
        'Builds new drawing parts for this style: its background, pictures, letters and movement. Then it holds its version next to your reel and corrects it. Much closer, not identical.',
    },
  ] as const;
  return (
    <Card>
      <CardTitle>Make a style from a reel</CardTitle>
      <div
        className="rounded-xl border border-dashed border-line p-5 text-sm"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (!message) choose(e.dataTransfer.files[0]);
        }}
      >
        <input
          hidden
          ref={picker}
          type="file"
          aria-label="Reel to study"
          accept=".mp4,.mov,.m4v,video/mp4,video/quicktime"
          onChange={(e) => {
            choose(e.target.files?.[0]);
            e.target.value = '';
          }}
        />
        <Button disabled={!!message} onClick={() => picker.current?.click()}>
          <Upload className="h-4 w-4" aria-hidden />
          {file ? 'Choose another' : 'Choose a reel'}
        </Button>{' '}
        <span className="text-fg-muted">
          {file ? file.name : 'or drop an MP4 or MOV here, up to 3 minutes long'}
        </span>
      </div>
      <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="font-semibold">Works with</dt>
          <dd className="text-fg-muted">
            Moving words and line drawings, cartoons, 3D cartoons, text screens (chats, notes,
            quizzes, rankings) and still pictures with words.
          </dd>
        </div>
        <div>
          <dt className="font-semibold">Not yet</dt>
          <dd className="text-fg-muted">
            Filmed reels, even with words on top, and recordings of a screen or a game. The app sees
            this first, stops there and saves nothing. That check costs about 1p.
          </dd>
        </div>
      </dl>
      {file ? (
        <fieldset className="mt-4">
          <legend className="mb-1.5 text-sm font-semibold">How close should it be?</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {ways.map((w) => (
              <label
                key={w.id}
                className={`cursor-pointer rounded-xl border p-3 text-sm ${copy === w.id ? 'border-accent' : 'border-line'}`}
              >
                <span className="flex items-center gap-2 font-semibold">
                  <input
                    type="radio"
                    name="copy"
                    checked={copy === w.id}
                    disabled={!!message}
                    onChange={() => setCopy(w.id)}
                  />
                  {w.title} · {w.price}
                </span>
                <span className="mt-1 block text-fg-muted">{w.gives}</span>
                <span className="mt-1 block text-xs text-fg-subtle">
                  Never more than {pence(w.most)} for this reel.
                </span>
              </label>
            ))}
          </div>
          <p className="mt-2 text-xs text-fg-subtle">
            The good copy works for moving words, flat drawings and text screens. 3D cartoons and
            still pictures are always copied the cheap way, for the cheap price.
          </p>
        </fieldset>
      ) : null}
      {file ? (
        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Field label="Name (optional)">
              <input
                className={inputClass}
                maxLength={40}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="The app names it if you don't"
              />
            </Field>
          </div>
          <div className="flex-1">
            <Field label="What kind of reel is it? (optional)">
              <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="">The app works it out</option>
                {Object.entries(KINDS).map(([id, what]) => (
                  <option key={id} value={id}>
                    {what}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <Button variant="accent" disabled={!!message || !info.ready || !copy} onClick={() => void study()}>
            {message ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
            {message ||
              (copy
                ? `Make the ${copy} copy · up to ${pence(copy === 'good' ? good.most_gbp : price.most_gbp)}`
                : 'Choose one of the two first')}
          </Button>
        </div>
      ) : null}
      <p className="mt-3 text-xs text-fg-subtle">
        You pay once for each reel you upload. After that the style is free to pick, and reels made in it cost the same
        as any other. The uploaded video is deleted once it has been looked at; three small pictures
        of it stay to compare with.
      </p>
      {!info.ready ? <Notice tone="danger">Add a Claude key in Settings first.</Notice> : null}
      {info.ready && !info.hears ? (
        <Notice>
          Without the Gemini key in Settings the app can look at a reel but not listen to it.
        </Notice>
      ) : null}
      {error ? (
        <div className="mt-3" role="alert">
          <Notice tone="danger">{error}</Notice>
        </div>
      ) : null}
    </Card>
  );
}

function Stills({
  style,
  kind,
  label,
}: {
  style: CopiedStyle;
  kind: 'original' | 'sample';
  label: string;
}) {
  if (!style.stills[kind].length) return null;
  return (
    <figure className="min-w-0 flex-1">
      <figcaption className="mb-1.5 text-xs font-semibold text-fg-muted">{label}</figcaption>
      <div className="grid grid-cols-3 gap-1.5">
        {style.stills[kind].map((n) => (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            key={n}
            alt={`${label} ${n}`}
            className="aspect-[9/16] w-full rounded-lg border border-line object-cover"
            src={`${FACTORY_BASE}/copied-styles/${style.id}/files/${kind}-${n}.jpg?v=${style.look?.accent ?? ''}${style.look?.back ?? style.look?.paper ?? ''}${style.drawing ? 1 : 0}`.replaceAll(
              '#',
              '',
            )}
          />
        ))}
      </div>
    </figure>
  );
}

export function StyleCard({
  style,
  info,
  onChange,
}: {
  style: CopiedStyle;
  info: CopiedStylesResponse;
  onChange: () => void;
}) {
  const [error, setError] = useState('');
  const [sure, setSure] = useState(false);
  const [kind, setKind] = useState(style.kind ?? '');
  const act = async (path: string, method: string, body: unknown = {}) => {
    setError('');
    try {
      await sendJson(`/copied-styles/${style.id}${path}`, method, body);
      onChange();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <Card data-testid={style.id}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-lg font-bold">{style.name || 'New style'}</h2>
        {style.kit ? <Pill>Good copy</Pill> : null}
        {style.match ? <Pill>{MATCH[style.match]}</Pill> : null}
        <span className="text-xs text-fg-subtle">Cost {pence(style.cost_gbp)}</span>
      </div>
      {style.status === 'studying' ? (
        <p className="mt-3 flex items-center gap-2 text-sm" aria-live="polite">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> {style.step}…
        </p>
      ) : null}
      {style.status === 'cannot' ? (
        <div className="mt-3 space-y-4">
          <Notice>{style.error}</Notice>
          <div className="max-w-sm">
            <Stills style={style} kind="original" label="The reel you uploaded" />
          </div>
        </div>
      ) : null}
      {style.status === 'failed' ? (
        <div className="mt-3 space-y-3">
          <Notice tone="danger">{style.error}</Notice>
          {style.again && style.kind && KINDS[style.kind] ? (
            <Field label="The app took this reel for">
              <select
                className={inputClass}
                value={kind || style.kind}
                onChange={(e) => setKind(e.target.value)}
              >
                {Object.entries(KINDS).map(([id, what]) => (
                  <option key={id} value={id}>
                    {what}
                  </option>
                ))}
              </select>
            </Field>
          ) : null}
          {style.again ? (
            <Button
              variant="accent"
              onClick={() =>
                void act('/again', 'POST', kind && kind !== style.kind ? { kind } : {})
              }
            >
              Try again
            </Button>
          ) : null}
        </div>
      ) : null}
      {style.status === 'ready' ? (
        <>
          <p className="mt-1 text-xs text-fg-subtle">
            {style.kit ? 'Drawing parts of its own, with a narrator' : MADE[style.made]}
            {style.quality && LEVEL[style.quality] ? `, in ${LEVEL[style.quality]}` : ''}
          </p>
          <div className="mt-4 flex flex-col gap-4 sm:flex-row">
            <Stills style={style} kind="original" label="The reel you uploaded" />
            <Stills style={style} kind="sample" label="How the app draws this style" />
          </div>
          {style.sample && !style.drawing ? (
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer text-fg-muted">
                See it move (a few seconds, no sound)
              </summary>
              <video
                className="mt-2 aspect-[9/16] w-56 rounded-lg border border-line"
                src={`${FACTORY_BASE}/copied-styles/${style.id}/files/sample.mp4`}
                controls
                muted
                loop
                playsInline
                preload="none"
              />
            </details>
          ) : null}
          {style.stills.sample.length ? (
            <p className="mt-2 text-xs text-fg-subtle">
              {style.kit
                ? 'These are scenes like the ones in the reel, about something else.'
                : SAMPLE[style.made]}{' '}
              It shows the look only, not how good a whole reel is.
              {style.quality && style.quality !== '3d'
                ? ' Real 3D takes longer to draw, so this sample stands in for it with a simpler 3D look.'
                : ''}
            </p>
          ) : style.made === 'pictures' ? (
            <p className="mt-2 text-xs text-fg-subtle">
              There is no free sample: new pictures are made for every reel, and each one is paid
              for as part of that reel.
            </p>
          ) : null}
          <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="font-semibold">What it saw</dt>
              <dd className="text-fg-muted">{style.sees}</dd>
            </div>
            <div>
              <dt className="font-semibold">What it heard</dt>
              <dd className="text-fg-muted">
                {style.hears}
                {style.unsure ? ` Not sure about: ${style.unsure}` : ''}
              </dd>
            </div>
          </dl>
          {style.cannot?.length ? (
            <div className="mt-3 text-sm">
              <p className="font-semibold">What will be different</p>
              <ul className="ml-4 list-disc text-fg-muted">
                {style.cannot.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <Tweaks style={style} info={info} onSave={(body) => void act('', 'PATCH', body)} />
        </>
      ) : null}
      {error ? (
        <div className="mt-3" role="alert">
          <Notice tone="danger">{error}</Notice>
        </div>
      ) : null}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {style.status === 'ready' ? (
          <Button asChild variant="accent">
            <Link
              href={
                style.template_id
                  ? `/create?template=${style.template_id}`
                  : `/create?style=${style.id}`
              }
            >
              Make reels in this style
            </Link>
          </Button>
        ) : null}
        {style.status !== 'studying' ? (
          <Button
            variant="ghost"
            onClick={() => (sure ? void act('', 'DELETE') : setSure(true))}
            onBlur={() => setSure(false)}
          >
            <Trash2 className="h-4 w-4" aria-hidden />
            {sure ? 'Press again to delete' : 'Delete'}
          </Button>
        ) : null}
      </div>
    </Card>
  );
}

/** Everything the app may have got wrong, above all what it heard. Free to change. */
function Tweaks({
  style,
  info,
  onSave,
}: {
  style: CopiedStyle;
  info: CopiedStylesResponse;
  onSave: (body: Record<string, unknown>) => void;
}) {
  const [name, setName] = useState(style.name);
  const ground = style.look?.back ?? style.look?.paper;
  const narrated = style.made !== 'text';
  const [accent, setAccent] = useState(style.look?.accent ?? '#ffffff');
  const [back, setBack] = useState(ground ?? '#000000');
  const want = style.music?.want ?? 'under';
  const recoloured = accent !== style.look?.accent || back !== ground;
  return (
    <details className="mt-4 rounded-xl border border-line p-3 text-sm">
      <summary className="cursor-pointer font-semibold">Change something (free)</summary>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <Field label="Name">
          <input
            className={inputClass}
            maxLength={40}
            value={name}
            onChange={(e) => setName(e.target.value)}
            onBlur={() => name.trim() && name !== style.name && onSave({ name })}
          />
        </Field>
        {narrated ? (
          <>
            <Field label="Narrator">
              <select
                className={inputClass}
                value={style.voice?.name ?? ''}
                onChange={(e) => onSave({ voice: e.target.value })}
              >
                <option value="">The page&apos;s usual voice</option>
                {info.voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.id} · {v.what}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Talking speed">
              <select
                className={inputClass}
                value={style.voice?.pace ?? ''}
                onChange={(e) => onSave({ pace: Number(e.target.value) })}
              >
                {!style.voice?.pace ? <option value="">Usual</option> : null}
                {Array.from(new Set([2.4, 2.8, 3.1, 3.5, style.voice?.pace ?? 2.8]))
                  .sort()
                  .map((p) => (
                    <option key={p} value={p}>
                      {p < 2.6 ? 'Calm' : p < 3 ? 'Normal' : p < 3.4 ? 'Quick' : 'Very quick'} · {p}{' '}
                      words a second
                    </option>
                  ))}
              </select>
            </Field>
          </>
        ) : null}
        <Field label="Short sound effects">
          <select
            className={inputClass}
            value={style.effects?.much ?? 'few'}
            onChange={(e) => onSave({ effects: e.target.value })}
          >
            <option value="none">None</option>
            <option value="few">On the big moments</option>
            <option value="many">On nearly everything</option>
          </select>
        </Field>
        {narrated ? (
          <Field label="Music" hint="Only tracks you added to the asset bank are ever used.">
            <select
              className={inputClass}
              value={want === 'none' ? 'none' : (style.music?.asset_id ?? '')}
              onChange={(e) =>
                onSave(
                  e.target.value === 'none'
                    ? { music: 'none' }
                    : { music: want === 'leads' ? 'leads' : 'under', track: e.target.value },
                )
              }
            >
              <option value="none">No music</option>
              <option value="">Whichever of my tracks fits</option>
              {info.tracks.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
        {(style.made === 'neon' && !style.kit) || style.made === 'text' ? (
          <Field label="Background and accent colour">
            <div className="flex items-center gap-2">
              <input
                type="color"
                aria-label="Background colour"
                value={back}
                onChange={(e) => setBack(e.target.value)}
              />
              <input
                type="color"
                aria-label="Accent colour"
                value={accent}
                onChange={(e) => setAccent(e.target.value)}
              />
              <Button
                disabled={!recoloured || style.drawing}
                onClick={() =>
                  onSave({
                    ...(accent !== style.look?.accent ? { accent } : {}),
                    ...(back !== ground ? { back } : {}),
                  })
                }
              >
                {style.drawing ? 'Drawing…' : 'Use these'}
              </Button>
            </div>
          </Field>
        ) : null}
      </div>
    </details>
  );
}
