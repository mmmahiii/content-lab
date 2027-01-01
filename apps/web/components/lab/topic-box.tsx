'use client';

import { useLayoutEffect, useRef } from 'react';

import { inputClass } from '@/components/lab/ui';
import { cn } from '@/lib/cn';

/** About a long paragraph. Kept in step with TOPIC_CHARS in the factory's reels/asked.py. */
export const TOPIC_CHARS = 1000;
const WARN_AT = 800;

/** "What's it about?": one line for a short topic, and it grows with what you type. */
export function TopicBox({
  value,
  onChange,
  label,
  placeholder,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
  placeholder?: string;
  className?: string;
}) {
  const box = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const fit = () => {
      el.style.height = 'auto';
      el.style.height = `${el.scrollHeight + el.offsetHeight - el.clientHeight}px`;
    };
    fit();
    window.addEventListener('resize', fit);
    return () => window.removeEventListener('resize', fit);
  }, [value]);
  return (
    <span className="block min-w-0 flex-1">
      <textarea
        ref={box}
        rows={1}
        maxLength={TOPIC_CHARS}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label={label}
        placeholder={placeholder}
        className={cn(inputClass, 'block max-h-80 resize-none', className)}
      />
      {value.length >= WARN_AT ? (
        <span aria-live="polite" className="mt-1 block text-right text-xs text-fg-subtle">
          {value.length >= TOPIC_CHARS
            ? `That's the most it can take: ${TOPIC_CHARS} characters`
            : `${value.length} of ${TOPIC_CHARS} characters`}
        </span>
      ) : null}
    </span>
  );
}
