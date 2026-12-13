import type { Metadata } from 'next';
import { Suspense } from 'react';

import { PageDetailView } from './page-detail';

export const metadata: Metadata = { title: 'Page · Content Lab' };

export default async function PagePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense>
      <PageDetailView id={id} />
    </Suspense>
  );
}
