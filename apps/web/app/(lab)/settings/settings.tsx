'use client';

import { CheckCircle2, ChevronDown, Loader2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Field, Notice, PageHeader, Skeleton, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { factoryFetch, sendJson, useFactory, type Capability } from '@/lib/factory';

import { InstagramWatchlist } from './instagram-watchlist';
import { OwnPages } from './own-pages';
import { KeyRow, Section, type KeyCheck } from './key-row';
import { MoneyKeysCard } from './money-keys';

type KeyName = 'openai' | 'anthropic' | 'gemini' | 'pexels' | 'pixabay' | 'youtube';

interface KeyInfo {
  label: string;
  set: boolean;
  source: 'saved' | 'environment' | 'none';
  hint: string | null;
}

interface ModelOption {
  id: string;
  label: string;
  pence: number;
  per: string;
}

interface KeysView {
  keys: Partial<Record<KeyName, KeyInfo>>;
  writer?: {
    preferred: 'openai' | 'anthropic';
    using: 'openai' | 'anthropic' | null;
    openai_ready: boolean;
    claude_ready: boolean;
    openai_model: string;
    claude_model: string;
  };
  capabilities: { image_maker: Capability; writer: Capability };
  models?: Partial<Record<KeyName, { current: string; options: ModelOption[] }>>;
}

type CheckResult = Partial<Record<KeyName, KeyCheck>>;

const HELP: Record<KeyName, { what: string; where: string; url: string; steps: string }> = {
  openai: {
    what: 'ChatGPT (GPT-6 Luna, the same price as Claude Haiku) writes the plans, reads pictures and talks for the NPCs when ChatGPT is chosen below.',
    where: 'OpenAI platform',
    url: 'https://platform.openai.com/api-keys',
    steps:
      'Sign in, choose “Create new secret key”, copy it (it starts with sk-) and paste it here. Add a little credit under Billing.',
  },
  pixabay: {
    what: 'Free stock video. With it, real-life reels use real moving footage (cooking hands, pans, streets) instead of moving pictures. It costs nothing, and the clips are free to use without credit.',
    where: 'Pixabay API',
    url: 'https://pixabay.com/api/docs/',
    steps:
      'Make a free Pixabay account (Join, top right), then open this page again: your key is shown under “Parameters” next to “key”. Copy it and paste it here.',
  },
  youtube: {
    what: 'Lets the app scroll by itself: it searches random topics on YouTube for short videos strangers are watching now, and learns from them. Searching is free. Watching uses Gemini, at most 3p a day.',
    where: 'Google Cloud',
    url: 'https://console.cloud.google.com/apis/library/youtube.googleapis.com',
    steps:
      'Press Enable, then open Credentials, choose “Create credentials”, then “API key”. Copy it and paste it here.',
  },
  pexels: {
    what: 'Free stock video (Pexels has paused new keys for now; use Pixabay instead). With it, real-life reels use real moving footage (cooking hands, pans, streets) instead of moving pictures. It costs nothing.',
    where: 'Pexels API',
    url: 'https://www.pexels.com/api/',
    steps: 'Make a free account, choose “Your API key”, copy it and paste it here.',
  },
  anthropic: {
    what: 'Claude writes the hooks, captions and reel plans, reads your page for its Page DNA, and powers Quick Reel’s hooks.',
    where: 'Claude Console',
    url: 'https://console.anthropic.com/settings/keys',
    steps: 'Sign in, choose “Create key”, copy it (it starts with sk-ant-) and paste it here.',
  },
  gemini: {
    what: 'Gemini makes the pictures: backgrounds, scenes and the couple’s look. Without it, grey stand-ins are used.',
    where: 'Google AI Studio',
    url: 'https://aistudio.google.com/apikey',
    steps:
      'Sign in, choose “Create API key”, copy it and paste it here. Image making needs billing turned on.',
  },
};

function ModelPicker({
  name,
  models,
  onSaved,
}: {
  name: KeyName;
  models: { current: string; options: ModelOption[] };
  onSaved: (view: KeysView) => void;
}) {
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  const current = models.options.find((o) => o.id === models.current);
  const choose = async (model: string) => {
    setBusy(true);
    try {
      onSaved(await sendJson<KeysView>('/settings/models', 'PUT', { [name]: model }));
      notify('Model changed', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Field label="Model">
      <select
        aria-label={`${name === 'anthropic' ? 'Claude' : 'Gemini'} model`}
        className={inputClass}
        value={models.current}
        disabled={busy}
        onChange={(e) => choose(e.target.value)}
      >
        {models.options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label} · about {o.pence < 0.1 ? '<0.1' : o.pence.toFixed(1)}p
          </option>
        ))}
      </select>
      {current ? (
        <p className="mt-1 text-xs text-fg-subtle">
          About {current.pence < 0.1 ? 'less than 0.1' : current.pence.toFixed(1)}p {current.per}.
        </p>
      ) : null}
    </Field>
  );
}

