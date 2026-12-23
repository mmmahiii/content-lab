'use client';

import { Check, ImagePlus, Plus, Sparkles, Trash2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, CardTitle, Field, Notice, Pill, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import {
  FACTORY_BASE,
  factoryFetch,
  sendJson,
  timeAgo,
  type PageDNA,
  type PageDetail,
  type Persona,
} from '@/lib/factory';

const EMPTY: PageDNA = {
  niche: '',
  niche_tags: [],
  audience: '',
  language: 'English (UK)',
  voice: '',
  personas: [],
  visual_style: '',
  sound_style: '',
  posting_rhythm: '',
  caption_style: '',
  hashtags: [],
  off_limits: [],
  past_winners: '',
  suggested_reel_type: '',
  open_questions: [],
};

const TEXT_FIELDS: { key: keyof PageDNA; label: string; long?: boolean }[] = [
  { key: 'niche', label: 'What the page is about' },
  { key: 'audience', label: 'Audience', long: true },
  { key: 'voice', label: 'Voice (how the page talks)', long: true },
  { key: 'visual_style', label: 'Visual style', long: true },
  { key: 'sound_style', label: 'Sound style' },
  { key: 'posting_rhythm', label: 'Posting rhythm' },
  { key: 'caption_style', label: 'Caption style' },
  { key: 'language', label: 'Language' },
  { key: 'past_winners', label: 'What the best posts have in common', long: true },
  { key: 'suggested_reel_type', label: 'First reel type to test', long: true },
];

const LIST_FIELDS: {
  key: 'niche_tags' | 'hashtags' | 'off_limits';
  label: string;
  hint: string;
}[] = [
  { key: 'niche_tags', label: 'Niche tags', hint: 'Comma separated. Used to find matching parts.' },
  {
    key: 'hashtags',
    label: 'Usual hashtags',
    hint: 'Up to 5 (Instagram’s limit), separated by spaces.',
  },
  {
    key: 'off_limits',
    label: 'Never mention',
    hint: 'Words or topics. Any reel that uses one is blocked.',
  },
];

const PERSONA_FIELDS: { key: keyof Persona; label: string }[] = [
  { key: 'archetype', label: 'Archetype' },
  { key: 'age_band', label: 'Age band' },
  { key: 'look', label: 'Look (build, face, hair, framing)' },
  { key: 'fashion_signature', label: 'Fashion signature' },
  { key: 'tone', label: 'Tone' },
  { key: 'role_on_page', label: 'Role on the page' },
];

const splitList = (text: string) =>
  text
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);

