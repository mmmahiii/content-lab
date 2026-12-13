import type { Metadata } from 'next';
import { Suspense } from 'react';

import { AssetBankView } from './asset-bank';

export const metadata: Metadata = { title: 'Asset bank · Content Lab' };

export default function AssetsPage() {
  return (
    <Suspense>
      <AssetBankView />
    </Suspense>
  );
}
