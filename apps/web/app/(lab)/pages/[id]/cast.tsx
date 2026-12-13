'use client';

import { Check, ImagePlus, Sparkles, Users, X } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, Field, Notice, Pill, Skeleton, inputClass } from '@/components/lab/ui';
import { useToast } from '@/components/ui/toast';
import {
  FACTORY_BASE,
  factoryFetch,
  sendJson,
  useFactory,
  type Character,
  type CharacterProfile,
  type PageDetail,
} from '@/lib/factory';

const FIELDS: { key: keyof CharacterProfile; label: string }[] = [
  { key: 'archetype', label: 'Archetype' },
  { key: 'age_band', label: 'Age band' },
  { key: 'look', label: 'Look (build, face, hair, framing)' },
  { key: 'fashion_signature', label: 'Fashion signature' },
  { key: 'tone', label: 'Tone and mood' },
  { key: 'role_on_page', label: 'Role on the page' },
  { key: 'role_in_template', label: 'Role in reels (e.g. girlfriend)' },
];

const STATUS_TONE = { draft: 'draft', approved: 'approved', retired: 'retired' } as const;

function CharacterCard({ id, onChange }: { id: string; onChange: () => void }) {
  const notify = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const { data, reload } = useFactory<Character>(`/characters/${id}`);
  const [name, setName] = useState('');
  const [profile, setProfile] = useState<CharacterProfile | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (data) {
      setName(data.name);
      setProfile(data.profile);
    }
  }, [data]);

  if (!data || !profile) return <Skeleton className="h-96" />;
  const dirty = name !== data.name || JSON.stringify(profile) !== JSON.stringify(data.profile);
  const refresh = () => {
    reload();
    onChange();
  };

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try {
      await fn();
      notify(ok, 'success');
      refresh();
    } catch (err) {
      notify((err as Error).message, 'danger');
    } finally {
      setBusy(false);
    }
  };
  const upload = (files: FileList | null) => {
    if (!files?.length) return;
    void run(async () => {
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.set('file', file);
        await factoryFetch(`/characters/${id}/references`, { method: 'POST', body: form });
      }
      if (fileRef.current) fileRef.current.value = '';
    }, 'Reference added');
  };

  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs text-fg-subtle">{data.id}</span>
          <Pill tone={STATUS_TONE[data.status]}>
            {data.status === 'draft'
              ? 'Needs approval'
              : data.status === 'approved'
                ? 'Approved'
                : 'Retired'}
          </Pill>
        </div>
        <div className="flex gap-1.5">
          {data.status !== 'approved' ? (
            <Button
              size="sm"
              variant="accent"
              disabled={busy || !data.reference_asset_ids.length}
              onClick={() =>
                run(
                  () =>
                    sendJson(`/characters/${id}`, 'PATCH', { name, profile, status: 'approved' }),
                  `${name} approved`,
                )
              }
            >
              <Check className="h-4 w-4" /> Approve
            </Button>
          ) : (
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() =>
                run(
                  () => sendJson(`/characters/${id}`, 'PATCH', { status: 'retired' }),
                  `${name} retired`,
                )
              }
            >
              <X className="h-4 w-4" /> Retire
            </Button>
          )}
        </div>
      </div>
      <div className="mb-3">
        <div className="mb-1.5 text-xs font-semibold text-fg-muted">Look reference</div>
        <div className="flex flex-wrap gap-2">
          {data.references?.map((a) => (
            <Link
              key={a.id}
              href={`/assets/${a.id}`}
              className="relative block w-24 overflow-hidden rounded-xl border border-line"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={`${FACTORY_BASE}/assets/${a.id}/thumb?v=${a.current_version}`}
                alt={a.title}
                className="aspect-[3/4] w-full bg-white/5 object-contain"
              />
              {a.flags.includes('placeholder') ? (
                <span className="absolute inset-x-0 bottom-0 bg-ink/80 text-center text-[10px] text-fg-muted">
                  stand-in
                </span>
              ) : null}
            </Link>
          ))}
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            multiple
            className="hidden"
            onChange={(e) => upload(e.target.files)}
          />
          <div className="flex flex-col gap-1.5">
            <Button
              size="sm"
              variant="glass"
              disabled={busy}
              onClick={() => fileRef.current?.click()}
            >
              <ImagePlus className="h-4 w-4" /> Upload
            </Button>
            <Button
              size="sm"
              variant="glass"
              disabled={busy}
              onClick={() =>
                run(
                  () => sendJson(`/characters/${id}/references/make`, 'POST', {}),
                  'Reference made',
                )
              }
            >
              <Sparkles className="h-4 w-4" /> {busy ? 'Working…' : 'Make with AI'}
            </Button>
          </div>
        </div>
        {!data.reference_asset_ids.length ? (
          <p className="mt-2 text-xs text-fg-subtle">
            Add one picture of this person (upload or make one). Every new picture of them uses it,
            so they look the same in every reel.
          </p>
        ) : null}
      </div>
      <div className="space-y-2">
        <Field label="Name">
          <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        {FIELDS.map((f) => (
          <Field key={f.key} label={f.label}>
            <input
              className={inputClass}
              value={String(profile[f.key] ?? '')}
              onChange={(e) => setProfile((p) => (p ? { ...p, [f.key]: e.target.value } : p))}
            />
          </Field>
        ))}
        <Field label="Typical phrases" hint="Comma separated">
          <input
            className={inputClass}
            value={(profile.phrases ?? []).join(', ')}
            onChange={(e) =>
              setProfile((p) =>
                p ? { ...p, phrases: e.target.value.split(',').map((s) => s.trimStart()) } : p,
              )
            }
          />
        </Field>
      </div>
      {dirty ? (
        <div className="mt-3 flex justify-end">
          <Button
            size="sm"
            variant="primary"
            disabled={busy}
            onClick={() =>
              run(
                () =>
                  sendJson(`/characters/${id}`, 'PATCH', {
                    name,
                    profile: {
                      ...profile,
                      phrases: profile.phrases.map((s) => s.trim()).filter(Boolean),
                    },
                  }),
                'Saved',
              )
            }
          >
            Save
          </Button>
        </div>
      ) : null}
    </Card>
  );
}

export function CastTab({ page, onChange }: { page: PageDetail; onChange: () => void }) {
  const notify = useToast();
  const personas = page.dna.personas ?? [];
  const fromDna = async () => {
    try {
      const r = await sendJson<{ characters: Character[] }>(
        `/pages/${page.id}/cast/from-dna`,
        'POST',
        {},
      );
      notify(
        r.characters.length
          ? `${r.characters.length} added from the Page DNA`
          : 'Everyone in the Page DNA is already here',
        'success',
      );
      onChange();
    } catch (err) {
      notify((err as Error).message, 'danger');
    }
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-sm text-fg-muted">
          The recurring fictional couple. Their profile goes into every picture and script they
          appear in, and their reference picture keeps them looking the same.
        </p>
        <Button size="sm" variant="glass" onClick={fromDna} disabled={!personas.length}>
          <Users className="h-4 w-4" /> Add from Page DNA
        </Button>
      </div>
      {!page.characters.length ? (
        <Notice>
          {personas.length
            ? 'Press “Add from Page DNA” to set up the people it describes.'
            : 'Add the couple to the Page DNA first (Page DNA tab), then add them here.'}
        </Notice>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-2">
        {page.characters.map((c) => (
          <CharacterCard key={c.id} id={c.id} onChange={onChange} />
        ))}
      </div>
    </div>
  );
}
