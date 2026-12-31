'use client';

import { useState } from 'react';

import { Notice, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { sendJson } from '@/lib/factory';

export interface LoginState {
  ready: boolean;
  app_id: string;
  address: string;
}

/** The one-time setup behind the Connect button: our Meta app's ID, secret and way back. */
export function InstagramApp({ login, reload }: { login?: LoginState | null; reload: () => void }) {
  const [appId, setAppId] = useState('');
  const [secret, setSecret] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');

  async function send(path: string, method: string, body: unknown) {
    setBusy(true);
    setProblem('');
    try {
      await sendJson(path, method, body);
      setSecret('');
      reload();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : 'Could not save this.');
    } finally {
      setBusy(false);
    }
  }

  const id = appId || login?.app_id || '';
  return (
    <details>
      <summary className="cursor-pointer font-semibold text-fg">
        {login?.ready ? 'Instagram login is set up' : 'Set up Instagram login (once)'}
      </summary>
      <ol className="my-3 list-decimal space-y-3 pl-5">
        <li>
          In{' '}
          <a
            className="underline"
            href="https://developers.facebook.com/apps/"
            target="_blank"
            rel="noreferrer"
          >
            Meta for Developers
          </a>
          , open your app, then Instagram, then API setup with Instagram login.
        </li>
        <li>
          <p>Add this address under Set up Instagram business login, as the redirect URL.</p>
          {login?.address ? (
            <code className="mt-1 block break-all text-fg">{login.address}</code>
          ) : (
            <Button
              size="sm"
              variant="glass"
              className="mt-2"
              disabled={busy}
              onClick={() => send('/instagram/login/address', 'POST', {})}
            >
              Show address
            </Button>
          )}
        </li>
        <li>
          <p>Copy the Instagram app ID and secret from the top of that page.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <input
              aria-label="Instagram app ID"
              className={inputClass}
              inputMode="numeric"
              placeholder="Instagram app ID"
              value={id}
              onChange={(e) => setAppId(e.target.value)}
            />
            <input
              type="password"
              autoComplete="off"
              aria-label="Instagram app secret"
              className={inputClass}
              placeholder="Instagram app secret"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
            />
            <Button
              size="sm"
              disabled={busy || !id.trim() || !secret.trim()}
              onClick={() => send('/instagram/login', 'PUT', { app_id: id, secret })}
            >
              Save app
            </Button>
          </div>
        </li>
        <li>For each new page, add its account as an Instagram Tester and accept the invite.</li>
      </ol>
      {problem ? <Notice tone="danger">{problem}</Notice> : null}
    </details>
  );
}
