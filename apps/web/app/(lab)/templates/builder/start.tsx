'use client';

import { ArrowLeft, Sparkles } from 'lucide-react';
import Link from 'next/link';
import { useState } from 'react';

import { STARTERS, screenInfo } from '@content-lab/reel-templates/text';

import { PageHeader, inputClass } from '@/components/lab/ui';
import { Button } from '@/components/ui/button';
import type { CardDeck } from '@/lib/factory';

import { Builder } from './builder';
import { PreviewsOffline } from './offline';
import { ReelThumb } from './reel-view';

/** A new template: describe one, or start from a design that already works. */
export function Start() {
  const [chosen, setChosen] = useState<{ deck: CardDeck; ask?: string } | null>(null);
  const [idea, setIdea] = useState('');
  if (chosen) return <Builder initial={chosen.deck} ask={chosen.ask} />;
  const blank = STARTERS.find((s) => s.id === 'small-mysteries')!.deck;
  return (
    <>
      <Link href="/templates" className="mb-3 inline-flex items-center gap-1 text-sm text-fg-muted">
        <ArrowLeft size={15} /> Templates
      </Link>
      <PageHeader
        title="New template"
        subtitle="Describe the reel you want, or start from one of these. You can change everything afterwards."
      />
      <PreviewsOffline />
      <form
        className="mb-8 flex flex-col gap-3 sm:flex-row"
        onSubmit={(e) => {
          e.preventDefault();
          if (idea.trim()) setChosen({ deck: blank, ask: idea.trim() });
        }}
      >
        <input
          className={inputClass}
          aria-label="Describe your template"
          placeholder="A text chat between a boss and someone who clearly isn’t at home sick"
          maxLength={1000}
          value={idea}
          onChange={(e) => setIdea(e.target.value)}
        />
        <Button type="submit" variant="accent" disabled={!idea.trim()}>
          <Sparkles size={16} /> Design it
        </Button>
      </form>
      <div className="grid grid-cols-2 gap-x-4 gap-y-7 sm:grid-cols-3 lg:grid-cols-5">
        {STARTERS.map((s) => (
          <button
            key={s.id}
            type="button"
            className="group text-left"
            onClick={() => setChosen({ deck: s.deck as CardDeck })}
          >
            <span className="block overflow-hidden rounded-2xl border border-line transition-transform duration-200 group-hover:-translate-y-1 group-hover:border-line-strong">
              <ReelThumb deck={s.deck} />
            </span>
            <span className="mt-2.5 block text-sm font-semibold">{s.deck.name}</span>
            <span className="block text-xs text-fg-muted">{screenInfo(s.deck.screen).name}</span>
          </button>
        ))}
      </div>
    </>
  );
}
