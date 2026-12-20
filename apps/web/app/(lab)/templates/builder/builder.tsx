'use client';

import { ArrowLeft, ArrowUp, Clapperboard, Pause, Play, Plus, Save, Trash2 } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';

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

const starter: CardDeck = {
  name: 'Small mysteries',
  direction: 'Open with an everyday mystery. Give a clue, then reveal the unexpected explanation.',
  paper: '#f8eed8',
  ink: '#20283b',
  accent: '#e95b35',
  font: 'Playfair',
  scenes: [
    {
      kind: 'question',
      layout: 'poster',
      label: 'Small mysteries',
      text: 'Why do we knock on watermelons?',
      fixed: false,
      seconds: 3,
    },
    {
      kind: 'fact',
      layout: 'split',
      label: 'The clue',
      text: 'Listen for a deep, hollow sound.',
      fixed: false,
      seconds: 3,
    },
    {
      kind: 'reveal',
      layout: 'ticket',
      label: 'The reveal',
      text: 'A dull thud can mean the flesh has gone soft.',
      fixed: false,
      seconds: 4,
    },
  ],
};

const types: { id: DeckStyle; label: string; hint: string }[] = [
  { id: 'cards', label: 'Text cards', hint: 'Words on coloured paper. Silent.' },
  {
    id: 'pictures',
    label: 'Still pictures',
    hint: 'A new picture for each scene with slow camera moves, words on top and a narrator. Not animation.',
  },
];

const wordStyles = [
  { id: 'tiktok', label: 'Bold outline' },
  { id: 'sans', label: 'Clean' },
  { id: 'serif', label: 'Elegant serif' },
  { id: 'boxed', label: 'White boxes' },
] as const;

