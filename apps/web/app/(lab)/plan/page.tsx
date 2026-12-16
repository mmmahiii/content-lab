import type { Metadata } from 'next';

import { PlanMap } from './plan-map';

export const metadata: Metadata = { title: 'The plan · Content Lab' };

export default function PlanPage() {
  return <PlanMap />;
}
