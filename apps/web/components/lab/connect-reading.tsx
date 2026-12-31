'use client';

import { Check, Copy, ExternalLink } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { sendJson, useFactory } from '@/lib/factory';
import { Field, Modal, Notice, inputClass } from './ui';

const root = '/reading/login';
const API_PAGE = 'use_cases/customize/API-Setup/?use_case_enum=INSTAGRAM_BUSINESS';
const progress = 'reading-setup-step';
const titles = [
  'Link your Facebook Page to Instagram',
  'Add Instagram API with Facebook Login',
  'Give Meta your private return address',
  'Save your Meta app details',
  'Log in with Facebook',
];
type Status = {
  ready: boolean;
  app_id: string;
  connected: boolean;
  expires_at: string | null;
  warning: boolean;
  expired: boolean;
  attempt: string | null;
  result: { ok: boolean; message?: string } | null;
};
type Start = { url: string; attempt: string; address: string };
const date = (value: string) =>
  new Date(value).toLocaleDateString(undefined, { dateStyle: 'long' });

function Open({ href, title }: { href: string; title: string }) {
  return (
    <Button asChild className="w-full">
      <a href={href} target="_blank" rel="noreferrer">
        {title} <ExternalLink size={16} />
      </a>
    </Button>
  );
}

function Address({ settings, next }: { settings: string; next: () => void }) {
  const [address, setAddress] = useState('');
  const [problem, setProblem] = useState('');
  const [copied, setCopied] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  async function load() {
    setProblem('');
    try {
      setAddress((await sendJson<{ address: string }>(root + '/address', 'POST', {})).address);
    } catch (err) {
      setProblem((err as Error).message);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  async function copy() {
    try {
      await navigator.clipboard.writeText(address);
      setCopied(true);
    } catch {
      box.current?.select();
      setCopied(document.execCommand('copy'));
    }
  }
  return (
    <>
      <p>Copy the whole address below. Only devices on your Tailscale network can open it.</p>
      {address ? (
        <div className="flex gap-2">
          <input
            ref={box}
            value={address}
            readOnly
            aria-label="Private return address"
            className={inputClass + ' min-w-0'}
            onFocus={(e) => e.target.select()}
          />
          <Button className="shrink-0" onClick={copy}>
            {copied ? <Check size={16} /> : <Copy size={16} />}
            {copied ? 'Copied' : 'Copy'}
          </Button>
        </div>
      ) : problem ? (
        <>
          <Notice tone="danger">{problem}</Notice>
          <Button onClick={load}>Try again</Button>
        </>
      ) : (
        <p>Getting the address…</p>
      )}
      <Open href={settings} title="Open Facebook Login settings" />
      <p>
        Paste it into <b>Valid OAuth Redirect URIs</b> and save. If the link opens somewhere else,
        choose <b>Facebook Login for Business → Settings</b> in the menu on the left. If that isn’t
        there, add <b>Facebook Login for Business</b> to your app first.
      </p>
      <Button variant="accent" className="w-full" disabled={!address} onClick={next}>
        I’ve saved it
      </Button>
    </>
  );
}

function Credentials({ initial, link, next }: { initial: Status; link: string; next: () => void }) {
  const [id, setId] = useState(initial.app_id);
  const [secret, setSecret] = useState('');
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      await sendJson(root, 'PUT', { app_id: id, secret });
      next();
    } catch (err) {
      setProblem((err as Error).message);
    } finally {
      setBusy(false);
      setSecret('');
    }
  }
  return (
    <>
      <p>
        Open <b>App settings → Basic</b> in your Meta app. Copy <b>App ID</b> and press <b>Show</b>{' '}
        beside <b>App Secret</b>. These are different from the Instagram app ID and secret you used
        for posting.
      </p>
      <Open href={link} title="Open basic app settings" />
      <Field label="Meta app ID">
        <input
          value={id}
          inputMode="numeric"
          className={inputClass}
          onChange={(e) => setId(e.target.value)}
        />
      </Field>
      <Field label="Meta app secret" hint="Saved in a private file on your computer.">
        <input
          type="password"
          autoComplete="off"
          value={secret}
          className={inputClass}
          onChange={(e) => setSecret(e.target.value)}
        />
      </Field>
      {problem && <Notice tone="danger">{problem}</Notice>}
      <Button
        variant="accent"
        className="w-full"
        disabled={busy || !id.trim() || !secret.trim()}
        onClick={save}
      >
        Save and continue
      </Button>
      {initial.ready && (
        <Button className="w-full" onClick={next}>
          Keep saved app details
        </Button>
      )}
    </>
  );
}

