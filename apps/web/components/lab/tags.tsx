'use client';

import { cn } from '@/lib/cn';
import { Plus, X } from 'lucide-react';
import { useState } from 'react';

import { inputClass } from '@/components/lab/ui';
import type { Tags } from '@/lib/factory';

const GROUPS = ['setting', 'niche', 'mood', 'emotion', 'style', 'theme', 'topic', 'other'];

export function TagList({ tags, max }: { tags: Tags; max?: number }) {
  const flat = Object.entries(tags).flatMap(([group, values]) =>
    values.map((value) => ({ group, value })),
  );
  const shown = max ? flat.slice(0, max) : flat;
  if (!flat.length) return <span className="text-xs text-fg-subtle">No tags yet</span>;
  return (
    <div className="flex flex-wrap gap-1">
      {shown.map(({ group, value }) => (
        <span
          key={`${group}:${value}`}
          className="rounded-full bg-white/8 px-2 py-0.5 text-[11px] text-fg-muted"
          title={group}
        >
          {value}
        </span>
      ))}
      {max && flat.length > max ? (
        <span className="text-[11px] text-fg-subtle">+{flat.length - max}</span>
      ) : null}
    </div>
  );
}

/** Edit tags grouped by kind of tag (setting, mood, niche...). */
export function TagEditor({ value, onChange }: { value: Tags; onChange: (tags: Tags) => void }) {
  const [group, setGroup] = useState('setting');
  const [text, setText] = useState('');
  const add = () => {
    const words = text
      .split(',')
      .map((w) => w.trim().toLowerCase())
      .filter(Boolean);
    if (!words.length) return;
    const next = { ...value, [group]: Array.from(new Set([...(value[group] ?? []), ...words])) };
    onChange(next);
    setText('');
  };
  const remove = (g: string, v: string) => {
    const rest = (value[g] ?? []).filter((x) => x !== v);
    const next = { ...value, [g]: rest };
    if (!rest.length) delete next[g];
    onChange(next);
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(value).flatMap(([g, values]) =>
          values.map((v) => (
            <span
              key={`${g}:${v}`}
              className="inline-flex items-center gap-1 rounded-full border border-line bg-white/6 py-1 pl-2.5 pr-1 text-xs"
            >
              <span className="text-fg-subtle">{g}</span>
              <span>{v}</span>
              <button
                type="button"
                aria-label={`Remove ${v}`}
                onClick={() => remove(g, v)}
                className="rounded-full p-0.5 text-fg-subtle hover:bg-white/10 hover:text-fg"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          )),
        )}
        {!Object.keys(value).length ? (
          <span className="text-xs text-fg-subtle">
            No tags yet. Tags are how parts get found and reused.
          </span>
        ) : null}
      </div>
      <div className="flex gap-2">
        <select
          aria-label="Tag group"
          value={group}
          onChange={(e) => setGroup(e.target.value)}
          className={cn(inputClass, 'w-32 shrink-0')}
        >
          {GROUPS.map((g) => (
            <option key={g}>{g}</option>
          ))}
        </select>
        <input
          aria-label="Tag words"
          className={inputClass}
          placeholder="e.g. penthouse, golden hour"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              add();
            }
          }}
        />
        <button
          type="button"
          onClick={add}
          aria-label="Add tags"
          className="shrink-0 rounded-xl border border-line px-3 text-fg-muted hover:bg-white/8 hover:text-fg"
        >
          <Plus className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
