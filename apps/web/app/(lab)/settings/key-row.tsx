'use client';

import { CheckCircle2, ChevronDown, ExternalLink, XCircle } from 'lucide-react';
import { useState, type ReactNode } from 'react';

import { inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/cn';

export interface KeyCheck {
  ok: boolean;
  message: string;
  detail?: string;
}

/* One tidy line per key: name, what it's for, whether it's set. Everything else (how to get
   a key, the paste box, the model) opens underneath only when you press Add key / Change. */
export function KeyRow({
  name,
  purpose,
  set,
  hint,
  fromComputer,
  summary,
  check,
  help,
  placeholder,
  extra,
  canRemove,
  busy,
  onSave,
  onRemove,
}: {
  name: string;
  purpose: string;
  set: boolean;
  hint: string | null;
  fromComputer: boolean;
  /** a short line under the name once set, e.g. the model in use */
  summary?: ReactNode;
  check?: KeyCheck;
  help: { url: string; where: string; steps: string };
  placeholder: string;
  /** shown when open, above the paste box (e.g. the model choice) */
  extra?: ReactNode;
  canRemove: boolean;
  busy: boolean;
  onSave: (value: string) => Promise<boolean>;
  onRemove: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState('');

  const save = async () => {
    if (await onSave(value)) {
      setValue('');
      setOpen(false);
    }
  };

  return (
    <div className="py-3.5">
      <div className="flex items-center gap-3">
        <span
          aria-hidden
          className={cn(
            'h-2.5 w-2.5 shrink-0 rounded-full',
            check && !check.ok ? 'bg-danger' : set ? 'bg-signal' : 'bg-white/15',
          )}
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-2">
            <span className="font-semibold">{name}</span>
            <span className="text-xs text-fg-subtle">
              {set
                ? `Key ${hint ?? ''}${fromComputer ? ' (from the computer’s settings)' : ''}`
                : 'No key yet'}
            </span>
          </div>
          <p className="truncate text-sm text-fg-muted">{summary ?? purpose}</p>
        </div>
        <Button
          size="sm"
          variant={set ? 'ghost' : 'glass'}
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
        >
          {set ? 'Change' : 'Add key'}
          <ChevronDown className={cn('h-3.5 w-3.5 transition-transform', open && 'rotate-180')} />
        </Button>
      </div>

      {check ? (
        <div
          className={cn(
            'mt-1.5 flex items-start gap-1.5 pl-5.5 text-xs',
            check.ok ? 'text-signal' : 'text-danger',
          )}
        >
          {check.ok ? (
            <CheckCircle2 className="mt-px h-3.5 w-3.5 shrink-0" />
          ) : (
            <XCircle className="mt-px h-3.5 w-3.5 shrink-0" />
          )}
          <span>
            {check.message}
            {check.detail ? (
              <span className="block break-all text-fg-subtle">
                What the service said: {check.detail}
              </span>
            ) : null}
          </span>
        </div>
      ) : null}

      {open ? (
        <div className="mt-3 space-y-3 rounded-xl border border-line bg-ink-sunken/60 p-4 sm:ml-5.5">
          {summary ? <p className="text-sm text-fg-muted">{purpose}</p> : null}
          {extra}
          <div>
            <p className="mb-1.5 text-xs text-fg-subtle">
              Get one from{' '}
              <a
                href={help.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-0.5 text-fg underline"
              >
                {help.where} <ExternalLink className="h-3 w-3" />
              </a>
              . {help.steps}
            </p>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                type="password"
                autoComplete="off"
                spellCheck={false}
                aria-label={`${name} key`}
                className={inputClass}
                value={value}
                placeholder={placeholder}
                onChange={(e) => setValue(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && value.trim() && void save()}
              />
              <div className="flex shrink-0 gap-2">
                <Button
                  variant="accent"
                  disabled={busy || !value.trim()}
                  onClick={() => void save()}
                >
                  Save
                </Button>
                {canRemove ? (
                  <Button variant="ghost" disabled={busy} onClick={onRemove}>
                    Remove
                  </Button>
                ) : null}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function Section({
  title,
  hint,
  children,
}: {
  title: string;
  hint?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="rounded-card border border-line bg-ink-raised px-5 pb-1 pt-4">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-fg-subtle">{title}</h2>
        {hint ? <span className="text-xs text-fg-subtle">{hint}</span> : null}
      </div>
      <div className="divide-y divide-line">{children}</div>
    </section>
  );
}
