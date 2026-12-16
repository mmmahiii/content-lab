import type { Metadata } from 'next';

import { NpcFloor } from './npc-floor';

export const metadata: Metadata = { title: 'Your NPCs · Content Lab' };

export default function HomePage() {
  return <NpcFloor />;
}
