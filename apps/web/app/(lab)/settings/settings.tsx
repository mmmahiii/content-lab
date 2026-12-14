'use client';

import { CheckCircle2, ExternalLink, KeyRound, Loader2, XCircle } from 'lucide-react';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, Field, Notice, PageHeader, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory, type Capability } from '@/lib/factory';

type KeyName = 'anthropic' | 'gemini';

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
  keys: Record<KeyName, KeyInfo>;
  capabilities: { image_maker: Capability; writer: Capability };
  models?: Record<KeyName, { current: string; options: ModelOption[] }>;
}

type CheckResult = Record<KeyName, { ok: boolean; message: string; detail?: string }>;

const HELP: Record<KeyName, { what: string; where: string; url: string; steps: string }> = {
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
          placeholder={name === 'anthropic' ? 'sk-ant-…' : 'AIza…'}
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
        subtitle="Paste your Claude and Gemini keys here. They are kept in a private file on this computer and are never shown again in full. Everything they cost counts towards the monthly cap on the control panel."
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
          {(['anthropic', 'gemini'] as const).map((name) => (
            <KeyCard
              key={name}
              name={name}
              info={current.keys[name]}
              check={checks?.[name]}
              models={current.models?.[name]}
              onSaved={onSaved}
            />
          ))}
        </div>
      ) : null}
      <p className="mt-4 text-xs text-fg-subtle">
        Checking a key makes a free call to see that it works; it costs nothing.
      </p>
    </>
  );
}
