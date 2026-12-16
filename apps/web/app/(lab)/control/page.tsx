import type { Metadata } from 'next';

import { ControlPanel } from '../control-panel';

export const metadata: Metadata = { title: 'Control panel · Content Lab' };

export default function ControlPage() {
  return <ControlPanel />;
}
