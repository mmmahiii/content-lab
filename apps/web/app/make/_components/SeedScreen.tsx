'use client';

import { motion } from 'framer-motion';
import { ArrowUp, Shuffle } from 'lucide-react';
import { useEffect, useMemo, useState, type FormEvent } from 'react';

import type { QuickReelVisual } from '@content-lab/reel-templates';

import { Button } from '@/components/ui/button';
import { Chip } from '@/components/ui/chip';

import { topicSuggestions } from '../_lib/suggestions';
import { idleTimeline } from '../_lib/timelines';
import { ReelPlayer } from './ReelPlayer';

export interface SeedScreenProps {
  visuals: QuickReelVisual[];
  onStart: (topic: string, surprise: boolean) => void;
}

/** ① Seed: type a topic or tap a suggestion. The only typing in the flow. */
export function SeedScreen(props: SeedScreenProps) {
  const { onStart } = props;
  const [topic, setTopic] = useState('');
  const suggestions = useMemo(() => topicSuggestions(), []);
  // The typed topic plays live as kinetic text; debounced so it re-animates per pause.
  const settled = useDebounced(topic.trim(), 450);
  const preview = useMemo(
    () => idleTimeline(settled || 'What is your reel about?', props.visuals),
    [settled, props.visuals],
  );
  const ready = true;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ready && topic.trim()) onStart(topic.trim(), false);
  };

  return (
    <div className="absolute inset-0">
      <div className="absolute inset-0 opacity-80" aria-hidden>
        <ReelPlayer timeline={preview} loop />
      </div>
      <div className="absolute inset-x-0 top-0 flex items-center justify-between px-5 pt-[max(1rem,env(safe-area-inset-top))]">
        <p className="shrink-0 font-display text-lg font-black tracking-tight">Quick Reel</p>
      </div>

      <motion.div
        initial={{ y: 40, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ type: 'spring', damping: 26, stiffness: 260 }}
        className="absolute inset-x-0 bottom-0 space-y-4 rounded-t-[28px] border-t border-line bg-ink/75 px-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-5 backdrop-blur-xl"
      >
        <form onSubmit={submit} className="flex items-center gap-2">
          <label htmlFor="topic" className="sr-only">
            Topic
          </label>
          <input
            id="topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value.slice(0, 120))}
            placeholder={suggestions[0] ? `e.g. ${suggestions[0]}` : 'What is it about?'}
            autoComplete="off"
            enterKeyHint="go"
            disabled={!ready}
            className="h-14 min-w-0 flex-1 rounded-2xl border border-line-strong bg-white/8 px-4 text-base text-fg placeholder:text-fg-subtle focus:border-fg focus:outline-none disabled:opacity-50"
          />
          <Button
            type="submit"
            variant="accent"
            size="icon"
            className="h-14 w-14 rounded-2xl"
            disabled={!ready || !topic.trim()}
            aria-label="Make hooks"
          >
            <ArrowUp className="h-5 w-5" />
          </Button>
        </form>

        <div className="-mx-5 flex gap-2 overflow-x-auto px-5 pb-1" aria-label="Suggested topics">
          {suggestions.map((s) => (
            <Chip key={s} disabled={!ready} onClick={() => onStart(s, false)}>
              {s}
            </Chip>
          ))}
        </div>

        <Button
          variant="ghost"
          size="sm"
          className="w-full"
          disabled={!ready}
          onClick={() => onStart(topic.trim() || suggestions[Math.floor(Math.random() * suggestions.length)] || 'one quick win', true)}
        >
          <Shuffle className="h-4 w-4" /> Surprise me
        </Button>
      </motion.div>
    </div>
  );
}

function useDebounced<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return settled;
}
