'use client';

import { CheckCircle2, Loader2 } from 'lucide-react';
import { useState } from 'react';

import { Skeleton } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory } from '@/lib/factory';

import { KeyRow } from './key-row';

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

export function MoneyKeysCard() {
  const notify = useToast();
  const { data, reload } = useFactory<AdminKeysView>('/money/admin-keys');
  const [view, setView] = useState<AdminKeysView | null>(null);
  const [checks, setChecks] = useState<Checks | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const current = view ?? data;

  const runCheck = async () => {
    setChecking(true);
    try {
      setChecks(await sendJson<Checks>('/money/admin-keys/check', 'POST', {}));
    } finally {
      setChecking(false);
    }
  };
  const save = async (provider: Provider, next: string) => {
    setBusy(true);
    const name = HELP[provider].name;
    try {
      const fresh = await sendJson<AdminKeysView>('/money/admin-keys', 'PUT', {
        [`${provider}_admin`]: next,
      });
      setView(fresh);
      setChecks(null);
      reload();
      void runCheck();
      notify(next ? `${name} admin key saved` : `${name} admin key removed`, 'success');
      return true;
    } catch (err) {
      notify((err as Error).message, 'danger');
      return false;
    } finally {
      setBusy(false);
    }
  };

  return (
    <div id="exact-money">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">Exact money left</h3>
        {current && Object.values(current.keys).some((k) => k.set) ? (
          <Button size="sm" variant="ghost" onClick={runCheck} disabled={checking}>
            {checking ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
            Check
          </Button>
        ) : null}
      </div>
      <p className="mt-1 text-sm text-fg-muted">
        Optional. &ldquo;Money left&rdquo; on the control panel is an estimate, because a normal key
        can&apos;t see what other tools (like Codex) spend. An admin key lets the app read the
        account&apos;s real bill instead (read only, free). Gemini can&apos;t do this.
      </p>
      {current ? (
        <div className="divide-y divide-line">
          {(['anthropic', 'openai'] as const)
            .filter((p) => p !== 'openai' || current.openai_ready)
            .map((p) => {
              const info = current.keys[p];
              const help = HELP[p];
              return (
                <KeyRow
                  key={p}
                  name={`${help.name} admin key`}
                  purpose={`Reads your ${help.name} account's real spending, so money left is marked Exact.`}
                  set={info.set}
                  hint={info.hint}
                  fromComputer={info.source === 'environment'}
                  check={checks?.[p]}
                  help={{
                    url: info.make_url,
                    where: `${help.name} admin keys page`,
                    steps: help.steps,
                  }}
                  placeholder={help.placeholder}
                  canRemove={info.source === 'saved'}
                  busy={busy}
                  onSave={(v) => save(p, v)}
                  onRemove={() => void save(p, '')}
                />
              );
            })}
        </div>
      ) : (
        <Skeleton className="mt-3 h-14" />
      )}
    </div>
  );
}
