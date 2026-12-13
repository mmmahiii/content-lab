'use client';

import { Check, Heart, Loader2 } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';

import type { RenderJobView } from '../_lib/types';

interface PageLite {
  id: string;
  handle: string;
  status: 'active' | 'paused';
  dna_status: 'none' | 'draft' | 'approved';
}

type Saved = { reelId: string; handle: string };

/** Sends the finished MP4 and its caption into a pilot page's review queue. */
export function SaveToPilot({
  render,
  hook,
  caption,
}: {
  render: RenderJobView | null;
  hook: string;
  caption: string;
}) {
  const [pages, setPages] = useState<PageLite[] | null>(null);
  const [pageId, setPageId] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch('/api/factory/pages')
      .then((r) => (r.ok ? r.json() : { pages: [] }))
      .then((body: { pages: PageLite[] }) => {
        if (cancelled) return;
        const ready = body.pages.filter(
          (p) => p.dna_status === 'approved' && p.status === 'active',
        );
        setPages(ready);
        setPageId(ready[0]?.id ?? '');
      })
      .catch(() => !cancelled && setPages([]));
    return () => {
      cancelled = true;
    };
  }, []);

  // A new render (remix, change one thing) can be saved again.
  useEffect(() => {
    setSaved(null);
    setError(null);
  }, [render?.renderId]);

  if (pages === null || !pages.length) {
    return pages?.length === 0 ? (
      <p className="text-center text-[11px] text-fg-subtle">
        <Link href="/pages" className="underline-offset-2 hover:underline">
          Set up a pilot page
        </Link>{' '}
        to send reels from here into its queue.
      </p>
    ) : null;
  }
  const page = pages.find((p) => p.id === pageId) ?? pages[0];
  if (saved) {
    return (
      <Link
        href={`/reels/${saved.reelId}`}
        className="flex items-center justify-center gap-1.5 text-center text-xs font-semibold text-signal hover:underline"
      >
        <Check className="h-4 w-4" /> In {saved.handle}&apos;s queue as {saved.reelId}. Open it →
      </Link>
    );
  }
  const ready = render?.status === 'done' && Boolean(render.videoUrl);

  const save = async () => {
    if (!render?.videoUrl) return;
    setBusy(true);
    setError(null);
    try {
      const video = await fetch(render.videoUrl);
      if (!video.ok) throw new Error('Could not read the finished MP4');
      const form = new FormData();
      form.set('file', await video.blob(), 'quick-reel.mp4');
      form.set('hook', hook);
      form.set('caption', caption);
      form.set('page_id', page.id);
      form.set('export_id', render.renderId);
      const response = await fetch('/api/factory/reels/import', { method: 'POST', body: form });
      const body = (await response.json().catch(() => ({}))) as { id?: string; detail?: unknown };
      if (!response.ok || !body.id) {
        throw new Error(typeof body.detail === 'string' ? body.detail : 'Could not save it');
      }
      setSaved({ reelId: body.id, handle: page.handle });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-1">
      <div className="flex gap-2">
        {pages.length > 1 ? (
          <select
            aria-label="Page"
            value={page.id}
            onChange={(e) => setPageId(e.target.value)}
            className="rounded-full border border-line bg-ink-sunken px-3 text-sm"
          >
            {pages.map((p) => (
              <option key={p.id} value={p.id}>
                {p.handle}
              </option>
            ))}
          </select>
        ) : null}
        <Button className="flex-1" onClick={save} disabled={!ready || busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Heart className="h-4 w-4" />}
          {ready ? `Save to ${page.handle}'s queue` : 'Save to the pilot (after the MP4 is ready)'}
        </Button>
      </div>
      {error ? <p className="text-center text-xs text-danger">{error}</p> : null}
    </div>
  );
}
