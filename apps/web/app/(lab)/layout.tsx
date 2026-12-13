import type { ReactNode } from 'react';

import { LabNav } from '@/components/lab/nav';

export default function LabLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen md:flex">
      <LabNav />
      <main className="mx-auto w-full max-w-6xl px-4 pb-16 pt-6 md:px-8 md:pt-8">{children}</main>
    </div>
  );
}
