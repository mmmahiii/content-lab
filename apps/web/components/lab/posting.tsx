'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { ConnectInstagram } from '@/components/lab/connect-instagram';
import { Card, CardTitle, inputClass, Notice } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { sendJson, useFactory, type ReelSummary } from '@/lib/factory';

type Job = {
  reel_id: string;
  page_id: string;
  state: string;
  kind: string;
  scheduled: string;
  retry_at: string | null;
  caption: string;
  error: string | null;
  permalink: string | null;
};
type Base = { stopped: boolean; timezone: string };
type Schedule = { mode: string; slots: Record<string, string> };
const modes = { off: 'Off', approve: 'Post the reels I approve', auto: 'Post without asking me' };
const labels: Record<string, string> = {
  queued: 'Queued',
  fetching: 'Sending video',
  sending: 'Posting',
  tested: 'Instagram accepted the video. Nothing was posted.',
  check: 'Check this one',
  failed: 'Stopped',
  retry: 'Trying again',
  posted: 'Posted',
};

function Status({ job, zone }: { job: Job; zone: string }) {
  const approval = job.error?.match(/https:\/\/login\.tailscale\.com\/\S+/)?.[0];
  return (
    <div role="status" className="min-w-0 text-sm">
      {job.kind === 'test' && job.state !== 'tested' ? 'Test · ' : ''}
      {labels[job.state]}
      {['queued', 'retry'].includes(job.state) && (
        <>
          {' '}
          ·{' '}
          {new Date(job.retry_at || job.scheduled).toLocaleString('en-GB', {
            timeZone: zone,
            dateStyle: 'medium',
            timeStyle: 'short',
          })}{' '}
          ({zone})
        </>
      )}
      {job.error && (
        <p className="text-fg-muted">
          {approval ? (
            <a className="underline" href={approval} target="_blank" rel="noreferrer">
              Allow video sharing in Tailscale
            </a>
          ) : (
            job.error
          )}
        </p>
      )}
      {job.permalink && (
        <a className="underline" href={job.permalink}>
          {' '}
          View on Instagram
        </a>
      )}
    </div>
  );
}

export function StopPosting() {
  const { data, reload } = useFactory<Base>('/posting', 5000);
  const notify = useToast();
  if (!data) return null;
  return (
    <label className="flex items-center gap-2 text-sm font-semibold">
      <input
        type="checkbox"
        checked={data.stopped}
        onChange={async (e) => {
          try {
            await sendJson('/posting/stop', 'PUT', { stopped: e.target.checked });
            reload();
          } catch (err) {
            notify((err as Error).message, 'danger');
          }
        }}
      />{' '}
      Stop all posting
    </label>
  );
}

export function PostingToday({ page }: { page: string }) {
  const { data, reload, error } = useFactory<Base & Schedule & { can_post: boolean; queue: Job[] }>(
    `/posting?page=${page}`,
    5000,
  );
  const [draft, setDraft] = useState<Schedule | null>(null);
  const [connecting, setConnecting] = useState(false);
  const notify = useToast();
  if (!data) return error ? <Notice tone="danger">{error}</Notice> : null;
  const { mode, slots } = draft ?? data;
  async function save() {
    const confirmed = mode === 'auto' && data?.mode !== 'auto';
    if (
      confirmed &&
      !window.confirm(
        'Post new reels on this page without asking you? Only reels that pass every check will go live.',
      )
    )
      return;
    try {
      await sendJson('/posting/pages/' + page, 'PUT', { mode, slots, confirmed });
      setDraft(null);
      reload();
      notify('Posting settings saved', 'success');
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  }
  return (
    <Card>
      <CardTitle>Instagram</CardTitle>
      <div className="space-y-3 text-sm">
        {connecting && (
          <ConnectInstagram
            page={page}
            onClose={() => {
              setConnecting(false);
              reload();
            }}
          />
        )}
        <StopPosting />
        {!data.can_post && (
          <Button size="sm" variant="accent" onClick={() => setConnecting(true)}>
            Connect Instagram
          </Button>
        )}
        <select
          aria-label="Posting mode"
          className={inputClass}
          value={mode}
          onChange={(e) => setDraft({ mode: e.target.value, slots })}
        >
          {Object.entries(modes).map(([key, name]) => (
            <option key={key} value={key} disabled={!data.can_post && key !== 'off'}>
              {name}
            </option>
          ))}
        </select>
        <details>
          <summary className="cursor-pointer">Posting times · {data.timezone}</summary>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((day, i) => (
              <div className="flex items-center gap-3" key={day}>
                <label className="flex w-20 items-center gap-2">
                  <input
                    type="checkbox"
                    checked={i in slots}
                    onChange={(e) => {
                      const next = { ...slots };
                      if (e.target.checked) next[i] = '18:00';
                      else delete next[i];
                      setDraft({ mode, slots: next });
                    }}
                  />
                  {day}
                </label>
                {i in slots && (
                  <input
                    type="time"
                    aria-label={day + ' time'}
                    className={inputClass}
                    value={slots[i]}
                    onChange={(e) => setDraft({ mode, slots: { ...slots, [i]: e.target.value } })}
                  />
                )}
              </div>
            ))}
          </div>
        </details>
        {draft && (
          <Button size="sm" onClick={save}>
            Save posting settings
          </Button>
        )}
        <b>Queue</b>
        {data.queue.length === 0 && <p className="text-fg-muted">No reels waiting.</p>}
        {data.queue.map((j) => (
          <div className="flex flex-wrap gap-2" key={j.reel_id}>
            <Link className="underline" href={'/reels/' + j.reel_id}>
              {j.reel_id}
            </Link>
            <Status job={j} zone={data.timezone} />
          </div>
        ))}
      </div>
    </Card>
  );
}

