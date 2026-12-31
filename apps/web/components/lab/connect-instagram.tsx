'use client';

import { Check, Copy, ExternalLink } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';

import { Button } from '@/components/ui/button';
import { sendJson, useFactory } from '@/lib/factory';

import { Field, Modal, Notice, inputClass } from './ui';

export interface OwnPage {
  page_id: string;
  handle: string;
  connected: boolean;
  can_post: boolean;
  test_page: boolean;
  checked_at: string | null;
  error: string | null;
  posted: number;
  measured: number;
  missing_link: number;
}

interface Login {
  ready: boolean;
  app_id: string;
  address: string;
  meta_app: string;
  results: Record<string, Result | null>;
}

interface Result {
  ok: boolean;
  can_post?: boolean;
  message?: string;
}

type Step = 'app' | 'address' | 'secret' | 'invite' | 'accept' | 'login';

const TITLES: Record<Step, string> = {
  app: 'Open your app on Meta’s site',
  address: 'Give Meta this address',
  secret: 'Copy the ID and secret',
  invite: 'Invite the account',
  accept: 'Accept the invite',
  login: 'Log in to Instagram',
};
const ONCE: Step[] = ['app', 'address', 'secret'];

/** Only what is still missing. The first three are needed once, whatever the page. */
export function stepsFor(login: Login, connected: boolean): Step[] {
  const once = login.ready ? [] : ONCE.filter((s) => s !== 'app' || !login.meta_app);
  return [...once, ...(connected ? [] : (['invite', 'accept'] as Step[])), 'login'];
}

const failure = (err: unknown) => (err instanceof Error ? err.message : 'Something went wrong.');

function Problem({ text }: { text: string }) {
  if (!text) return null;
  const link = text.match(/https:\/\/login\.tailscale\.com\/\S+/)?.[0];
  return (
    <Notice tone="danger">
      {link ? (
        <a className="underline" href={link} target="_blank" rel="noreferrer">
          Allow this in Tailscale, then try again
        </a>
      ) : (
        text
      )}
    </Notice>
  );
}

function Open({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Button asChild variant="glass" className="w-full">
      <a href={href} target="_blank" rel="noreferrer">
        {children} <ExternalLink className="h-4 w-4" />
      </a>
    </Button>
  );
}

function CopyBox({ label, value }: { label: string; value: string }) {
  const box = useRef<HTMLInputElement>(null);
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
    } catch {
      // Phones reach the app without https, where only the older way to copy works.
      box.current?.select();
      setCopied(document.execCommand('copy'));
    }
  }
  return (
    <div className="flex gap-2">
      <input
        ref={box}
        readOnly
        aria-label={label}
        className={inputClass}
        value={value}
        onFocus={(e) => e.target.select()}
      />
      <Button className="shrink-0" onClick={copy}>
        {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </div>
  );
}

function List({ children }: { children: ReactNode }) {
  return <ol className="list-decimal space-y-2 pl-5 text-sm text-fg-muted">{children}</ol>;
}

/** Everything needed to let the app post to one page, one small step at a time. */
export function ConnectInstagram({ page: id, onClose }: { page: string; onClose: () => void }) {
  const pages = useFactory<{ pages: OwnPage[] }>('/instagram/pages');
  const login = useFactory<Login>('/instagram/login');
  const page = pages.data?.pages.find((p) => p.page_id === id);
  const error = pages.error || login.error;
  return (
    <Modal open title={`Connect ${page?.handle ?? 'Instagram'}`} onClose={onClose}>
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {page?.test_page ? (
        <p className="text-sm text-fg-muted">This is a test page, so it can’t post.</p>
      ) : page && login.data ? (
        <Steps page={page} login={login.data} onClose={onClose} />
      ) : null}
    </Modal>
  );
}

