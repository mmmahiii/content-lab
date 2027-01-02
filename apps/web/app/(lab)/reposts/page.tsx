'use client';

import Link from 'next/link';
import { Suspense, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { ConnectReading } from '@/components/lab/connect-reading';
import { Button } from '@/components/ui/button';
import { Card, CardTitle, inputClass, Notice, PageHeader, Skeleton } from '@/components/lab/ui';
import { sendJson, useFactory, formatWhen } from '@/lib/factory';
import { useToast } from '@/components/ui/toast';

type Source = {
  add_credit: number;
  search_status: 'searching' | 'done' | 'failed' | null;
  searched_at: string | null;
  checked: number;
  standouts: number;
  ready: number;
  left_out: Record<string, number>;
  handle: string;
  reason: string;
  note: string;
  confirmed: string | null;
  state: string;
  error: string | null;
};
type Item = {
  id: string;
  handle: string;
  reason: string;
  stage: string;
  state: string | null;
  multiple: number;
  scheduled: string | null;
  link: string;
  permalink: string | null;
  final_caption: string;
  route: string;
  error: string | null;
};
type Done = {
  id: string;
  handle: string;
  link: string;
  credited: number;
  route: string;
  posted_at: string;
  permalink: string | null;
};
type Data = {
  chosen: string | null;
  search_problem: string;
  enabled: boolean;
  weekly: number;
  connected: boolean;
  posting: boolean;
  one: { looking: boolean; message: string };
  sources: Source[];
  items: Item[];
  history: Done[];
  cost: number;
};
const groups = ['Add credit', 'Waiting to post', 'Left out'];
function group(item: Item) {
  if (item.state === 'posted') return 'Add credit';
  return item.stage === 'skipped' ? 'Left out' : 'Waiting to post';
}

function SearchResult({ source: s }: { source: Source }) {
  const reasons = Object.entries(s.left_out);
  const total = reasons.reduce((sum, [, count]) => sum + count, 0);
  return (
    <div className="space-y-1 break-words">
      <p className="font-semibold">
        {s.search_status === 'searching'
          ? 'Searching…'
          : s.search_status === 'failed'
            ? 'Search failed'
            : s.search_status === 'done'
              ? 'Search done'
              : 'No search yet'}
        {s.searched_at && ' · ' + formatWhen(s.searched_at)}
      </p>
      {s.search_status === 'done' && !s.checked && (
        <p>Instagram returned no posts for this page.</p>
      )}
      {(s.checked > 0 || s.search_status === 'done') && (
        <>
          <p>
            {s.checked} checked · {s.standouts} standouts · {s.ready} ready
          </p>
          {!!total && (
            <details key={s.searched_at} open>
              <summary className="cursor-pointer font-medium">{total} left out</summary>
              <ul className="space-y-1 text-fg-muted">
                {reasons.map(([reason, count]) => (
                  <li key={reason}>
                    {count} · {reason}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </div>
  );
}

function Board({ page }: { page: string }) {
  const path = '/reposts/' + page;
  const { data, error, reload } = useFactory<Data>(path, 15000);
  const [name, setName] = useState('');
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [ticked, setTicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ at: string; text: string } | null>(null);
  const notify = useToast();
  if (!data) return error ? <Notice tone="danger">{error}</Notice> : <Skeleton className="h-48" />;
  const ask = data.sources.filter((s) => s.state === 'ask');
  const selected = ask.filter((s) => ticked.includes(s.handle)).map((s) => s.handle);
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      notify('Copied', 'success');
    } catch {
      window.prompt('Copy these names', text);
    }
  }
  async function change(action: string, values: Record<string, unknown> = {}) {
    setBusy(true);
    setProblem(null);
    try {
      await sendJson(path, 'POST', { action, ...values });
      if (action === 'add') setName('');
      if (action === 'confirm') {
        setTicked([]);
        setNotes({});
        notify('Permission saved', 'success');
      }
      if (values.handle) setTicked((old) => old.filter((n) => n !== values.handle));
      if (action === 'now') notify('On its way. It takes a few minutes', 'success');
      if (action === 'suggest') notify('Pages added to your list', 'success');
      reload();
    } catch (err) {
      const text = (err as Error).message;
      // A press that didn't post says why beside the button, and the reason stays there.
      if (action === 'now' || action === 'one') setProblem({ at: String(values.item ?? ''), text });
      else notify(text, 'danger');
    } finally {
      setBusy(false);
    }
  }
  function confirm() {
    if (
      window.confirm(
        'Do you have ongoing permission to repost from these pages?\n\n' +
          selected.map((h) => '@' + h).join('\n'),
      )
    ) {
      void change('confirm', {
        notes: Object.fromEntries(selected.map((h) => [h, notes[h] ?? ''])),
      });
    }
  }
  const sending = data.items.some((i) => ['retry', 'fetching', 'sending'].includes(i.state ?? ''));
  return (
    <fieldset disabled={busy} className="min-w-0 space-y-4 text-sm disabled:opacity-75">
      {error && <Notice tone="danger">{error}</Notice>}
      <ConnectReading place="reposts" onChange={reload} />
      <Card>
        <div>
          <Button
            variant="accent"
            disabled={data.one.looking || sending}
            onClick={() => {
              if (window.confirm('Repost one reel on this page now? The app picks the best one.'))
                void change('one');
            }}
          >
            {data.one.looking ? 'Looking for one…' : sending ? 'On its way…' : 'Repost one now'}
          </Button>
        </div>
        <p className="mt-2 text-fg-muted">
          Picks the best reel from your confirmed pages that you haven’t reposted yet. Works with
          automatic reposts off, and at any time.
        </p>
        {problem?.at === '' && <Notice tone="danger">Not reposted. {problem.text}</Notice>}
        {data.one.message && <p className="mt-2">{data.one.message}</p>}
      </Card>
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex min-h-11 items-center gap-3 font-semibold">
            <input
              type="checkbox"
              role="switch"
              className="size-5 accent-accent"
              checked={data.enabled}
              onChange={(e) =>
                change('settings', { enabled: e.target.checked, weekly: data.weekly })
              }
            />
            Automatic reposts {data.enabled ? 'on' : 'off'}
          </label>
          <label className="flex items-center gap-2">
            Posts per week
            <select
              className={inputClass + ' max-w-20'}
              value={data.weekly}
              onChange={(e) =>
                change('settings', { enabled: data.enabled, weekly: Number(e.target.value) })
              }
            >
              {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        <p className="mt-2 text-fg-muted">
          Automatic reposts controls posting only. Confirmed pages are searched daily, even when
          it’s off. Searching alone never schedules a post. With automatic reposts off, the app uses
          free built-in captions. AI cost so far £{data.cost.toFixed(4)}.
        </p>
        {!data.posting && (
          <Link href={'/pages/' + page} className="mt-2 block underline">
            Connect Instagram and turn on scheduled posting in Today.
          </Link>
        )}
      </Card>
      {groups.map((title) => {
        const items = data.items.filter((i) => group(i) === title);
        if (!items.length) return null;
        const list = items.map((i) => (
          <div key={i.id} className="space-y-2 border-t border-line py-3">
            <div className="flex flex-wrap items-center gap-2">
              <strong className="break-all">@{i.handle}</strong>
              <span className="text-fg-muted">
                {Number(i.multiple.toFixed(1))}x this page’s normal
              </span>
              <a
                className="underline"
                target="_blank"
                rel="noreferrer"
                href={i.permalink || i.link}
              >
                {i.permalink ? 'Open live post' : 'See original'}
              </a>
            </div>
            {data.chosen === i.id && <strong className="text-signal">Chosen next</strong>}
            {i.stage === 'ready' && (
              <p>{i.route === 'public' ? 'Public post via yt-dlp' : 'Instagram API'}</p>
            )}
            {i.reason && <p>{i.reason}</p>}
            {problem?.at === i.id && <Notice tone="danger">Not posted. {problem.text}</Notice>}
            {i.error && <Notice tone="danger">{i.error}</Notice>}
            {i.final_caption && !i.permalink && (
              <p className="whitespace-pre-wrap break-words text-fg-muted">{i.final_caption}</p>
            )}
            {['retry', 'fetching', 'sending'].includes(i.state ?? '') && <p>On its way</p>}
            {i.state === 'queued' && i.scheduled && <p>Scheduled for {formatWhen(i.scheduled)}</p>}
            {i.state === 'posted' ? (
              <div className="flex flex-wrap gap-2">
                <Button onClick={() => copy('@' + i.handle)}>Copy</Button>
                <Button variant="accent" onClick={() => change('credit', { item: i.id })}>
                  Credit added
                </Button>
              </div>
            ) : null}
            <div className="flex flex-wrap gap-2">
              {i.state === 'check' && (
                <Button onClick={() => change('live', { item: i.id })}>It’s on my page</Button>
              )}
              {(i.state === 'failed' || i.state === 'check') && (
                <Button onClick={() => change('retry', { item: i.id })}>
                  {i.state === 'check' ? 'It’s not there, try again' : 'Try again'}
                </Button>
              )}
              {i.stage === 'ready' && (i.state ?? 'queued') === 'queued' && (
                <Button
                  onClick={() => {
                    if (window.confirm('Post this on your page now?'))
                      void change('now', { item: i.id });
                  }}
                >
                  Post this one now
                </Button>
              )}
              {i.stage !== 'skipped' && !['posted', 'sending', 'check'].includes(i.state ?? '') && (
                <Button variant="ghost" onClick={() => change('skip', { item: i.id })}>
                  Don’t post
                </Button>
              )}
            </div>
          </div>
        ));
        return (
          <Card key={title}>
            {title === 'Left out' ? (
              <details open key={data.sources.map((s) => s.searched_at).join()}>
                <summary className="cursor-pointer text-fg-muted">
                  {title} ({items.length})
                </summary>
                {list}
              </details>
            ) : (
              <>
                <CardTitle hint={String(items.length)}>{title}</CardTitle>
                {list}
              </>
            )}
          </Card>
        );
      })}
      <Card>
        <CardTitle hint={String(data.history.length)}>Reposted on this page</CardTitle>
        {!data.history.length && <p className="text-fg-muted">Nothing reposted yet.</p>}
        <ul>
          {data.history.map((d) => (
            <li key={d.id} className="space-y-1 border-t border-line py-3">
              <div className="flex flex-wrap items-center justify-between gap-x-3">
                <strong className="break-all">@{d.handle}</strong>
                <span>{d.route === 'public' ? 'Public post via yt-dlp' : 'Instagram API'}</span>
                <span className="text-fg-muted">{formatWhen(d.posted_at)}</span>
              </div>
              <div className="flex flex-wrap items-center gap-x-4">
                {d.permalink && (
                  <a
                    className="flex min-h-11 items-center underline"
                    target="_blank"
                    rel="noreferrer"
                    href={d.permalink}
                  >
                    Your post
                  </a>
                )}
                <a
                  className="flex min-h-11 items-center underline"
                  target="_blank"
                  rel="noreferrer"
                  href={d.link}
                >
                  Original
                </a>
                <span className={d.credited ? 'text-signal' : 'text-fg-muted'}>
                  {d.credited ? 'Credit added' : 'Credit not added yet'}
                </span>
              </div>
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <CardTitle>Ask these next</CardTitle>
        <p className="mb-4 text-fg-muted">
          Contact the owners yourself. Tick only the pages that gave you ongoing permission. Content
          Lab never sends messages.
        </p>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void change('add', { handle: name });
          }}
        >
          <input
            className={inputClass + ' min-w-0'}
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="Instagram page"
            placeholder="@name"
          />
          <Button type="submit" className="shrink-0" disabled={!name.trim()}>
            Add
          </Button>
        </form>
        <div className="my-3 flex flex-wrap gap-2">
          <Button onClick={() => change('suggest')}>Suggest pages</Button>
          <Button
            disabled={!ask.length}
            onClick={() => copy(ask.map((s) => '@' + s.handle).join('\n'))}
          >
            Copy all
          </Button>
          <Button
            disabled={!ask.length}
            onClick={() =>
              setTicked(selected.length === ask.length ? [] : ask.map((s) => s.handle))
            }
          >
            {ask.length > 0 && selected.length === ask.length ? 'Untick all' : 'Tick all'}
          </Button>
        </div>
        {['ask', 'confirmed', 'blocked'].map((state) => {
          const rows = data.sources.filter((s) => s.state === state);
          if (!rows.length) return null;
          return (
            <div key={state} className="mt-4">
              {state !== 'ask' && (
                <CardTitle>{state === 'blocked' ? 'Blocked' : 'Permission saved'}</CardTitle>
              )}
              {rows.map((s) => {
                const h = s.handle;
                return (
                  <div className="space-y-2 border-t border-line py-3" key={h}>
                    <div className="flex flex-wrap items-center gap-3">
                      {state === 'ask' && (
                        <input
                          aria-label={'Permission from @' + h}
                          type="checkbox"
                          className="size-5 accent-accent"
                          checked={selected.includes(h)}
                          onChange={(e) =>
                            setTicked(
                              e.target.checked ? [...selected, h] : selected.filter((n) => n !== h),
                            )
                          }
                        />
                      )}
                      <a
                        target="_blank"
                        rel="noreferrer"
                        className="break-all font-semibold underline"
                        href={'https://www.instagram.com/' + h + '/'}
                      >
                        @{h}
                      </a>
                      {s.confirmed && <span>{formatWhen(s.confirmed)}</span>}
                    </div>
                    <p className="break-words text-fg-muted">{s.note || s.reason}</p>
                    {s.confirmed && (
                      <>
                        <SearchResult source={s} />
                        {data.search_problem && data.search_problem !== s.error && (
                          <p>{data.search_problem}</p>
                        )}
                        <label className="flex min-h-11 items-center gap-3">
                          <input
                            type="checkbox"
                            role="switch"
                            className="size-5 shrink-0 accent-accent"
                            checked={!!s.add_credit}
                            onChange={(e) =>
                              change('add_credit', { handle: h, enabled: e.target.checked })
                            }
                          />
                          Add credit to the caption
                        </label>
                        <Button
                          disabled={!!data.search_problem || s.search_status === 'searching'}
                          onClick={() => change('search', { handle: h })}
                        >
                          Search again
                        </Button>
                      </>
                    )}
                    {s.error && <Notice tone="danger">{s.error}</Notice>}
                    {state === 'ask' && (
                      <input
                        maxLength={500}
                        aria-label={'Note for @' + h}
                        className={inputClass}
                        placeholder="Optional note"
                        value={notes[h] ?? ''}
                        onChange={(e) => setNotes({ ...notes, [h]: e.target.value })}
                      />
                    )}
                    <div className="flex flex-wrap gap-2">
                      {s.confirmed && (
                        <Button onClick={() => change('revoke', { handle: h })}>
                          Remove permission
                        </Button>
                      )}
                      <Button variant="ghost" onClick={() => change('remove', { handle: h })}>
                        {state === 'blocked' ? 'Unblock' : 'Remove'}
                      </Button>
                      {state !== 'blocked' && (
                        <Button variant="ghost" onClick={() => change('block', { handle: h })}>
                          Block
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
              {state === 'ask' && (
                <Button
                  className="h-auto min-h-11 w-full whitespace-normal py-3"
                  variant="accent"
                  disabled={!selected.length}
                  onClick={confirm}
                >
                  I have permission from the ticked pages
                </Button>
              )}
            </div>
          );
        })}
      </Card>
    </fieldset>
  );
}

function Reposts() {
  const { data, error } = useFactory<{
    pages: { id: string; handle: string; test_page: boolean }[];
  }>('/pages');
  const query = useSearchParams();
  const [selected, setSelected] = useState(query.get('page'));
  const pages = data?.pages.filter((p) => !p.test_page) ?? [];
  const page = pages.find((p) => p.id === selected) ?? pages[0];
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Reposts"
        subtitle="Find standout videos from pages you have permission to share."
        actions={
          page && (
            <select
              className={inputClass}
              value={page.id}
              onChange={(e) => setSelected(e.target.value)}
              aria-label="Your page"
            >
              {pages.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.handle}
                </option>
              ))}
            </select>
          )
        }
      />
      {error ? (
        <Notice tone="danger">{error}</Notice>
      ) : page ? (
        <Board key={page.id} page={page.id} />
      ) : data ? (
        <Link href="/pages">Add a page first</Link>
      ) : (
        <Skeleton className="h-48" />
      )}
    </div>
  );
}
export default function Page() {
  return (
    <Suspense>
      <Reposts />
    </Suspense>
  );
}
