import type { Metadata } from 'next';

import { NpcRoom } from './npc-room';

export const metadata: Metadata = { title: 'NPC · Content Lab' };

export default async function NpcPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <NpcRoom id={id} />;
}
