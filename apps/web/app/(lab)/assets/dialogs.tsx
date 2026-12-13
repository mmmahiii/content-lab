'use client';

import { cn } from '@/lib/cn';
import { useEffect, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Field, Modal, Notice, inputClass } from '@/components/lab/ui';
import { TagEditor } from '@/components/lab/tags';
import { useToast } from '@/components/ui/toast';
import {
  factoryFetch,
  FactoryError,
  sendJson,
  type Asset,
  type AssetKind,
  type Tags,
} from '@/lib/factory';

const ACCEPT: Record<string, string> = {
  image: 'image/png,image/jpeg,image/webp',
  video: 'video/mp4,video/quicktime,video/webm',
  audio: 'audio/*',
};

export function UploadDialog({
  open,
  kinds,
  initialKind,
  onClose,
  onDone,
}: {
  open: boolean;
  kinds: AssetKind[];
  initialKind: string;
  onClose: () => void;
  onDone: (asset: Asset) => void;
}) {
  const notify = useToast();
  const [kind, setKind] = useState(initialKind || 'background');
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [tags, setTags] = useState<Tags>({});
  const [source, setSource] = useState('uploaded');
  const [licence, setLicence] = useState('');
  const [expires, setExpires] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setKind(initialKind || 'background');
      setTitle('');
      setText('');
      setFile(null);
      setTags({});
      setError(null);
    }
  }, [open, initialKind]);

  const spec = kinds.find((k) => k.name === kind);
  const needsFile = spec && ['image', 'video', 'audio'].includes(spec.media);

  const submit = async () => {
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.set('kind', kind);
    form.set('title', title);
    form.set('tags', JSON.stringify(tags));
    form.set('rights_source', source);
    if (licence) form.set('rights_licence', licence);
    if (expires) form.set('rights_expires', expires);
    if (spec?.media === 'text') form.set('text', text);
    if (spec?.media === 'spec') form.set('spec', JSON.stringify({ description: text }));
    if (file) form.set('file', file);
    try {
      const asset = await factoryFetch<Asset>('/assets', { method: 'POST', body: form });
      notify(`${asset.id} added`, 'success');
      onDone(asset);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title="Add to the asset bank" onClose={onClose}>
      <div className="space-y-4">
        <Field label="What is it?" hint={spec?.description}>
          <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}>
            {kinds.map((k) => (
              <option key={k.name} value={k.name}>
                {k.label}
              </option>
            ))}
          </select>
        </Field>
        {needsFile ? (
          <Field
            label="File"
            hint={spec?.needs_alpha ? 'Use a PNG with a transparent background.' : undefined}
          >
            <input
              type="file"
              accept={ACCEPT[spec?.media ?? 'image']}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-fg-muted file:mr-3 file:rounded-full file:border-0 file:bg-white/12 file:px-4 file:py-2 file:text-sm file:font-semibold file:text-fg"
            />
          </Field>
        ) : (
          <Field label={spec?.media === 'spec' ? 'Describe the format' : 'Text'}>
            <textarea
              className={cn(inputClass, 'min-h-24')}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={
                kind === 'hook' ? 'e.g. He thinks I don’t know what he did last Friday…' : undefined
              }
            />
          </Field>
        )}
        <Field label="Name (optional)">
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Tags">
          <TagEditor value={tags} onChange={setTags} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Where it's from">
            <select
              className={inputClass}
              value={source}
              onChange={(e) => setSource(e.target.value)}
            >
              <option value="uploaded">My own</option>
              <option value="licensed">Licensed</option>
              <option value="royalty_free">Royalty-free</option>
              <option value="generated">AI-made elsewhere</option>
            </select>
          </Field>
          <Field label="Licence (optional)">
            <input
              className={inputClass}
              value={licence}
              onChange={(e) => setLicence(e.target.value)}
            />
          </Field>
          <Field label="Rights end (optional)">
            <input
              type="date"
              className={inputClass}
              value={expires}
              onChange={(e) => setExpires(e.target.value)}
            />
          </Field>
        </div>
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={submit}
            disabled={busy || (needsFile ? !file : !text.trim())}
          >
            {busy ? 'Adding…' : 'Add'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

const DESCRIPTION_HINTS: Record<string, string> = {
  background: 'e.g. Minimal luxury apartment living room at golden hour, cream sofa, city view',
  scene: 'e.g. Couple laughing on a hotel balcony at night, she wears his blazer',
  character: 'e.g. Tall man in his late twenties, camel overcoat, quiet confident look',
  object: 'e.g. Gold watch with a green dial',
  overlay: 'e.g. Warm film light leak from the left edge',
};

export function GenerateDialog({
  open,
  kinds,
  initialKind,
  onClose,
  onDone,
}: {
  open: boolean;
  kinds: AssetKind[];
  initialKind: string;
  onClose: () => void;
  onDone: (asset: Asset) => void;
}) {
  const notify = useToast();
  const [kind, setKind] = useState('background');
  const [description, setDescription] = useState('');
  const [style, setStyle] = useState('');
  const [tags, setTags] = useState<Tags>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setKind(kinds.some((k) => k.name === initialKind) ? initialKind : 'background');
      setDescription('');
      setTags({});
      setError(null);
    }
  }, [open, initialKind, kinds]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const asset = await sendJson<Asset>('/assets/generate', 'POST', {
        kind,
        description,
        tags,
        style,
      });
      notify(`${asset.id} made. Review it before it's reused.`, 'success');
      onDone(asset);
    } catch (err) {
      setError(
        err instanceof FactoryError && err.status === 402
          ? `${err.message} You can change this on the control panel.`
          : (err as Error).message,
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} title="Make with AI" onClose={onClose}>
      <div className="space-y-4">
        <Field label="What to make">
          <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}>
            {kinds.map((k) => (
              <option key={k.name} value={k.name}>
                {k.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Describe it">
          <textarea
            className={cn(inputClass, 'min-h-24')}
            value={description}
            placeholder={DESCRIPTION_HINTS[kind]}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        <Field
          label="Look (optional)"
          hint="Shared style words, e.g. soft luxury, muted warm tones, 35mm film"
        >
          <input className={inputClass} value={style} onChange={(e) => setStyle(e.target.value)} />
        </Field>
        <Field label="Tags" hint="So it can be found and reused later.">
          <TagEditor value={tags} onChange={setTags} />
        </Field>
        <p className="text-xs text-fg-subtle">
          New assets arrive as “Needs review”. They are only reused after you approve them. The cost
          counts towards your monthly cap.
        </p>
        {error ? <Notice tone="danger">{error}</Notice> : null}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={submit}
            disabled={busy || description.trim().length < 3}
          >
            {busy ? 'Making…' : 'Make it'}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
