import type { Metadata } from 'next';
import type { ReactNode } from 'react';

import { StudioDataProvider } from './_components/StudioData';
import { StudioShell } from './_components/StudioShell';

export const metadata: Metadata = {
  title: 'Studio · Content Lab',
  description: 'Make, review and track content for every page.',
};

export default function StudioLayout({ children }: { children: ReactNode }) {
  return (
    <StudioDataProvider>
      <StudioShell>{children}</StudioShell>
    </StudioDataProvider>
  );
}