const PURPOSE: Record<KeyName, string> = {
  anthropic: 'Writes the hooks, captions and reel plans, reads screenshots and talks for the NPCs.',
  openai: 'Can do the writing instead of Claude, at the same price. Optional.',
  gemini: 'Makes the pictures and scenes. Without it, grey stand-ins are used.',
  youtube:
    'Lets the app scroll by itself and learn from what is spreading. Searching is free, watching costs up to 3p a day.',
  pixabay: 'Free real stock video, so real-life reels use moving footage. Costs nothing.',
  pexels: 'Free stock video too, but Pexels has paused new keys. Use Pixabay instead.',
};

const PLACEHOLDER: Record<KeyName, string> = {
  anthropic: 'sk-ant-…',
  gemini: 'AIza…',
  openai: 'sk-…',
  pexels: 'Your Pexels key',
  pixabay: 'Your Pixabay key',
  youtube: 'AIza…',
};

function modelLine(models?: { current: string; options: ModelOption[] }) {
  const m = models?.options.find((o) => o.id === models.current);
  if (!m) return undefined;
  return `${m.label} · about ${m.pence < 0.1 ? 'less than 0.1' : m.pence.toFixed(1)}p ${m.per}`;
}

function WriterChoice({ view, onSaved }: { view: KeysView; onSaved: (v: KeysView) => void }) {
  const notify = useToast();
  const w = view.writer;
  if (!w) return null;
  const choose = async (provider: 'openai' | 'anthropic') => {
    if (provider === w.preferred) return;
    try {
      onSaved(await sendJson<KeysView>('/settings/writer', 'PUT', { provider }));
      notify(provider === 'openai' ? 'ChatGPT chosen' : 'Claude chosen', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const fallback = w.preferred === 'openai' && w.using !== 'openai';
  return (
    <section className="flex flex-col gap-3 rounded-card border border-line bg-ink-raised p-5 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <h2 className="font-semibold">Which AI does the writing?</h2>
        <p className="text-sm text-fg-muted">
          Same price either way. Pictures always come from Gemini.
        </p>
      </div>
      <div className="inline-flex rounded-full border border-line bg-ink-sunken p-1">
        {(
          [
            ['anthropic', 'Claude', w.claude_ready],
            ['openai', 'ChatGPT', w.openai_ready],
          ] as const
        ).map(([id, label, ready]) => (
          <button
            key={id}
            type="button"
            onClick={() => choose(id)}
            disabled={!ready && w.preferred !== id}
            title={!ready ? `Add a ${label} key below first` : undefined}
            className={`rounded-full px-4 py-1.5 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${w.preferred === id ? 'bg-fg text-ink' : 'text-fg-muted hover:text-fg'}`}
          >
            {label}
          </button>
        ))}
      </div>
      {fallback ? (
        <p className="text-sm text-accent sm:basis-full">
          ChatGPT is chosen but has no key yet, so{' '}
          {w.claude_ready ? 'Claude is used for now' : 'built-in drafts are used'}.
        </p>
      ) : null}
    </section>
  );
}

export function SettingsView() {
  const notify = useToast();
  const { data, error, reload } = useFactory<KeysView>('/settings/keys');
  const [view, setView] = useState<KeysView | null>(null);
  const [checks, setChecks] = useState<CheckResult | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const current = view ?? data;
  const more = useRef<HTMLDetailsElement>(null);
  const loaded = Boolean(current);

  // The control panel links to /settings#exact-money: open "More" so it can be seen.
  useEffect(() => {
    if (!loaded || window.location.hash !== '#exact-money' || !more.current) return;
    more.current.open = true;
    document.getElementById('exact-money')?.scrollIntoView({ block: 'start' });
  }, [loaded]);

  const runCheck = async () => {
    setChecking(true);
    try {
      setChecks(await sendJson<CheckResult>('/settings/keys/check', 'POST', {}));
    } finally {
      setChecking(false);
    }
  };
  const onSaved = (next: KeysView) => {
    setView(next);
    setChecks(null);
    reload();
    void runCheck();
  };
  const saveKey = async (name: KeyName, value: string) => {
    setBusy(true);
    try {
      onSaved(await sendJson<KeysView>('/settings/keys', 'PUT', { [name]: value }));
      const label = current?.keys[name]?.label ?? 'The';
      notify(value ? `${label} key saved` : `${label} key removed`, 'success');
      return true;
    } catch (err) {
      notify((err as Error).message, 'danger');
      return false;
    } finally {
      setBusy(false);
    }
  };

  const row = (name: KeyName) => {
    const info = current?.keys[name];
    if (!info) return null;
    const models = current?.models?.[name];
    return (
      <KeyRow
        key={name}
        name={info.label.replace(/ \((free stock video|OpenAI)\)$/, '')}
        purpose={PURPOSE[name]}
        set={info.set}
        hint={info.hint}
        fromComputer={info.source === 'environment'}
        summary={info.set ? modelLine(models) : undefined}
        check={checks?.[name]}
        help={HELP[name]}
        placeholder={PLACEHOLDER[name]}
        extra={models ? <ModelPicker name={name} models={models} onSaved={onSaved} /> : undefined}
        canRemove={info.source === 'saved'}
        busy={busy}
        onSave={(v) => saveKey(name, v)}
        onRemove={() => void saveKey(name, '')}
      />
    );
  };

  const writer = current?.writer?.preferred ?? 'anthropic';
  const otherWriter: KeyName = writer === 'openai' ? 'anthropic' : 'openai';
  const needed: KeyName[] = [writer, 'gemini'];
  const optional: KeyName[] = ['youtube', otherWriter, 'pixabay'];
  if (current?.keys.pexels?.set) optional.push('pexels');
  const missing = needed.filter((n) => current?.keys[n] && !current.keys[n]?.set).length;

  return (
    <div className="max-w-3xl">
      <PageHeader
        title="Settings"
        subtitle="Your keys and which AI to use. Keys stay in a private file on this computer and are never shown again in full."
        actions={
          <Button size="sm" variant="glass" onClick={runCheck} disabled={checking || !current}>
            {checking ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
            Check the keys
          </Button>
        }
      />
      {error && !current ? <Notice tone="danger">{error}</Notice> : null}
      {!current && !error ? <Skeleton className="h-64" /> : null}
      {current ? (
        <div className="space-y-4">
          <BackupPanel />
          <WriterChoice view={current} onSaved={onSaved} />
          <Section title="Needed" hint={missing ? `${missing} still to add` : 'all set'}>
            {needed.map(row)}
          </Section>
          <Section title="Optional" hint="free extras">
            {optional.map(row)}
          </Section>
          <InstagramWatchlist />
          <OwnPages />
          <details ref={more} className="group rounded-card border border-line bg-ink-raised">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-5 py-4 [&::-webkit-details-marker]:hidden">
              <span>
                <span className="text-sm font-semibold uppercase tracking-wider text-fg-subtle">
                  More
                </span>
                <span className="ml-2 text-xs text-fg-subtle">
                  exact money left, other video sources
                </span>
              </span>
              <ChevronDown className="h-4 w-4 text-fg-subtle transition-transform group-open:rotate-180" />
            </summary>
            <div className="space-y-4 border-t border-line px-5 pb-5 pt-4">
              <MoneyKeysCard />
              {current.keys.pexels && !current.keys.pexels.set ? (
                <div className="divide-y divide-line">{row('pexels')}</div>
              ) : null}
              <p className="text-sm text-fg-muted">
                <b className="text-fg">AI video (Veo Lite) is off.</b> It costs about 16p a clip,
                more than your 10p per-reel limit, so real-life reels use bank clips, free stock
                footage or moving pictures instead.
              </p>
            </div>
          </details>
          <p className="text-xs text-fg-subtle">
            Checking the keys makes a free call to each service; it costs nothing. Everything the
            keys spend counts towards the monthly cap on the control panel.
          </p>
        </div>
      ) : null}
    </div>
  );
}

function BackupPanel() {
  const { data, error, reload } = useFactory<string[]>('/backups');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function run(name?: string) {
    if (
      name &&
      !window.confirm(
        'Restore ' +
          name +
          '? Everything made since then goes back to how it was. What you have now is backed up' +
          ' first, so you can undo this.',
      )
    )
      return;
    setBusy(true);
    setMessage('');
    try {
      await factoryFetch(name ? '/backups/' + name + '/restore' : '/backups', {
        method: 'POST',
        body: name ? JSON.stringify({ restore: name }) : undefined,
      });
      if (name) window.location.reload();
      else {
        reload();
        setMessage('Backup saved.');
      }
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Could not finish. Try again.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Section title="Local backups" hint="Last seven days">
      <div className="space-y-3 py-3">
        <p className="text-sm text-fg-muted">
          Your reels, pictures, pages and settings are copied once a day while the app is open. Your
          saved keys are never in a backup. The copies stay on this laptop, so they don&apos;t help
          if the laptop itself is lost.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <Button disabled={busy} onClick={() => run()}>
            Back up now
          </Button>
          <p role="status" className="text-sm">
            {busy ? 'Working…' : message || error}
          </p>
        </div>
      </div>
      {data?.map((n) => (
        <div key={n} className="flex flex-wrap items-center justify-between gap-2 py-3">
          <time className="text-sm">
            {n
              .slice(0, 19)
              .replace('_', ' ')
              .replace(/-(?=\d\d(-\d\d)?$)/g, ':')}
          </time>
          <Button variant="glass" disabled={busy} onClick={() => run(n)}>
            Restore
          </Button>
        </div>
      ))}
    </Section>
  );
}
