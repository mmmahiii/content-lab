import type { Metadata } from 'next';

import { EarsView } from './ears-view';

export const metadata: Metadata = { title: 'Ears · Content Lab' };

export default function EarsPage() {
  return <EarsView />;
}
