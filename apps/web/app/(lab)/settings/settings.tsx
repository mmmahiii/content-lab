'use client';

import { CheckCircle2, ExternalLink, KeyRound, Loader2, XCircle } from 'lucide-react';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, Field, Notice, PageHeader, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory, type Capability } from '@/lib/factory';

import { MoneyKeysCard } from './money-keys';

type KeyName = 'openai' | 'anthropic' | 'gemini' | 'pexels' | 'pixabay';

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

type CheckResult = Partial<Record<KeyName, { ok: boolean; message: string; detail?: string }>>;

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

function KeyCard({
  name,
  info,
  check,
  models,
  onSaved,
}: {
  name: KeyName;
  info: KeyInfo;
  check?: { ok: boolean; message: string; detail?: string };
  models?: { current: string; options: ModelOption[] };
  onSaved: (view: KeysView) => void;
}) {
  const notify = useToast();
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const help = HELP[name];

  const save = async (next: string) => {
    setBusy(true);
    try {
      const view = await sendJson<KeysView>('/settings/keys', 'PUT', { [name]: next });
      setValue('');
      onSaved(view);
      notify(next ? `${info.label} key saved` : `${info.label} key removed`, 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-bold">
          <KeyRound className="h-4 w-4 text-fg-subtle" /> {info.label}
        </h2>
        {info.set ? (
          <Pill tone="approved">
            Key {info.hint}{' '}
            {info.source === 'environment' ? '(from the computer’s settings)' : 'saved'}
          </Pill>
        ) : (
          <Pill tone="draft">No key yet</Pill>
        )}
      </div>
      <p className="mb-3 text-sm text-fg-muted">{help.what}</p>
      <p className="mb-4 text-sm text-fg-muted">
        Get one from{' '}
        <a
          href={help.url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-0.5 text-fg underline"
        >
          {help.where} <ExternalLink className="h-3 w-3" />
        </a>
        . {help.steps}
      </p>
      {models ? (
        <div className="mb-4">
          <ModelPicker name={name} models={models} onSaved={onSaved} />
        </div>
      ) : null}
      <Field label={info.set ? 'Replace the key' : 'Paste the key'}>
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          className={inputClass}
          value={value}
          placeholder={
            {
              anthropic: 'sk-ant-…',
              gemini: 'AIza…',
              openai: 'sk-…',
              pexels: 'Your Pexels key',
              pixabay: 'Your Pixabay key',
            }[name]
          }
          onChange={(e) => setValue(e.target.value)}
        />
      </Field>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        {check ? (
          <span
            className={`inline-flex items-center gap-1.5 text-sm ${check.ok ? 'text-signal' : 'text-danger'}`}
          >
            {check.ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
            <span>
              {check.message}
              {check.detail ? (
                <span className="mt-1 block break-all text-xs text-fg-subtle">
                  What the service said: {check.detail}
                </span>
              ) : null}
            </span>
          </span>
        ) : (
          <span />
        )}
        <div className="flex gap-2">
          {info.source === 'saved' ? (
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => save('')}>
              Remove
            </Button>
          ) : null}
          <Button
            size="sm"
            variant="accent"
            disabled={busy || !value.trim()}
            onClick={() => save(value)}
          >
            Save
          </Button>
        </div>
      </div>
    </Card>
  );
}

function WriterChoice({ view, onSaved }: { view: KeysView; onSaved: (v: KeysView) => void }) {
  const notify = useToast();
  const w = view.writer;
  if (!w) return null;
  const choose = async (provider: 'openai' | 'anthropic') => {
    try {
      onSaved(await sendJson<KeysView>('/settings/writer', 'PUT', { provider }));
      notify(provider === 'openai' ? 'ChatGPT chosen' : 'Claude chosen', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const fallback = w.preferred === 'openai' && w.using !== 'openai';
  return (
    <Card className="lg:col-span-2">
      <h2 className="text-lg font-bold">Which AI writes and reads?</h2>
      <p className="mb-3 text-sm text-fg-muted">
        Used for reel plans, hooks, reading screenshots in Eyes, Page DNA and NPC chat. Both options
        cost the same (about a tenth of a penny per plan). Pictures always come from Gemini.
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        {(
          [
            ['openai', 'ChatGPT', w.openai_model, w.openai_ready],
            ['anthropic', 'Claude', w.claude_model, w.claude_ready],
          ] as const
        ).map(([id, label, model, ready]) => (
          <button
            key={id}
            type="button"
            onClick={() => choose(id)}
            disabled={!ready && w.preferred !== id}
            className={`rounded-2xl border p-4 text-left disabled:cursor-not-allowed disabled:opacity-60 ${w.preferred === id ? 'border-fg bg-white/8' : 'border-line hover:border-line-strong'}`}
          >
            <div className="flex items-center justify-between">
              <span className="font-bold">{label}</span>
              {w.preferred === id ? <Pill tone="approved">Chosen</Pill> : null}
            </div>
            <div className="text-xs text-fg-subtle">{model}</div>
            <div className="mt-1 text-xs text-fg-muted">
              {ready
                ? 'Key saved'
                : id === 'openai'
                  ? 'Available once you add an OpenAI key below (optional)'
                  : 'No key yet'}
            </div>
          </button>
        ))}
      </div>
      {fallback ? (
        <p className="mt-3 text-sm text-accent">
          ChatGPT is chosen but there&apos;s no OpenAI key yet, so{' '}
          {w.claude_ready ? 'Claude is used for now' : 'built-in drafts are used'}. Paste an OpenAI
          key below.
        </p>
      ) : null}
    </Card>
  );
}

export function SettingsView() {
  const { data, error, reload } = useFactory<KeysView>('/settings/keys');
  const [view, setView] = useState<KeysView | null>(null);
  const [checks, setChecks] = useState<CheckResult | null>(null);
  const [checking, setChecking] = useState(false);
  const current = view ?? data;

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

  return (
    <>
      <PageHeader
        title="Settings"
        subtitle="Choose ChatGPT or Claude, and paste your keys here. They are kept in a private file on this computer and are never shown again in full. Everything they cost counts towards the monthly cap on the control panel."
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
        <div className="grid gap-4 lg:grid-cols-2">
          <WriterChoice view={current} onSaved={onSaved} />
          {(['openai', 'anthropic', 'gemini', 'pixabay', 'pexels'] as const)
            .filter((name) => current.keys[name])
            .map((name) => (
              <KeyCard
                key={name}
                name={name}
                info={current.keys[name] as KeyInfo}
                check={checks?.[name]}
                models={current.models?.[name]}
                onSaved={onSaved}
              />
            ))}
        </div>
      ) : null}
      <MoneyKeysCard />
      <div className="mt-4">
        <Notice>
          <b className="text-fg">AI video (Veo Lite): off.</b> It costs about 16p a clip, more than
          your 10p per-reel limit, so real-life reels use bank clips, free Pixabay or Pexels footage
          or moving pictures instead.
        </Notice>
      </div>
      <p className="mt-4 text-xs text-fg-subtle">
        Checking a key makes a free call to see that it works; it costs nothing.
      </p>
    </>
  );
}
