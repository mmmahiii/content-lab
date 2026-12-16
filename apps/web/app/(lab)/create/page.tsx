import type { Metadata } from 'next';
import { Suspense } from 'react';

import { BatchBuilder } from './batch-builder';

export const metadata: Metadata = { title: 'Create · Content Lab' };

export default function CreatePage() {
  return (
    <Suspense>
      <BatchBuilder />
    </Suspense>
  );
}
