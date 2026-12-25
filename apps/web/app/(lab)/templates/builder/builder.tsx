'use client';

import {
  ArrowLeft,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  Clapperboard,
  LayoutGrid,
  Pause,
  Play,
  Plus,
  Redo2,
  Save,
  Shuffle,
  Timer,
  Trash2,
  Undo2,
  Volume2,
  VolumeX,
} from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';

import {
  ACTS,
  APP_LOOKS,
  BACKDROPS,
  contrast,
  OWN_BACKDROP,
  PALETTES,
  readingSeconds,
  screenInfo,
  STARTERS,
  TEXT_FONTS,
  variation,
  withScreen,
  type Act,
  type Backdrop,
  type Motion,
  type TextDeck,
} from '@content-lab/reel-templates/text';

import { Card, CardTitle, Field, inputClass, Notice, PageHeader } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import {
  factoryFetch,
  sendJson,
  type CardDeck,
  type CardScene,
  type DeckStyle,
  type Template,
} from '@/lib/factory';

import { sceneLabel } from '../scenes';
import { LookPicker } from './look-picker';
import { PreviewsOffline } from './offline';
import { ReelThumb, ReelView, type ReelViewHandle } from './reel-view';

const starter = STARTERS.find((x) => x.id === 'small-mysteries')!.deck as CardDeck;

const types: { id: DeckStyle; label: string; hint: string }[] = [
  { id: 'cards', label: 'Text', hint: 'Words are the whole show: chats, notes, quizzes, posters.' },
  {
    id: 'pictures',
    label: 'Still pictures',
    hint: 'A new picture for each scene with slow camera moves, words on top and a narrator. Not animation.',
  },
];

const LAYOUTS = [
  { id: 'poster', label: 'Centred' },
  { id: 'split', label: 'Colour band' },
  { id: 'ticket', label: 'Ticket' },
  { id: 'quote', label: 'Quote mark' },
  { id: 'spotlight', label: 'Big circle' },
];
const KINDS = [
  ['hook', 'The opening'],
  ['question', 'A question'],
  ['fact', 'A fact'],
  ['tip', 'A tip'],
  ['quote', 'A quote'],
  ['story', 'Part of the story'],
  ['reveal', 'The reveal'],
  ['cta', 'A sign-off'],
] as const;
const MOTIONS: { id: Motion; label: string }[] = [
  { id: 'calm', label: 'Calm' },
  { id: 'snappy', label: 'Snappy' },
  { id: 'loud', label: 'Loud' },
];
const BACKDROP_NAMES: Record<Backdrop, string> = {
  plain: 'Plain',
  glow: 'Soft glow',
  grid: 'Moving grid',
  dots: 'Dots',
  rays: 'Sun rays',
  waves: 'Waves',
  stripes: 'Stripes',
  confetti: 'Confetti',
};

/** What is sent to be saved: no empty boxes left over from editing. */
function tidy(deck: CardDeck): CardDeck {
  return {
    ...deck,
    scenes: deck.scenes.map((s) => {
      const extras = (s.extras ?? []).map((e) => e.trim()).filter(Boolean);
      const { extras: _drop, act, ...rest } = s;
      return { ...rest, ...(act ? { act } : {}), ...(extras.length ? { extras } : {}) };
    }),
  };
}

const wordStyles = [
  { id: 'tiktok', label: 'Bold outline' },
  { id: 'sans', label: 'Clean' },
  { id: 'serif', label: 'Elegant serif' },
  { id: 'boxed', label: 'White boxes' },
] as const;

/** A still-pictures scene: its real pictures only exist once a reel is made. */
function PictureFrame({
  deck,
  scene,
  onReady,
}: {
  deck: CardDeck;
  scene: number;
  onReady: (key: string) => void;
}) {
  const [image, setImage] = useState('');
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    const key = JSON.stringify([deck, scene]);
    onReady('');

    const timer = setTimeout(async () => {
      try {
        const result = await factoryFetch<{ image: string }>(`/builder/preview?scene=${scene}`, {
          method: 'POST',
          body: JSON.stringify(deck),
          signal: controller.signal,
        });
        if (!controller.signal.aborted) {
          setImage(result.image);
          onReady(key);
          setError('');
        }
      } catch (err) {
        if (!controller.signal.aborted) setError((err as Error).message);
      }
    }, 140);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [deck, scene, onReady]);
  return (
    <div className="grid h-full w-full place-items-center bg-ink text-sm text-fg-muted">
      {error ? (
        <span role="alert" className="p-5">
          {error}
        </span>
      ) : image ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={image} alt={`Rendered frame for scene ${scene + 1}`} className="w-full" />
      ) : (
        'Rendering…'
      )}
    </div>
  );
}

