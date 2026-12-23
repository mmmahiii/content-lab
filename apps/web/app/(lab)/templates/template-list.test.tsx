// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { TemplateList } from './template-list';

vi.mock('@/lib/factory', () => ({
  useFactory: () => {
    const beat = { seconds: 3, role: 'hook', text: 'hook' };
    return {
      data: {
        templates: [
          {
            id: '1',
            name: 'Quote',
            status: 'active',
            spec: { cards: { scenes: [{}] }, beats: [beat] },
          },
          { id: '2', name: 'Quiz', status: 'active', spec: { beats: [beat, beat] } },
        ],
      },
    };
  },
}));

vi.mock('./builder/reel-view', () => ({ ReelThumb: () => null }));

afterEach(cleanup);

it('offers one builder and filters both saved layouts and older text templates', () => {
  render(<TemplateList />);
  expect(screen.getByRole('link', { name: 'New template' }).getAttribute('href')).toBe(
    '/templates/builder',
  );
  for (const [filter, show, hide] of [
    ['Single-scene', 'Quote', 'Quiz'],
    ['Multi-scene', 'Quiz', 'Quote'],
  ] as const) {
    fireEvent.click(screen.getByRole('button', { name: filter }));
    expect(screen.getByText(show)).toBeTruthy();
    expect(screen.queryByText(hide)).toBeNull();
    expect(screen.getAllByText(filter)).toHaveLength(2);
  }
});