export function ReelPosting({ reel, reload }: { reel: ReelSummary; reload: () => void }) {
  const {
    data,
    reload: refresh,
    error,
  } = useFactory<
    Base & { pages: { id: string; handle: string }[]; caption: string; job: Job | null }
  >(`/posting?rid=${reel.id}`, 4000);
  const [selected, setSelected] = useState('');
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const notify = useToast();
  const job = data?.job;
  useEffect(() => {
    if (job?.state === 'posted' && reel.status !== 'posted') reload();
  }, [job?.state, reel.status, reload]);
  if (!data) return error ? <Notice tone="danger">{error}</Notice> : null;
  const page = selected || data.pages.find((p) => p.id === reel.page_id)?.id || '';
  const caption = draft ?? job?.caption ?? data.caption;
  const waiting = job && ['queued', 'retry'].includes(job.state);
  const locked = job && ['sending', 'fetching', 'posted', 'check'].includes(job.state);
  async function act(kind: string) {
    const replace = kind === 'test' && !!waiting;
    if (replace && !window.confirm('Remove this reel from the queue and test it without posting?'))
      return;
    const move = !['remove', 'notposted'].includes(kind) && page !== reel.page_id;
    const name = data?.pages.find((p) => p.id === page)?.handle;
    if (
      (move || kind === 'now') &&
      !window.confirm(
        move
          ? `Move this reel to ${name}${kind === 'now' ? ' and post now' : ''}?`
          : `Post to ${name} now?`,
      )
    )
      return;
    setBusy(true);
    try {
      await sendJson('/posting/reels/' + reel.id, 'POST', { kind, page, move, caption, replace });
      refresh();
      reload();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <CardTitle>Instagram</CardTitle>
      <div className="space-y-3 text-sm">
        {data.stopped && <p>Posting is stopped in Settings.</p>}
        {job && <Status job={job} zone={data.timezone} />}
        {job?.state === 'check' && (
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => {
              if (window.confirm('Have you looked on Instagram, and the reel is not there?'))
                void act('notposted');
            }}
          >
            It’s not on Instagram
          </Button>
        )}
        {!locked && (
          <>
            {data.pages.length === 0 ? (
              <Link className="block underline" href="/settings">
                Connect a page in Settings
              </Link>
            ) : (
              <>
                <select
                  aria-label="Instagram page"
                  className={inputClass}
                  disabled={!!waiting}
                  value={page}
                  onChange={(e) => setSelected(e.target.value)}
                >
                  <option value="">Choose a page</option>
                  {data.pages.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.handle}
                    </option>
                  ))}
                </select>
                <textarea
                  className={inputClass}
                  aria-label="Instagram caption"
                  rows={5}
                  value={caption}
                  onChange={(e) => setDraft(e.target.value)}
                />
                <p className="text-xs text-fg-muted">
                  {Array.from(caption).length} / 2,200 · Up to five hashtags
                </p>
                <div className="flex flex-wrap gap-2">
                  {waiting ? (
                    <Button size="sm" disabled={busy} onClick={() => act('edit')}>
                      Save caption
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="glass"
                      disabled={busy || !page}
                      onClick={() => act('slot')}
                    >
                      Add to queue
                    </Button>
                  )}
                  {(!waiting || job.kind === 'slot' || job.kind === 'auto') && (
                    <>
                      <Button
                        size="sm"
                        variant="accent"
                        disabled={busy || !page || data.stopped}
                        onClick={() => act('now')}
                      >
                        Post now
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={busy || !page || data.stopped}
                        onClick={() => act('test')}
                      >
                        Test without posting
                      </Button>
                    </>
                  )}
                </div>
              </>
            )}
            {waiting && (
              <Button size="sm" variant="ghost" disabled={busy} onClick={() => act('remove')}>
                Remove
              </Button>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
