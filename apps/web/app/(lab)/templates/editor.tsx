'use client';

import { Plus, Trash2 } from 'lucide-react';
import type { ReactNode } from 'react';

import { Chip } from '@/components/ui/chip';
import { Card, CardTitle, Field, inputClass } from '@/components/lab/ui';
import { cn } from '@/lib/cn';
import type { BeatSpec, TemplateSpec } from '@/lib/factory';

import { BeatBar } from './beat-bar';

const CAMERAS: [string, string][] = [
  ['locked', 'Still'],
  ['push_in', 'Push in'],
  ['pull_out', 'Pull out'],
  ['pan_left', 'Pan left'],
  ['pan_right', 'Pan right'],
  ['drift_up', 'Drift up'],
  ['handheld', 'Handheld'],
];

const NEW_BEAT: BeatSpec = {
  role: 'beat',
  seconds: 2.5,
  text: 'line',
  text_hint: '',
  shot: {
    route: 'scene_still',
    setting_hint: '',
    cast_roles: [],
    action_hint: '',
    cameras: ['push_in'],
  },
};

function Select<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: [T, string][];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <select
      aria-label={label}
      className={inputClass}
      value={value}
      onChange={(e) => onChange(e.target.value as T)}
    >
      {options.map(([v, l]) => (
        <option key={v} value={v}>
          {l}
        </option>
      ))}
    </select>
  );
}

function Row({ children }: { children: ReactNode }) {
  return <div className="grid gap-3 sm:grid-cols-2">{children}</div>;
}

const splitList = (text: string) =>
  text
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);