function Steps({ page, login, onClose }: { page: OwnPage; login: Login; onClose: () => void }) {
  const saved = `connect-instagram:${page.page_id}`;
  const [setup, setSetup] = useState(login);
  // Fixed once opened: finishing a step must not renumber the ones after it.
  const [steps, setSteps] = useState(() => stepsFor(login, page.connected));
  const [at, setAt] = useState(() =>
    Math.max(0, steps.indexOf(window.localStorage.getItem(saved) as Step)),
  );
  const [done, setDone] = useState<Result | null>(null);
  const step = steps[at] ?? 'login';

  function go(to: number) {
    setAt(to);
    window.localStorage.setItem(saved, steps[to] ?? '');
  }
  function finish(result: Result) {
    window.localStorage.removeItem(saved);
    setDone(result);
  }

  if (done)
    return (
      <div className="space-y-4">
        <p className="flex items-center gap-2 text-lg font-bold">
          <Check className="h-5 w-5 text-signal" /> {page.handle} is connected
        </p>
        {done.can_post ? (
          <p className="text-sm text-fg-muted">
            The app can post to it. Nothing goes out until you approve a reel and turn posting on in
            the page’s Today tab.
          </p>
        ) : (
          <Notice tone="danger">
            Instagram didn’t allow posting. Log in again and leave every switch on.
          </Notice>
        )}
        <Button variant="accent" className="w-full" onClick={onClose}>
          Done
        </Button>
        {done.can_post ? null : (
          <Button className="w-full" onClick={() => setDone(null)}>
            Log in again
          </Button>
        )}
      </div>
    );

  const next = () => go(at + 1);
  const props = { page, setup, setSetup, next };
  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-semibold text-fg-subtle">
          Step {at + 1} of {steps.length}
          {ONCE.includes(step) ? ' · You only do this once' : ''}
        </p>
        <div className="mt-2 flex gap-1" aria-hidden>
          {steps.map((s, i) => (
            <span
              key={s}
              className={`h-1 flex-1 rounded-full ${i <= at ? 'bg-accent' : 'bg-white/10'}`}
            />
          ))}
        </div>
      </div>
      <h3 className="text-base font-bold">{TITLES[step]}</h3>
      {step === 'app' ? <AppStep {...props} /> : null}
      {step === 'address' ? <AddressStep {...props} /> : null}
      {step === 'secret' ? <SecretStep {...props} /> : null}
      {step === 'invite' ? <InviteStep {...props} /> : null}
      {step === 'accept' ? <AcceptStep {...props} /> : null}
      {step === 'login' ? (
        <LoginStep
          page={page}
          onDone={finish}
          onSetup={() => {
            setSteps([
              ...(setup.meta_app ? [] : (['app'] as Step[])),
              'address',
              'secret',
              'login',
            ]);
            setAt(0);
          }}
        />
      ) : null}
      {ONCE.includes(step) ? (
        <details className="text-sm text-fg-muted">
          <summary className="cursor-pointer font-semibold">Already have a token?</summary>
          <div className="mt-3 space-y-3">
            <PasteBox page={page} onDone={finish} />
          </div>
        </details>
      ) : null}
      {at > 0 ? (
        <Button size="sm" variant="ghost" onClick={() => go(at - 1)}>
          Back
        </Button>
      ) : null}
    </div>
  );
}

interface StepProps {
  page: OwnPage;
  setup: Login;
  setSetup: (login: Login) => void;
  next: () => void;
}

const meta = (setup: Login, path: string) =>
  `https://developers.facebook.com/apps/${setup.meta_app ? `${setup.meta_app}/${path}` : ''}`;
const API_PAGE = 'use_cases/customize/API-Setup/?use_case_enum=INSTAGRAM_BUSINESS';

/** Send something to the app, showing what went wrong in place. */
function useSend() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  async function send<T>(path: string, method: string, body: unknown, then: (value: T) => void) {
    setBusy(true);
    setProblem('');
    try {
      then(await sendJson<T>(path, method, body));
    } catch (err) {
      setProblem(failure(err));
    } finally {
      setBusy(false);
    }
  }
  return { busy, problem, send };
}

function AppStep({ setup, setSetup, next }: StepProps) {
  const [link, setLink] = useState('');
  const { busy, problem, send } = useSend();
  return (
    <>
      <List>
        <li>Open Meta’s site and log in with Facebook.</li>
        <li>
          Open your app. If you don’t have one, press <b>Create app</b> and choose{' '}
          <b>Manage messaging &amp; content on Instagram</b>.
        </li>
        <li>Copy that page’s address from the top of the browser and paste it here.</li>
      </List>
      <Open href={meta(setup, '')}>Open Meta’s site</Open>
      <Field label="Address of your app’s page">
        <input
          className={inputClass}
          placeholder="https://developers.facebook.com/apps/…"
          value={link}
          onChange={(e) => setLink(e.target.value)}
        />
      </Field>
      <Problem text={problem} />
      <Button
        variant="accent"
        className="w-full"
        disabled={busy || !link.trim()}
        onClick={() =>
          send<Login>('/instagram/login/app', 'PUT', { link }, (value) => {
            setSetup(value);
            next();
          })
        }
      >
        Next
      </Button>
    </>
  );
}

