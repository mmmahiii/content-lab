import type { Metadata } from 'next';
import { Suspense } from 'react';

import { RoutineScreen } from './routine-view';

export const metadata: Metadata = { title: 'Routine · Content Lab' };

export default function RoutinePage() {
  return (
    <Suspense>
      <RoutineScreen />
    </Suspense>
  );
}
