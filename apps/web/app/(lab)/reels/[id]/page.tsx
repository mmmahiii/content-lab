import type { Metadata } from 'next';

import { ReelDetailView } from './reel-detail';

export const metadata: Metadata = { title: 'Reel · Content Lab' };

export default async function ReelPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ReelDetailView id={id} />;
}
