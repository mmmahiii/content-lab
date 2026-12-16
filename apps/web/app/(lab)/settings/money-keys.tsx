'use client';

import { BadgeCheck, CheckCircle2, ExternalLink, Loader2, XCircle } from 'lucide-react';
import { useState } from 'react';

import { Card, Field, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory } from '@/lib/factory';

/* Optional admin keys: they let "money left" on the control panel read each account's real
   spending from the provider's own bill, so Codex or any other tool using the same account
   is counted too. Read-only use; reading a bill is free. Kept in the same private keys file. */

type Provider = 'anthropic' | 'openai';

interface AdminKey {
  provider: Provider;
  label: string;
  set: boolean;
  source: 'saved' | 'environment' | 'none';
  hint: string | null;
  make_url: string;
}

interface AdminKeysView {
  /** an OpenAI (ChatGPT) key exists, so its admin key is worth offering */
  openai_ready?: boolean;
  keys: Record<Provider, AdminKey>;
}

type Checks = Partial<Record<Provider, { ok: boolean; message: string }>>;

const HELP: Record<Provider, { name: string; placeholder: string; steps: string }> = {
  anthropic: {
    name: 'Claude',
    placeholder: 'sk-ant-admin01-…',
    steps:
      'Choose “Create admin key”, give it a name, copy it (it starts with sk-ant-admin01-) and paste it here. Only an organisation admin can make one; a personal account first needs an organisation (Settings → Organization in the Console).',
  },
  openai: {
    name: 'OpenAI',
    placeholder: 'Your OpenAI admin key',
    steps:
      'Choose “Create new admin key”, copy it and paste it here. It is a different key from the normal one above, and only an organisation owner can make one.',
  },
};

function AdminKeyRow({
  info,
  check,
  onSaved,
}: {
  info: AdminKey;
  check?: { ok: boolean; message: string };
  onSaved: (view: AdminKeysView) => void;
}) {
  const notify = useToast();
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const help = HELP[info.provider];

  const save = async (next: string) => {
    setBusy(true);
    try {
      const view = await sendJson<AdminKeysView>('/money/admin-keys', 'PUT', {
        [`${info.provider}_admin`]: next,
      });
      setValue('');
      onSaved(view);
      notify(next ? `${help.name} admin key saved` : `${help.name} admin key removed`, 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-line bg-white/[0.03] p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">{help.name} admin key</span>
        {info.set ? (
          <Pill tone="approved">
            Key {info.hint}{' '}
            {info.source === 'environment' ? '(from the computer’s settings)' : 'saved'}
          </Pill>
        ) : (
          <Pill tone="neutral">Optional · not set</Pill>
        )}
      </div>
      <p className="mb-3 text-sm text-fg-muted">
        Make one on the{' '}
        <a
          href={info.make_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-0.5 text-fg underline"
        >
          {help.name} admin keys page <ExternalLink className="h-3 w-3" />
        </a>
        . {help.steps}
      </p>
      <Field label={info.set ? 'Replace the admin key' : 'Paste the admin key'}>
        <input
          type="password"
          autoComplete="off"
          spellCheck={false}
          className={inputClass}
          value={value}
          placeholder={help.placeholder}
          onChange={(e) => setValue(e.target.value)}
        />
      </Field>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        {check ? (
          <span
            className={`inline-flex items-center gap-1.5 text-sm ${check.ok ? 'text-signal' : 'text-danger'}`}
          >
            {check.ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
            {check.message}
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
    </div>
  );
}

export function MoneyKeysCard() {
  const { data, reload } = useFactory<AdminKeysView>('/money/admin-keys');
  const [view, setView] = useState<AdminKeysView | null>(null);
  const [checks, setChecks] = useState<Checks | null>(null);
  const [checking, setChecking] = useState(false);
  const current = view ?? data;

  const runCheck = async () => {
    setChecking(true);
    try {
      setChecks(await sendJson<Checks>('/money/admin-keys/check', 'POST', {}));
    } finally {
      setChecking(false);
    }
  };
  const onSaved = (next: AdminKeysView) => {
    setView(next);
    setChecks(null);
    reload();
    void runCheck();
  };

  return (
    <Card className="mt-4" id="exact-money">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-bold">
          <BadgeCheck className="h-4 w-4 text-fg-subtle" /> Exact money left
          <Pill tone="neutral">Optional</Pill>
        </h2>
        <Button
          size="sm"
          variant="glass"
          onClick={runCheck}
          disabled={checking || !current || !Object.values(current.keys).some((k) => k.set)}
        >
          {checking ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <CheckCircle2 className="h-4 w-4" />
          )}
          Check
        </Button>
      </div>
      <p className="mb-4 text-sm text-fg-muted">
        Normal keys can&apos;t see what other tools (like Codex) spend from the same account, so
        &ldquo;money left&rdquo; on the control panel is an estimate. An admin key lets the app read
        the account&apos;s own daily bill instead, so every tool&apos;s spending is counted and the
        number is marked <b className="text-fg">Exact</b>. The app only reads the bill with it: it
        never makes anything, and reading the bill is free. Gemini has no simple way to do this, so
        it stays an estimate. You can skip this.
      </p>
      {current ? (
        <div className="grid gap-3 lg:grid-cols-2">
          {(['anthropic', 'openai'] as const)
            .filter((p) => p !== 'openai' || current.openai_ready)
            .map((p) => (
              <AdminKeyRow key={p} info={current.keys[p]} check={checks?.[p]} onSaved={onSaved} />
            ))}
          {current.openai_ready ? null : (
            <p className="self-center text-sm text-fg-subtle">
              An OpenAI (ChatGPT) admin key can go here too, once you&apos;ve added an OpenAI key.
            </p>
          )}
        </div>
      ) : (
        <Skeleton className="h-40" />
      )}
    </Card>
  );
}
