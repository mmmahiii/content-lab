import type { Metadata } from 'next';

import { ReelList } from './reel-list';

export const metadata: Metadata = { title: 'Reels · Content Lab' };

export default function ReelsPage() {
  return <ReelList />;
}
