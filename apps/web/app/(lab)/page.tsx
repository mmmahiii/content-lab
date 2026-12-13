import type { Metadata } from 'next';

import { ControlPanel } from './control-panel';

export const metadata: Metadata = { title: 'Control panel · Content Lab' };

export default function HomePage() {
  return <ControlPanel />;
}
