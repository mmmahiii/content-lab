import type { Metadata } from 'next';

import { AssetDetail } from './asset-detail';

export const metadata: Metadata = { title: 'Asset · Content Lab' };

export default async function AssetPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AssetDetail id={id} />;
}
