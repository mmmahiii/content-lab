import type { Metadata } from 'next';

import { EyesBoard } from './eyes-board';

export const metadata: Metadata = { title: 'Eyes · Content Lab' };

export default function EyesPage() {
  return <EyesBoard />;
}