export function Builder({
  initial = starter,
  saved,
  ask,
}: {
  initial?: CardDeck;
  saved?: Template;
  /** A first request to design from, sent as soon as the builder opens. */
  ask?: string;
}) {
  const router = useRouter();
  const [deck, setDraft] = useState(initial);
  const [past, setPast] = useState<CardDeck[]>([]);
  const [future, setFuture] = useState<CardDeck[]>([]);
  const lastEdit = useRef({ what: '', at: 0 });
  const [record, setRecord] = useState(saved);
  const [scene, setScene] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(true);
  const [looks, setLooks] = useState(false);
  /** Editing on the picture itself: the end away from the words, so they stay in view. */
  const [tap, setTap] = useState<'top' | 'bottom' | null>(null);
  const view = useRef<ReelViewHandle>(null);
  const wordsBox = useRef<HTMLTextAreaElement>(null);
  const [ready, setReady] = useState('');
  const [chat, setChat] = useState<{ request: string; reply: string }[]>([]);
  const [message, setMessage] = useState('');
  const [topic, setTopic] = useState('');
  const [count, setCount] = useState(3);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const transcript = useRef<HTMLDivElement>(null);
  const current = deck.scenes[Math.min(scene, deck.scenes.length - 1)]!;
  const look = screenInfo(deck.screen);
  const pictures = deck.style === 'pictures';
  const duration = deck.scenes.reduce((sum, s) => sum + s.seconds, 0);
  const clean = record && JSON.stringify(record.spec.cards) === JSON.stringify(deck);
  /** Every change goes through here, so every change can be undone. Typing in one box counts
   * as one step. */
  const change = (next: CardDeck, what = '') => {
    const now = Date.now();
    const same = what && what === lastEdit.current.what && now - lastEdit.current.at < 1200;
    if (!same) setPast((p) => [...p.slice(-60), deck]);
    lastEdit.current = { what, at: now };
    setFuture([]);
    setDraft(next);
  };
  const travel = (back: boolean) => {
    const from = back ? past : future;
    const next = from[from.length - 1];
    if (!next) return;
    (back ? setPast : setFuture)(from.slice(0, -1));
    (back ? setFuture : setPast)((list) => [...list, deck]);
    lastEdit.current = { what: '', at: 0 };
    setDraft(next);
    setScene(Math.min(scene, next.scenes.length - 1));
  };
  /** Restyling replays the scene, so a new look or motion is seen moving. */
  const restyle = (patch: Partial<CardDeck>) => {
    change({ ...deck, ...patch });
    if (!pictures) {
      view.current?.show(scene, 0);
      view.current?.play();
    }
  };
  /** Editing words holds the scene still, with everything on it. */
  const hold = () => {
    setPlaying(false);
    view.current?.pause();
  };
  const update = (patch: Partial<CardDeck>) => {
    hold();
    change({ ...deck, ...patch }, Object.keys(patch).join());
  };
  const edit = (patch: Partial<CardScene>) => {
    hold();
    change(
      { ...deck, scenes: deck.scenes.map((s, i) => (i === scene ? { ...s, ...patch } : s)) },
      `${scene}${Object.keys(patch).join()}`,
    );
  };
  const arrange = (scenes: CardScene[], next: number) => {
    hold();
    change({ ...deck, scenes });
    setScene(next);
  };
  const setExtra = (n: number, value: string) => {
    const extras = Array.from({ length: Math.max(n + 1, current.extras?.length ?? 0) }, (_, i) =>
      i === n ? value : (current.extras?.[i] ?? ''),
    );
    edit({ extras });
  };
  // While paused, keep the preview on the scene being edited, at its fullest.
  useEffect(() => {
    if (!playing && !pictures) view.current?.show(scene, 0.92);
  }, [deck, scene, playing, pictures]);
  const onScene = useCallback((n: number) => setScene(n), []);
  useEffect(() => {
    if (!pictures || !playing || ready !== JSON.stringify([deck, scene])) return;
    const timer = setTimeout(() => {
      if (scene + 1 === deck.scenes.length) setPlaying(false);
      else setScene(scene + 1);
    }, current.seconds * 1000);
    return () => clearTimeout(timer);
  }, [playing, scene, current.seconds, deck, ready, pictures]);
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [chat]);

  async function run(action: 'chat' | 'save' | 'batch', request = message.trim()) {
    setError('');
    hold();
    setBusy(action);
    try {
      if (action === 'chat') {
        const result = await sendJson<{ reply: string; deck: CardDeck }>('/builder/chat', 'POST', {
          deck: tidy(deck),
          messages: [...chat.slice(-5).map((t) => t.request), request],
        });
        change(result.deck);
        const changed = result.deck.scenes.findIndex(
          (s, i) => JSON.stringify(s) !== JSON.stringify(deck.scenes[i]),
        );
        setScene(changed >= 0 ? changed : Math.min(scene, result.deck.scenes.length - 1));
        setChat([...chat, { request, reply: result.reply }]);
        setMessage('');
      } else if (action === 'save') {
        const result = await sendJson<Template>(
          '/builder/save' + (record ? `?template_id=${record.id}` : ''),
          'POST',
          tidy(deck),
        );
        setRecord(result);
        setDraft(result.spec.cards!);
        window.history.replaceState(null, '', `/templates/${result.id}`);
      } else if (record && clean) {
        await sendJson('/reels/batch', 'POST', {
          template_id: record.id,
          count,
          brief: { topic: topic.trim(), kind: 'text' },
        });
        router.push('/reels');
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  }

  // A description typed on the start page is sent once, straight away.
  const asked = useRef(false);
  useEffect(() => {
    if (!ask || asked.current) return;
    asked.current = true;
    void run('chat', ask);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ask]);

  const selectScene = (i: number) => {
    hold();
    setScene(i);
  };
  const toggle = () => {
    if (pictures) {
      if (!playing) setScene(0);
      setPlaying(!playing);
    } else if (playing) view.current?.pause();
    else {
      view.current?.show(scene, 0);
      view.current?.play();
    }
  };
  const shuffle = () => {
    const pick = <T,>(list: T[]) => list[Math.floor(Math.random() * list.length)]!;
    const colours = pick(PALETTES.filter((p) => p.paper !== deck.paper));
    const app = APP_LOOKS.includes(look.id);
    restyle({
      ...(app
        ? { accent: colours.accent }
        : { paper: colours.paper, ink: colours.ink, accent: colours.accent }),
      ...(app || ['receipt', 'search', 'flap'].includes(look.id)
        ? {}
        : { font: pick(Object.keys(TEXT_FONTS)) }),
      ...(OWN_BACKDROP.includes(look.id) ? {} : { backdrop: pick(BACKDROPS) }),
    });
  };
  const drafted = current.act === 'rethink' && current.side === 'me';
  const hardToRead = !pictures && contrast(deck.ink, deck.paper) < 4.5;
  const rushed = deck.scenes.filter((s, i) => readingSeconds(s, deck.screen, i === 0) > s.seconds + 0.25);
  const several: TextDeck[] =
    deck.vary && !pictures ? [deck, ...[1, 2, 3].map((n) => variation<TextDeck>(deck, n))] : [];
  return (
    <>
      <Link href="/templates" className="mb-3 inline-flex items-center gap-1 text-sm text-fg-muted">
        <ArrowLeft size={15} /> Templates
      </Link>
      <PageHeader
        title="Template builder"
        subtitle="Describe a change or make it yourself. The preview is the finished reel, playing live."
        actions={
          <>
            {record && (
              <span className="text-sm text-fg-muted">
                {clean ? 'Saved' : 'Unsaved changes'} · v{record.version}
              </span>
            )}
            <Button
              size="icon"
              variant="ghost"
              aria-label="Undo"
              disabled={!past.length || !!busy}
              onClick={() => travel(true)}
            >
              <Undo2 size={18} />
            </Button>
            <Button
              size="icon"
              variant="ghost"
              aria-label="Redo"
              disabled={!future.length || !!busy}
              onClick={() => travel(false)}
            >
              <Redo2 size={18} />
            </Button>
            <Button variant="accent" disabled={!!busy || !!clean} onClick={() => run('save')}>
              <Save size={16} />
              {busy === 'save' ? 'Saving…' : 'Save template'}
            </Button>
          </>
        }
      />
      <PreviewsOffline />
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="grid items-start gap-5 lg:grid-cols-[1.35fr_1fr]">
        <fieldset disabled={!!busy} className="min-w-0 space-y-4">
          <Card>
            <CardTitle hint="Chat">Design together</CardTitle>
            <div
              ref={transcript}
              className="mb-3 max-h-48 space-y-3 overflow-auto text-sm leading-relaxed"
            >
              {chat.length === 0 && (
                <p className="text-fg-muted">
                  {pictures
                    ? 'Try “Five scenes about forgotten kitchen tricks, cosy film-photo pictures, words at the top.”'
                    : 'Try “Turn this into a text chat between two sisters”, “make it louder” or “four rounds instead of three”.'}
                </p>
              )}
              {chat.map((t, i) => (
                <div key={i}>
                  <p className="mb-2 ml-auto w-fit max-w-[90%] rounded-2xl bg-white/10 px-4 py-2">
                    {t.request}
                  </p>
                  <p className="text-fg-muted">{t.reply}</p>
                </div>
              ))}
            </div>
            <form
              className="flex items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (message.trim() && !busy) run('chat');
              }}
            >
              <input
                className={inputClass}
                aria-label="Describe a change"
                placeholder={chat.length ? 'What should change next?' : 'Describe your template…'}
                value={message}
                maxLength={1000}
                onChange={(e) => setMessage(e.target.value)}
              />
              <Button
                type="submit"
                size="icon"
                className="shrink-0"
                aria-label="Send message"
                variant="accent"
                disabled={!message.trim()}
              >
                <ArrowUp size={20} />
              </Button>
            </form>
            {busy === 'chat' && (
              <p role="status" className="mt-2 text-sm text-signal">
                Updating your draft…
              </p>
            )}
          </Card>
          <Card className="space-y-4">
            <CardTitle
              hint={
                deck.scenes.length === 1 ? 'One screen' : `${deck.scenes.length} screens in order`
              }
            >
              Template
            </CardTitle>
            <div role="group" aria-label="Template type" className="grid grid-cols-2 gap-2">
              {types.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  aria-pressed={(deck.style ?? 'cards') === t.id}
                  onClick={() => update({ style: t.id })}
                  className={`rounded-xl border p-3 text-left text-sm transition-colors ${
                    (deck.style ?? 'cards') === t.id
                      ? 'border-accent bg-accent/10'
                      : 'border-line hover:border-line-strong'
                  }`}
                >
                  <span className="block font-semibold">{t.label}</span>
                  <span className="text-xs text-fg-muted">{t.hint}</span>
                </button>
              ))}
            </div>
            {!pictures && (
              <div className="flex items-center justify-between gap-3 rounded-xl border border-line p-3">
                <div className="min-w-0 text-sm">
                  <span className="block font-semibold">{look.name}</span>
                  <span className="text-xs text-fg-muted">{look.hint}</span>
                </div>
                <Button size="sm" className="shrink-0" onClick={() => setLooks(true)}>
                  <LayoutGrid size={15} /> Change look
                </Button>
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <Field label="Name">
                <input
                  className={inputClass}
                  maxLength={70}
                  value={deck.name}
                  onChange={(e) => update({ name: e.target.value })}
                />
              </Field>
              {pictures ? (
                <Field label="Words style">
                  <select
                    className={inputClass}
                    value={deck.words ?? 'tiktok'}
                    onChange={(e) => update({ words: e.target.value as CardDeck['words'] })}
                  >
                    {wordStyles.map((w) => (
                      <option key={w.id} value={w.id}>
                        {w.label}
                      </option>
                    ))}
                  </select>
                </Field>
              ) : (
                <Field label="Lettering">
                  <select
                    className={inputClass}
                    value={deck.font}
                    onChange={(e) => restyle({ font: e.target.value })}
                  >
                    {Object.keys(TEXT_FONTS).map((f) => (
                      <option key={f}>{f}</option>
                    ))}
                  </select>
                </Field>
              )}
            </div>
            {pictures ? (
              <>
                <Field label="How the pictures look">
                  <input
                    className={inputClass}
                    maxLength={200}
                    placeholder="e.g. soft film photo, warm window light"
                    value={deck.look ?? ''}
                    onChange={(e) => update({ look: e.target.value })}
                  />
                </Field>
                <Field label="Words position">
                  <select
                    className={inputClass}
                    value={deck.place ?? 'lower'}
                    onChange={(e) => update({ place: e.target.value as CardDeck['place'] })}
                  >
                    <option value="upper">Top</option>
                    <option value="center">Middle</option>
                    <option value="lower">Bottom</option>
                  </select>
                </Field>
              </>
            ) : (
              <>
                <div>
                  <span className="mb-1.5 block text-xs font-semibold text-fg-muted">Colours</span>
                  <div className="mb-3 flex flex-wrap gap-2">
                    {PALETTES.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        aria-label={`Colours: ${p.id}`}
                        aria-pressed={p.paper === deck.paper && p.accent === deck.accent}
                        onClick={() => restyle({ paper: p.paper, ink: p.ink, accent: p.accent })}
                        className="h-9 w-9 rounded-full border-2 border-line transition-transform hover:scale-110 aria-pressed:border-fg"
                        style={{
                          backgroundOrigin: 'border-box',
                          backgroundImage: `linear-gradient(135deg, ${p.paper} 0 50%, ${p.accent} 50%)`,
                        }}
                      />
                    ))}
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {(['paper', 'ink', 'accent'] as const).map((k) => (
                      <label
                        key={k}
                        className="flex cursor-pointer flex-col items-start gap-1 rounded-xl border border-line p-2 text-[11px] sm:flex-row sm:items-center sm:gap-2 font-medium sm:text-xs"
                      >
                        <input
                          type="color"
                          className="h-7 w-7 shrink-0 cursor-pointer border-none bg-transparent"
                          value={deck[k]}
                          onChange={(e) => update({ [k]: e.target.value })}
                        />
                        {{ paper: 'Background', ink: 'Words', accent: 'Accent' }[k]}
                      </label>
                    ))}
                  </div>
                  {hardToRead && (
                    <p className="mt-2 text-xs text-accent">
                      These words are hard to read on this background, so the reel uses black or
                      white words instead.
                    </p>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Movement">
                    <select
                      className={inputClass}
                      value={deck.motion ?? 'snappy'}
                      onChange={(e) => restyle({ motion: e.target.value as Motion })}
                    >
                      {MOTIONS.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </Field>
                  {!OWN_BACKDROP.includes(look.id) && (
                    <Field label="Behind the words">
                      <select
                        className={inputClass}
                        value={deck.backdrop ?? 'plain'}
                        onChange={(e) => restyle({ backdrop: e.target.value as Backdrop })}
                      >
                        {BACKDROPS.map((b) => (
                          <option key={b} value={b}>
                            {BACKDROP_NAMES[b]}
                          </option>
                        ))}
                      </select>
                    </Field>
                  )}
                  {look.title && (
                    <Field label={look.title}>
                      <input
                        className={inputClass}
                        maxLength={30}
                        value={deck.title ?? ''}
                        onChange={(e) => update({ title: e.target.value })}
                      />
                    </Field>
                  )}
                </div>
                <div className="space-y-2 text-sm">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={!!deck.sounds}
                      onChange={(e) => {
                        restyle({ sounds: e.target.checked });
                        setMuted(!e.target.checked);
                      }}
                    />
                    Real clicks, pops and typing sounds (never music)
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={!!deck.vary}
                      onChange={(e) => update({ vary: e.target.checked })}
                    />
                    Give each reel in a batch its own colours and lettering
                  </label>
                </div>
              </>
            )}
            <Field label="Writing direction">
              <textarea
                rows={4}
                className={inputClass}
                maxLength={300}
                value={deck.direction}
                onChange={(e) => update({ direction: e.target.value })}
              />
            </Field>
          </Card>
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              {deck.scenes.map((s, i) => (
                <Button
                  key={i}
                  size="sm"
                  aria-pressed={i === scene}
                  variant={i === scene ? 'primary' : 'glass'}
                  onClick={() => selectScene(i)}
                >
                  {i + 1}
                </Button>
              ))}
              <Button
                size="sm"
                disabled={deck.scenes.length >= 10}
                onClick={() => {
                  const fresh = {
                    ...current,
                    fixed: false,
                    act: undefined,
                    ...(look.id === 'texts' ? { extras: undefined } : {}),
                    ...(look.id === 'texts'
                      ? { side: current.side === 'me' ? ('them' as const) : ('me' as const) }
                      : {}),
                  };
                  arrange(
                    [...deck.scenes.slice(0, scene + 1), fresh, ...deck.scenes.slice(scene + 1)],
                    scene + 1,
                  );
                }}
              >
                <Plus size={15} />
                Scene
              </Button>
              <div className="ml-auto flex">
                {[-1, 1].map((step) => (
                  <Button
                    key={step}
                    size="sm"
                    variant="ghost"
                    aria-label={step < 0 ? 'Move scene earlier' : 'Move scene later'}
                    disabled={!deck.scenes[scene + step]}
                    onClick={() => {
                      const list = [...deck.scenes];
                      list.splice(scene + step, 0, ...list.splice(scene, 1));
                      arrange(list, scene + step);
                    }}
                  >
                    {step < 0 ? <ChevronLeft size={16} /> : <ChevronRight size={16} />}
                  </Button>
                ))}
                <Button
                  size="sm"
                  aria-label="Remove scene"
                  variant="ghost"
                  disabled={deck.scenes.length === 1}
                  onClick={() =>
                    arrange(
                      deck.scenes.filter((_, i) => i !== scene),
                      Math.max(0, scene - 1),
                    )
                  }
                >
                  <Trash2 size={16} />
                </Button>
              </div>
            </div>
            <Field
              label={current.fixed ? 'Fixed text' : 'Example text'}
              hint={
                pictures ? undefined : 'Put *stars* around a word or two to make them stand out.'
              }
            >
              <textarea
                ref={wordsBox}
                className={inputClass}
                maxLength={105}
                value={current.text}
                onChange={(e) => edit({ text: e.target.value })}
              />
            </Field>
            {!pictures && look.id === 'texts' && (
              <div role="group" aria-label="Who sends it" className="grid grid-cols-2 gap-2">
                {(['them', 'me'] as const).map((side) => (
                  <Button
                    key={side}
                    size="sm"
                    aria-pressed={(current.side ?? 'them') === side}
                    variant={(current.side ?? 'them') === side ? 'primary' : 'glass'}
                    onClick={() =>
                      edit({ side, ...(side === 'them' ? { extras: undefined } : {}) })
                    }
                  >
                    {side === 'me'
                      ? 'Sent by me'
                      : `Sent by ${current.label || deck.title || 'them'}`}
                  </Button>
                ))}
              </div>
            )}
            {!pictures && look.id === 'texts' && current.side !== 'me' && (
              <Field
                label="Who says it"
                hint="Use two or more names to make it a group chat. Leave it empty for a chat between two people."
              >
                <input
                  className={inputClass}
                  maxLength={26}
                  placeholder={deck.title || 'Mum'}
                  value={current.label}
                  onChange={(e) => edit({ label: e.target.value })}
                />
              </Field>
            )}
            {!pictures && ACTS[look.id] && (
              <Field label="What happens to it">
                <select
                  className={inputClass}
                  value={current.act ?? ''}
                  onChange={(e) => {
                    const act = (e.target.value || undefined) as Act | undefined;
                    restyle({
                      scenes: deck.scenes.map((s, i) =>
                        i === scene
                          ? {
                              ...s,
                              act,
                              ...(look.id === 'texts'
                                ? {
                                    extras:
                                      act === 'rethink' && s.side === 'me'
                                        ? s.extras?.length
                                          ? s.extras
                                          : ['what i really think']
                                        : undefined,
                                  }
                                : {}),
                              seconds: Math.max(s.seconds, act === 'rethink' ? 4.5 : 2.4),
                            }
                          : s,
                      ),
                    });
                  }}
                >
                  <option value="">Nothing</option>
                  {ACTS[look.id]!.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.label}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            {!pictures && look.extras_max > 0 && (look.id !== 'texts' || drafted) && (
              <div>
                <span className="mb-1.5 block text-xs font-semibold text-fg-muted">
                  {look.extras}
                </span>
                <div className="grid grid-cols-2 gap-2">
                  {Array.from({ length: look.extras_max }, (_, n) => (
                    <input
                      key={n}
                      className={inputClass}
                      aria-label={`${look.extras} ${n + 1}`}
                      maxLength={look.id === 'search' ? 72 : 44}
                      placeholder={n < look.extras_min ? '' : 'Optional'}
                      value={current.extras?.[n] ?? ''}
                      onChange={(e) => setExtra(n, e.target.value)}
                    />
                  ))}
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {!pictures && look.id === 'paper' && (
                <Field label="Layout">
                  <select
                    className={inputClass}
                    value={current.layout}
                    onChange={(e) => edit({ layout: e.target.value })}
                  >
                    {LAYOUTS.map((l) => (
                      <option key={l.id} value={l.id}>
                        {l.label}
                      </option>
                    ))}
                  </select>
                </Field>
              )}
              <Field label="This scene is">
                <select
                  className={inputClass}
                  value={current.kind}
                  onChange={(e) => edit({ kind: e.target.value })}
                >
                  {KINDS.map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Seconds">
                <input
                  type="number"
                  className={inputClass}
                  min={1}
                  max={9}
                  step={0.1}
                  value={current.seconds || ''}
                  onChange={(e) => edit({ seconds: Number(e.target.value) })}
                />
              </Field>
            </div>
            {pictures ? (
              <Field label="Picture shows">
                <textarea
                  className={inputClass}
                  maxLength={200}
                  placeholder="An example. Each reel gets new pictures for its own topic."
                  value={current.picture ?? ''}
                  onChange={(e) => edit({ picture: e.target.value })}
                />
              </Field>
            ) : ['paper', 'magazine'].includes(look.id) ? (
              <Field label="Permanent label">
                <input
                  className={inputClass}
                  maxLength={26}
                  value={current.label}
                  onChange={(e) => edit({ label: e.target.value })}
                />
              </Field>
            ) : null}
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={current.fixed}
                onChange={(e) => edit({ fixed: e.target.checked })}
              />{' '}
              Keep this exact text in every reel{pictures ? ' (and say it)' : ''}
            </label>
          </Card>
        </fieldset>
        <div className="row-start-1 min-w-0 space-y-4 lg:sticky lg:top-4 lg:col-start-2">
          <Card>
            <CardTitle hint={`${sceneLabel(deck.scenes.length)} · ${duration.toFixed(1)}s`}>
              <span className="text-signal">Live preview</span>
            </CardTitle>
            <div
              className="relative mx-auto aspect-[9/16] w-full max-w-[min(38vh,400px)] cursor-text overflow-hidden rounded-3xl bg-ink shadow-2xl lg:max-w-[min(37vh,400px)]"
              title="Tap any words to change them"
              onClick={
                pictures
                  ? () => {
                      hold();
                      wordsBox.current?.focus({ preventScroll: false });
                    }
                  : undefined
              }
            >
              {pictures ? (
                <PictureFrame deck={deck} scene={scene} onReady={setReady} />
              ) : (
                <ReelView
                  ref={view}
                  deck={deck}
                  muted={muted}
                  onScene={onScene}
                  onPlaying={setPlaying}
                  onTap={(tapped, y) => {
                    const at = tapped ?? scene;
                    if (at !== scene) selectScene(at);
                    else hold();
                    setTap(y > 0.62 ? 'top' : 'bottom');
                  }}
                />
              )}
              {!pictures && tap !== null && (
                <textarea
                  key={scene}
                  autoFocus
                  aria-label="Change these words"
                  className={`absolute inset-x-2 ${tap === 'top' ? 'top-2' : 'bottom-2'} z-10 rounded-2xl border-2 border-accent bg-ink p-3 text-base font-semibold text-fg shadow-2xl outline-none`}
                  rows={3}
                  maxLength={105}
                  value={current.text}
                  onFocus={(e) => e.currentTarget.select()}
                  onChange={(e) => edit({ text: e.target.value })}
                  onBlur={() => setTap(null)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape' || (e.key === 'Enter' && !e.shiftKey)) {
                      e.preventDefault();
                      setTap(null);
                    }
                  }}
                />
              )}
            </div>
            {!pictures && (
              <p className="mt-2 text-center text-xs text-fg-muted">
                Tap any words to change them.
              </p>
            )}
            <div className="mt-3 flex items-center gap-3">
              <Button size="sm" aria-label={playing ? 'Pause' : 'Play scenes'} onClick={toggle}>
                {playing ? <Pause size={14} /> : <Play size={14} />}
              </Button>
              <div className="flex flex-1 gap-1">
                {deck.scenes.map((s, i) => (
                  <button
                    key={i}
                    aria-label={`Preview scene ${i + 1}`}
                    style={{ flex: s.seconds }}
                    className="py-3"
                    onClick={() => selectScene(i)}
                  >
                    <span
                      className={`block h-1.5 rounded-full ${i === scene ? 'bg-accent' : 'bg-white/20'}`}
                    />
                  </button>
                ))}
              </div>
              {!pictures && (
                <>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={muted ? 'Turn sound on' : 'Turn sound off'}
                    disabled={!deck.sounds}
                    onClick={() => setMuted(!muted)}
                  >
                    {muted ? <VolumeX size={16} /> : <Volume2 size={16} />}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={shuffle}>
                    <Shuffle size={15} /> Shuffle
                  </Button>
                </>
              )}
            </div>
            {!pictures && rushed.length > 0 && (
              <div className="mt-3 flex items-center justify-between gap-3 text-xs text-fg-muted">
                <span>
                  {rushed.length === 1 ? 'One scene is' : `${rushed.length} scenes are`} too quick
                  to read.
                </span>
                <Button
                  size="sm"
                  onClick={() =>
                    update({
                      scenes: deck.scenes.map((s, i) => ({
                        ...s,
                        seconds: Math.max(s.seconds, readingSeconds(s, deck.screen, i === 0)),
                      })),
                    })
                  }
                >
                  <Timer size={14} /> Give them time
                </Button>
              </div>
            )}
          </Card>
          <Card className="space-y-3">
            <CardTitle hint="10p limit per reel">Make batch</CardTitle>
            <div className="grid grid-cols-[1fr_5rem] gap-2">
              <Field label="Topic">
                <input
                  className={inputClass}
                  maxLength={300}
                  placeholder="e.g. Kitchen myths"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                />
              </Field>
              <Field label="Reels">
                <input
                  type="number"
                  className={inputClass}
                  min={1}
                  max={50}
                  value={count || ''}
                  onChange={(e) => setCount(Number(e.target.value))}
                />
              </Field>
            </div>
            <Button
              className="w-full"
              variant="primary"
              disabled={
                !clean ||
                !!busy ||
                !topic.trim() ||
                !Number.isInteger(count) ||
                count < 1 ||
                count > 50
              }
              onClick={() => run('batch')}
            >
              <Clapperboard size={16} />
              {busy === 'batch' ? 'Queuing…' : 'Make batch'}
            </Button>
            {several.length > 0 && (
              <div>
                <div className="grid grid-cols-4 gap-2">
                  {several.map((d, i) => (
                    <div key={i} className="overflow-hidden rounded-lg">
                      <ReelThumb deck={d} />
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-xs text-fg-muted">
                  Each reel gets its own words and look, like these.
                </p>
              </div>
            )}
            <p className="text-xs text-fg-muted">
              {!clean
                ? 'Save your template to start a batch.'
                : pictures
                  ? 'Fresh writing, new pictures and a narrator for each reel. No music.'
                  : deck.sounds
                    ? 'Fresh writing for each reel, with real clicks and typing. No music.'
                    : 'Fresh writing for each reel. Silent, ready for your own sound.'}
            </p>
          </Card>
        </div>
      </div>
      <LookPicker
        deck={deck}
        open={looks}
        onClose={() => setLooks(false)}
        onPick={(id) => {
          setLooks(false);
          restyle(withScreen(deck, id));
        }}
      />
    </>
  );
}