/** Every part of a template, editable as a form. */
export function TemplateEditor({
  spec,
  onChange,
}: {
  spec: TemplateSpec;
  onChange: (spec: TemplateSpec) => void;
}) {
  const set = <K extends keyof TemplateSpec>(key: K, value: TemplateSpec[K]) =>
    onChange({ ...spec, [key]: value });
  const setBeat = (i: number, beat: BeatSpec) =>
    set(
      'beats',
      spec.beats.map((b, j) => (j === i ? beat : b)),
    );
  const total = spec.beats.reduce((s, b) => s + b.seconds, 0);
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle>The reel type</CardTitle>
        <div className="space-y-4">
          <Field label="Reel type">
            <input
              className={inputClass}
              value={spec.reel_type}
              onChange={(e) => set('reel_type', e.target.value)}
            />
          </Field>
          <Field label="What it is">
            <textarea
              className={cn(inputClass, 'min-h-20')}
              value={spec.summary}
              onChange={(e) => set('summary', e.target.value)}
            />
          </Field>
          <Row>
            <Field label="Hook style">
              <input
                className={inputClass}
                value={spec.hook_style}
                onChange={(e) => set('hook_style', e.target.value)}
              />
            </Field>
            <Field label="Look">
              <input
                className={inputClass}
                value={spec.visual_style}
                onChange={(e) => set('visual_style', e.target.value)}
              />
            </Field>
          </Row>
          <Row>
            <Field label="Colour grade">
              <Select
                label="Colour grade"
                value={spec.grade}
                onChange={(v) => set('grade', v)}
                options={[
                  ['', 'None'],
                  ['warm', 'Warm'],
                  ['golden', 'Golden'],
                  ['muted', 'Muted'],
                  ['film', 'Film'],
                  ['cool', 'Cool'],
                  ['night', 'Night'],
                ]}
              />
            </Field>
            <Field label={`Film grain: ${Math.round(spec.grain * 100)}%`}>
              <input
                type="range"
                min={0}
                max={0.12}
                step={0.01}
                value={spec.grain}
                onChange={(e) => set('grain', Number(e.target.value))}
                className="w-full accent-[var(--color-accent)]"
              />
            </Field>
          </Row>
          <Field label="Never use these words or topics" hint="Comma separated">
            <input
              className={inputClass}
              value={spec.avoid.join(', ')}
              onChange={(e) => set('avoid', splitList(e.target.value))}
            />
          </Field>
        </div>
      </Card>

      <Card>
        <CardTitle hint="Recurring characters fill these roles">Cast</CardTitle>
        <div className="space-y-2">
          {spec.cast.map((c, i) => (
            <div key={i} className="flex gap-2">
              <input
                aria-label="Role"
                className={cn(inputClass, 'w-40 shrink-0')}
                value={c.role}
                onChange={(e) =>
                  set(
                    'cast',
                    spec.cast.map((x, j) => (j === i ? { ...x, role: e.target.value } : x)),
                  )
                }
              />
              <input
                aria-label="Description"
                className={inputClass}
                value={c.description}
                onChange={(e) =>
                  set(
                    'cast',
                    spec.cast.map((x, j) => (j === i ? { ...x, description: e.target.value } : x)),
                  )
                }
              />
              <button
                type="button"
                aria-label="Remove role"
                onClick={() =>
                  set(
                    'cast',
                    spec.cast.filter((_, j) => j !== i),
                  )
                }
                className="rounded-xl px-2 text-fg-subtle hover:bg-white/8 hover:text-fg"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))}
          <button
            type="button"
            onClick={() => set('cast', [...spec.cast, { role: 'role', description: '' }])}
            className="inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg"
          >
            <Plus className="h-4 w-4" /> Add a role
          </button>
        </div>
      </Card>

      <Card>
        <CardTitle hint={`${total.toFixed(1)}s total`}>Beats</CardTitle>
        <BeatBar beats={spec.beats} className="mb-4" />
        <div className="space-y-4">
          {spec.beats.map((beat, i) => (
            <div key={i} className="rounded-2xl border border-line p-4">
              <div className="mb-3 flex items-center gap-2">
                <span className="text-xs font-semibold text-fg-subtle">{i + 1}</span>
                <input
                  aria-label="Beat name"
                  className={cn(inputClass, 'w-36')}
                  value={beat.role}
                  onChange={(e) => setBeat(i, { ...beat, role: e.target.value })}
                />
                <input
                  aria-label="Seconds"
                  type="number"
                  min={0.8}
                  max={15}
                  step={0.5}
                  className={cn(inputClass, 'w-24')}
                  value={beat.seconds}
                  onChange={(e) => setBeat(i, { ...beat, seconds: Number(e.target.value) })}
                />
                <span className="text-xs text-fg-subtle">sec</span>
                <div className="ml-auto flex gap-1">
                  <button
                    type="button"
                    aria-label="Remove beat"
                    disabled={spec.beats.length === 1}
                    onClick={() =>
                      set(
                        'beats',
                        spec.beats.filter((_, j) => j !== i),
                      )
                    }
                    className="rounded-xl p-2 text-fg-subtle hover:bg-white/8 hover:text-fg disabled:opacity-30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-[10rem_1fr]">
                <Field label="On-screen text">
                  <Select
                    label="On-screen text"
                    value={beat.text}
                    onChange={(v) => setBeat(i, { ...beat, text: v })}
                    options={[
                      ['hook', 'Hook'],
                      ['line', 'Line'],
                      ['reveal', 'Reveal'],
                      ['cta', 'Call to action'],
                      ['none', 'No text'],
                    ]}
                  />
                </Field>
                <Field label="What the text does">
                  <input
                    className={inputClass}
                    value={beat.text_hint}
                    onChange={(e) => setBeat(i, { ...beat, text_hint: e.target.value })}
                  />
                </Field>
                <Field label="Picture">
                  <Select
                    label="Picture"
                    value={beat.shot.route}
                    onChange={(v) => setBeat(i, { ...beat, shot: { ...beat.shot, route: v } })}
                    options={[
                      ['scene_still', 'Cast in a place'],
                      ['composite', 'Cut-outs on a place'],
                      ['background_only', 'Place only'],
                    ]}
                  />
                </Field>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Place">
                    <input
                      className={inputClass}
                      value={beat.shot.setting_hint}
                      onChange={(e) =>
                        setBeat(i, {
                          ...beat,
                          shot: { ...beat.shot, setting_hint: e.target.value },
                        })
                      }
                    />
                  </Field>
                  <Field label="Who's in it" hint="Cast roles, comma separated">
                    <input
                      className={inputClass}
                      value={beat.shot.cast_roles.join(', ')}
                      onChange={(e) =>
                        setBeat(i, {
                          ...beat,
                          shot: { ...beat.shot, cast_roles: splitList(e.target.value) },
                        })
                      }
                    />
                  </Field>
                </div>
              </div>
              <div className="mt-3">
                <Field label="What happens">
                  <input
                    className={inputClass}
                    value={beat.shot.action_hint}
                    onChange={(e) =>
                      setBeat(i, { ...beat, shot: { ...beat.shot, action_hint: e.target.value } })
                    }
                  />
                </Field>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {CAMERAS.map(([value, label]) => {
                  const on = beat.shot.cameras.includes(value);
                  return (
                    <Chip
                      key={value}
                      selected={on}
                      className="h-8 px-3 text-xs"
                      onClick={() => {
                        const cameras = on
                          ? beat.shot.cameras.filter((c) => c !== value)
                          : [...beat.shot.cameras, value];
                        if (cameras.length)
                          setBeat(i, { ...beat, shot: { ...beat.shot, cameras } });
                      }}
                    >
                      {label}
                    </Chip>
                  );
                })}
              </div>
            </div>
          ))}
          <button
            type="button"
            disabled={spec.beats.length >= 10}
            onClick={() =>
              set('beats', [...spec.beats, { ...NEW_BEAT, shot: { ...NEW_BEAT.shot } }])
            }
            className="inline-flex items-center gap-1.5 text-sm text-fg-muted hover:text-fg disabled:opacity-40"
          >
            <Plus className="h-4 w-4" /> Add a beat
          </button>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Text on screen</CardTitle>
          <div className="space-y-3">
            <Row>
              <Field label="Font">
                <Select
                  label="Font"
                  value={spec.text.look}
                  onChange={(v) => set('text', { ...spec.text, look: v })}
                  options={[
                    ['tiktok', 'App caption (bold, outlined)'],
                    ['serif', 'Elegant serif'],
                    ['sans', 'Clean sans'],
                    ['boxed', 'White boxes'],
                    ['note', 'Notes-app card'],
                    ['chat', 'Text-message bubbles'],
                  ]}
                />
              </Field>
              <Field label="Where">
                <Select
                  label="Where"
                  value={spec.text.position}
                  onChange={(v) => set('text', { ...spec.text, position: v })}
                  options={[
                    ['upper', 'Upper'],
                    ['center', 'Middle'],
                    ['lower', 'Lower'],
                  ]}
                />
              </Field>
            </Row>
            <Row>
              <Field label="Size">
                <Select
                  label="Size"
                  value={spec.text.size}
                  onChange={(v) => set('text', { ...spec.text, size: v })}
                  options={[
                    ['s', 'Small'],
                    ['m', 'Medium'],
                    ['l', 'Large'],
                  ]}
                />
              </Field>
              <Field label="Letters">
                <Select
                  label="Letters"
                  value={spec.text.case}
                  onChange={(v) => set('text', { ...spec.text, case: v })}
                  options={[
                    ['as_written', 'As written'],
                    ['lower', 'all lower case'],
                    ['upper', 'ALL CAPS'],
                  ]}
                />
              </Field>
            </Row>
          </div>
        </Card>
        <Card>
          <CardTitle>Sound and length</CardTitle>
          <div className="space-y-3">
            <Row>
              <Field label="Sound">
                <Select
                  label="Sound"
                  value={spec.sound.mode}
                  onChange={(v) => set('sound', { ...spec.sound, mode: v })}
                  options={[
                    ['auto', 'Fits each scene'],
                    ['music', 'Always music'],
                    ['none', 'Silent'],
                  ]}
                />
              </Field>
              <Field label="Mood">
                <input
                  className={inputClass}
                  value={spec.sound.mood}
                  onChange={(e) => set('sound', { ...spec.sound, mood: e.target.value })}
                />
              </Field>
            </Row>
            <Field label="Note for posting">
              <input
                className={inputClass}
                value={spec.sound.note}
                onChange={(e) => set('sound', { ...spec.sound, note: e.target.value })}
              />
            </Field>
            <Row>
              <Field label="Shortest (sec)">
                <input
                  type="number"
                  className={inputClass}
                  value={spec.min_seconds}
                  onChange={(e) => set('min_seconds', Number(e.target.value))}
                />
              </Field>
              <Field label="Longest (sec)">
                <input
                  type="number"
                  className={inputClass}
                  value={spec.max_seconds}
                  onChange={(e) => set('max_seconds', Number(e.target.value))}
                />
              </Field>
            </Row>
          </div>
        </Card>
      </div>

      <Card>
        <CardTitle>Caption</CardTitle>
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Versions">
            <input
              type="number"
              min={1}
              max={5}
              className={inputClass}
              value={spec.caption.variants}
              onChange={(e) =>
                set('caption', { ...spec.caption, variants: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="Hashtags (min)">
            <input
              type="number"
              min={0}
              max={5}
              className={inputClass}
              value={spec.caption.hashtags_min}
              onChange={(e) =>
                set('caption', { ...spec.caption, hashtags_min: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="Hashtags (max)" hint="Instagram allows 5">
            <input
              type="number"
              min={0}
              max={5}
              className={inputClass}
              value={spec.caption.hashtags_max}
              onChange={(e) =>
                set('caption', { ...spec.caption, hashtags_max: Number(e.target.value) })
              }
            />
          </Field>
          <Field label="Closing ask">
            <input
              className={inputClass}
              value={spec.caption.cta}
              onChange={(e) => set('caption', { ...spec.caption, cta: e.target.value })}
            />
          </Field>
        </div>
      </Card>
    </div>
  );
}