function AddressStep({ setup, setSetup, next }: StepProps) {
  const { busy, problem, send } = useSend();
  const load = () => send<Login>('/instagram/login/address', 'POST', {}, setSetup);
  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the step opens
  }, []);
  return (
    <>
      <p className="text-sm text-fg-muted">
        It’s where Instagram brings you back after you log in. Only your own devices can open it.
      </p>
      {setup.address ? (
        <CopyBox label="Address for Meta" value={setup.address} />
      ) : busy ? (
        <p className="text-sm text-fg-muted">Getting the address…</p>
      ) : null}
      <Problem text={problem} />
      {problem ? <Button onClick={load}>Try again</Button> : null}
      <Open href={meta(setup, API_PAGE)}>Open the right page on Meta</Open>
      <List>
        <li>
          Scroll down to <b>4. Set up Instagram business login</b> and press <b>Set up</b>.
        </li>
        <li>
          Paste the address into <b>Redirect URL</b> and press <b>Save</b>.
        </li>
      </List>
      <Button variant="accent" className="w-full" disabled={!setup.address} onClick={next}>
        I’ve saved it
      </Button>
    </>
  );
}

function SecretStep({ setup, setSetup, next }: StepProps) {
  const [id, setId] = useState(setup.app_id);
  const [secret, setSecret] = useState('');
  const { busy, problem, send } = useSend();
  return (
    <>
      <p className="text-sm text-fg-muted">
        Both are at the top of the same Meta page. Press <b>Show</b> next to the secret first. Meta
        may ask for your Facebook password.
      </p>
      <Open href={meta(setup, API_PAGE)}>Open that page again</Open>
      <Field label="Instagram app ID">
        <input
          className={inputClass}
          inputMode="numeric"
          value={id}
          onChange={(e) => setId(e.target.value)}
        />
      </Field>
      <Field
        label="Instagram app secret"
        hint="Works like a password. It stays in a private file on your computer."
      >
        <input
          type="password"
          autoComplete="off"
          className={inputClass}
          value={secret}
          onChange={(e) => setSecret(e.target.value)}
        />
      </Field>
      <Problem text={problem} />
      <Button
        variant="accent"
        className="w-full"
        disabled={busy || !id.trim() || !secret.trim()}
        onClick={() =>
          send<Login>('/instagram/login', 'PUT', { app_id: id, secret }, (value) => {
            setSetup(value);
            next();
          })
        }
      >
        Save and continue
      </Button>
      {setup.ready ? (
        <Button className="w-full" onClick={next}>
          Keep the ones already saved
        </Button>
      ) : null}
    </>
  );
}

function InviteStep({ page, setup, next }: StepProps) {
  return (
    <>
      <p className="text-sm text-fg-muted">
        Meta wants every new account added by hand. The account must be a free <b>Creator</b> or{' '}
        <b>Business</b> one.
      </p>
      <CopyBox label="Instagram name" value={page.handle.replace(/^@/, '')} />
      <Open href={meta(setup, 'roles/roles/')}>Open the right page on Meta</Open>
      <List>
        <li>
          Press <b>Add People</b> and choose <b>Instagram Tester</b>.
        </li>
        <li>Paste the name, pick the account and add it.</li>
      </List>
      <Button variant="accent" className="w-full" onClick={next}>
        I’ve added it
      </Button>
    </>
  );
}

function AcceptStep({ page, next }: StepProps) {
  return (
    <>
      <p className="text-sm text-fg-muted">
        Make sure Instagram is logged in as <b>{page.handle}</b>.
      </p>
      <Open href="https://www.instagram.com/accounts/manage_access/">Open Instagram</Open>
      <List>
        <li>
          Choose <b>Tester invites</b>.
        </li>
        <li>
          Press <b>Accept</b> next to your app’s name.
        </li>
      </List>
      <Button variant="accent" className="w-full" onClick={next}>
        I’ve accepted it
      </Button>
    </>
  );
}