function Sources({ page, onChange }: { page: PageDetail; onChange: () => void }) {
  const notify = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [captions, setCaptions] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    try {
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.set('kind', 'screenshot');
        form.set('file', file);
        await factoryFetch(`/pages/${page.id}/sources`, { method: 'POST', body: form });
      }
      notify(`${files.length} screenshot${files.length > 1 ? 's' : ''} added`, 'success');
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };
  const addText = async (kind: 'captions' | 'note', text: string, clear: () => void) => {
    const form = new FormData();
    form.set('kind', kind);
    form.set('text', text);
    try {
      const r = await factoryFetch<{ added: number }>(`/pages/${page.id}/sources`, {
        method: 'POST',
        body: form,
      });
      notify(
        kind === 'note' ? 'Note added' : `${r.added} caption${r.added === 1 ? '' : 's'} added`,
        'success',
      );
      clear();
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const remove = async (sid: number) => {
    await factoryFetch(`/pages/${page.id}/sources/${sid}`, { method: 'DELETE' });
    onChange();
  };

  const shots = page.sources.filter((s) => s.kind === 'screenshot');
  const texts = page.sources.filter((s) => s.kind !== 'screenshot');

  return (
    <Card>
      <CardTitle hint={`${page.sources.length} shared`}>What the factory reads</CardTitle>
      <p className="mb-4 text-sm text-fg-muted">
        Share screenshots of the page grid, your best posts and their insights, and paste some
        captions. The more it sees, the better the Page DNA.
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            multiple
            className="hidden"
            onChange={(e) => upload(e.target.files)}
          />
          <Button
            variant="glass"
            size="sm"
            onClick={() => fileRef.current?.click()}
            disabled={busy}
          >
            <ImagePlus className="h-4 w-4" /> {busy ? 'Adding…' : 'Add screenshots'}
          </Button>
          {shots.length ? (
            <div className="grid grid-cols-4 gap-2">
              {shots.map((s) => (
                <div
                  key={s.id}
                  className="group relative overflow-hidden rounded-xl border border-line"
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`${FACTORY_BASE}/pages/${page.id}/sources/${s.id}/file`}
                    alt="Screenshot"
                    className="aspect-[9/16] w-full object-cover"
                  />
                  <button
                    type="button"
                    aria-label="Remove screenshot"
                    onClick={() => remove(s.id)}
                    className="absolute right-1 top-1 rounded-full bg-ink/80 p-1.5 max-md:opacity-100 md:opacity-0 group-hover:opacity-100 focus:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : null}
        </div>
        <div className="space-y-3">
          <Field label="Paste captions" hint="Separate posts with a blank line or ---">
            <textarea
              rows={4}
              className={inputClass}
              value={captions}
              onChange={(e) => setCaptions(e.target.value)}
            />
          </Field>
          <Button
            variant="glass"
            size="sm"
            disabled={!captions.trim()}
            onClick={() => addText('captions', captions, () => setCaptions(''))}
          >
            <Plus className="h-4 w-4" /> Add captions
          </Button>
          <Field
            label="Anything else it should know"
            hint="e.g. who follows the page, what never to post"
          >
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <Button
            variant="glass"
            size="sm"
            disabled={!note.trim()}
            onClick={() => addText('note', note, () => setNote(''))}
          >
            <Plus className="h-4 w-4" /> Add note
          </Button>
        </div>
      </div>
      {texts.length ? (
        <ul className="mt-4 max-h-56 space-y-1.5 overflow-y-auto text-sm">
          {texts.map((s) => (
            <li
              key={s.id}
              className="flex items-start justify-between gap-3 rounded-xl bg-white/5 px-3 py-2"
            >
              <span className="min-w-0">
                <Pill>{s.kind}</Pill> <span className="text-fg-muted">{s.text}</span>
              </span>
              <button
                type="button"
                aria-label="Remove"
                onClick={() => remove(s.id)}
                className="shrink-0 text-fg-subtle hover:text-fg"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

export function DnaTab({ page, onChange }: { page: PageDetail; onChange: () => void }) {
  const notify = useToast();
  const [dna, setDna] = useState<PageDNA>({ ...EMPTY, ...page.dna });
  const [lists, setLists] = useState<Record<string, string>>({});
  const [reading, setReading] = useState(false);

  useEffect(() => {
    setDna({ ...EMPTY, ...page.dna });
    setLists({
      niche_tags: (page.dna.niche_tags ?? []).join(', '),
      hashtags: (page.dna.hashtags ?? []).join(' '),
      off_limits: (page.dna.off_limits ?? []).join(', '),
    });
  }, [page.dna]);

  const current = (): PageDNA => ({
    ...dna,
    niche_tags: splitList(lists.niche_tags ?? ''),
    hashtags: (lists.hashtags ?? '').split(/[\s,]+/).filter(Boolean),
    off_limits: splitList(lists.off_limits ?? ''),
  });
  const saved = JSON.stringify({ ...EMPTY, ...page.dna });
  const dirty = page.dna_status !== 'none' && JSON.stringify(current()) !== saved;

  const read = async () => {
    setReading(true);
    try {
      const r = await sendJson<{ source: string }>(`/pages/${page.id}/dna/extract`, 'POST', {});
      notify(
        r.source === 'claude'
          ? 'Page DNA drafted. Check it and approve.'
          : 'Rough draft made from the captions. Fill in the rest.',
        'success',
      );
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setReading(false);
    }
  };
  const save = async () => {
    try {
      await sendJson(`/pages/${page.id}/dna`, 'PUT', current());
      notify('Saved. Approve it when it looks right.', 'success');
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const approve = async () => {
    try {
      if (dirty) await sendJson(`/pages/${page.id}/dna`, 'PUT', current());
      await sendJson(`/pages/${page.id}/dna/approve`, 'POST', {});
      notify('Page DNA approved', 'success');
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  const setPersona = (i: number, patch: Partial<Persona>) =>
    setDna((d) => ({
      ...d,
      personas: d.personas.map((p, j) => (j === i ? { ...p, ...patch } : p)),
    }));

  return (
    <div className="space-y-4">
      <Sources page={page} onChange={onChange} />
      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold">Page DNA</h2>
            <p className="text-sm text-fg-muted">
              {page.dna_status === 'none'
                ? 'Not written yet.'
                : page.dna_status === 'approved'
                  ? 'Approved. Every reel for this page follows it. Editing it sends it back for approval.'
                  : `Draft${page.dna._source === 'claude' ? ' by Claude' : ''}, from ${page.dna._from ?? 0} things you shared. Check it, fix anything wrong, then approve.`}
            </p>
          </div>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="glass"
              onClick={read}
              disabled={reading || !page.sources.length}
            >
              <Sparkles className="h-4 w-4" />{' '}
              {reading ? 'Reading…' : page.dna_status === 'none' ? 'Read the page' : 'Read again'}
            </Button>
            {page.dna_status !== 'none' ? (
              <>
                <Button size="sm" variant="ghost" onClick={save} disabled={!dirty}>
                  Save
                </Button>
                <Button
                  size="sm"
                  variant="accent"
                  onClick={approve}
                  disabled={page.dna_status === 'approved' && !dirty}
                >
                  <Check className="h-4 w-4" /> Approve
                </Button>
              </>
            ) : null}
          </div>
        </div>
        {page.dna_status === 'none' ? (
          <Notice>Share a few screenshots or captions above, then press “Read the page”.</Notice>
        ) : (
          <div className="space-y-5">
            {dna.open_questions.length ? (
              <Notice tone="accent">
                <div className="mb-1 font-semibold">Questions the posts didn&apos;t answer</div>
                <ul className="list-disc space-y-0.5 pl-5">
                  {dna.open_questions.map((q) => (
                    <li key={q}>{q}</li>
                  ))}
                </ul>
              </Notice>
            ) : null}
            <div className="grid gap-4 md:grid-cols-2">
              {TEXT_FIELDS.map((f) => (
                <Field key={f.key} label={f.label}>
                  {f.long ? (
                    <textarea
                      rows={2}
                      className={inputClass}
                      value={String(dna[f.key] ?? '')}
                      onChange={(e) => setDna((d) => ({ ...d, [f.key]: e.target.value }))}
                    />
                  ) : (
                    <input
                      className={inputClass}
                      value={String(dna[f.key] ?? '')}
                      onChange={(e) => setDna((d) => ({ ...d, [f.key]: e.target.value }))}
                    />
                  )}
                </Field>
              ))}
              {LIST_FIELDS.map((f) => (
                <Field key={f.key} label={f.label} hint={f.hint}>
                  <input
                    className={inputClass}
                    value={lists[f.key] ?? ''}
                    onChange={(e) => setLists((l) => ({ ...l, [f.key]: e.target.value }))}
                  />
                </Field>
              ))}
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-semibold uppercase tracking-wider text-fg-subtle">
                  Recurring couple
                </h3>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    setDna((d) => ({
                      ...d,
                      personas: [
                        ...d.personas,
                        {
                          role: d.personas.some((p) => p.role === 'girlfriend')
                            ? 'boyfriend'
                            : 'girlfriend',
                          name: '',
                          archetype: '',
                          age_band: '',
                          look: '',
                          fashion_signature: '',
                          tone: '',
                          phrases: [],
                          role_on_page: '',
                        },
                      ],
                    }))
                  }
                >
                  <Plus className="h-4 w-4" /> Add person
                </Button>
              </div>
              <p className="mb-3 text-xs text-fg-subtle">
                Fictional people the page&apos;s reels are built around. The starter template
                expects a “girlfriend” and a “boyfriend”.
              </p>
              <div className="grid gap-3 md:grid-cols-2">
                {dna.personas.map((p, i) => (
                  <div key={i} className="space-y-2 rounded-2xl border border-line p-3">
                    <div className="grid grid-cols-2 gap-2">
                      <Field label="Name">
                        <input
                          className={inputClass}
                          value={p.name}
                          onChange={(e) => setPersona(i, { name: e.target.value })}
                        />
                      </Field>
                      <Field label="Role in reels">
                        <input
                          className={inputClass}
                          value={p.role}
                          onChange={(e) => setPersona(i, { role: e.target.value })}
                        />
                      </Field>
                    </div>
                    {PERSONA_FIELDS.map((f) => (
                      <Field key={f.key} label={f.label}>
                        <input
                          className={inputClass}
                          value={String(p[f.key] ?? '')}
                          onChange={(e) => setPersona(i, { [f.key]: e.target.value })}
                        />
                      </Field>
                    ))}
                    <button
                      type="button"
                      className={cn('text-xs text-fg-subtle hover:text-danger')}
                      onClick={() =>
                        setDna((d) => ({ ...d, personas: d.personas.filter((_, j) => j !== i) }))
                      }
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
        {page.events.length ? (
          <p className="mt-4 text-xs text-fg-subtle">Last change {timeAgo(page.events[0].at)}</p>
        ) : null}
      </Card>
    </div>
  );
}
