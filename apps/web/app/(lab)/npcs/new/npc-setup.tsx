'use client';

import { ArrowRight, Loader2, Sparkles, Wand2 } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';

import { NpcAvatar } from '@/components/npc/avatar';
import { Card, Field, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import { useToast } from '@/components/ui/toast';
import { cn } from '@/lib/cn';
import { factoryFetch, sendJson } from '@/lib/factory';
import type { NpcDetail, NpcLook } from '@/lib/studio';

const COLORS = [
  '#f4a259',
  '#8b7cf6',
  '#ff5d5d',
  '#7cf2c4',
  '#5ab0ff',
  '#ffd23f',
  '#ff8fd1',
  '#9be564',
];
const SHAPES: NpcLook['shape'][] = ['bean', 'orb', 'block', 'ghost'];
const EYES: NpcLook['eyes'][] = ['happy', 'calm', 'wide', 'sleepy'];
const ACCESSORIES: NpcLook['accessory'][] = [
  'none',
  'chef_hat',
  'glasses',
  'headphones',
  'cap',
  'mask',
  'halo',
  'beanie',
];

interface Q {
  id: string;
  q: string;
  chips: string[];
}

export function NpcSetup() {
  const router = useRouter();
  const notify = useToast();
  const [stage, setStage] = useState<'look' | 'interview'>('look');
  const [name, setName] = useState('');
  const [handle, setHandle] = useState('');
  const [look, setLook] = useState<NpcLook>({
    color: COLORS[3],
    shape: 'bean',
    eyes: 'happy',
    accessory: 'none',
  });
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [log, setLog] = useState<{ q: string; a: string }[]>([]);
  const [question, setQuestion] = useState<Q | null>(null);
  const [deeper, setDeeper] = useState(0);
  const [draft, setDraft] = useState('');
  const [saving, setSaving] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (stage !== 'interview') return;
    const answered = Object.keys(answers)
      .filter((k) => !k.startsWith('deeper:'))
      .join(',');
    factoryFetch<{ question: Q | null }>(
      `/setup/next?answered=${encodeURIComponent(answered)}&deeper=${deeper}`,
    )
      .then((r) => setQuestion(r.question))
      .catch((err) => notify((err as Error).message, 'danger'));
  }, [stage, answers, deeper, notify]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' });
  }, [log.length, question]);

  function reply(value: string) {
    if (!question) return;
    setLog([...log, { q: question.q, a: value || '(skipped: you decide)' }]);
    const key = question.id;
    setAnswers({ ...answers, [key]: value || (key === 'about' ? '' : 'you decide') });
    if (key.startsWith('deeper:')) setDeeper(deeper + 1);
    setDraft('');
  }

  async function finish() {
    if (!answers.about) {
      notify('Answer the first question (what the page is about) first', 'danger');
      return;
    }
    setSaving(true);
    try {
      const deeperAnswers = Object.fromEntries(
        log.filter((l, i) => i >= 0).map((l, i) => [`q${i}`, `${l.q} → ${l.a}`]),
      );
      const npc = await sendJson<NpcDetail>('/npcs', 'POST', {
        name,
        handle,
        look,
        answers: { ...deeperAnswers, ...answers },
        let_ai_decide: true,
      });
      router.push(`/npcs/${npc.id}`);
    } catch (err) {
      notify((err as Error).message, 'danger');
      setSaving(false);
    }
  }

  if (stage === 'look') {
    return (
      <div className="mx-auto max-w-3xl">
        <h1 className="text-2xl font-bold tracking-tight md:text-[30px]">Set up a new NPC</h1>
        <p className="mt-1 text-sm text-fg-muted">
          An NPC runs a page for you. First its look and its page, then a short interview. You can
          answer as many questions as you like, and stop whenever: it decides the rest and learns as
          it goes.
        </p>
        <Card className="mt-6 grid gap-6 md:grid-cols-[200px_minmax(0,1fr)]">
          <div
            className="flex flex-col items-center justify-center rounded-2xl bg-white/5 p-4"
            style={{
              background: `radial-gradient(circle at 50% 30%, ${look.color}33, transparent 70%)`,
            }}
          >
            <NpcAvatar look={look} size={150} mood="happy" />
            <div className="mt-2 text-lg font-bold">{name || 'Your NPC'}</div>
            <div className="text-xs text-fg-subtle">{handle || '@new.page'}</div>
          </div>
          <div className="space-y-4">
            <Field label="Name">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Rio"
                className={inputClass}
              />
            </Field>
            <Field label="Page it runs" hint="Instagram handle. It doesn't need to exist yet.">
              <input
                value={handle}
                onChange={(e) => setHandle(e.target.value)}
                placeholder="@gym.myths"
                className={inputClass}
              />
            </Field>
            <Picker label="Colour">
              {COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setLook({ ...look, color: c })}
                  aria-label={c}
                  className={cn(
                    'h-8 w-8 rounded-full border-2',
                    look.color === c ? 'border-white' : 'border-transparent',
                  )}
                  style={{ background: c }}
                />
              ))}
            </Picker>
            <Picker label="Body">
              {SHAPES.map((s) => (
                <Opt key={s} on={look.shape === s} onClick={() => setLook({ ...look, shape: s })}>
                  {s}
                </Opt>
              ))}
            </Picker>
            <Picker label="Eyes">
              {EYES.map((s) => (
                <Opt key={s} on={look.eyes === s} onClick={() => setLook({ ...look, eyes: s })}>
                  {s}
                </Opt>
              ))}
            </Picker>
            <Picker label="Wears">
              {ACCESSORIES.map((s) => (
                <Opt
                  key={s}
                  on={look.accessory === s}
                  onClick={() => setLook({ ...look, accessory: s })}
                >
                  {s.replace('_', ' ')}
                </Opt>
              ))}
            </Picker>
            <Button
              variant="accent"
              disabled={!name.trim() || !handle.trim()}
              onClick={() => setStage('interview')}
            >
              Start the interview <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-4 flex items-center gap-3">
        <NpcAvatar look={look} size={72} mood={saving ? 'thinking' : 'talking'} />
        <div>
          <h1 className="text-xl font-bold">
            {name} wants to get to know {handle}
          </h1>
          <p className="text-sm text-fg-muted">Answer, skip, or stop whenever you like.</p>
        </div>
      </div>
      <Card className="space-y-3">
        {log.map((l, i) => (
          <div key={i} className="space-y-1.5">
            <div className="max-w-[85%] rounded-2xl rounded-bl-sm border border-line bg-white/6 px-3 py-2 text-sm">
              {l.q}
            </div>
            <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-fg px-3 py-2 text-right text-sm text-ink">
              {l.a}
            </div>
          </div>
        ))}
        {question ? (
          <div className="space-y-2">
            <div className="max-w-[85%] rounded-2xl rounded-bl-sm border border-line bg-white/6 px-3 py-2 text-sm font-medium">
              {question.q}
            </div>
            {question.chips.length ? (
              <div className="flex flex-wrap gap-1.5">
                {question.chips.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => reply(c)}
                    className="rounded-full border border-line px-3 py-1 text-xs hover:border-line-strong"
                  >
                    {c}
                  </button>
                ))}
              </div>
            ) : null}
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (draft.trim()) reply(draft.trim());
              }}
            >
              <input
                autoFocus
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Type your answer"
                className={inputClass}
              />
              <Button type="submit" variant="primary" disabled={!draft.trim()}>
                Answer
              </Button>
            </form>
            {question.id !== 'about' ? (
              <button
                type="button"
                onClick={() => reply('')}
                className="text-xs text-fg-subtle hover:text-fg"
              >
                Skip this one
              </button>
            ) : null}
          </div>
        ) : (
          <p className="text-sm text-fg-muted">
            That&apos;s everything {name} wanted to ask for now.
          </p>
        )}
        <div ref={bottom} />
      </Card>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button variant="accent" onClick={finish} disabled={saving || !answers.about}>
          {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}
          {question ? "That's enough, you decide the rest" : `Bring ${name} to life`}
        </Button>
        <span className="text-xs text-fg-subtle">
          <Sparkles className="mr-1 inline h-3 w-3" />
          {Object.keys(answers).length} answered. It keeps learning from your approvals and the Eyes
          afterwards.
        </span>
      </div>
    </div>
  );
}

function Picker({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="mb-1.5 text-xs font-semibold text-fg-muted">{label}</div>
      <div className="flex flex-wrap gap-1.5">{children}</div>
    </div>
  );
}

function Opt({
  on,
  onClick,
  children,
}: {
  on: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'rounded-full border px-3 py-1 text-xs capitalize',
        on ? 'border-fg bg-fg text-ink' : 'border-line text-fg-muted hover:border-line-strong',
      )}
    >
      {children}
    </button>
  );
}