export function ConnectReading({
  place,
  onChange,
}: {
  place: 'settings' | 'reposts' | 'today';
  onChange?: () => void;
}) {
  const [step, setStep] = useState<number | null>(null);
  const [attempt, setAttempt] = useState<Start | null>(null);
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);
  const { data, error, reload } = useFactory<Status>(root, attempt ? 2000 : 60000);
  const result = attempt && data?.attempt === attempt.attempt ? data.result : null;
  useEffect(() => {
    if (!result) return;
    setAttempt(null);
    if (result.ok) {
      localStorage.removeItem(progress);
      setStep(5);
      onChange?.();
    } else setProblem(result.message || 'Try logging in again.');
  }, [result, onChange]);

  if (!data) return error && place !== 'today' ? <Notice tone="danger">{error}</Notice> : null;
  if (place === 'today' && !data.warning && step === null) return null;
  const app = 'https://developers.facebook.com/apps/';
  const meta = (path: string) => (data.app_id ? app + data.app_id + '/' + path : app);
  const expires = data.expires_at ? date(data.expires_at) : null;
  function go(n: number) {
    setProblem('');
    setStep(n);
    setAttempt(null);
    localStorage.setItem(progress, String(n));
  }
  async function login() {
    // Open in the tap handler so phone browsers can keep Content Lab open behind Facebook.
    const tab = window.open('about:blank', '_blank');
    if (tab) tab.opener = null;
    setBusy(true);
    setProblem('');
    setStep(4);
    setAttempt(null);
    try {
      const start = await sendJson<Start>(root + '/start', 'POST', {});
      setAttempt(start);
      if (tab) tab.location.replace(start.url);
    } catch (err) {
      tab?.close();
      setProblem((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const renew = data.ready && (data.connected || data.warning);
  const first = renew
    ? () => void login()
    : () =>
        go(
          data.ready
            ? 4
            : Math.max(
                data.connected ? 1 : 0,
                Math.min(3, Number(localStorage.getItem(progress)) || 0),
              ),
        );
  return (
    <>
      <Notice tone={data.warning ? 'danger' : 'neutral'}>
        <div className="space-y-3">
          {data.warning && expires ? (
            <p>
              Reading other pages {data.expired ? 'expired on' : 'expires on'} {expires}. Log in
              again for Reposts and the watchlist.
            </p>
          ) : data.connected ? (
            <p>
              Reading other pages is connected.{' '}
              {expires
                ? 'Expires on ' + expires + '.'
                : 'The previous login has no saved expiry date.'}
            </p>
          ) : (
            <p>
              {place === 'reposts'
                ? 'You can choose pages and ask for permission now. Finding their best posts needs one more connection. '
                : ''}
              Your posting login can’t read other people’s pages. Connect once for Reposts and the
              watchlist.
            </p>
          )}
          {(place === 'settings' || !data.connected || data.warning) && (
            <Button
              className="h-auto min-h-11 whitespace-normal py-2"
              disabled={busy}
              onClick={first}
            >
              {renew ? 'Log in again' : 'Connect reading other pages'}
            </Button>
          )}
        </div>
      </Notice>
      {step !== null && (
        <Modal
          open
          title="Connect reading other pages"
          onClose={() => {
            setStep(null);
            setAttempt(null);
            reload();
            onChange?.();
          }}
        >
          <div className="space-y-4 text-sm text-fg-muted">
            {step === 5 ? (
              <>
                <p className="flex items-center gap-2 text-lg font-bold text-fg">
                  <Check className="text-signal" />
                  Connected
                </p>
                <p>
                  Reposts and the watchlist can now read other pages.
                  {expires ? ' Log in again by ' + expires + '.' : ''}
                </p>
                <Button className="w-full" variant="accent" onClick={() => setStep(null)}>
                  Done
                </Button>
              </>
            ) : (
              <>
                <div>
                  <p className="text-xs font-semibold text-fg-subtle">
                    Step {step + 1} of 5{step < 4 ? ' · One-time setup' : ''}
                  </p>
                  <div className="mt-2 flex gap-1" aria-hidden>
                    {titles.map((t, i) => (
                      <span
                        key={t}
                        className={
                          'h-1 flex-1 rounded-full ' + (i <= step ? 'bg-accent' : 'bg-white/10')
                        }
                      />
                    ))}
                  </div>
                </div>
                <h3 className="text-base font-bold text-fg">{titles[step]}</h3>
                {step === 0 && (
                  <>
                    <p>
                      Use a Facebook Page you manage. If you don’t have one, create a Page first. A
                      personal Instagram account needs to switch to Creator or Business.
                    </p>
                    <Open href="https://www.facebook.com/pages/" title="Open Facebook Pages" />
                    <p>
                      Switch to the Page, then open <b>Settings → Linked accounts → Instagram</b>{' '}
                      and connect your account.
                    </p>
                    <Button variant="accent" className="w-full" onClick={() => go(1)}>
                      My Page is linked
                    </Button>
                  </>
                )}
                {step === 1 && (
                  <>
                    <Open href={meta(API_PAGE)} title="Open the right page on Meta" />
                    <p>
                      In the menu on the left, choose <b>API setup with Facebook login</b>, then
                      press <b>Add all required permissions</b>.
                    </p>
                    <p>
                      Next open <b>Permissions and features</b> in the same menu and add{' '}
                      <b>instagram_manage_insights</b> and <b>business_management</b> if they aren’t
                      there. Leave the Instagram login setup as it is, because posting uses it.
                    </p>
                    <Button variant="accent" className="w-full" onClick={() => go(2)}>
                      I’ve set this up
                    </Button>
                  </>
                )}
                {step === 2 && (
                  <Address settings={meta('business-login/settings/')} next={() => go(3)} />
                )}
                {step === 3 && (
                  <Credentials
                    initial={data}
                    link={meta('settings/basic/')}
                    next={() => {
                      reload();
                      go(4);
                    }}
                  />
                )}
                {step === 4 && (
                  <>
                    <p>
                      Use the Facebook account that manages your Page. Select the linked Page, its
                      business portfolio if Facebook shows one, and your Instagram account. Leave
                      every permission ticked. We’ll test a public post from @instagram before
                      changing your connection.
                    </p>
                    {problem && <Notice tone="danger">{problem}</Notice>}
                    {error && <Notice tone="danger">{error}</Notice>}
                    {attempt ? (
                      <>
                        <Open href={attempt.url} title="Open Facebook again" />
                        <p role="status">Waiting for Facebook. Come back here after logging in.</p>
                      </>
                    ) : (
                      <Button variant="accent" className="w-full" disabled={busy} onClick={login}>
                        {busy ? 'Getting ready…' : 'Log in with Facebook'}
                      </Button>
                    )}
                    <p>
                      If Facebook says the address isn’t allowed, copy the return address again in
                      step 3. If it says <b>Invalid Scopes</b>, add the permission it names in step
                      2. Keep Tailscale on during login.
                    </p>
                    <Button variant="ghost" disabled={busy} onClick={() => go(0)}>
                      Check setup steps
                    </Button>
                  </>
                )}
                {step > 0 && (
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => go(step - 1)}>
                    Back
                  </Button>
                )}
              </>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}