function Frame({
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
    <div className="mx-auto grid aspect-[9/16] w-full max-w-[min(32vh,310px)] place-items-center overflow-hidden rounded-2xl bg-ink text-sm text-fg-muted shadow-xl">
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

export function Builder({ initial = starter, saved }: { initial?: CardDeck; saved?: Template }) {
  const router = useRouter();
  const [deck, setDeck] = useState(initial);
  const [record, setRecord] = useState(saved);
  const [scene, setScene] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [ready, setReady] = useState('');
  const [chat, setChat] = useState<{ request: string; reply: string }[]>([]);
  const [message, setMessage] = useState('');
  const [topic, setTopic] = useState('');
  const [count, setCount] = useState(3);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const transcript = useRef<HTMLDivElement>(null);
  const current = deck.scenes[scene]!;
  const pictures = deck.style === 'pictures';
  const duration = deck.scenes.reduce((sum, s) => sum + s.seconds, 0);
  const clean = record && JSON.stringify(record.spec.cards) === JSON.stringify(deck);
  const update = (patch: Partial<CardDeck>) => {
    setPlaying(false);
    setDeck({ ...deck, ...patch });
  };
  const edit = (patch: Partial<CardScene>) =>
    update({ scenes: deck.scenes.map((s, i) => (i === scene ? { ...s, ...patch } : s)) });
  useEffect(() => {
    if (!playing || ready !== JSON.stringify([deck, scene])) return;
    const timer = setTimeout(() => {
      if (scene + 1 === deck.scenes.length) setPlaying(false);
      else setScene(scene + 1);
    }, current.seconds * 1000);
    return () => clearTimeout(timer);
  }, [playing, scene, current.seconds, deck, ready]);
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [chat]);

  async function run(action: 'chat' | 'save' | 'batch') {
    setError('');
    setPlaying(false);
    setBusy(action);
    try {
      if (action === 'chat') {
        const result = await sendJson<{ reply: string; deck: CardDeck }>('/builder/chat', 'POST', {
          deck,
          messages: [...chat.slice(-5).map((t) => t.request), message.trim()],
        });
        setDeck(result.deck);
        const changed = result.deck.scenes.findIndex((s, i) =>
          Object.entries(s).some(
            ([key, value]) => deck.scenes[i]?.[key as keyof CardScene] !== value,
          ),
        );
        setScene(changed >= 0 ? changed : Math.min(scene, result.deck.scenes.length - 1));
        setChat([...chat, { request: message, reply: result.reply }]);
        setMessage('');
      } else if (action === 'save') {
        const result = await sendJson<Template>(
          '/builder/save' + (record ? `?template_id=${record.id}` : ''),
          'POST',
          deck,
        );
        setRecord(result);
        setDeck(result.spec.cards!);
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

  const selectScene = (i: number) => {
    setPlaying(false);
    setScene(i);
  };
  return (
    <>
      <Link href="/templates" className="mb-3 inline-flex items-center gap-1 text-sm text-fg-muted">
        <ArrowLeft size={15} /> Templates
      </Link>
      <PageHeader
        title="Template builder"
        subtitle="Describe a reel or edit it directly: text cards, or still pictures with a narrator. Use one scene for a quote or list, or add scenes to play in order."
        actions={
          <>
            {record && (
              <span className="text-sm text-fg-muted">
                {clean ? 'Saved' : 'Unsaved changes'} · v{record.version}
              </span>
            )}
            <Button variant="accent" disabled={!!busy || !!clean} onClick={() => run('save')}>
              <Save size={16} />
              {busy === 'save' ? 'Saving…' : 'Save template'}
            </Button>
          </>
        }
      />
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
                    : 'Try “Make a four-scene quiz with a midnight blue background. Keep the answer until the last scene.”'}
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
                <Field label="Font">
                  <select
                    className={inputClass}
                    value={deck.font}
                    onChange={(e) => update({ font: e.target.value })}
                  >
                    {['Inter', 'Playfair', 'Playfair Italic'].map((f) => (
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
              <div className="grid grid-cols-3 gap-2">
                {(['paper', 'ink', 'accent'] as const).map((k) => (
                  <label
                    key={k}
                    className="flex cursor-pointer items-center gap-2 rounded-xl border border-line p-2 text-xs font-medium"
                  >
                    <input
                      type="color"
                      className="h-7 w-8 cursor-pointer border-none bg-transparent"
                      value={deck[k]}
                      onChange={(e) => update({ [k]: e.target.value })}
                    />
                    {{ paper: 'Paper', ink: 'Text', accent: 'Accent' }[k]}
                  </label>
                ))}
              </div>
            )}
            <Field label="Writing direction">
              <textarea
                rows={2}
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
                  update({ scenes: [...deck.scenes, { ...current, fixed: false }] });
                  setScene(deck.scenes.length);
                }}
              >
                <Plus size={15} />
                Scene
              </Button>
              <Button
                className="ml-auto"
                size="sm"
                aria-label="Remove scene"
                variant="ghost"
                disabled={deck.scenes.length === 1}
                onClick={() => {
                  update({ scenes: deck.scenes.filter((_, i) => i !== scene) });
                  setScene(Math.max(0, scene - 1));
                }}
              >
                <Trash2 size={16} />
              </Button>
            </div>
            <div className={`grid gap-2 ${pictures ? 'grid-cols-2' : 'grid-cols-3'}`}>
              {!pictures && (
                <Field label="Layout">
                  <select
                    className={inputClass}
                    value={current.layout}
                    onChange={(e) => edit({ layout: e.target.value })}
                  >
                    {['poster', 'split', 'ticket'].map((l) => (
                      <option key={l}>{l}</option>
                    ))}
                  </select>
                </Field>
              )}
              <Field label="Slot type">
                <select
                  className={inputClass}
                  value={current.kind}
                  onChange={(e) => edit({ kind: e.target.value })}
                >
                  {['hook', 'question', 'fact', 'tip', 'quote', 'story', 'reveal', 'cta'].map(
                    (k) => (
                      <option key={k}>{k}</option>
                    ),
                  )}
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
            ) : (
              <Field label="Permanent label">
                <input
                  className={inputClass}
                  maxLength={26}
                  value={current.label}
                  onChange={(e) => edit({ label: e.target.value })}
                />
              </Field>
            )}
            <Field label={current.fixed ? 'Fixed text' : 'Example text'}>
              <textarea
                className={inputClass}
                maxLength={105}
                value={current.text}
                onChange={(e) => edit({ text: e.target.value })}
              />
            </Field>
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
            <Frame deck={deck} scene={scene} onReady={setReady} />
            <div className="mt-4 flex items-center gap-3">
              <Button
                size="sm"
                aria-label={playing ? 'Pause' : 'Play scenes'}
                onClick={() => {
                  if (!playing) setScene(0);
                  setPlaying(!playing);
                }}
              >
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
              <span className="text-xs tabular-nums text-fg-muted">
                {scene + 1} / {deck.scenes.length}
              </span>
            </div>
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
            <p className="text-xs text-fg-muted">
              {!clean
                ? 'Save your template to start a batch.'
                : pictures
                  ? 'Fresh writing, new pictures and a narrator for each reel. No music.'
                  : 'Fresh writing for each reel. Silent, ready for your own sound.'}
            </p>
          </Card>
        </div>
      </div>
    </>
  );
}
