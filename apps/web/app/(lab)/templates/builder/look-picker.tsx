'use client';

import { useMemo } from 'react';

import {
  SCREENS,
  withScreen,
  type ScreenId,
  type TextDeck,
} from '@content-lab/reel-templates/text';

import { cn } from '@/lib/cn';
import { Modal } from '@/components/lab/ui';

import { ReelThumb } from './reel-view';

/** Your own words drawn in every look, so choosing one is choosing by eye. */
export function LookPicker({
  deck,
  open,
  onClose,
  onPick,
}: {
  deck: TextDeck;
  open: boolean;
  onClose: () => void;
  onPick: (screen: ScreenId) => void;
}) {
  const options = useMemo(
    () => (open ? SCREENS.map((s) => ({ ...s, deck: withScreen(deck, s.id) })) : []),
    [open, deck],
  );
  return (
    <Modal open={open} title="Your words in every look" onClose={onClose} wide>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {options.map((o) => {
          const active = (deck.screen ?? 'paper') === o.id;
          return (
            <button
              key={o.id}
              type="button"
              aria-pressed={active}
              onClick={() => onPick(o.id)}
              className="group text-left"
            >
              <span
                className={cn(
                  'block overflow-hidden rounded-xl border-2 transition-colors',
                  active ? 'border-accent' : 'border-transparent group-hover:border-line-strong',
                )}
              >
                <ReelThumb deck={o.deck} />
              </span>
              <span className="mt-2 block text-sm font-semibold">{o.name}</span>
              <span className="block text-xs text-fg-muted">{o.hint}</span>
            </button>
          );
        })}
      </div>
    </Modal>
  );
}
