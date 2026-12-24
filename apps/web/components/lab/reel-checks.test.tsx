// @vitest-environment jsdom
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';

import { ReelChecks } from './reel-checks';

it('distinguishes weak, failed and missing results and keeps small charges visible', () => {
  const { rerender } = render(<ReelChecks />);
  expect(screen.getByText('No check results recorded.')).toBeTruthy();
  rerender(
    <ReelChecks
      report={{
        checks: { Opening: 'Weak', Subject: 'Failed', Pacing: 'Passed', Contrast: 'Not checked' },
        facts: [
          {
            claim: 'Spider-Man first appeared in issue 14',
            status: 'fixed',
            actually: 'issue 15',
            source: 'Amazing Fantasy',
            url: 'https://en.wikipedia.org/wiki/Amazing_Fantasy',
          },
        ],
        steps: [
          { name: 'Design', seconds: null, cost_gbp: 0.00002, interrupted: true },
          { name: 'Pictures', seconds: 1.25, cost_gbp: 0.003, interrupted: false },
        ],
      }}
    />,
  );
  expect(screen.getByText(/Really: issue 15/)).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Amazing Fantasy', hidden: true })).toBeTruthy();
  for (const status of ['Weak', 'Failed', 'Passed', 'Not checked'])
    expect(screen.getByText(status)).toBeTruthy();
  fireEvent.click(screen.getByText('Time and cost by step'));
  for (const value of ['Design (interrupted)', '—', '<0.01p', '1.3s', '0.3p'])
    expect(screen.getByText(value)).toBeTruthy();
});
