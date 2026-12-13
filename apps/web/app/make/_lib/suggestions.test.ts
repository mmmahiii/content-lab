import { describe, expect, it } from 'vitest';

import { topicSuggestions } from './suggestions';

describe('topicSuggestions', () => {
  it('puts the given pillars first, then niche ideas, without duplicates', () => {
    const s = topicSuggestions('cooking', ['Crispy potatoes', 'weeknight dinners']);
    expect(s).toEqual(['Crispy potatoes', 'weeknight dinners', '5-minute pasta', 'knife skills']);
  });

  it('falls back to generic ideas for an unknown niche or none', () => {
    expect(topicSuggestions('pottery')).toHaveLength(4);
    expect(topicSuggestions()[0]).toBe('a beginner mistake');
  });
});