/** For when the last page can't open, or a token was made on Meta's site instead. */
function PasteBox({ page, onDone }: { page: OwnPage; onDone: (result: Result) => void }) {
  const [pasted, setPasted] = useState('');
  const [offer, setOffer] = useState('');
  const paste = useSend();
  const finish = (value: { pages?: OwnPage[]; offer?: string }) => {
    if (value.offer) return setOffer(value.offer);
    const now = value.pages?.find((p) => p.page_id === page.page_id);
    onDone({ ok: true, can_post: !!now?.can_post });
  };
  const submit = () =>
    /^https?:/.test(pasted.trim())
      ? paste.send('/instagram/login/finish', 'POST', { address: pasted }, finish)
      : paste.send(
          `/instagram/pages/${page.page_id}`,
          'PUT',
          offer ? { token: pasted, rename: offer } : { token: pasted },
          finish,
        );

  return (
    <>
      <input
        type="password"
        autoComplete="off"
        aria-label="Address or token"
        className={inputClass}
        value={pasted}
        onChange={(e) => {
          setOffer('');
          setPasted(e.target.value);
        }}
      />
      <Problem text={paste.problem} />
      <Button size="sm" disabled={paste.busy || !pasted.trim()} onClick={submit}>
        {offer ? `Use ${offer} for this page` : 'Use this'}
      </Button>
    </>
  );
}

function LoginStep({
  page,
  onDone,
  onSetup,
}: {
  page: OwnPage;
  onDone: (result: Result) => void;
  onSetup: () => void;
}) {
  const [url, setUrl] = useState('');
  const [opened, setOpened] = useState(false);
  const [problem, setProblem] = useState('');
  const [round, setRound] = useState(0);
  const status = useFactory<Login>(opened ? '/instagram/login' : null, 2000);
  const result = status.data?.results[page.page_id];
  const seen = useRef<Result | null>(null);

  useEffect(() => {
    let stale = false;
    setUrl('');
    sendJson<{ url: string }>(`/instagram/login/start/${page.page_id}`, 'POST', {})
      .then((value) => !stale && setUrl(value.url))
      .catch((err) => !stale && setProblem(failure(err)));
    return () => {
      stale = true;
    };
  }, [page.page_id, round]);

  useEffect(() => {
    // The last answer stays in memory until the next one is fetched.
    if (!opened || !result || seen.current === result) return;
    seen.current = result;
    if (result.ok) onDone(result);
    else {
      setProblem(result.message ?? 'Something went wrong.');
      setOpened(false);
      setRound((n) => n + 1);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when an answer arrives
  }, [result, opened]);

  return (
    <>
      <p className="text-sm text-fg-muted">
        Log in as <b>{page.handle}</b>, leave every switch on and press <b>Allow</b>. Then come back
        here.
      </p>
      <Problem text={problem} />
      {url ? (
        <Button asChild variant="accent" className="w-full">
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            onClick={() => {
              setProblem('');
              setOpened(true);
            }}
          >
            {opened ? 'Open Instagram again' : 'Log in to Instagram'}{' '}
            <ExternalLink className="h-4 w-4" />
          </a>
        </Button>
      ) : problem ? (
        <Button
          className="w-full"
          onClick={() => {
            setProblem('');
            setRound((n) => n + 1);
          }}
        >
          Try again
        </Button>
      ) : (
        <p className="text-sm text-fg-muted">Getting ready…</p>
      )}
      {opened ? (
        <p role="status" className="text-center text-sm text-fg-muted">
          Waiting for Instagram. This page moves on by itself.
        </p>
      ) : null}
      <details className="text-sm text-fg-muted">
        <summary className="cursor-pointer font-semibold">Something not working?</summary>
        <div className="mt-3 space-y-3">
          <p>
            <b>Instagram says the redirect or app is invalid:</b>{' '}
            <button type="button" className="underline" onClick={onSetup}>
              check the setup steps
            </button>
            .
          </p>
          <p>
            <b>The last page wouldn’t open:</b> copy its whole address and paste it here. A token
            from Meta’s site works too.
          </p>
          <PasteBox page={page} onDone={onDone} />
        </div>
      </details>
    </>
  );
}
